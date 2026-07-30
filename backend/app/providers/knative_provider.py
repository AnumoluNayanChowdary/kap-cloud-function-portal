"""
Knative Serving provider. Talks to the Knative CRDs directly via the
Kubernetes API (no `kn` CLI dependency), and reads metrics from Prometheus
(kube-prometheus-stack + knative-extensions/monitoring ServiceMonitors -
see backend/README.md for the one-time cluster setup this depends on).

Auth to the cluster:
- In-cluster (recommended for production): run this backend as a Deployment
  in the GKE cluster with a ServiceAccount bound via RBAC to the
  serving.knative.dev Service resource (get/list/create/delete).
- Local dev: `gcloud container clusters get-credentials <cluster> --region <region>`
  writes a kubeconfig; set kube_in_cluster=False and point kube_config_path at it.

IMPORTANT: Knative's default request-metrics-protocol changed to OTLP in
recent versions. For the Prometheus queries below to return data, the
knative-serving config-observability ConfigMap needs:
    metrics-protocol: prometheus
    request-metrics-protocol: prometheus
"""
import asyncio
import time
from urllib.parse import urlsplit

import httpx
from kubernetes import client, config
from kubernetes.client.rest import ApiException

from app.config import settings
from app.models import CreateFunctionRequest, FunctionSummary, MetricsResponse, MetricSeries
from app.providers.base import FunctionProvider

GROUP = "serving.knative.dev"
VERSION = "v1"
PLURAL = "services"


def _load_kube():
    if settings.kube_in_cluster:
        config.load_incluster_config()
    else:
        config.load_kube_config(config_file=settings.kube_config_path)
    return client.CustomObjectsApi()


