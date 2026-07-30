"""
GCP Cloud Functions (2nd gen, which itself runs on Cloud Run/Knative under
the hood) provider. Uses the official google-cloud-functions and
google-cloud-monitoring clients.

Auth: relies on Application Default Credentials - run
`gcloud auth application-default login` locally, or attach a service
account with roles/cloudfunctions.developer + roles/monitoring.viewer
when running in GCP.
"""
import asyncio
import time

from google.cloud import functions_v2
from google.cloud import monitoring_v3

from app.config import settings
from app.models import CreateFunctionRequest, FunctionSummary, MetricsResponse, MetricSeries
from app.providers.base import FunctionProvider

_STATE_MAP = {
    functions_v2.Function.State.ACTIVE: "ACTIVE",
    functions_v2.Function.State.FAILED: "FAILED",
    functions_v2.Function.State.DEPLOYING: "DEPLOYING",
    functions_v2.Function.State.DELETING: "DELETING",
    functions_v2.Function.State.UNKNOWN: "UNKNOWN",
}


class GCPFunctionsProvider(FunctionProvider):
    def __init__(self):
        self._client = functions_v2.FunctionServiceClient()
        self._monitoring = monitoring_v3.MetricServiceClient()

    def _parent(self, region: str | None = None) -> str:
        region = region or settings.gcp_default_region
        return f"projects/{settings.gcp_project_id}/locations/{region}"

    def _full_name(self, name: str, region: str | None = None) -> str:
        return f"{self._parent(region)}/functions/{name}"

    # ---- list ----
    async def list_functions(self) -> list[FunctionSummary]:
        def _sync_list():
            # "-" as the location wildcard lists across all regions
            parent = f"projects/{settings.gcp_project_id}/locations/-"
            req = functions_v2.ListFunctionsRequest(parent=parent)
            out = []
            for fn in self._client.list_functions(request=req):
                short_name = fn.name.rsplit("/", 1)[-1]
                region = fn.name.split("/locations/")[1].split("/")[0]
                trigger = "http"
                if fn.event_trigger and fn.event_trigger.event_type:
                    if "pubsub" in fn.event_trigger.event_type:
                        trigger = "pubsub"
                    elif "storage" in fn.event_trigger.event_type:
                        trigger = "storage"
                out.append(
                    FunctionSummary(
                        name=short_name,
                        backend="gcp",
                        status=_STATE_MAP.get(fn.state, "UNKNOWN"),
                        trigger_type=trigger,
                        runtime_or_image=fn.build_config.runtime,
                        region_or_namespace=region,
                        url=fn.service_config.uri or None,
                        updated_at=fn.update_time.rfc3339() if fn.update_time else None,
                    )
                )
            return out

        return await asyncio.to_thread(_sync_list)

    # ---- create ----
    async def create_function(self, req: CreateFunctionRequest) -> FunctionSummary:
        def _sync_create():
            region = req.region or settings.gcp_default_region
            parent = self._parent(region)

            build_config = functions_v2.BuildConfig(
                runtime=req.runtime or "python312",
                entry_point=req.entry_point or "main",
                source=functions_v2.Source(
                    storage_source=functions_v2.StorageSource(
                        bucket=req.source_archive_bucket,
                        object_=req.source_archive_object,
                    )
                ),
            )
            service_config = functions_v2.ServiceConfig(
                environment_variables=req.env_vars or {},
                available_memory="256M",
                timeout_seconds=60,
            )

            event_trigger = None
            if req.trigger_type == "pubsub":
                event_trigger = functions_v2.EventTrigger(
                    event_type="google.cloud.pubsub.topic.v1.messagePublished",
                    pubsub_topic=f"projects/{settings.gcp_project_id}/topics/{req.pubsub_topic}",
                )
            elif req.trigger_type == "storage":
                event_trigger = functions_v2.EventTrigger(
                    event_type="google.cloud.storage.object.v1.finalized",
                    event_filters=[
                        functions_v2.EventFilter(attribute="bucket", value=req.storage_bucket)
                    ],
                )
            # "http" and "scheduled" (scheduled = Cloud Scheduler -> HTTP
            # target) both deploy as a plain HTTP function.

            function = functions_v2.Function(
                name=self._full_name(req.name, region),
                build_config=build_config,
                service_config=service_config,
                event_trigger=event_trigger,
            )
            op = self._client.create_function(
                request=functions_v2.CreateFunctionRequest(
                    parent=parent, function_id=req.name, function=function
                )
            )
            result = op.result(timeout=540)  # deploys are slow, this can take minutes
            return FunctionSummary(
                name=req.name,
                backend="gcp",
                status=_STATE_MAP.get(result.state, "UNKNOWN"),
                trigger_type=req.trigger_type,
                runtime_or_image=result.build_config.runtime,
                region_or_namespace=region,
                url=result.service_config.uri or None,
            )

        return await asyncio.to_thread(_sync_create)

    # ---- delete ----
    async def delete_function(self, name: str, **scope) -> None:
        region = scope.get("region") or settings.gcp_default_region

        def _sync_delete():
            op = self._client.delete_function(
                request=functions_v2.DeleteFunctionRequest(name=self._full_name(name, region))
            )
            op.result(timeout=300)

        await asyncio.to_thread(_sync_delete)

    # ---- metrics ----
    async def get_metrics(self, name: str, range_minutes: int, **scope) -> MetricsResponse:
        def _sync_metrics():
            now = time.time()
            interval = monitoring_v3.TimeInterval(
                start_time={"seconds": int(now - range_minutes * 60)},
                end_time={"seconds": int(now)},
            )
            aggregation_rate = monitoring_v3.Aggregation(
                alignment_period={"seconds": 60},
                per_series_aligner=monitoring_v3.Aggregation.Aligner.ALIGN_RATE,
            )

            def _query(metric_type: str, extra_filter: str = "", aligner=None):
                agg = aggregation_rate
                if aligner:
                    agg = monitoring_v3.Aggregation(
                        alignment_period={"seconds": 60}, per_series_aligner=aligner
                    )
                flt = (
                    f'metric.type="{metric_type}" AND '
                    f'resource.labels.function_name="{name}"{extra_filter}'
                )
                results = self._monitoring.list_time_series(
                    request=monitoring_v3.ListTimeSeriesRequest(
                        name=f"projects/{settings.gcp_project_id}",
                        filter=flt,
                        interval=interval,
                        aggregation=agg,
                        view=monitoring_v3.ListTimeSeriesRequest.TimeSeriesView.FULL,
                    )
                )
                ts, vs = [], []
                for series in results:
                    for point in series.points:
                        ts.append(point.interval.end_time.timestamp())
                        val = point.value.double_value or point.value.int64_value
                        vs.append(val)
                return MetricSeries(timestamps=ts, values=vs)

            request_rate = _query("cloudfunctions.googleapis.com/function/execution_count")
            error_rate = _query(
                "cloudfunctions.googleapis.com/function/execution_count",
                extra_filter=' AND metric.labels.status!="ok"',
            )
            latency_p50 = _query(
                "cloudfunctions.googleapis.com/function/execution_times",
                aligner=monitoring_v3.Aggregation.Aligner.ALIGN_PERCENTILE_50,
            )
            latency_p99 = _query(
                "cloudfunctions.googleapis.com/function/execution_times",
                aligner=monitoring_v3.Aggregation.Aligner.ALIGN_PERCENTILE_99,
            )
            instance_count = _query(
                "cloudfunctions.googleapis.com/function/active_instances",
                aligner=monitoring_v3.Aggregation.Aligner.ALIGN_MEAN,
            )
            # convert nanoseconds -> ms for latency, GCP reports these in ns
            latency_p50.values = [v / 1e6 for v in latency_p50.values]
            latency_p99.values = [v / 1e6 for v in latency_p99.values]

            return MetricsResponse(
                backend="gcp",
                name=name,
                request_rate=request_rate,
                error_rate=error_rate,
                latency_p50_ms=latency_p50,
                latency_p99_ms=latency_p99,
                instance_count=instance_count,
            )

        return await asyncio.to_thread(_sync_metrics)
