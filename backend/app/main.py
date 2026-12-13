"""StockScope 后端入口。"""
from __future__ import annotations

import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import data, disclosures, market

app = FastAPI(title="StockScope API", version="1.0.0")

# 公共查询与公告采集接口，默认允许所有来源；如需限制，设置 FRONTEND_ORIGINS（逗号分隔）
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

class FetchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=64)


def validated_query(value: str) -> str:
    query = disclosures.normalize_query(value)
    if not query:
        raise HTTPException(422, "请输入股票代码、公司简称或关键词")
    return query


@app.post("/api/intel/fetch")
def fetch_intel(request: FetchRequest) -> dict:
    try:
        return disclosures.fetch(validated_query(request.query))
    except disclosures.SourceUnavailable:
        raise HTTPException(503, "巨潮资讯暂时无法连接，可继续查看已有归档")


@app.get("/api/intel")
def list_intel(
    query: str = Query(..., min_length=1, max_length=64),
    source: Literal["all", "cninfo_ann"] = "all",
    sort: Literal["time", "relevance"] = "time",
    include_text: bool = True,
) -> dict:
    return disclosures.read_archive(validated_query(query), source, sort, include_text)


@app.get("/api/disclosures")
def search_disclosures(q: str = Query(..., min_length=1, max_length=64)) -> dict:
    query = validated_query(q)
    try:
        return disclosures.search(query)
    except disclosures.SourceUnavailable:
        raise HTTPException(503, "巨潮资讯暂时无法连接，请稍后重试")


@app.get("/api/disclosures/{announcement_id}")
def disclosure_detail(announcement_id: str) -> dict:
    record = disclosures.detail(announcement_id)
    if not record:
        raise HTTPException(404, "未找到已归档的公告")
    return record


@app.get("/api/market/{code}")
def prices(code: str, period: Literal["minute", "day", "week", "month"] = "day") -> dict:
    try:
        return market.market(code, period)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except market.Unavailable as exc:
        raise HTTPException(503, "未获取到行情，请核对股票代码或稍后重试") from exc
