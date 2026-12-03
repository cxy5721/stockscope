"""StockScope 后端入口。"""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import data

app = FastAPI(title="StockScope API", version="1.0.0")

# 公共只读接口，默认允许所有来源；如需限制，设置 FRONTEND_ORIGINS（逗号分隔）
_origins = os.getenv("FRONTEND_ORIGINS", "").strip()
origins = [o.strip() for o in _origins.split(",") if o.strip()] or ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/stock/{code}")
def get_stock(code: str) -> dict:
    quote = data.get_quote(code)
    if quote is None:
        raise HTTPException(status_code=404, detail="未找到该代码对应的行情")
    return quote
