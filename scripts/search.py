#!/usr/bin/env python3
"""
Unified CLI search utility for joy-gif-gallery (Images + GIFs + Editing SFX).

Examples:
    python3 scripts/search.py 猫 --gif
    python3 scripts/search.py --sfx 震惊
    python3 scripts/search.py --sfx 弹出
    python3 scripts/search.py --all 鼓掌
    python3 scripts/search.py --stats
"""

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG_CATALOG_PATH = ROOT / "data" / "catalog.json"
SFX_CATALOG_PATH = ROOT / "data" / "sfx-catalog.json"


def load_json(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def main():
    parser = argparse.ArgumentParser(description="Search joy-gif-gallery images, GIFs, and editing SFX.")
    parser.add_argument("query", nargs="?", default="", help="Keyword to search in text, scene, filename, subcategory, tags, or mood.")
    parser.add_argument("-c", "--category", default="", help="Filter by category folder prefix (e.g. 01-cats or 02-funny).")
    parser.add_argument("--gif", action="store_true", help="Only show animated GIFs.")
    parser.add_argument("--image", action="store_true", help="Only show static images.")
    parser.add_argument("--sfx", action="store_true", help="Search sound effects (SFX) instead of visual media.")
    parser.add_argument("--all", action="store_true", help="Search both visual media AND sound effects together.")
    parser.add_argument("--with-text", action="store_true", help="Only show items that have mapped text/caption.")
    parser.add_argument("-n", "--limit", type=int, default=30, help="Max results to display (default: 30).")
    parser.add_argument("--stats", action="store_true", help="Print repository statistics and exit.")
    args = parser.parse_args()

    img_cat = load_json(IMG_CATALOG_PATH)
    sfx_cat = load_json(SFX_CATALOG_PATH)

    if args.stats:
        if img_cat:
            items = img_cat["items"]
            print(f"Visual media total : {len(items)} (Animated GIFs: {sum(1 for x in items if x['is_animated'])}, Static: {sum(1 for x in items if not x['is_animated'])}, With text: {sum(1 for x in items if x['has_text'])})")
            by_c = Counter(x["category"] for x in items)
            for c, cnt in sorted(by_c.items()):
                title = img_cat["categories"].get(c, {}).get("title", c)
                print(f"  media/{c:28s} {cnt:4d}  {title}")
        if sfx_cat:
            s_items = sfx_cat["items"]
            print(f"\nEditing SFX total  : {len(s_items)} (WAV: {sfx_cat['stats']['wav']}, MP3: {sfx_cat['stats']['mp3']}, Size: {sfx_cat['stats']['total_size_mb']} MB)")
            by_sc = Counter(x["category"] for x in s_items)
            for c, cnt in sorted(by_sc.items()):
                title = sfx_cat["categories"].get(c, {}).get("title", c)
                print(f"  sfx/{c:30s} {cnt:4d}  {title}")
        return

    q = args.query.strip().lower()
    cat_q = args.category.strip().lower()

    pool = []
    if args.sfx or args.all:
        if sfx_cat:
            pool.extend(sfx_cat["items"])
    if not args.sfx or args.all:
        if img_cat:
            pool.extend(img_cat["items"])

    matched = []
    for x in pool:
        is_audio = x.get("media_type") == "audio"
        if cat_q and cat_q not in x["category"].lower():
            continue
        if args.gif and (is_audio or not x.get("is_animated")):
            continue
        if args.image and (is_audio or x.get("is_animated")):
            continue
        if args.with_text and not x.get("has_text"):
            continue
        if q:
            hay = " ".join([
                x.get("text", ""),
                x.get("scene", ""),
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
        if x.get("media_type") == "audio":
            dur = f"{x.get('duration_sec', 0):.2f}s" if x.get("duration_sec") else "-"
            print(f"[{x['id']}] [{x['format']:4s} {dur:6s}] {x['path']}")
            print(f"    名称: {x['text']} | 场景: {x.get('scene', '')}")
        else:
            kind = f"GIF({x['n_frames']}f)" if x.get("is_animated") else x["format"]
            txt = x["text"] if x.get("text") else "(无对应文字)"
            print(f"[{x['id']}] [{kind:9s}] {x['path']}")
            print(f"    分类: {x['category']} / {x['subcategory']} | 文字: {txt}")


if __name__ == "__main__":
    main()
