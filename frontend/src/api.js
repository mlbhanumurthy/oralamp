const BASE = (import.meta.env && import.meta.env.VITE_API_BASE) || "";

export class ApiError extends Error {
  constructor(status, body) {
    super(body?.error || `http_${status}`);
    this.status = status;
    this.code = body?.error || "generic";
    this.body = body || {};
  }
}

async function request(path, { method = "GET", json, form } = {}) {
  const headers = { "X-Requested-With": "ORALAMP" };
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = form;
  }
  let res;
  try {
    res = await fetch(BASE + path, { method, headers, body, credentials: "include" });
  } catch {
    throw new ApiError(0, { error: "network" });
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) throw new ApiError(res.status, data || { error: res.status >= 500 ? "server_error" : "generic" });
  return data;
}

export const api = {
  me: () => request("/api/auth/me"),
  login: (email, password) => request("/api/auth/login", { method: "POST", json: { email, password } }),
  register: (payload) => request("/api/auth/register", { method: "POST", json: payload }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  setLanguage: (language) => request("/api/auth/language", { method: "PUT", json: { language } }),
  changePassword: (current_password, new_password) =>
    request("/api/auth/password", { method: "PUT", json: { current_password, new_password } }),

  modelStatus: () => request("/api/model/status"),
  submitScreening: (form) => request("/api/screenings", { method: "POST", form }),
  listScreenings: () => request("/api/screenings"),
  getScreening: (id) => request(`/api/screenings/${id}`),
  deleteScreening: (id) => request(`/api/screenings/${id}`, { method: "DELETE" }),
  reportUrl: (id) => `${BASE}/api/screenings/${id}/report`,
  assetUrl: (path) => `${BASE}${path}`,

  specialists: (lat, lng, radiusKm = 50) =>
    request(`/api/specialists?lat=${encodeURIComponent(lat)}&lng=${encodeURIComponent(lng)}&radius_km=${radiusKm}`),
};
