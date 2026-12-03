const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export async function fetchQuote(code) {
  const res = await fetch(`${BASE}/api/stock/${encodeURIComponent(code)}`);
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