class KnativeProvider(FunctionProvider):
    def __init__(self):
        self._api = _load_kube()
        self._prom = settings.prometheus_url

    def _ns(self, namespace: str | None) -> str:
        return namespace or settings.knative_default_namespace

    def _get_service(self, name: str, namespace: str) -> dict:
        return self._api.get_namespaced_custom_object(
            group=GROUP, version=VERSION, namespace=namespace, plural=PLURAL, name=name
        )

    # ---- list ----
    async def list_functions(self) -> list[FunctionSummary]:
        def _sync_list():
            out = []
            # "-" would list cluster-wide but requires broader RBAC; default
            # to the configured namespace, and let callers add more namespaces
            # if they split functions across them.
            ns = self._ns(None)
            items = self._api.list_namespaced_custom_object(
                group=GROUP, version=VERSION, namespace=ns, plural=PLURAL
            )["items"]
            for svc in items:
                status = "Unknown"
                for cond in svc.get("status", {}).get("conditions", []):
                    if cond.get("type") == "Ready":
                        status = "Ready" if cond.get("status") == "True" else "NotReady"
                containers = svc["spec"]["template"]["spec"]["containers"]
                image = containers[0]["image"] if containers else ""
                out.append(
                    FunctionSummary(
                        name=svc["metadata"]["name"],
                        backend="knative",
                        status=status,
                        trigger_type="http",  # Eventing Triggers would be listed separately
                        runtime_or_image=image,
                        region_or_namespace=ns,
                        url=svc.get("status", {}).get("url"),
                        updated_at=svc["metadata"].get("creationTimestamp"),
                    )
                )
            return out

        return await asyncio.to_thread(_sync_list)

    def _manifest(self, req: CreateFunctionRequest, ns: str) -> dict:
        env = [{"name": k, "value": v} for k, v in (req.env_vars or {}).items()]
        return {
            "apiVersion": f"{GROUP}/{VERSION}",
            "kind": "Service",
            "metadata": {"name": req.name, "namespace": ns},
            "spec": {
                "template": {
                    "metadata": {
                        "annotations": {
                            "autoscaling.knative.dev/minScale": str(req.min_scale or 0),
                            "autoscaling.knative.dev/maxScale": str(req.max_scale or 10),
                        }
                    },
                    "spec": {
                        "containerConcurrency": req.concurrency or 100,
                        **(
                            {"imagePullSecrets": [{"name": settings.image_pull_secret}]}
                            if settings.image_pull_secret
                            else {}
                        ),
                        "containers": [
                            {
                                "image": req.image,
                                "env": env,
                                **(
                                    {"envFrom": [{"secretRef": {"name": s}} for s in req.secret_refs]}
                                    if req.secret_refs
                                    else {}
                                ),
                                "resources": {
                                    "limits": {
                                        "cpu": req.cpu_limit or "1",
                                        "memory": req.memory_limit or "256Mi",
                                    }
                                },
                            }
                        ],
                    },
                }
            },
        }

    # ---- create ----
    async def create_function(self, req: CreateFunctionRequest) -> FunctionSummary:
        ns = self._ns(req.namespace)
        manifest = self._manifest(req, ns)

        def _sync_create():
            self._api.create_namespaced_custom_object(
                group=GROUP, version=VERSION, namespace=ns, plural=PLURAL, body=manifest
            )
            return FunctionSummary(
                name=req.name,
                backend="knative",
                status="Deploying",
                trigger_type=req.trigger_type,
                runtime_or_image=req.image or "",
                region_or_namespace=ns,
                url=None,
            )

        return await asyncio.to_thread(_sync_create)

    # ---- upsert (what CI calls on every deploy) ----
    async def upsert_function(self, req: CreateFunctionRequest) -> FunctionSummary:
        ns = self._ns(req.namespace)
        manifest = self._manifest(req, ns)

        def _sync_upsert():
            try:
                self._api.create_namespaced_custom_object(
                    group=GROUP, version=VERSION, namespace=ns, plural=PLURAL, body=manifest
                )
                status = "Deploying"
            except ApiException as e:
                if e.status != 409:
                    raise
                # already exists - merge-patch spec only; any change under
                # spec.template triggers a new Knative Revision automatically,
                # same as `kubectl apply` would.
                self._api.patch_namespaced_custom_object(
                    group=GROUP, version=VERSION, namespace=ns, plural=PLURAL,
                    name=req.name, body={"spec": manifest["spec"]},
                )
                status = "Updating"
            return FunctionSummary(
                name=req.name,
                backend="knative",
                status=status,
                trigger_type=req.trigger_type,
                runtime_or_image=req.image or "",
                region_or_namespace=ns,
                url=None,
            )

        return await asyncio.to_thread(_sync_upsert)

    # ---- delete ----
    async def delete_function(self, name: str, **scope) -> None:
        ns = self._ns(scope.get("namespace"))

        def _sync_delete():
            self._api.delete_namespaced_custom_object(
                group=GROUP, version=VERSION, namespace=ns, plural=PLURAL, name=name
            )

        await asyncio.to_thread(_sync_delete)

    # ---- metrics ----
    async def get_metrics(self, name: str, range_minutes: int, **scope) -> MetricsResponse:
        ns = self._ns(scope.get("namespace"))
        now = time.time()
        start = now - range_minutes * 60
        step = "60s"

        async def _range_query(promql: str) -> MetricSeries:
            async with httpx.AsyncClient(timeout=15) as c:
                resp = await c.get(
                    f"{self._prom}/api/v1/query_range",
                    params={"query": promql, "start": start, "end": now, "step": step},
                )
                resp.raise_for_status()
                data = resp.json()["data"]["result"]
                if not data:
                    return MetricSeries(timestamps=[], values=[])
                # single aggregated series expected; take the first
                pairs = data[0]["values"]
                return MetricSeries(
                    timestamps=[float(p[0]) for p in pairs],
                    values=[float(p[1]) for p in pairs],
                )

        label_sel = f'namespace_name="{ns}", revision_name="{name}"'
        pod_sel = f'namespace="{ns}", pod=~"{name}-.*"'
        deploy_sel = f'namespace="{ns}", deployment=~"{name}-.*"'

        request_rate, error_rate, p50, p99, instances, cpu, mem = await asyncio.gather(
            _range_query(f"sum(rate(revision_request_count{{{label_sel}}}[1m]))"),
            _range_query(
                f'sum(rate(revision_request_count{{{label_sel}, response_code_class="5xx"}}[1m]))'
            ),
            _range_query(
                f"histogram_quantile(0.50, sum(rate(revision_request_latencies_bucket"
                f"{{{label_sel}}}[1m])) by (le)) * 1000"
            ),
            _range_query(
                f"histogram_quantile(0.99, sum(rate(revision_request_latencies_bucket"
                f"{{{label_sel}}}[1m])) by (le)) * 1000"
            ),
            _range_query(f"sum(kube_deployment_status_replicas{{{deploy_sel}}})"),
            _range_query(f"sum(rate(container_cpu_usage_seconds_total{{{pod_sel}}}[1m]))"),
            _range_query(f"sum(container_memory_working_set_bytes{{{pod_sel}}})"),
        )

        return MetricsResponse(
            backend="knative",
            name=name,
            request_rate=request_rate,
            error_rate=error_rate,
            latency_p50_ms=p50,
            latency_p99_ms=p99,
            instance_count=instances,
            cpu_usage_cores=cpu,
            memory_usage_bytes=mem,
        )

    # ---- invoke ----
    async def invoke_function(self, name: str, method: str, path: str, body: str, **scope) -> dict:
        ns = self._ns(scope.get("namespace"))

        def _sync_get_url():
            svc = self._get_service(name, ns)
            return svc.get("status", {}).get("url")

        url = await asyncio.to_thread(_sync_get_url)
        if not url:
            raise RuntimeError(f"'{name}' has no ready URL yet")
        host = urlsplit(url).hostname

        # Every ksvc shares the same Kourier gateway; the Host header (read
        # fresh off this function's own status, never hardcoded) is what
        # routes the request to the right revision.
        async with httpx.AsyncClient(timeout=60) as c:
            resp = await c.request(
                method,
                settings.kourier_gateway_url.rstrip("/") + "/" + path.lstrip("/"),
                headers={"Host": host, "Content-Type": "application/json"},
                content=body.encode() if body else None,
            )
        return {
            "status_code": resp.status_code,
            "headers": dict(resp.headers),
            "body": resp.text,
        }
