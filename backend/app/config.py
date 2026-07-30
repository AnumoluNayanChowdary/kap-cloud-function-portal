"""
Central configuration, loaded from environment variables (.env in dev).
Nothing here is hardcoded to a specific project/cluster on purpose -
fill in your own values via .env (copy .env.example).
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- GCP Cloud Functions backend ---
    gcp_project_id: str = ""
    gcp_default_region: str = "us-central1"

    # --- Knative backend ---
    # If running the API inside the same GKE cluster as Knative, leave
    # kube_in_cluster=True and it will use the pod's service account.
    # If running locally against a GKE cluster, set kube_in_cluster=False
    # and point kube_config_path at a kubeconfig with GKE credentials
    # (gcloud container clusters get-credentials ... writes this for you).
    kube_in_cluster: bool = False
    kube_config_path: str = "~/.kube/config"
    knative_default_namespace: str = "default"

    # Name of a pre-existing kubernetes.io/dockerconfigjson Secret (in the same
    # namespace as deployed functions) used to pull private-registry images.
    # Configured once here, not asked from whoever is using the portal - leave
    # blank if images are public or only ever built into the cluster's own
    # docker daemon (as kapture-cloud-function:local currently is).
    image_pull_secret: str = ""

    # --- Metrics ---
    # Self-hosted Prometheus (e.g. kube-prometheus-stack) URL, reachable
    # from wherever this backend runs. Port-forward or expose internally:
    #   kubectl port-forward -n observability svc/knative-kube-prometheus-st-prometheus 9090:9090
    prometheus_url: str = "http://localhost:9090"

    # --- Invoking functions ---
    # Every Knative Service shares the same Kourier gateway; routing to the
    # right revision happens purely via the Host header (set to the
    # function's own status.url hostname - never hardcoded per-function).
    # In-cluster, that gateway is reachable directly; from a laptop it's
    # reachable through `kubectl port-forward -n kourier-system svc/kourier-internal <port>:80`.
    kourier_gateway_url: str = "http://kourier-internal.kourier-system.svc.cluster.local"

    # --- Auth (existing Keycloak instance, not deployed by this repo) ---
    # Standard OIDC - fill these in from your Keycloak realm's client
    # (Realm settings -> Clients -> your client -> Credentials/Settings).
    keycloak_server_url: str = "https://keycloak.example.com"
    keycloak_realm: str = "kapture"
    keycloak_client_id: str = ""
    keycloak_client_secret: str = ""

    # Where Keycloak redirects back to after login - must be registered as a
    # valid redirect URI on the Keycloak client.
    oidc_redirect_uri: str = "http://localhost:8000/auth/callback"

    # Signs the session cookie - not the Keycloak secret, just this portal's
    # own cookie-signing key. Generate a real one before running for real:
    #   python3 -c "import secrets; print(secrets.token_hex(32))"
    session_secret_key: str = "dev-only-change-me"

    # Only emails on this domain can complete login, even if Keycloak itself
    # would authenticate them - a second gate in front of the portal itself.
    allowed_email_domain: str = "kapturecrm.com"

    # Separate credential for machine callers (CI) that can't do an
    # interactive browser login - sent as `Authorization: Bearer <key>`.
    # Generate a real one before using: python3 -c "import secrets; print(secrets.token_urlsafe(32))"
    # Leave blank to disable machine access entirely (only human OIDC login works).
    portal_api_key: str = ""

    class Config:
        env_file = ".env"


settings = Settings()
