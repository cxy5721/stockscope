import { useEffect, useRef, useState } from 'react';
import * as echarts from 'echarts/core';
import { BarChart, CandlestickChart, LineChart } from 'echarts/charts';
import { GridComponent, DataZoomComponent, TooltipComponent, MarkPointComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { formatBig } from './format';

echarts.use([GridComponent, DataZoomComponent, TooltipComponent, MarkPointComponent,
  BarChart, CandlestickChart, LineChart, CanvasRenderer]);

const fixed = value => value == null ? '—' : value.toFixed(2);

function eventPoints(rows, notices) {
  const groups = new Map();
  for (const item of notices) {
    const day = item.published.slice(0, 10);
    if (day < (rows[0].start || rows[0].time)) continue;
    const row = rows.find(r => r.time >= day);
    if (!row) continue;
    if (!groups.has(row)) groups.set(row, []);
    groups.get(row).push(item);
  }
  return [...groups].map(([row, items]) => ({ row, items }));
}

// Group nearby announcements in screen space so touch targets stay distinct after zooming.
function positionEvents(chart, events) {
  const groups = [];
  for (const { row, items } of events) {
    const [x, y] = chart.convertToPixel({ gridIndex: 0 }, [row.time, row.low]);
    if (!Number.isFinite(x + y) || !chart.containPixel({ gridIndex: 0 }, [x, y])) continue;
    const left = Math.max(24, Math.min(x, chart.getWidth() - 72));
    const top = Math.min(y + 30, chart.getHeight() * .5 - 14);
    const previous = groups.at(-1);
    if (previous && Math.abs(previous.left - left) < 48) {
      previous.items.push(...items);
      previous.top = Math.max(previous.top, top);
    } else {
      groups.push({ left, top, items: [...items] });
    }
  }
  return groups;
}

function rangeStart(rows, months) {
  const end = new Date(rows.at(-1).time);
  const cutoff = new Date(Date.UTC(end.getUTCFullYear(), end.getUTCMonth() - months, 1));
  const last = new Date(Date.UTC(cutoff.getUTCFullYear(), cutoff.getUTCMonth() + 1, 0));
  cutoff.setUTCDate(Math.min(end.getUTCDate(), last.getUTCDate()));
  return rows.findIndex(r => r.time >= cutoff.toISOString().slice(0, 10));
}

function chartOptions({ bars: rows, period }, layers, range, el) {
  const styles = getComputedStyle(el);
  const color = name => styles.getPropertyValue('--' + name).trim();
  const up = color('up'), down = color('down'), gridColor = color('grid');
  const minute = period === 'minute';
  const macd = layers.MACD;
  const clocks = rows.map(r => r.time);
  const columns = macd ? [0, 1, 2] : [0, 1];
  const direction = (r, i) => r.close >= (r.open ?? rows[i - 1]?.close ?? r.close) ? up : down;
  const panels = macd ? [[6, 44], [56, 14], [77, 16]] : [[6, 60], [73, 20]];
  const line = (name, key, token, axis = 0, dashed = false) => ({
    name, type: 'line', data: rows.map(r => r[key]), xAxisIndex: axis, yAxisIndex: axis,
    showSymbol: false, silent: true, color: color(token),
    lineStyle: { width: key === 'close' ? 2 : 1.35, type: dashed ? 'dashed' : 'solid' },
    emphasis: { disabled: true },
  });
  const price = minute ? line('价格', 'close', 'mint') : {
    name: '行情', type: 'candlestick', barMaxWidth: 34, itemStyle: {
      color: up, color0: down, borderColor: up, borderColor0: down,
    }, data: rows.map(r => [r.open, r.close, r.low, r.high]),
    markPoint: {
      symbol: 'circle', symbolSize: 4, itemStyle: { color: color('muted') },
      label: { color: color('text'), fontSize: 11, formatter: p => fixed(p.value) },
      data: [{ type: 'max', valueDim: 'highest', label: { position: 'top' } },
        { type: 'min', valueDim: 'lowest', label: { position: 'bottom' } }],
    },
  };
  const series = [price];
  if (layers.MA) series.push(line('MA5', 'ma5', 'gold'), line('MA10', 'ma10', 'blue'));
  if (layers.MA || layers.BOLL) series.push(line('MA20', 'ma20', 'purple'));
  if (layers.BOLL) series.push(line('上轨', 'upper', 'band', 0, true), line('下轨', 'lower', 'band', 0, true));
  series.push({
    type: 'bar', name: '成交量', xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 34,
    data: rows.map((r, i) => ({ value: r.volume, itemStyle: { color: direction(r, i), opacity: .8 },
      label: r.spike ? { show: true, position: 'top', formatter: '◆', color: color('gold'), fontSize: 10 } : undefined })),
  });
  if (macd) series.push({
    type: 'bar', name: 'MACD', xAxisIndex: 2, yAxisIndex: 2, barMaxWidth: 12,
    data: rows.map(r => ({ value: r.macd, itemStyle: { color: r.macd >= 0 ? up : down } })),
  }, line('DIF', 'dif', 'gold', 2), line('DEA', 'dea', 'blue', 2));

  return {
    animation: false,
    grid: panels.map(([top, height]) => ({ top: top + '%', height: height + '%', left: 12, right: 68,
      outerBoundsMode: 'none' })),
    xAxis: columns.map(i => ({
      gridIndex: i, type: 'category', data: clocks, axisPointer: { label: { show: false } }, axisTick: { show: false },
      axisLabel: { show: i === columns.at(-1), color: color('muted'), margin: 14, hideOverlap: true, padding: [0, 12],
        formatter: t => minute ? t.slice(11) : period === 'month' ? t.slice(0, 7) : t.slice(2).replaceAll('-', '/') },
      axisLine: { onZero: false, lineStyle: { color: gridColor } },
    })),
    yAxis: columns.map(i => ({
      type: 'value', gridIndex: i, scale: i === 0, position: 'right', splitNumber: i ? 3 : 5,
      boundaryGap: i === 0 ? ['23%', '12%'] : [0, '15%'],
      axisLabel: { color: color('muted'), fontSize: 11, hideOverlap: true,
        formatter: i === 1 ? n => formatBig(n) : n => n.toFixed(2) },
      splitLine: { lineStyle: { color: gridColor, type: 'dashed' } },
    })),
    axisPointer: { link: [{ xAxisIndex: 'all' }], label: { show: false } },
    tooltip: {
      trigger: 'axis', renderMode: 'richText', confine: true, transitionDuration: 0,
      backgroundColor: color('paper'), borderColor: color('rule'), textStyle: { color: color('text'), fontSize: 12, lineHeight: 21 },
      axisPointer: { type: 'cross', lineStyle: { color: color('muted') } },
      formatter: params => {
        const row = rows.find(r => r.time === params[0]?.axisValue);
        if (!row) return '';
        return [row.time, minute ? '价格   ' + fixed(row.close) :
          '开   ' + fixed(row.open) + '    收   ' + fixed(row.close) + '\n高   ' + fixed(row.high) + '    低   ' + fixed(row.low),
          '成交量   ' + formatBig(row.volume) + '股',
          row.spike && '放量   ' + row.spike + ' × 前 20 日均量',
        ].filter(Boolean).join('\n');
      },
    },
    dataZoom: [{ type: 'inside', xAxisIndex: columns, startValue: minute ? 0 : rangeStart(rows, range),
      endValue: rows.length - 1, minValueSpan: Math.min(1, rows.length - 1), preventDefaultMouseMove: false }],
    series,
  };
}

export default function MarketChart({ data, theme, range, layers, notices, onNotice }) {
  const root = useRef(null);
  const [events, setEvents] = useState([]);
  const [cursor, setCursor] = useState(null);
  const rows = data.bars;
  const r = rows[cursor] ?? rows.at(-1);
  useEffect(() => {
    const el = root.current;
    const chart = echarts.init(el);
    chart.setOption(chartOptions(data, layers, range, el));
    chart.on('updateAxisPointer', e => setCursor(e.axesInfo.find(a => a.axisDim === 'x')?.value ?? null));
    chart.on('globalout', () => setCursor(null));
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(el);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [data, theme, range, layers]);

  useEffect(() => {
    const chart = echarts.getInstanceByDom(root.current);
    const points = data.period === 'minute' ? [] : eventPoints(rows, notices);
    const reposition = () => setEvents(positionEvents(chart, points));
    reposition();
    chart.on('datazoom', reposition);
    const observer = new ResizeObserver(reposition);
    observer.observe(root.current);
    return () => {
      observer.disconnect();
      if (!chart.isDisposed()) chart.off('datazoom', reposition);
    };
  }, [data, theme, range, layers, notices, rows]);

  function inspect(event) {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    event.preventDefault();
    const next = Math.min(rows.length - 1, Math.max(0, (cursor ?? rows.length - 1) + (event.key === 'ArrowLeft' ? -1 : 1)));
    const chart = echarts.getInstanceByDom(root.current);
    chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: next });
    setCursor(next);
  }

  return <div className={'plot' + (layers.MACD ? '' : ' short')}>
    <div className="chart-canvas" ref={root} tabIndex={0} onKeyDown={inspect}
      role="img" aria-label={data.name + '价格与成交量，左右方向键查看数据'} />
    {events.map(({ left, top, items }) =>
      <button className="pin" key={items[0].id} style={{ left, top }}
        aria-label={items[0].published.slice(0, 10) + ' 等公告，共 ' + items.length + ' 篇'}
        onClick={() => onNotice(items)}><span>告</span></button>)}
    <div className="chart-labels">
      {layers.MA && <><span className="gold">MA5 {fixed(r.ma5)}</span><span className="blue">MA10 {fixed(r.ma10)}</span></>}
      {(layers.MA || layers.BOLL) && <span className="purple">MA20 {fixed(r.ma20)}</span>}
      {layers.BOLL && <span className="bands">BOLL ↑ {fixed(r.upper)}　↓ {fixed(r.lower)}</span>}
    </div>
    <div className="chart-labels vol">成交量 {formatBig(r.volume)}股
      {data.period === 'day' && <span className="gold">◆ 放量 ≥ 2×</span>}
    </div>
    {layers.MACD && <div className="chart-labels oscillator">MACD {fixed(r.macd)}
      <span className="gold">DIF {fixed(r.dif)}</span><span className="blue">DEA {fixed(r.dea)}</span></div>}
    <span className="visually-hidden" aria-live="polite">{r.time} 收 {r.close} 成交量 {r.volume} 股</span>
  </div>;
}
