import { useState } from "react";
import { createFunction } from "../api.js";

const initial = {
  backend: "knative",
  name: "",
  trigger_type: "http",
  image: "",
  cpu_limit: "1",
  memory_limit: "256Mi",
  concurrency: 100,
  min_scale: 0,
  max_scale: 10,
};

const NAME_PATTERN = /^[a-z][a-z0-9-]{1,61}[a-z0-9]$/;
const MEMORY_PATTERN = /^[0-9]+(Mi|Gi)$/;
const CPU_PATTERN = /^[0-9]+(\.[0-9]+)?m?$/;

function validate(form, envText) {
  const errors = [];

  if (!NAME_PATTERN.test(form.name)) {
    errors.push(
      "Name must be lowercase alphanumeric with dashes, start with a letter, 3-63 chars (e.g. my-function)."
    );
  }
  if (!form.image.trim()) {
    errors.push("Container image is required.");
  }
  if (!CPU_PATTERN.test(form.cpu_limit.trim())) {
    errors.push("CPU limit must look like \"1\", \"0.5\", or \"500m\".");
  }
  if (!MEMORY_PATTERN.test(form.memory_limit.trim())) {
    errors.push("Memory limit must look like \"256Mi\" or \"1Gi\".");
  }
  const concurrency = Number(form.concurrency);
  if (!Number.isInteger(concurrency) || concurrency < 1) {
    errors.push("Concurrency must be a positive integer.");
  }
  const minScale = Number(form.min_scale);
  const maxScale = Number(form.max_scale);
  if (!Number.isInteger(minScale) || minScale < 0) {
    errors.push("Min instances must be a non-negative integer.");
  }
  if (!Number.isInteger(maxScale) || maxScale < 1) {
    errors.push("Max instances must be a positive integer.");
  }
  if (Number.isInteger(minScale) && Number.isInteger(maxScale) && minScale > maxScale) {
    errors.push("Min instances can't be greater than max instances.");
  }

  let envVars = {};
  const trimmedEnv = envText.trim();
  if (trimmedEnv) {
    try {
      const parsed = JSON.parse(trimmedEnv);
      if (typeof parsed !== "object" || Array.isArray(parsed) || parsed === null) {
        errors.push("Environment variables must be a JSON object, e.g. {\"KEY\": \"value\"}.");
      } else {
        for (const [k, v] of Object.entries(parsed)) {
          if (typeof v === "object") {
            errors.push(`Environment variable "${k}" must be a string or number, not an object/array.`);
          } else {
            envVars[k] = String(v);
          }
        }
      }
    } catch {
      errors.push("Environment variables field isn't valid JSON.");
    }
  }

  return { errors, envVars };
}

export default function CreateFunctionModal({ onClose, onCreated }) {
  const [form, setForm] = useState(initial);
  const [envText, setEnvText] = useState("{}");
  const [secretRefsText, setSecretRefsText] = useState("");
  const [advanced, setAdvanced] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errors, setErrors] = useState([]);
  const [apiError, setApiError] = useState(null);

  const set = (key) => (e) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const submit = async () => {
    const { errors: validationErrors, envVars } = validate(form, envText);
    if (validationErrors.length > 0) {
      setErrors(validationErrors);
      setApiError(null);
      return;
    }
    setErrors([]);
    setApiError(null);
    setSubmitting(true);
    const secretRefs = secretRefsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      await createFunction({
        ...form,
        env_vars: envVars,
        secret_refs: secretRefs.length > 0 ? secretRefs : null,
      });
      onCreated();
    } catch (e) {
      setApiError(e.response?.data?.detail || e.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>Create function</h2>

        {apiError && <div className="error-banner">{apiError}</div>}
        {errors.length > 0 && (
          <div className="error-banner">
            <ul className="error-list">
              {errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="field">
          <label>Name</label>
          <input value={form.name} onChange={set("name")} placeholder="olx-data-sharing" />
        </div>
        <div className="field">
          <label>Container image</label>
          <input
            value={form.image}
            onChange={set("image")}
            placeholder="asia-south1-docker.pkg.dev/sublime-amp-160011/kapture-microservice/olx-data-sharing:f528b90"
          />
        </div>

        <button
          type="button"
          className="advanced-toggle"
          onClick={() => setAdvanced((a) => !a)}
        >
          {advanced ? "▾" : "▸"} Runtime, build, connections and security settings
        </button>

        {advanced && (
          <div className="advanced-section">
            <div className="field">
              <label>CPU limit</label>
              <input value={form.cpu_limit} onChange={set("cpu_limit")} />
            </div>
            <div className="field">
              <label>Memory limit</label>
              <input value={form.memory_limit} onChange={set("memory_limit")} />
            </div>
            <div className="field">
              <label>Concurrency</label>
              <input type="number" value={form.concurrency} onChange={set("concurrency")} />
            </div>
            <div className="field">
              <label>Min / max instances</label>
              <div className="input-row">
                <input type="number" value={form.min_scale} onChange={set("min_scale")} />
                <input type="number" value={form.max_scale} onChange={set("max_scale")} />
              </div>
            </div>
            <div className="field">
              <label>Environment variables (JSON object) — optional</label>
              <textarea
                rows={4}
                value={envText}
                onChange={(e) => setEnvText(e.target.value)}
                placeholder={'{"MAIN_HOST": "host.minikube.internal", "MAIN_DB": "adjetter"}'}
              />
            </div>
            <div className="field">
              <label>
                Secret references — optional, comma-separated names of
                pre-existing Kubernetes Secrets to inject as env vars
              </label>
              <input
                value={secretRefsText}
                onChange={(e) => setSecretRefsText(e.target.value)}
                placeholder="kapture-function-config"
              />
            </div>
          </div>
        )}

        <div className="modal-actions">
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="btn" onClick={submit} disabled={submitting}>
            {submitting ? "Creating..." : "Create"}
          </button>
        </div>
      </div>
    </div>
  );
}
