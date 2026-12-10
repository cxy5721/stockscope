const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export async function api(path, signal, options = {}) {
  const res = await fetch(BASE + path, { ...options, signal });
  if (!res.ok) {
    let detail = '';
    try {
      const body = await res.json();
      detail = typeof body.detail === 'string' ? body.detail : '';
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
