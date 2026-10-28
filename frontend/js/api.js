const API_BASE = "/api";

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json")
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail =
      body && typeof body === "object" ? body.detail || JSON.stringify(body) : body;
    throw new Error(detail || `Error HTTP ${response.status}`);
  }
  return body;
}
