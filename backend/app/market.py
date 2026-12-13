"""Unadjusted A-share bars. All volumes are shares and all times are Beijing time."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from itertools import groupby
import json
import logging
from math import isfinite
import re
from statistics import fmean, pstdev
from threading import Lock
import time

import akshare as ak
import requests

from .cninfo import TZ

log = logging.getLogger(__name__)
_workers = ThreadPoolExecutor(max_workers=4)
_cache = OrderedDict()
_locks = [Lock() for _ in range(32)]
_cache_lock = Lock()


class Unavailable(Exception):
    pass


def symbol_for(code):
    if re.fullmatch(r"(60[0135]|688)[0-9]{3}", code):
        return "sh" + code
    if re.fullmatch(r"(00[0123]|30[01])[0-9]{3}", code):
        return "sz" + code
    if re.fullmatch(r"(920[0-9]|[48][0-9]{3})[0-9]{2}", code):
        return "bj" + code
    raise ValueError("请输入有效的六位 A 股代码")


def company(symbol):
    try:
        response = requests.get("https://qt.gtimg.cn/q=" + symbol, timeout=2)
        parts = response.content.decode("gb18030").split("~")
        if len(parts) > 2 and parts[2] == symbol[2:]:
            return parts[1]
    except (requests.RequestException, UnicodeError):
        pass
    return {"600519": "贵州茅台", "000001": "平安银行", "300750": "宁德时代"}.get(symbol[2:], symbol[2:])


def number(value):
    v = float(value)
    if not isfinite(v) or v < 0:
        raise ValueError("invalid quote")
    return v


def normalize(rows, minute):
    bars = {}
    for row in rows:
        stamp = str(row.get("date") or row["day"])[:16 if minute else 10]
        datetime.fromisoformat(stamp)
        bar = dict(time=stamp, close=number(row["close"]), volume=int(number(row["volume"])))
        if not minute:
            bar.update({k: number(row[k]) for k in ("open", "high", "low")})
            if not (0 < bar["low"] <= min(bar["open"], bar["close"])
                    <= max(bar["open"], bar["close"]) <= bar["high"]):
                raise ValueError("inconsistent prices")
        if bar["close"] == 0:
            raise ValueError("zero price")
        if row.get("amount") is not None and isfinite(float(row["amount"])):
            bar["amount"] = number(row["amount"])
        bars[stamp] = bar
    if not bars:
        raise ValueError("no prices")
    latest = max(bars)[:10]
    return [bars[t] for t in sorted(bars) if not minute or t[:10] == latest]


def primary(symbol, minute):
    if minute:
        frame = ak.stock_zh_a_hist_min_sina(symbol=symbol, period="1", adjust="")
    else:
        start = datetime.now(TZ).date() - timedelta(days=4 * 366)
        frame = ak.stock_zh_a_hist_tx(symbol=symbol, start_date=start.strftime("%Y%m%d"), adjust="")
    return normalize(frame.to_dict("records"), minute)


def alternate(symbol, minute):
    if not minute:
        url = "https://quotes.sina.cn/cn/api/jsonp_v2.php/=/CN_MarketDataService.getKLineData"
        res = requests.get(url, params=dict(symbol=symbol, scale=240, ma="no", datalen=1100), timeout=5)
        res.raise_for_status()
        return normalize(json.loads(res.text.split("=(")[1].split(");")[0]), False)
    res = requests.get("https://web.ifzq.gtimg.cn/appstock/app/minute/query",
                       params={"code": symbol}, timeout=5)
    res.raise_for_status()
    data = res.json()["data"][symbol]["data"]
    day = datetime.strptime(data["date"], "%Y%m%d").date()
    rows, prev = [], 0
    for line in data["data"]:
        clock, price, total, *_ = line.split()
        if "0930" <= clock <= "1500":
            shares = int(total) * 100
            rows.append(dict(day=f"{day} {clock[:2]}:{clock[2:]}", close=price, volume=shares - prev))
            prev = shares
    return normalize(rows, True)


def load(symbol, minute):
    # Serialize requests for the same instrument, including concurrent weekly/monthly views.
    key = (symbol, minute)
    with _locks[hash(key) % len(_locks)]:
        with _cache_lock:
            hit = _cache.get(key)
        if hit and time.monotonic() < hit[0]:
            return hit[1]
        task = _workers.submit(primary, symbol, minute)
        name = company(symbol)
        try:
            bars = task.result(timeout=6)
            source = "AkShare · " + ("新浪财经" if minute else "腾讯证券")
        except Exception as exc:
            task.cancel()
            log.warning("AKShare %s: %s", symbol, type(exc).__name__)
            try:
                bars = alternate(symbol, minute)
                source = "腾讯证券" if minute else "新浪财经"
            except Exception as err:
                if not hit:
                    raise Unavailable from err
                return dict(hit[1], stale=True)
        result = dict(name=name, source=source, bars=bars, stale=False,
                      fetched_at=datetime.now(TZ).isoformat(timespec="seconds"))
        with _cache_lock:
            _cache[key] = (time.monotonic() + (60 if minute else 180), result)
            _cache.move_to_end(key)
            if len(_cache) > 64:
                _cache.popitem(last=False)
        return result


def aggregate(bars, period):
    if period in ("day", "minute"):
        return bars

    def bucket(row):
        day = date.fromisoformat(row["time"])
        return day.isocalendar()[:2] if period == "week" else (day.year, day.month)

    result = []
    for _, group in groupby(bars, bucket):
        rows = list(group)
        result.append(dict(time=rows[-1]["time"], start=rows[0]["time"], open=rows[0]["open"],
                           close=rows[-1]["close"], high=max(r["high"] for r in rows),
                           low=min(r["low"] for r in rows), volume=sum(r["volume"] for r in rows)))
    return result


def indicators(bars, period):
    closes, volumes, result = [], [], []
    fast = slow = bars[0]["close"]
    dea = 0
    for bar in bars:
        row = bar.copy()
        price = bar["close"]
        closes.append(price)
        for window in (5, 10, 20):
            row[f"ma{window}"] = round(fmean(closes[-window:]), 4) if len(closes) >= window else None
        row.update(upper=None, lower=None)
        if len(closes) >= 20:
            mean = fmean(closes[-20:])
            width = 2 * pstdev(closes[-20:])
            row.update(upper=round(mean + width, 4), lower=round(mean - width, 4))
        fast += 2 / 13 * (price - fast)
        slow += 2 / 27 * (price - slow)
        diff = fast - slow
        dea += 2 / 10 * (diff - dea)
        row.update(dif=round(diff, 4), dea=round(dea, 4), macd=round(2 * (diff - dea), 4))
        if period == "day" and len(volumes) >= 20:
            average = fmean(volumes[-20:])
            if average > 0 and bar["volume"] >= average * 2:
                row["spike"] = round(bar["volume"] / average, 2)
        volumes.append(bar["volume"])
        result.append(row)
    return result


def market(code, period):
    symbol = symbol_for(code)
    raw = load(symbol, period == "minute")
    bars = raw["bars"]
    quote = dict(bars[-1], previous=bars[-2]["close"] if len(bars) > 1 else None)
    series = indicators(aggregate(bars, period), period)
    # Compute before slicing so even the first displayed MA has history.
    limit = {"minute": 300, "day": 500, "week": 106, "month": 24}[period]
    return dict(raw, code=code, exchange=symbol[:2].upper(), period=period,
                quote=quote if period != "minute" else None, bars=series[-limit:])
