"""Fetch A-share announcement metadata and original PDF text from CNINFO."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html import unescape
from io import BytesIO
import re
import unicodedata

import requests
from pypdf import PdfReader

BASE = "https://www.cninfo.com.cn"
STATIC = "https://static.cninfo.com.cn/"
TZ = timezone(timedelta(hours=8))
SOURCE = "cninfo_ann"
LIMIT = 12


def normalize_query(query):
    value = unicodedata.normalize("NFKC", query).strip()
    market_code = re.fullmatch(r"(?:SH|SZ|BJ)[. ]?(\d{6})|(\d{6})[. ]?(?:SH|SZ|BJ)", value, re.I)
    return next(group for group in market_code.groups() if group) if market_code else value


def headers():
    return {"User-Agent": "StockScope-CourseProject/2.0", "Referer": BASE + "/"}


@lru_cache(maxsize=2)
def directory(day):
    res = requests.get(BASE + "/new/data/szse_stock.json", headers=headers(), timeout=(4, 8))
    res.raise_for_status()
    return [s for s in res.json()["stockList"] if s.get("category") == "A股"]


def discover(query, limit):
    stocks = directory(datetime.now(TZ).date())
    stock = next((s for s in stocks if query in (s["code"], s["zwjc"])), None)
    if query.isdigit() and stock is None:
        return []
    form = {"tabName": "fulltext", "column": "szse", "pageNum": 1, "pageSize": min(30, limit * 2),
            "sortName": "time", "sortType": "desc", "isHLtitle": "false"}
    if stock:
        form["stock"] = stock["code"] + "," + stock["orgId"]
    else:
        form["searchkey"] = query
    res = requests.post(BASE + "/new/hisAnnouncement/query", data=form, headers=headers(), timeout=(4, 12))
    res.raise_for_status()
    rows = res.json()["announcements"] or []
    codes = {s["code"] for s in stocks}
    records = {}
    for item in rows:
        code = item["secCode"]
        title = unescape(re.sub("<[^>]*>", "", item["announcementTitle"])).strip()
        path = item.get("adjunctUrl") or ""
        if (code not in codes or (stock and stock["code"] != code)
                or (not stock and query.casefold() not in title.casefold())
                or not re.fullmatch(r"finalpage/[\d-]+/[\w.-]+\.pdf", path, re.I)):
            continue
        key = str(item["announcementId"])
        records[key] = dict(id=key, code=code, company=item["secName"], title=title,
                            published=datetime.fromtimestamp(item["announcementTime"] / 1000, TZ).strftime("%Y-%m-%d %H:%M"),
                            url=STATIC + path)
        if len(records) >= limit:
            break
    return list(records.values())


def extract(record):
    with requests.get(record["url"], headers=headers(), timeout=(4, 12), stream=True) as res:
        res.raise_for_status()
        buf = BytesIO()
        for chunk in res.iter_content(65536):
            buf.write(chunk)
            if buf.tell() > 10_000_000:
                raise ValueError("PDF 超过单篇大小限制")
    buf.seek(0)
    pdf = PdfReader(buf, strict=False)
    if len(pdf.pages) > 160:
        raise ValueError("PDF 超过单篇页数限制")
    pages = [page.extract_text() or "" for page in pdf.pages]
    raw = "\n\f\n".join(pages)
    if len(raw.strip()) < 24:
        raise ValueError("PDF 未提供可提取的正文")
    return dict(record, pages=len(pages), fetched=datetime.now(TZ).isoformat(timespec="seconds"),
                raw=raw)
