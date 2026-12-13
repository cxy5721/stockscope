import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import Archive from './Archive.jsx';
import { fetchQuote } from './api.js';
import { formatPrice, signed, signedPct, formatBig } from './format.js';
import {
  IconSearch,
  IconSun,
  IconMoon,
  IconAlert,
  IconCaret,
} from './icons.jsx';

const EXAMPLES = ['AAPL', 'TSLA', 'NVDA', '600519', '000001'];

const Market = lazy(() => import('./Market.jsx'));

function ThemeToggle({ theme, setTheme }) {

  function toggle() {
    const next = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    localStorage.setItem('theme', next);
    setTheme(next);
  }

  const label = theme === 'dark' ? '切换为浅色' : '切换为深色';
  return (
    <button type="button" className="theme-toggle" onClick={toggle} aria-label={label} title={label}>
      {theme === 'dark' ? <IconSun /> : <IconMoon />}
    </button>
  );
}

function Stat({ k, v }) {
  return (
    <div className="stat">
      <dt>{k}</dt>
      <dd>{v}</dd>
    </div>
  );
}

function QuoteCard({ quote }) {
  const up = quote.change_pct >= 0;
  const dir = up ? 'up' : 'down';
  const updated = new Date(quote.updated_at).toLocaleTimeString('zh-CN', {
    hour12: false,
  });

  return (
    <article className="quote" data-market={quote.market}>
      <header className="quote-head">
        <div className="ticker">
          <h2 className="name">{quote.name}</h2>
          <span className="code">{quote.code}</span>
          <span className="badge">{quote.market}</span>
        </div>
        <span className={`src is-${quote.source}`}>
          {quote.source === 'mock' ? '模拟数据' : '实时行情'}
        </span>
      </header>

      <div className="quote-price">
        <span className="price">{formatPrice(quote.price, quote.currency)}</span>
        <span className={`delta ${dir}`}>
          <IconCaret direction={dir} />
          <span>{signed(quote.change)}</span>
          <span>{signedPct(quote.change_pct)}</span>
        </span>
      </div>

      <dl className="stats">
        <Stat k="今开" v={formatPrice(quote.open, quote.currency)} />
        <Stat k="最高" v={formatPrice(quote.high, quote.currency)} />
        <Stat k="最低" v={formatPrice(quote.low, quote.currency)} />
        <Stat k="昨收" v={formatPrice(quote.prev_close, quote.currency)} />
        <Stat k="成交量" v={formatBig(quote.volume)} />
        <Stat k="成交额" v={formatBig(quote.turnover)} />
      </dl>

      <footer className="quote-foot">
        <time dateTime={quote.updated_at}>更新于 {updated}</time>
      </footer>
    </article>
  );
}

