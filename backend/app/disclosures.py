"""CNINFO A-share disclosures: source retrieval, conservative cleaning and archive."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import unicodedata

import requests

from .cninfo import LIMIT, SOURCE, discover, extract, normalize_query
DB = Path(os.getenv("DISCLOSURE_DB", Path(__file__).resolve().parents[1] / "var" / "disclosures.sqlite3"))
DATABASE_URL = os.getenv("DISCLOSURE_DATABASE_URL")
SEED = Path(__file__).with_name("disclosure_sample.json")
FIELDS = "id,code,company,title,published,url,fetched,pages,raw,clean,content_hash"
SUMMARY = "id,code,company,title,published,url,fetched,pages,clean"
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


def content_hash(record):
    title = re.sub(r"\s+", "", unicodedata.normalize("NFKC", record["title"])).casefold()
    key = f'{normalize_query(record["code"])}|{title}|{record["published"][:10]}'
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def insert(db, record):
    columns = FIELDS.split(",")
    values = dict(record, content_hash=content_hash(record))
    cursor = execute(db, f"INSERT INTO notices ({FIELDS}) VALUES ({','.join('?' for _ in columns)}) ON CONFLICT DO NOTHING",
                     [values[key] for key in columns])
    return cursor.rowcount == 1


@lru_cache(maxsize=1)
def initialize():
    if not DATABASE_URL:
        DB.parent.mkdir(parents=True, exist_ok=True)
    with connection() as db:
        if not DATABASE_URL:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS notices (
            id TEXT PRIMARY KEY, code TEXT NOT NULL, company TEXT NOT NULL, title TEXT NOT NULL,
            published TEXT NOT NULL, url TEXT NOT NULL, fetched TEXT NOT NULL, pages INTEGER NOT NULL,
            raw TEXT NOT NULL, clean TEXT NOT NULL, content_hash TEXT)""")
        if DATABASE_URL:
            db.execute("LOCK TABLE notices IN ACCESS EXCLUSIVE MODE")
            db.execute("ALTER TABLE notices ADD COLUMN IF NOT EXISTS content_hash TEXT")
        elif "content_hash" not in {row["name"] for row in db.execute("PRAGMA table_info(notices)")}:
            db.execute("ALTER TABLE notices ADD COLUMN content_hash TEXT")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS notices_content_hash ON notices (content_hash)")
        # Keep historical IDs readable. Only the canonical record enters the feed.
        hashes = {row["content_hash"] for row in db.execute(
            "SELECT content_hash FROM notices WHERE content_hash IS NOT NULL")}
        pending = db.execute("SELECT id, code, title, published FROM notices WHERE content_hash IS NULL ORDER BY id").fetchall()
        for record in pending:
            key = content_hash(record)
            if key not in hashes:
                execute(db, "UPDATE notices SET content_hash=? WHERE id=?", (key, record["id"]))
                hashes.add(key)
        if SEED.is_file() and os.getenv("DISCLOSURE_SEED", "1") != "0":
            for record in json.loads(SEED.read_text(encoding="utf-8")):
                insert(db, record)
    return True


# Remove standalone distribution boilerplate, preserving the issuer's legal statements.
NOISE = re.compile(r"^(?:[（(]?文章来源[：:].+[）)]?|点击查看原文[。！!↗]?|"
                   r"免责声明[：:]\s*(?:本文|以上内容).*(?:仅供参考|不构成投资建议).*)$")


def clean_pages(pages):
    """Keep numbers and table rows intact. Join wrapped prose, remove page furniture."""
    cleaned = []
    occurrences = {}
    normalized = []
    for page in pages:
        lines = [re.sub(r"[ \t\u3000\xa0]+", " ", line).strip()
                 for line in page.replace("\u200b", "").replace("\x00", "").splitlines()]
        lines = [line for line in lines if line and not NOISE.fullmatch(line)]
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


def normalize_time(value):
    return value[:16].replace("T", " ") if len(value) >= 16 else value + " 00:00"


