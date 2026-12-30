// Leave Authorization to the browser on reader routes (including HTTP Basic).
export function apiHeaders(path, token) {
  const headers = { "Content-Type": "application/json" };
  if (token?.startsWith("ex_")) {
    if (/^processing\/expert(?:[/?]|$)/.test(path)) headers["X-Expert-Key"] = token;
    return headers;
  }
  const route = path.split(/[/?]/, 1)[0];
  if (token && ["admin", "processing", "merge", "import", "export"].includes(route)) {
    headers.Authorization = "Bearer " + token;
  }
  return headers;
}
