"""CP1: print raw CNINFO records without writing to the archive."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import sys
from pathlib import Path

from pypdf.errors import PdfReadError

from app.cninfo import discover, extract, normalize_query


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--limit", type=int, choices=range(1, 16), default=12, metavar="1–15")
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    candidates = discover(normalize_query(args.query), args.limit)
    records = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        outputs = [pool.submit(extract, candidate) for candidate in candidates]
        for candidate, output in zip(candidates, outputs):
            try:
                record = output.result()
            except (ValueError, OSError, PdfReadError) as exc:
                print(f"跳过 {candidate['id']}（{exc}）", file=sys.stderr)
                continue
            records.append(record)
            print(json.dumps({
                "title": record["title"], "published_at": record["published"],
                "url": record["url"], "raw_content": record["raw"][:220],
            }, ensure_ascii=False))
    if args.snapshot:
        args.snapshot.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"采到 {len(records)} 条含原始正文的公告")


if __name__ == "__main__":
    main()
