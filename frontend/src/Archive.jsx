import { useEffect, useRef, useState } from 'react';
import { api } from './api';
import { IconSearch } from './icons';
import './archive.css';

const modes = [['clean', '清洗后'], ['raw', '原始文本'], ['compare', '并排对照']];

function TextView({ doc, mode }) {
  const raw = mode === 'raw';
  return <section className={'text-view ' + (raw ? 'raw' : '')}>
    <h3>{raw ? '原始提取文本' : '清洗后正文'}</h3>
    {raw ? <pre>{doc.raw.replaceAll('\f', '\n')}</pre> :
      doc.clean.split('\n\n').map((p, i) => <p key={i}>{p}</p>)}
  </section>;
}

function Reader({ item, back }) {
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState('');
  const [mode, setMode] = useState('clean');
  useEffect(() => {
    const controller = new AbortController();
    api('/api/disclosures/' + encodeURIComponent(item.id), controller.signal)
      .then(result => { if (!controller.signal.aborted) setDoc(result); })
      .catch(() => { if (!controller.signal.aborted) setError('正文加载失败，请重新打开公告。'); });
    return () => controller.abort();
  }, [item.id]);
  return <article className={'reader ' + (mode === 'compare' ? 'comparing' : '')}>
    <button type="button" onClick={back} className="back-list">← 返回公告列表</button>
    <header className="document-head">
      <div className="doc-meta"><span>{item.company}</span><span>{item.code}</span><PublishedTime item={item} /></div>
      <h2 tabIndex={-1}>{item.title}</h2>
      <div className="provenance"><span>巨潮资讯网 · {item.pages} 页</span>
        <a href={item.url} target="_blank" rel="noreferrer">查看原始 PDF ↗</a></div>
    </header>
    <div className="reader-modes" role="group" aria-label="文本视图">{modes.map(([key, label]) =>
      <button key={key} type="button" aria-pressed={mode === key} onClick={() => setMode(key)}>{label}</button>)}</div>
    {!doc ? <p role="status">{error || '正在读取正文…'}</p> :
      <div className="reading-body" key={mode}>
        {mode !== 'clean' && <TextView doc={doc} mode="raw" />}
        {mode !== 'raw' && <TextView doc={doc} mode="clean" />}
        <small className="fetched">采集于 {doc.fetched.replace('T', ' ').slice(0, 19)}（北京时间）</small>
      </div>}
  </article>;
}

function PublishedTime({ item }) {
  const value = item.published_has_time ? item.published_at : item.published.slice(0, 10);
  return <time dateTime={value.replace(' ', 'T')} title="巨潮资讯披露时间（北京时间）">{value}</time>;
}

