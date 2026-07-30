import axios from "axios";

// Same-origin: the backend serves this built frontend directly (see
// backend/app/main.py), so no base URL is needed outside local `vite dev`,
// where VITE_API_BASE_URL points at the standalone backend instead.
const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "",
});

export const listFunctions = () => client.get("/api/functions").then((r) => r.data);

export const providerHealth = () => client.get("/api/functions/health").then((r) => r.data);

export const createFunction = (payload) =>
  client.post("/api/functions", payload).then((r) => r.data);

export const deleteFunction = (backend, name, { namespace, region } = {}) =>
  client
    .delete(`/api/functions/${backend}/${name}`, { params: { namespace, region } })
    .then((r) => r.data);

export const getMetrics = (backend, name, { namespace, region, rangeMinutes = 60 } = {}) =>
  client
    .get(`/api/functions/${backend}/${name}/metrics`, {
      params: { namespace, region, range_minutes: rangeMinutes },
    })
    .then((r) => r.data);

export const invokeFunction = (backend, name, { namespace, method, path, body } = {}) =>
  client
    .post(
      `/api/functions/${backend}/${name}/invoke`,
      { method, path, body },
      { params: { namespace } }
    )
    .then((r) => r.data);
