import { useState } from "react";
import { invokeFunction } from "../api.js";

export default function InvokeModal({ fn, onClose }) {
  const [method, setMethod] = useState("POST");
  const [path, setPath] = useState("/");
  const [body, setBody] = useState("{}");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const run = async () => {
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const res = await invokeFunction(fn.backend, fn.name, {
        namespace: fn.region_or_namespace,
        method,
        path,
        body,
      });
      setResult(res);
    } catch (e) {
      setError(e.response?.data?.detail || e.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>
          Execute <span className="mono">{fn.name}</span>
        </h2>
        <div className="field">
          <label>URL</label>
          <div className="mono url-readout">{fn.url}</div>
        </div>

        <div className="field">
          <label>Method</label>
          <select value={method} onChange={(e) => setMethod(e.target.value)}>
            <option>GET</option>
            <option>POST</option>
            <option>PUT</option>
            <option>DELETE</option>
          </select>
        </div>
        <div className="field">
          <label>Path</label>
          <input value={path} onChange={(e) => setPath(e.target.value)} placeholder="/" />
        </div>
        <div className="field">
          <label>Request body (JSON)</label>
          <textarea rows={5} value={body} onChange={(e) => setBody(e.target.value)} />
        </div>

        {error && <div className="error-banner">{error}</div>}

        {result && (
          <div className="field">
            <label>
              Response — <span className={result.status_code < 400 ? "text-ok" : "text-err"}>
                {result.status_code}
              </span>
            </label>
            <pre className="response-box">{result.body}</pre>
          </div>
        )}

        <div className="modal-actions">
          <button className="btn btn-secondary" onClick={onClose}>
            Close
          </button>
          <button className="btn" onClick={run} disabled={running}>
            {running ? "Running..." : "Execute"}
          </button>
        </div>
      </div>
    </div>
  );
}
