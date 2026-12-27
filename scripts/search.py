#!/usr/bin/env python3
"""
CLI search utility for joy-gif-gallery.

Examples:
    python3 scripts/search.py 猫
    python3 scripts/search.py --category 03-pandas-and-animals --gif
    python3 scripts/search.py 摸鱼 --limit 10
    python3 scripts/search.py --stats
"""

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "data" / "catalog.json"


def load_catalog() -> dict:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description="Search joy-gif-gallery by text, tags, category, or media type.")
    parser.add_argument("query", nargs="?", default="", help="Keyword to search in text, filename, subcategory, tags, or mood.")
    parser.add_argument("-c", "--category", default="", help="Filter by category folder prefix (e.g. 01-cats or cats).")
    parser.add_argument("--gif", action="store_true", help="Only show animated GIFs.")
    parser.add_argument("--image", action="store_true", help="Only show static images.")
    parser.add_argument("--with-text", action="store_true", help="Only show items that have mapped text/caption.")
    parser.add_argument("-n", "--limit", type=int, default=30, help="Max results to display (default: 30).")
    parser.add_argument("--stats", action="store_true", help="Print repository statistics and exit.")
    args = parser.parse_args()

    catalog = load_catalog()
    items = catalog["items"]

    if args.stats:
        print(f"Total items: {len(items)}")
        print(f"Animated GIFs: {sum(1 for x in items if x['is_animated'])}")
        print(f"Static images: {sum(1 for x in items if not x['is_animated'])}")
        print(f"Items with mapped text: {sum(1 for x in items if x['has_text'])}")
        print("\nBy category:")
        by_cat = Counter(x["category"] for x in items)
        for c, cnt in sorted(by_cat.items()):
            title = catalog["categories"].get(c, {}).get("title", c)
            print(f"  {c:28s} {cnt:4d}  {title}")
        return

    q = args.query.strip().lower()
    cat_q = args.category.strip().lower()

    matched = []
    for x in items:
        if cat_q and cat_q not in x["category"].lower():
            continue
        if args.gif and not x["is_animated"]:
            continue
        if args.image and x["is_animated"]:
            continue
        if args.with_text and not x["has_text"]:
            continue
        if q:
            hay = " ".join([
                x.get("text", ""),
                x.get("filename", ""),
                x.get("subcategory", ""),
                x.get("mood", ""),
                " ".join(x.get("tags", [])),
            ]).lower()
            if q not in hay:
                continue
        matched.append(x)

    print(f"Found {len(matched)} matching items (showing up to {args.limit}):\n")
    for x in matched[: args.limit]:
        kind = f"GIF({x['n_frames']}f)" if x["is_animated"] else x["format"]
        txt = x["text"] if x["text"] else "(无对应文字)"
        print(f"[{x['id']}] [{kind:9s}] {x['path']}")
        print(f"    分类: {x['category']} / {x['subcategory']} | 文字: {txt}")


if __name__ == "__main__":
    main()
