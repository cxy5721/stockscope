import { useEffect, useRef, useState } from 'react';
import { api } from './api';
import { formatBig, signed, signedPct } from './format';
import MarketChart from './MarketChart';
import './market.css';

const periods = { minute: '分时', day: '日 K', week: '周 K', month: '月 K' };
const ranges = [[1, '1 月'], [3, '3 月'], [6, '6 月'], [12, '1 年']];
const price = n => n == null ? '—' : n.toFixed(2);

function Header({ data, code }) {
  const q = data?.quote;
  const delta = q?.previous ? q.close - q.previous : null;
  const change = delta == null ? '' : delta > 0 ? 'rise' : delta < 0 ? 'fall' : '';
  return <section className="market-header" aria-label="最新日行情">
    <div>
      <h1>{data?.name || code} {data && <small>{code}.{data.exchange}</small>}</h1>
      <div className={'last-price ' + change}>
        <strong>{price(q?.close)}</strong>
        {delta != null && <span>{delta > 0 ? '↑' : delta < 0 ? '↓' : ''} {signed(delta)}　{signedPct(delta / q.previous * 100)}</span>}
      </div>
    </div>
    <dl>{[
      ['开盘', price(q?.open)], ['最高', price(q?.high)], ['最低', price(q?.low)],
      ['昨收', price(q?.previous)], ['成交量', q ? formatBig(q.volume) + '股' : '—'],
      ['成交额', q?.amount != null ? formatBig(q.amount) + '元' : '—'],
    ].map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
  </section>;
}

function Notices({ code, items, selected, setSelected, error }) {
  const dialog = useRef(null);
  useEffect(() => {
    if (selected.length) dialog.current.showModal();
  }, [selected]);
  return <section className="market-events">
    <header><h2>公司公告</h2><a href={'./?q=' + encodeURIComponent(code)}>公告归档 ↗</a></header>
    {error ? <p role="status">暂时无法读取公告</p> : items.length === 0 ?
      <p>暂无归档公告，可前往公告页抓取。</p> :
      items.map(item => <button className="notice-link" key={item.id} onClick={() => setSelected([item])}>
        <time>{item.published.slice(0, 10)}</time><span>{item.title}</span><span aria-hidden="true">↗</span>
      </button>)}
    <dialog ref={dialog} aria-label="公告摘要" onClose={() => setSelected([])}>
      <form method="dialog"><button aria-label="关闭公告">×</button></form>
      {selected.map(item => <article key={item.id}>
        <time>{item.published}</time>
        <h3>{item.title}</h3>
        <p>{item.summary}</p>
        <a href={item.url} target="_blank" rel="noreferrer">查看原文 PDF ↗</a>
      </article>)}
    </dialog>
  </section>;
}

export default function Market({ code, theme }) {
  const [period, setPeriod] = useState('day');
  const [range, setRange] = useState(6);
  const [reset, setReset] = useState(0);
  const [layers, setLayers] = useState({ MA: true, BOLL: true, MACD: true });
  const [daily, setDaily] = useState(null);
  const [series, setSeries] = useState(null);
  const [error, setError] = useState('');
  const [reload, setReload] = useState(0);
  const [notices, setNotices] = useState([]);
  const [noticeError, setNoticeError] = useState(false);
  const [selected, setSelected] = useState([]);
  const minute = period === 'minute';
  const current = series?.period === period ? series : null;

  useEffect(() => {
    const ctrl = new AbortController();
    setError('');
    const path = '/api/market/' + encodeURIComponent(code);
    api(path + '?period=' + period, ctrl.signal).then(data => {
      if (ctrl.signal.aborted) return;
      setSeries(data);
      if (data.quote) setDaily(data);
    }).catch(err => {
      if (!ctrl.signal.aborted) setError(err instanceof TypeError ? '行情服务暂时无法连接' : err.message);
    });
    if (minute) api(path, ctrl.signal).then(data => {
      if (!ctrl.signal.aborted) setDaily(data);
    }).catch(() => { /* A minute series remains usable without a day quote. */ });
    return () => ctrl.abort();
  }, [code, period, reload, minute]);

  useEffect(() => {
    const ctrl = new AbortController();
    api('/api/intel?include_text=false&query=' + encodeURIComponent(code), ctrl.signal)
      .then(result => { if (!ctrl.signal.aborted) setNotices(result.items.filter(item => item.code === code)); })
      .catch(() => { if (!ctrl.signal.aborted) setNoticeError(true); });
    return () => ctrl.abort();
  }, [code]);

  function refresh() {
    setSeries(null);
    setError('');
    setReload(n => n + 1);
  }

  return <main className="market">
    <Header data={daily || current} code={code} />
    <div className="chart-tools">
      <div role="group" aria-label="周期">
        {Object.entries(periods).map(([key, label]) =>
          <button key={key} aria-pressed={period === key} onClick={() => {
            setPeriod(key);
            setRange(key === 'month' ? 12 : 6);
          }}>{label}</button>)}
      </div>
      <div className="layers" role="group" aria-label="技术指标">
        {Object.entries(layers).map(([key, active]) =>
          <button key={key} aria-pressed={active} onClick={() => setLayers({ ...layers, [key]: !active })}>
            <span aria-hidden="true">{active ? '✓' : ''}</span>{key}
          </button>)}
      </div>
      {!minute && <div className="ranges" role="group" aria-label="显示范围">
        {ranges.map(([months, label]) =>
          <button key={months} aria-pressed={range === months} onClick={() => { setRange(months); setReset(n => n + 1); }}>{label}</button>)}
      </div>}
    </div>
    <div className="visually-hidden" role="status">
      {current && [current.name, periods[period], current.bars.at(-1).time, '收盘', current.bars.at(-1).close].join(' ')}
    </div>
    {current ? <>
      <MarketChart key={reset} data={current} theme={theme} range={range} layers={layers}
        notices={notices} onNotice={setSelected} />
      <footer className="market-source">
        <span>{current.source} · {minute ? '1 分钟' : '不复权'} · 截至 {current.bars.at(-1).time}</span>
        <span>{current.stale ? '上游暂不可用 · 缓存于 ' : '获取于 '}{current.fetched_at.slice(0, 16).replace('T', ' ')}
          <button onClick={refresh}>刷新</button></span>
      </footer>
    </> : <div className="market-status" role="status">{error || '正在获取' + periods[period] + '行情…'}
      {error && <button onClick={refresh}>重试</button>}</div>}
    <Notices code={code} items={notices} error={noticeError} selected={selected} setSelected={setSelected} />
  </main>;
}