def public_record(record):
    result = dict(record)
    result.update(stock_code=record["code"], source=SOURCE,
                  published_at=normalize_time(record["published"]),
                  published_has_time=len(record["published"]) > 10,
                  fetched_at=normalize_time(record["fetched"]))
    if "raw" in result:
        result.update(raw_content=record["raw"], clean_content=record["clean"])
    return result


def excerpt(clean):
    sections = [line for line in clean.split("\n\n")
                if len(line) >= 24 and not line.startswith(("证券简称", "证券代码", "股票代码", "本公司董事会", "本公司及"))]
    first = next(iter(sections), clean.replace("\n", " "))
    return first[:100] + ("…" if len(first) > 100 else "")


def read_archive(query, source="all", sort="time", include_text=False):
    initialize()
    if source not in ("all", SOURCE):
        return {"total": 0, "items": []}
    query = normalize_query(query)
    term = query.lower()
    needle = term.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    where = """content_hash IS NOT NULL AND (code=? OR company=? OR lower(title) LIKE ? ESCAPE '!')"""
    params = (query, query, "%" + needle + "%")
    order = "published DESC, id DESC"
    sort_params = ()
    if sort == "relevance":
        order = """CASE WHEN lower(title) LIKE ? ESCAPE '!' THEN 1 ELSE 0 END DESC,
                   (length(lower(title)) - length(replace(lower(title), ?, ''))) DESC, """ + order
        sort_params = (needle + "%", term)
    with connection() as db:
        total = execute(db, f"SELECT count(*) AS total FROM notices WHERE {where}", params).fetchone()["total"]
        fields = FIELDS if include_text else SUMMARY
        rows = execute(db, f"SELECT {fields} FROM notices WHERE {where} ORDER BY {order} LIMIT ?",
                       (*params, *sort_params, LIMIT)).fetchall()
    items = [public_record(row) for row in rows]
    for row in items:
        row["summary"] = excerpt(row.pop("clean"))
        row.pop("raw", None)
    return {"total": total, "items": items}


def ingest(record):
    with connection() as db:
        # The short-circuit avoids downloading the same PDFs on every request.
        known = execute(db, """SELECT 1 FROM notices WHERE id=? OR content_hash=?""",
                        (record["id"], content_hash(record))).fetchone()
        if known:
            execute(db, "UPDATE notices SET published=? WHERE id=? AND length(published)=10",
                    (record["published"], record["id"]))
            return "duplicate"
    try:
        full = extract(record)
        full["clean"] = clean_pages(full["raw"].split("\n\f\n"))
        if not full["clean"]:
            raise ValueError("公告正文为空")
    except Exception as exc:
        log.warning("公告 %s 提取失败：%s", record["id"], type(exc).__name__)
        return "failed"
    with connection() as db:
        return "inserted" if insert(db, full) else "duplicate"


# Limit concurrent PDF work across all requests handled by a worker process.
workers = ThreadPoolExecutor(max_workers=3)


class SourceUnavailable(Exception):
    pass


def fetch(query):
    query = normalize_query(query)
    initialize()
    try:
        records = discover(query, LIMIT)
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        raise SourceUnavailable() from exc
    results = list(workers.map(ingest, records))
    return {"query": query, "fetched": len(records), "inserted": results.count("inserted"),
            "skipped": results.count("duplicate"), "failed": results.count("failed")}


def search(query):
    try:
        stats = fetch(query)
    except SourceUnavailable:
        archived = read_archive(query)
        if not archived["items"]:
            raise
        return {"items": archived["items"], "cached": True, "skipped": 0}
    return {"items": read_archive(query)["items"], "cached": False, "skipped": stats["failed"]}


def detail(key):
    initialize()
    with connection() as db:
        row = execute(db, f"SELECT {FIELDS} FROM notices WHERE id=?", (key,)).fetchone()
        return public_record(row) if row else None
