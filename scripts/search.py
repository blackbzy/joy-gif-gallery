#!/usr/bin/env python3
"""
Unified Federated CLI search utility for joy-gif-gallery (+ sibling packs like joy-gif-gallery-pack2).

Examples:
    python3 scripts/search.py 奶龙 --gif
    python3 scripts/search.py --sfx 震惊
    python3 scripts/search.py --all 鼓掌
    python3 scripts/search.py --stats
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack_federation as pf


def main():
    parser = argparse.ArgumentParser(description="Search joy-gif-gallery (and linked companion packs) images, GIFs, and SFX.")
    parser.add_argument("query", nargs="?", default="", help="Keyword to search in text, scene, filename, subcategory, tags, or mood.")
    parser.add_argument("-c", "--category", default="", help="Filter by category folder prefix (e.g. 01-cats or 13-nailong).")
    parser.add_argument("--gif", action="store_true", help="Only show animated GIFs.")
    parser.add_argument("--image", action="store_true", help="Only show static images.")
    parser.add_argument("--sfx", action="store_true", help="Search sound effects (SFX) instead of visual media.")
    parser.add_argument("--all", action="store_true", help="Search both visual media AND sound effects together.")
    parser.add_argument("--with-text", action="store_true", help="Only show items that have mapped text/caption.")
    parser.add_argument("-n", "--limit", type=int, default=30, help="Max results to display (default: 30).")
    parser.add_argument("--stats", action="store_true", help="Print federated multi-pack repository statistics and exit.")
    args = parser.parse_args()

    items, img_cats, roots = pf.load_federated_visuals(ROOT)
    s_items, sfx_cats = pf.load_federated_sfx(ROOT)

    if args.stats:
        print(f"Federated packs    : {len(roots)} ({', '.join(r.name for r in roots)})")
        print(f"Visual media total : {len(items)} (Animated GIFs: {sum(1 for x in items if x['is_animated'])}, Static: {sum(1 for x in items if not x['is_animated'])}, With text: {sum(1 for x in items if x['has_text'])})")
        by_c = Counter((x["_pack_name"], x["category"]) for x in items)
        for (pk, c), cnt in sorted(by_c.items(), key=lambda t: (t[0][1], t[0][0])):
            title = img_cats.get(c, {}).get("title", c)
            print(f"  [{pk:22s}] media/{c:28s} {cnt:4d}  {title}")
        if s_items:
            wav_n = sum(1 for x in s_items if x.get("format") == "WAV")
            mp3_n = sum(1 for x in s_items if x.get("format") == "MP3")
            mb = sum(x.get("size_bytes", 0) for x in s_items) / (1024 * 1024)
            print(f"\nEditing SFX total  : {len(s_items)} (WAV: {wav_n}, MP3: {mp3_n}, Size: {mb:.1f} MB)")
            by_sc = Counter(x["category"] for x in s_items)
            for c, cnt in sorted(by_sc.items()):
                title = sfx_cats.get(c, {}).get("title", c)
                print(f"  sfx/{c:30s} {cnt:4d}  {title}")
        return

    q = args.query.strip().lower()
    cat_q = args.category.strip().lower()

    pool = []
    if args.sfx or args.all:
        pool.extend(s_items)
    if not args.sfx or args.all:
        pool.extend(items)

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

    print(f"Found {len(matched)} matching items across {len(roots)} pack(s) (showing up to {args.limit}):\n")
    for x in matched[: args.limit]:
        pk = x["_pack_name"]
        if x.get("media_type") == "audio":
            dur = f"{x.get('duration_sec', 0):.2f}s" if x.get("duration_sec") else "-"
            print(f"[{x['id']}] [{x['format']:4s} {dur:6s}] ({pk}) {x['path']}")
            print(f"    名称: {x['text']} | 场景: {x.get('scene', '')}")
        else:
            kind = f"GIF({x['n_frames']}f)" if x.get("is_animated") else x["format"]
            txt = x["text"] if x.get("text") else "(无对应文字)"
            print(f"[{x['id']}] [{kind:9s}] ({pk}) {x['path']}")
            print(f"    分类: {x['category']} / {x['subcategory']} | 文字: {txt}")


if __name__ == "__main__":
    main()
