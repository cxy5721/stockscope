"""接口返回的数据模型。"""
from __future__ import annotations

from pydantic import BaseModel


class StockQuote(BaseModel):
    code: str
    name: str
    market: str          # "A股" | "美股"
    currency: str        # "CNY" | "USD"
    price: float
    change: float
    change_pct: float
    open: float
    high: float
    low: float
    prev_close: float
    volume: int
    turnover: float | None = None
    source: str          # "mock" | "realtime"
    updated_at: str
