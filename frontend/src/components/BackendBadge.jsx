export default function BackendBadge({ backend }) {
  const label = backend === "gcp" ? "GCP Cloud Functions" : "Knative";
  return <span className={`badge badge-${backend}`}>{label}</span>;
}
