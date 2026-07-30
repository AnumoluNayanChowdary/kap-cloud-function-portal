import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth import require_user
from app.models import CreateFunctionRequest, FunctionSummary, InvokeRequest, InvokeResponse, MetricsResponse
from app.providers.knative_provider import KnativeProvider

router = APIRouter(prefix="/api/functions", tags=["functions"], dependencies=[Depends(require_user)])

# GCP Cloud Functions backend intentionally not wired up: this portal is only
# managing the local minikube Knative cluster for now.
_providers = {
    "knative": KnativeProvider(),
}


@router.get("", response_model=list[FunctionSummary])
async def list_all_functions():
    """Merged list across every configured backend - this is what the
    dashboard table renders. One backend failing (e.g. no GKE cluster
    configured yet) shouldn't take down the whole list."""
    results: list[FunctionSummary] = []
    tasks = {name: p.list_functions() for name, p in _providers.items()}
    done = await asyncio.gather(*tasks.values(), return_exceptions=True)
    for (backend_name, _), outcome in zip(tasks.items(), done):
        if isinstance(outcome, Exception):
            continue  # surfaced via /api/functions/health instead of failing the page
        results.extend(outcome)
    return results


@router.get("/health")
async def provider_health():
    """Lets the frontend show 'GCP: connected / Knative: unreachable' instead
    of silently dropping rows when one backend errors out."""
    status = {}
    for name, provider in _providers.items():
        try:
            await provider.list_functions()
            status[name] = "ok"
        except Exception as e:
            status[name] = f"error: {e}"
    return status


@router.post("", response_model=FunctionSummary)
async def create_function(req: CreateFunctionRequest):
    provider = _providers.get(req.backend)
    if provider is None:
        raise HTTPException(400, f"Unknown backend '{req.backend}'")
    if req.backend == "knative" and not req.image:
        raise HTTPException(400, "image is required for Knative functions")
    if req.backend == "gcp" and not (req.source_archive_bucket and req.source_archive_object):
        raise HTTPException(400, "source_archive_bucket/object are required for GCP functions")
    try:
        return await provider.create_function(req)
    except Exception as e:
        raise HTTPException(502, f"Deploy failed: {e}")


@router.put("", response_model=FunctionSummary)
async def upsert_function(req: CreateFunctionRequest):
    """Create if missing, update in place (new revision) if it already exists -
    what CI should call on every deploy, so it doesn't need to know ahead of
    time whether this is the function's first deploy or its hundredth."""
    provider = _providers.get(req.backend)
    if provider is None:
        raise HTTPException(400, f"Unknown backend '{req.backend}'")
    if req.backend == "knative" and not req.image:
        raise HTTPException(400, "image is required for Knative functions")
    try:
        return await provider.upsert_function(req)
    except Exception as e:
        raise HTTPException(502, f"Deploy failed: {e}")


@router.delete("/{backend}/{name}")
async def delete_function(
    backend: str,
    name: str,
    namespace: str | None = Query(None),
    region: str | None = Query(None),
):
    provider = _providers.get(backend)
    if provider is None:
        raise HTTPException(400, f"Unknown backend '{backend}'")
    try:
        await provider.delete_function(name, namespace=namespace, region=region)
    except Exception as e:
        raise HTTPException(502, f"Delete failed: {e}")
    return {"deleted": name}


@router.post("/{backend}/{name}/invoke", response_model=InvokeResponse)
async def invoke_function(
    backend: str,
    name: str,
    req: InvokeRequest,
    namespace: str | None = Query(None),
):
    provider = _providers.get(backend)
    if provider is None:
        raise HTTPException(400, f"Unknown backend '{backend}'")
    try:
        return await provider.invoke_function(
            name, req.method, req.path, req.body, namespace=namespace
        )
    except Exception as e:
        raise HTTPException(502, f"Invoke failed: {e}")


@router.get("/{backend}/{name}/metrics", response_model=MetricsResponse)
async def get_metrics(
    backend: str,
    name: str,
    range_minutes: int = Query(60, ge=5, le=1440),
    namespace: str | None = Query(None),
    region: str | None = Query(None),
):
    provider = _providers.get(backend)
    if provider is None:
        raise HTTPException(400, f"Unknown backend '{backend}'")
    try:
        return await provider.get_metrics(
            name, range_minutes, namespace=namespace, region=region
        )
    except Exception as e:
        raise HTTPException(502, f"Metrics query failed: {e}")
