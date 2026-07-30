import { useEffect, useState, useCallback } from "react";
import FunctionsTable from "./components/FunctionsTable.jsx";
import MetricsPanel from "./components/MetricsPanel.jsx";
import CreateFunctionModal from "./components/CreateFunctionModal.jsx";
import InvokeModal from "./components/InvokeModal.jsx";
import { listFunctions, providerHealth, deleteFunction } from "./api.js";

export default function App() {
  const [functions, setFunctions] = useState([]);
  const [health, setHealth] = useState({});
  const [selected, setSelected] = useState(null);
  const [invoking, setInvoking] = useState(null);
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(() => {
    setLoading(true);
    Promise.all([listFunctions(), providerHealth()])
      .then(([fns, h]) => {
        setFunctions(fns);
        setHealth(h);
        setError(null);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 30000); // keep the list/status fresh
    return () => clearInterval(interval);
  }, [refresh]);

  const handleDelete = async (fn) => {
    if (!confirm(`Delete ${fn.name} (${fn.backend})? This can't be undone.`)) return;
    await deleteFunction(fn.backend, fn.name, {
      namespace: fn.region_or_namespace,
      region: fn.region_or_namespace,
    });
    if (selected?.name === fn.name) setSelected(null);
    refresh();
  };

  return (
    <>
      <header className="topbar">
        <div className="topbar-brand">
          <img src="/kapture-logo.png" alt="Kapture" className="brand-logo" />
          <span className="brand-divider" />
          <span className="brand-title">Cloud Functions</span>
        </div>
        <div className="topbar-actions">
          <div className="health-row">
            {Object.entries(health).map(([name, status]) => (
              <span key={name} className="health-pill">
                <span
                  className="health-dot"
                  style={{ background: status === "ok" ? "var(--ok-color)" : "var(--err-color)" }}
                />
                {name}
              </span>
            ))}
          </div>
          <button className="btn" onClick={() => setShowCreate(true)}>
            + Create function
          </button>
        </div>
      </header>

      <div className="app">
        <div className="breadcrumb">Functions</div>

        {error && <div className="error-banner">Couldn't load functions: {error}</div>}

        <div className="card">
          {loading ? (
            <div className="loading-state">Loading...</div>
          ) : (
            <FunctionsTable
              functions={functions}
              onSelect={setSelected}
              onInvoke={setInvoking}
              onDelete={handleDelete}
            />
          )}
        </div>

        {selected && <MetricsPanel fn={selected} onClose={() => setSelected(null)} />}

        {invoking && <InvokeModal fn={invoking} onClose={() => setInvoking(null)} />}

        {showCreate && (
          <CreateFunctionModal
            onClose={() => setShowCreate(false)}
            onCreated={() => {
              setShowCreate(false);
              refresh();
            }}
          />
        )}
      </div>
    </>
  );
}
