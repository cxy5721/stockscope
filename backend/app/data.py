"""数据适配层。

优先读取真实行情（akshare，可选安装），失败或未安装时回退到确定性的
Mock 数据，保证「输入代码 -> 返回数据 -> 展示」链路始终可用。
"""
from __future__ import annotations

import hashlib
import os
import time
from datetime import datetime, timedelta, timezone

try:  # akshare 为可选依赖，未安装时自动回退 Mock
    import akshare as ak  # type: ignore
except Exception:  # pragma: no cover
    ak = None

# 东八区（北京时间）
TZ = timezone(timedelta(hours=8))

# 内置演示标的：base 用于生成稳定的 Mock 行情
MOCK_UNIVERSE = {
    "AAPL": {"name": "Apple Inc.", "market": "美股", "currency": "USD", "base": 232.58},
    "TSLA": {"name": "Tesla, Inc.", "market": "美股", "currency": "USD", "base": 351.42},
    "NVDA": {"name": "NVIDIA Corp.", "market": "美股", "currency": "USD", "base": 138.25},
    "MSFT": {"name": "Microsoft Corp.", "market": "美股", "currency": "USD", "base": 423.03},
    "600519": {"name": "贵州茅台", "market": "A股", "currency": "CNY", "base": 1510.00},
    "000001": {"name": "平安银行", "market": "A股", "currency": "CNY", "base": 11.23},
    "300750": {"name": "宁德时代", "market": "A股", "currency": "CNY", "base": 268.10},
}


def _classify(code: str) -> tuple[str, str]:
    """按代码形态判断市场与币种：6 位纯数字视为 A 股，其余视为美股。"""
    if code.isdigit() and len(code) == 6:
        return "A股", "CNY"
    return "美股", "USD"


def _seed(text: str) -> int:
    return int(hashlib.md5(text.encode("utf-8")).hexdigest(), 16)


def _mock_quote(code: str) -> dict:
    market, currency = _classify(code)
    known = MOCK_UNIVERSE.get(code)

    if known:
        name = known["name"]
        base = known["base"]
        # 代码 + 当日日期作种子：同一天内结果稳定，跨天有微小变化
        seed = _seed(code + datetime.now(TZ).strftime("%Y-%m-%d"))
    else:
        name = code
        seed = _seed(code)
        base = 10 + (seed % 90000) / 100.0  # 未知代码映射到 10 ~ 910 元

    rng = (seed % 1000) / 1000.0
    change_pct = round((rng - 0.5) * 6.0, 2)  # -3% ~ +3%
    prev_close = base
    price = round(prev_close * (1 + change_pct / 100.0), 2)
    change = round(price - prev_close, 2)
    high = round(max(price, prev_close) * (1 + abs(change_pct) / 200.0), 2)
    low = round(min(price, prev_close) * (1 - abs(change_pct) / 200.0), 2)
    open_ = round(prev_close * (1 + (change_pct / 100.0) * 0.3), 2)
    volume = (seed % 90000 + 1000) * 100
    turnover = round(volume * price, 2)

    return {
        "code": code,
        "name": name,
        "market": market,
        "currency": currency,
        "price": price,
        "change": change,
        "change_pct": change_pct,
        "open": open_,
        "high": high,
        "low": low,
        "prev_close": prev_close,
        "volume": volume,
        "turnover": turnover,
        "source": "mock",
        "updated_at": datetime.now(TZ).isoformat(timespec="seconds"),
    }


# 全市场快照缓存，避免每个请求都重新下载（key: market, value: (ts, DataFrame)）
_frame_cache: dict[str, tuple[float, object]] = {}
_FRAME_TTL = 30.0


def _spot_frame(market: str):
    """拉取全市场快照并缓存（含失败负缓存，避免限流时重复请求）。"""
    if ak is None:
        return None
    now = time.time()
    hit = _frame_cache.get(market)
    if hit is not None and now - hit[0] < _FRAME_TTL:
        return hit[1]
    try:
        df = ak.stock_zh_a_spot_em() if market == "A股" else ak.stock_us_spot_em()
    except Exception:
        df = None
    if df is not None and df.empty:
        df = None
    _frame_cache[market] = (now, df)
    return df


# 各市场 OHLC 列名差异（东方财富 A 股与美股口径不同）
_OHLC_COLS = {
    "A股": {"open": "今开", "high": "最高", "low": "最低", "prev": "昨收"},
    "美股": {"open": "开盘价", "high": "最高价", "low": "最低价", "prev": "昨收价"},
}


def _realtime_quote(code: str) -> dict | None:
    if ak is None:
        return None
    code = code.strip().upper()
    market, currency = _classify(code)
    try:
        df = _spot_frame(market)
        if df is None:
            return None
        code_col = "代码" if "代码" in df.columns else "code"
        if code_col not in df.columns:
            return None
        codes = df[code_col].astype(str).str.strip()
        if market == "美股":
            # 东方财富美股代码形如 "105.AAPL"，取小数点后的 ticker 匹配
            ticker = codes.str.split(".").str[-1].str.upper()
            rows = df[ticker == code]
        else:
            rows = df[codes == code]
        if rows.empty:
            return None
        row = rows.iloc[0]

        def num(col: str, default: float = 0.0) -> float:
            try:
                return float(row.get(col, default))
            except (TypeError, ValueError):
                return default

        cols = _OHLC_COLS[market]
        price = num("最新价")
        change_pct = num("涨跌幅")
        prev_close = num(cols["prev"])
        if prev_close == 0:
            prev_close = price
        change = num("涨跌额", round(price - prev_close, 2))

        return {
            "code": code,
            "name": str(row.get("名称", code)),
            "market": market,
            "currency": currency,
            "price": price,
            "change": change,
            "change_pct": change_pct,
            "open": num(cols["open"]),
            "high": num(cols["high"]),
            "low": num(cols["low"]),
            "prev_close": prev_close,
            "volume": int(num("成交量")),
            "turnover": num("成交额"),
            "source": "realtime",
            "updated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        }
    except Exception:
        return None


def get_quote(raw_code: str) -> dict | None:
    """返回行情字典；无法确定时返回 None（仅在 real 模式下发生）。"""
    code = raw_code.strip().upper()
    if not code:
        return None

    mode = os.getenv("DATA_SOURCE", "auto").lower()  # mock | auto | real
    if mode != "mock":
        quote = _realtime_quote(code)
        if quote is not None:
            return quote
        if mode == "real":  # real 模式不回退，交由上层返回 404
            return None
    return _mock_quote(code)
