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
      <div className="doc-meta"><span>{item.company}</span><span>{item.code}</span><time>{item.published}</time></div>
      <h2>{item.title}</h2>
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

export default function Archive() {
  const initial = new URLSearchParams(window.location.search).get('q')?.trim() || '600519';
  const [input, setInput] = useState(initial);
  const [request, setRequest] = useState({ q: initial });
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null);
  const [opened, setOpened] = useState(false);
  const list = useRef(null);
  useEffect(() => {
    const controller = new AbortController();
    setError(''); setResult(null); setSelected(null); setOpened(false);
    api('/api/disclosures?q=' + encodeURIComponent(request.q), controller.signal)
      .then(data => {
        if (!controller.signal.aborted) {
          setResult(data); setSelected(data.items[0] || null);
        }
      })
      .catch(err => { if (!controller.signal.aborted) setError(err.message || '公告检索失败，请重试'); });
    return () => controller.abort();
  }, [request]);
  function submit(e) {
    e.preventDefault();
    const q = input.trim();
    if (q) setRequest({ q });
  }
  function select(item) {
    setSelected(item); setOpened(true);
    if (window.matchMedia('(max-width: 760px)').matches) window.scrollTo(0, 0);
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
        <input id="archive-q" type="search" value={input} required maxLength={64}
          placeholder="股票代码、简称或关键词" onChange={e => setInput(e.target.value)}
          title="股票代码、公司简称或公告关键词" enterKeyHint="search" />
        <button type="submit">检索</button>
      </form></search>
    </div>
    <div className="desk">
      <aside className="results" ref={list} aria-label="公告列表">
        <div className="list-heading"><h2>检索结果</h2><span>{result ? result.items.length + ' 篇' : '…'}</span></div>
        <div className="notices-status" role="status">{error || (!result ? '正在检索巨潮资讯…' :
          [result.cached && '数据源暂不可用，显示已归档公告。', result.skipped > 0 && `有 ${result.skipped} 篇 PDF 暂未能提取，已保留可读结果。`,
          !result.items.length && '未找到可读公告，试试公司简称或其他关键词。'].filter(Boolean).join(' '))}</div>
        <ul>{result?.items.map(item => <li key={item.id}><button type="button"
          aria-current={selected?.id === item.id ? 'true' : undefined} onClick={() => select(item)}>
          <span className="row-date">{item.published}<span>{item.code}</span></span>
          <strong>{item.title}</strong>
        </button></li>)}</ul>
      </aside>
      {selected ? <Reader key={selected.id} item={selected} back={back} /> :
        <div className="reader reader-empty">{result || error ? '选择公告阅读正文' : '正在准备公告列表…'}</div>}
    </div>
  </main>;
}
