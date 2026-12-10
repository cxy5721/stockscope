const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export async function api(path, signal) {
  const res = await fetch(BASE + path, { signal });
  if (!res.ok) {
    let detail = '';
    try {
      const body = await res.json();
      detail = body.detail || '';
    } catch {
      /* ignore non-JSON body */
    }
    throw new Error(detail || `请求失败（${res.status}）`);
  }
  return res.json();
}

export function fetchQuote(code) {
  return api(`/api/stock/${encodeURIComponent(code)}`);
}