export default function Archive() {
  const initial = new URLSearchParams(window.location.search).get('q')?.trim().slice(0, 64) || '600519';
  const [input, setInput] = useState(initial);
  const [query, setQuery] = useState(initial);
  const [sort, setSort] = useState('time');
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState(null);
  const [stats, setStats] = useState(null);
  const [isFetching, setIsFetching] = useState(false);
  const [fetchError, setFetchError] = useState('');
  const [readError, setReadError] = useState('');
  const [selectedId, setSelectedId] = useState(null);
  const [opened, setOpened] = useState(false);
  const list = useRef(null);
  const capture = useRef(null);
  const field = useRef(null);
  const selected = result?.items.find(item => item.id === selectedId) ?? result?.items[0];

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ query, sort, include_text: 'false' });
    api('/api/intel?' + params, controller.signal)
      .then(data => { if (!controller.signal.aborted) setResult(data); })
      .catch(() => { if (!controller.signal.aborted) setReadError('归档读取失败，请重新抓取。'); });
    return () => controller.abort();
  }, [query, sort, revision]);

  useEffect(() => () => capture.current?.abort(), []);

  function validate(event) {
    event.currentTarget.setCustomValidity(event.currentTarget.value.trim() ? '' : '请输入股票代码或关键词');
    setInput(event.currentTarget.value);
  }

  async function submit(event) {
    event.preventDefault();
    if (capture.current) return;
    const value = input.trim();
    if (!value) {
      field.current.setCustomValidity('请输入股票代码或关键词');
      field.current.reportValidity();
      return;
    }
    const controller = new AbortController();
    capture.current = controller;
    setIsFetching(true);
    setStats(null);
    setFetchError('');
    setReadError('');
    let nextQuery = value;
    try {
      const data = await api('/api/intel/fetch', controller.signal, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: value }),
      });
      if (controller.signal.aborted) return;
      nextQuery = data.query;
      setInput(data.query);
      setStats(data);
    } catch (error) {
      if (controller.signal.aborted) return;
      setFetchError(error instanceof TypeError ? '无法连接服务，请稍后重试。' : error.message);
    } finally {
      if (!controller.signal.aborted) {
        capture.current = null;
        if (nextQuery !== query) {
          setResult(null);
          setSelectedId(null);
        }
        setQuery(nextQuery);
        setRevision(previous => previous + 1);
        setIsFetching(false);
      }
    }
  }

  function select(item) {
    setSelectedId(item.id);
    setOpened(true);
    if (window.matchMedia('(max-width: 760px)').matches) {
      window.scrollTo(0, 0);
      requestAnimationFrame(() => document.querySelector('.document-head h2')?.focus({ preventScroll: true }));
    }
  }

  function back() {
    setOpened(false);
    requestAnimationFrame(() => list.current?.querySelector('[aria-current="true"]')?.focus());
  }

  return <main className={'archive ' + (opened ? 'mobile-open' : '')}>
    <div className="mast">
      <h1>公告检索</h1>
      <search><form onSubmit={submit} className="archive-search">
        <IconSearch size={19} /><label className="visually-hidden" htmlFor="archive-q">股票代码、公司简称或公告关键词</label>
        <input ref={field} id="archive-q" name="query" type="search" value={input} required maxLength={64}
          placeholder="股票代码、简称或关键词" onChange={validate} readOnly={isFetching} enterKeyHint="search" />
        <button type="submit" aria-disabled={isFetching}>{isFetching ? '抓取中…' : '立即抓取'}</button>
      </form></search>
    </div>
    <div className="desk">
      <aside className="results" ref={list} aria-label="公告列表">
        <div className="list-heading">
          <h2>归档公告 <span>{result ? result.total + ' 篇' : ''}</span></h2>
          <label><span className="visually-hidden">排序方式</span><select value={sort} onChange={event => {
            setReadError('');
            setSort(event.target.value);
          }}><option value="time">按时间</option><option value="relevance">按相关性</option></select></label>
        </div>
        <div className="notices-status" role="status">
          {isFetching ? '正在从巨潮资讯抓取公告…' : fetchError || readError ||
            (stats && <div className="capture-stats"><span>抓取 <b>{stats.fetched}</b></span>
              <span>新增 <b>{stats.inserted}</b></span><span>跳过重复 <b>{stats.skipped}</b></span>
              {stats.failed > 0 && <span>提取失败 <b>{stats.failed}</b></span>}</div>) ||
            (!result && '正在读取归档…')}
        </div>
        {result && !result.items.length && <p className="archive-empty">暂无匹配公告。试试其他股票代码或关键词。</p>}
        <ul>{result?.items.map(item => <li key={item.id} className={selected?.id === item.id ? 'current' : ''}>
          <div className="row-date"><PublishedTime item={item} /><span>{item.code}</span></div>
          <a className="notice-title" href={item.url} target="_blank" rel="noreferrer">{item.title} <span aria-hidden="true">↗</span></a>
          <p className="notice-summary">{item.summary}</p>
          <div className="notice-actions">
            <a className="to-market" href={`?view=quotes&code=${item.code}`}>查看行情 ↗</a>
            <button type="button" aria-label={'阅读正文：' + item.title}
              aria-current={selected?.id === item.id ? 'true' : undefined} onClick={() => select(item)}>阅读正文</button>
          </div>
        </li>)}</ul>
      </aside>
      {selected ? <Reader key={selected.id} item={selected} back={back} /> :
        <div className="reader reader-empty">选择公告阅读正文</div>}
    </div>
  </main>;
}
