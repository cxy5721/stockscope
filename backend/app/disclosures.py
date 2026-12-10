"""CNINFO A-share disclosures: source retrieval, conservative cleaning and archive."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html import unescape
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import sqlite3

import requests
from pypdf import PdfReader

BASE = "https://www.cninfo.com.cn"
STATIC = "https://static.cninfo.com.cn/"
TZ = timezone(timedelta(hours=8))
DB = Path(os.getenv("DISCLOSURE_DB", Path(__file__).resolve().parents[1] / "var" / "disclosures.sqlite3"))
DATABASE_URL = os.getenv("DISCLOSURE_DATABASE_URL")
SEED = Path(__file__).with_name("disclosure_sample.json")
FIELDS = "id,code,company,title,published,url,fetched,pages,raw,clean"
SUMMARY = "id,code,company,title,published,url,fetched,pages"
LIMIT = 6
log = logging.getLogger(__name__)


@contextmanager
def connection():
    if DATABASE_URL:
        import psycopg
        from psycopg.rows import dict_row
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=8) as db:
            yield db
    else:
        db = sqlite3.connect(DB, timeout=12)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()


def execute(db, sql, params):
    return db.execute(sql.replace("?", "%s") if DATABASE_URL else sql, params)


def insert(db, record):
    columns = FIELDS.split(",")
    execute(db, f"INSERT INTO notices ({FIELDS}) VALUES ({','.join('?' for _ in columns)}) ON CONFLICT(id) DO NOTHING",
               [record[k] for k in columns])


@lru_cache(maxsize=1)
def initialize():
    if not DATABASE_URL:
        DB.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        if not DATABASE_URL:
            db.execute("PRAGMA journal_mode=WAL")
        db.execute("""CREATE TABLE IF NOT EXISTS notices (
            id TEXT PRIMARY KEY, code TEXT NOT NULL, company TEXT NOT NULL, title TEXT NOT NULL,
            published TEXT NOT NULL, url TEXT NOT NULL, fetched TEXT NOT NULL, pages INTEGER NOT NULL,
            raw TEXT NOT NULL, clean TEXT NOT NULL)""")
        if SEED.is_file():
            for record in json.loads(SEED.read_text(encoding="utf-8")):
                insert(db, record)
    return True


def headers():
    return {"User-Agent": "StockScope-CourseProject/2.0", "Referer": BASE + "/"}


@lru_cache(maxsize=2)
def directory(day):
    res = requests.get(BASE + "/new/data/szse_stock.json", headers=headers(), timeout=(4, 8))
    res.raise_for_status()
    return [s for s in res.json()["stockList"] if s.get("category") == "A股"]


def discover(query):
    stocks = directory(datetime.now(TZ).date())
    stock = next((s for s in stocks if query in (s["code"], s["zwjc"])), None)
    if query.isdigit() and stock is None:
        return []
    form = {"tabName": "fulltext", "column": "szse", "pageNum": 1, "pageSize": 24,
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
                            published=datetime.fromtimestamp(item["announcementTime"] / 1000, TZ).date().isoformat(),
                            url=STATIC + path)
        if len(records) >= LIMIT:
            break
    return list(records.values())


def clean_pages(pages):
    """Keep numbers and table rows intact. Join wrapped prose, remove page furniture."""
    cleaned = []
    occurrences = {}
    normalized = []
    for page in pages:
        lines = [re.sub(r"[ \t\u3000\xa0]+", " ", line).strip()
                 for line in page.replace("\u200b", "").replace("\x00", "").splitlines()]
        lines = [line for line in lines if line]
        normalized.append(lines)
        for line in set(lines[:1] + lines[-1:]):
            occurrences[line] = occurrences.get(line, 0) + 1
    heading = re.compile(r"^(?:[一二三四五六七八九十]+[、.]|[（(][一二三四五六七八九十\d]+[）)]|第.{1,8}[章节])")
    for page_no, lines in enumerate(normalized, 1):
        blocks = []
        prev = ""
        for index, line in enumerate(lines):
            edge = index == 0 or index == len(lines) - 1
            if edge and (line.strip(" -—") in (str(page_no), f"{page_no}/{len(normalized)}")
                         or (occurrences.get(line, 0) >= 2 and len(line) < 48 and not re.search(r"[。；%]", line))):
                continue
            if (blocks and len(prev) >= 27 and not re.search(r"[。！？；：:）)]$", prev)
                    and not heading.match(line) and not prev.startswith(("证券简称", "证券代码", "股票代码", "公告编号"))
                    and not re.search(r"\d[ ,.%\d]+\s+[-\d.,]+\s+[-\d.,]+", prev)):
                spacer = " " if prev[-1].isascii() and line[0].isascii() else ""
                blocks[-1] += spacer + line
            else:
                blocks.append(line)
            prev = line
        cleaned.extend(blocks)
    return "\n\n".join(cleaned)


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
    clean = clean_pages(pages)
    if len(clean) < 24:
        raise ValueError("PDF 未提供可提取的正文")
    return dict(record, pages=len(pages), fetched=datetime.now(TZ).isoformat(timespec="seconds"),
                raw="\n\f\n".join(pages), clean=clean)


def archived(query):
    with connection() as db:
        needle = query.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        rows = execute(db, f"""SELECT {SUMMARY} FROM notices
             WHERE code=? OR company=? OR lower(title) LIKE ? ESCAPE '!'
             ORDER BY published DESC,id DESC LIMIT ?""", (query, query, "%" + needle + "%", LIMIT))
        return [dict(row) for row in rows]


def ingest(record):
    try:
        with connection() as db:
            if execute(db, "SELECT 1 FROM notices WHERE id=?", (record["id"],)).fetchone():
                return True
        full = extract(record)
        with connection() as db:
            insert(db, full)
        return True
    except Exception as exc:
        log.warning("公告 %s 提取失败：%s", record["id"], type(exc).__name__)
        return False


# Limit concurrent PDF work across all requests handled by a worker process.
workers = ThreadPoolExecutor(max_workers=3)


def search(query):
    initialize()
    try:
        records = discover(query)
    except (requests.RequestException, KeyError, TypeError, ValueError):
        items = archived(query)
        if not items:
            raise SourceUnavailable()
        return {"items": items, "cached": True, "skipped": 0}
    succeeded = list(workers.map(ingest, records))
    return {"items": archived(query), "cached": False, "skipped": succeeded.count(False)}


class SourceUnavailable(Exception):
    pass


def detail(key):
    initialize()
    with connection() as db:
        row = execute(db, f"SELECT {FIELDS} FROM notices WHERE id=?", (key,)).fetchone()
        return dict(row) if row else None
