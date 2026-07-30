from typing import Literal, Optional
from pydantic import BaseModel, Field

Backend = Literal["gcp", "knative"]
TriggerType = Literal["http", "pubsub", "storage", "scheduled"]


class FunctionSummary(BaseModel):
    """One row in the unified dashboard list, regardless of backend."""
    name: str
    backend: Backend
    status: str  # e.g. ACTIVE, DEPLOYING, FAILED, Ready, Unknown
    trigger_type: TriggerType
    runtime_or_image: str
    region_or_namespace: str
    url: Optional[str] = None
    updated_at: Optional[str] = None


class CreateFunctionRequest(BaseModel):
    backend: Backend
    name: str = Field(..., pattern=r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$")
    trigger_type: TriggerType = "http"

    # --- GCP Cloud Functions fields (used when backend == "gcp") ---
    runtime: Optional[str] = None            # e.g. "python312", "java21"
    entry_point: Optional[str] = None
    source_archive_bucket: Optional[str] = None
    source_archive_object: Optional[str] = None
    region: Optional[str] = None
    pubsub_topic: Optional[str] = None        # required if trigger_type == pubsub
    storage_bucket: Optional[str] = None      # required if trigger_type == storage

    # --- Knative fields (used when backend == "knative") ---
    image: Optional[str] = None               # container image, e.g. gcr.io/proj/fn:v1
    namespace: Optional[str] = None
    cpu_limit: Optional[str] = "1"
    memory_limit: Optional[str] = "256Mi"
    concurrency: Optional[int] = 100
    min_scale: Optional[int] = 0
    max_scale: Optional[int] = 10
    env_vars: Optional[dict[str, str]] = None
    secret_refs: Optional[list[str]] = None   # names of pre-existing k8s Secrets
                                               # (same namespace) to inject via envFrom -
                                               # values resolved by the cluster, never
                                               # seen by whoever calls this API


class InvokeRequest(BaseModel):
    method: str = "POST"
    path: str = ""
    body: str = "{}"


class InvokeResponse(BaseModel):
    status_code: int
    headers: dict[str, str]
    body: str


class MetricSeries(BaseModel):
    timestamps: list[float]
    values: list[float]


class MetricsResponse(BaseModel):
    backend: Backend
    name: str
    request_rate: MetricSeries
    error_rate: MetricSeries
    latency_p50_ms: MetricSeries
    latency_p99_ms: MetricSeries
    instance_count: Optional[MetricSeries] = None
    cpu_usage_cores: Optional[MetricSeries] = None
    memory_usage_bytes: Optional[MetricSeries] = None
