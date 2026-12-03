const SYMBOL = { CNY: '¥', USD: '$' };

export function formatPrice(value, currency) {
  const n = Number(value);
  const symbol = SYMBOL[currency] ?? '';
  return (
    symbol +
    n.toLocaleString('zh-CN', {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
  );
}

export function signed(value) {
  const n = Number(value);
  return (n >= 0 ? '+' : '') + n.toFixed(2);
}

export function signedPct(value) {
  const n = Number(value);
  return (n >= 0 ? '+' : '') + n.toFixed(2) + '%';
}

export function formatBig(value) {
  const n = Number(value);
  const abs = Math.abs(n);
  if (abs >= 1e8) return (n / 1e8).toFixed(2) + '亿';
  if (abs >= 1e4) return (n / 1e4).toFixed(2) + '万';
  return n.toLocaleString('zh-CN');
}
