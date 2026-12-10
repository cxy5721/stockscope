"""CP2: fetch, deduplicate and save announcements to the configured archive."""
import argparse
import json

from app.disclosures import SourceUnavailable, fetch, read_archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    args = parser.parse_args()
    if not args.query.strip():
        parser.error("请输入股票代码、公司简称或关键词")
    try:
        stats = fetch(args.query)
    except SourceUnavailable:
        parser.exit(1, "巨潮资讯暂时无法连接\n")
    stats["total"] = read_archive(stats["query"])["total"]
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()
