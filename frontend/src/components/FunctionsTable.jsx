import BackendBadge from "./BackendBadge.jsx";

function statusClass(status) {
  const s = status.toLowerCase();
  if (["active", "ready"].includes(s)) return "status-ok";
  if (["deploying", "notready"].includes(s)) return "status-warn";
  if (["failed", "error"].includes(s)) return "status-err";
  return "";
}

export default function FunctionsTable({ functions, onSelect, onInvoke, onDelete }) {
  if (functions.length === 0) {
    return (
      <div className="empty-state">
        No functions yet. Click <strong>Create function</strong> to deploy one.
      </div>
    );
  }

  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>Backend</th>
            <th>Status</th>
            <th>Trigger</th>
            <th>Runtime / image</th>
            <th>Namespace</th>
            <th>URL</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {functions.map((fn) => (
            <tr key={`${fn.backend}-${fn.name}`}>
              <td className="mono">{fn.name}</td>
              <td><BackendBadge backend={fn.backend} /></td>
              <td>
                <span className={`status-dot ${statusClass(fn.status)}`}>{fn.status}</span>
              </td>
              <td>{fn.trigger_type}</td>
              <td className="mono">{fn.runtime_or_image}</td>
              <td className="mono">{fn.region_or_namespace}</td>
              <td className="mono url-cell" title={fn.url || ""}>{fn.url || "—"}</td>
              <td className="row-actions">
                <button className="btn btn-secondary btn-sm" onClick={() => onSelect(fn)}>
                  Metrics
                </button>
                <button className="btn btn-secondary btn-sm" onClick={() => onInvoke(fn)}>
                  Execute
                </button>
                <button className="btn btn-secondary btn-sm btn-danger" onClick={() => onDelete(fn)}>
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
