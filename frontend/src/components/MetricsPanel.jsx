import { useEffect, useState } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { getMetrics } from "../api.js";

// Matches the CSS custom properties in styles.css (--accent, --ok-color,
// --warn-color, --err-color, --text-dim) - recharts needs literal color
// strings, so these are kept as the exact hex values, not var() refs.
const CHART_COLOR = {
  accent: "#1a73e8",
  ok: "#188038",
  warn: "#e37400",
  err: "#d93025",
  dim: "#5f6368",
};

function seriesToChartData(series) {
  if (!series || series.timestamps.length === 0) return [];
  return series.timestamps.map((t, i) => ({
    time: new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    value: series.values[i],
  }));
}

function Chart({ title, data, color, unit }) {
  return (
    <div className="chart-box">
      <h4>{title}</h4>
      {data.length === 0 ? (
        <div className="muted-text">No data in range</div>
      ) : (
        <ResponsiveContainer width="100%" height={140}>
          <LineChart data={data}>
            <CartesianGrid strokeDasharray="3 3" stroke="#dadce0" />
            <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#5f6368" }} minTickGap={30} />
            <YAxis tick={{ fontSize: 10, fill: "#5f6368" }} width={40} />
            <Tooltip
              contentStyle={{ background: "#fff", border: "1px solid #dadce0", fontSize: 12 }}
              formatter={(v) => [`${v.toFixed(2)}${unit || ""}`, title]}
            />
            <Line type="monotone" dataKey="value" stroke={color} dot={false} strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}

export default function MetricsPanel({ fn, onClose }) {
  const [metrics, setMetrics] = useState(null);
  const [rangeMinutes, setRangeMinutes] = useState(60);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setMetrics(null);
    setError(null);
    getMetrics(fn.backend, fn.name, {
      namespace: fn.region_or_namespace,
      region: fn.region_or_namespace,
      rangeMinutes,
    })
      .then((data) => !cancelled && setMetrics(data))
      .catch((e) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [fn, rangeMinutes]);

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <strong className="mono">{fn.name}</strong>
          <span className="panel-subtitle">
            {fn.backend === "gcp" ? "GCP Cloud Functions" : "Knative"}
          </span>
        </div>
        <div className="panel-header-actions">
          <select
            className="range-select"
            value={rangeMinutes}
            onChange={(e) => setRangeMinutes(Number(e.target.value))}
          >
            <option value={30}>Last 30 min</option>
            <option value={60}>Last 1 hour</option>
            <option value={360}>Last 6 hours</option>
            <option value={1440}>Last 24 hours</option>
          </select>
          <button className="btn btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>

      {error && <div className="error-banner">Couldn't load metrics: {error}</div>}

      {!metrics && !error && <div className="muted-text">Loading metrics...</div>}

      {metrics && (
        <div className="chart-grid">
          <Chart
            title="Request rate"
            data={seriesToChartData(metrics.request_rate)}
            color={CHART_COLOR.accent}
            unit=" req/s"
          />
          <Chart
            title="Error rate"
            data={seriesToChartData(metrics.error_rate)}
            color={CHART_COLOR.err}
            unit=" err/s"
          />
          <Chart
            title="Latency p50"
            data={seriesToChartData(metrics.latency_p50_ms)}
            color={CHART_COLOR.ok}
            unit=" ms"
          />
          <Chart
            title="Latency p99"
            data={seriesToChartData(metrics.latency_p99_ms)}
            color={CHART_COLOR.warn}
            unit=" ms"
          />
          {metrics.instance_count && (
            <Chart
              title="Instance count"
              data={seriesToChartData(metrics.instance_count)}
              color={CHART_COLOR.dim}
              unit=""
            />
          )}
          {metrics.cpu_usage_cores && (
            <Chart
              title="CPU usage"
              data={seriesToChartData(metrics.cpu_usage_cores)}
              color={CHART_COLOR.accent}
              unit=" cores"
            />
          )}
          {metrics.memory_usage_bytes && (
            <Chart
              title="Memory usage"
              data={seriesToChartData(metrics.memory_usage_bytes).map((d) => ({
                ...d,
                value: d.value / (1024 * 1024),
              }))}
              color={CHART_COLOR.ok}
              unit=" MB"
            />
          )}
        </div>
      )}
    </div>
  );
}