function Quotes() {
  const [code, setCode] = useState('');
  const [fieldError, setFieldError] = useState('');
  const [quote, setQuote] = useState(null);
  const [status, setStatus] = useState('idle'); // idle | loading | success | error
  const [error, setError] = useState('');
  const inputRef = useRef(null);
  const announcerRef = useRef(null);

  function announce(text) {
    if (announcerRef.current) announcerRef.current.textContent = text;
  }

  async function runQuery(raw) {
    const value = raw.trim().toUpperCase();
    if (!value) {
      setFieldError('请输入股票代码');
      inputRef.current?.focus();
      return;
    }
    if (/^[0-9]{6}$/.test(value)) {
      window.location.assign('?view=quotes&code=' + value);
      return;
    }
    setFieldError('');
    setStatus('loading');
    setError('');
    announce('正在查询');
    try {
      const data = await fetchQuote(value);
      setQuote(data);
      setStatus('success');
      announce(`已更新 ${data.name} 行情`);
    } catch (err) {
      setQuote(null);
      setStatus('error');
      setError(err.message || '查询失败，请稍后重试');
      announce(`查询失败：${err.message || '请稍后重试'}`);
    }
  }

  function onSubmit(e) {
    e.preventDefault();
    runQuery(code);
  }

  function onPick(ex) {
    setCode(ex);
    setFieldError('');
    runQuery(ex);
  }

  // 支持 ?code=AAPL 直达某支行情（首次挂载时读取）
  useEffect(() => {
    const initial = new URLSearchParams(window.location.search).get('code');
    if (initial) {
      setCode(initial.toUpperCase());
      runQuery(initial);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <main className="stage">
        <search className="lookup">
          <form className="lookup-form" onSubmit={onSubmit}>
            <label className="visually-hidden" htmlFor="symbol-input">
              股票代码
            </label>
            <input
              id="symbol-input"
              ref={inputRef}
              type="text"
              value={code}
              onChange={(e) => {
                setCode(e.target.value);
                if (fieldError) setFieldError('');
              }}
              placeholder="输入股票代码"
              autoComplete="off"
              autoCapitalize="characters"
              autoCorrect="off"
              spellCheck="false"
              enterKeyHint="search"
              aria-invalid={fieldError ? 'true' : 'false'}
              aria-describedby={fieldError ? 'lookup-error' : undefined}
            />
            <button
              type="submit"
              className="submit"
              disabled={status === 'loading'}
            >
              <IconSearch />
              <span>查询</span>
            </button>
          </form>

          <div className="examples" aria-label="示例代码">
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                type="button"
                className="chip"
                onClick={() => onPick(ex)}
              >
                {ex}
              </button>
            ))}
          </div>

          <p id="lookup-error" className="field-error" hidden={!fieldError}>
            <IconAlert />
            {fieldError}
          </p>
        </search>

        <section className="result" aria-label="查询结果">
          {status === 'loading' && (
            <div className="state">
              <span className="spinner" aria-hidden="true" />
              <span>查询中…</span>
            </div>
          )}

          {status === 'error' && (
            <div className="state is-error">
              <IconAlert />
              <span>{error}</span>
            </div>
          )}

          {status === 'success' && quote && <QuoteCard quote={quote} />}
        </section>
      </main>

      <div className="visually-hidden" aria-live="polite" ref={announcerRef} />
    </>
  );
}

export default function App() {
  const params = new URLSearchParams(window.location.search);
  const [theme, setTheme] = useState(document.documentElement.dataset.theme || 'dark');
  const [code, setCode] = useState(params.get('code') || '600519');
  const quotes = params.get('view') === 'quotes' || params.has('code');
  const legacy = quotes && /^[a-z]+$/i.test(code);
  const dashboard = quotes && !legacy;
  const [revision, setRevision] = useState(0);
  const [invalid, setInvalid] = useState(false);

  function search(event) {
    event.preventDefault();
    const field = event.currentTarget.elements.code;
    const next = field.value.trim();
    if (!/^[0-9]{6}$/.test(next)) {
      setInvalid(true);
      field.focus();
      return;
    }
    field.blur();
    setCode(next);
    setRevision(value => value + 1);
    window.history.replaceState(null, '', '?view=quotes&code=' + next);
  }

  return (
    <div className={dashboard ? 'app terminal' : 'app'}>
      <header className="topbar sitebar">
        <a className="brand" href="./" aria-label="StockScope 首页"><span className="brand-mark" aria-hidden="true" />StockScope</a>
        <nav aria-label="主导航">
          <a href="?view=quotes" aria-current={quotes ? 'page' : undefined}>行情</a>
          <a href={dashboard ? './?q=' + encodeURIComponent(code) : './'} aria-current={quotes ? undefined : 'page'}>公告</a>
        </nav>
        {dashboard && <search>
          <form onSubmit={search} noValidate>
            <label className="visually-hidden" htmlFor="stock-code">六位 A 股代码</label>
            <input name="code" id="stock-code" required pattern="[0-9]{6}" inputMode="numeric"
              placeholder="搜索 A 股代码" enterKeyHint="search" autoComplete="off"
              aria-invalid={invalid} aria-describedby={invalid ? 'bad-code' : undefined}
              onChange={() => setInvalid(false)} onFocus={event => event.target.select()} />
            <button aria-label="查询行情" type="submit"><IconSearch /></button>
            {invalid && <span id="bad-code" role="alert">请输入六位股票代码</span>}
          </form>
        </search>}
        <ThemeToggle theme={theme} setTheme={setTheme} />
      </header>
      {dashboard ? <Suspense fallback={<p className="market-status" role="status">正在加载看板…</p>}>
        <Market key={code + ':' + revision} code={code} theme={theme} />
      </Suspense> : legacy ? <Quotes /> : <Archive />}
    </div>
  );
}
