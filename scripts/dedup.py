#!/usr/bin/env python3
"""
Reusable Deduplication Engine & Fingerprint Registry for joy-gif-gallery.

Supports both:
1. Full-repo deduplication audit & cleanup (exact SHA-256 + 256-bit multi-frame perceptual dHash)
2. Pre-ingestion duplicate checking for future collection batches (`--check <dir>`)

Anti-false-positive safeguards:
- Uses 256-bit (16x16) gradient dHash on frame 0 + middle frame (for animated GIFs).
- Requires matching aspect ratio (within 8%) and animation status.
- Protects distinct captioned memes: if both items carry different meaningful captions,
  they are NOT merged by perceptual similarity (only exact SHA-256 merges them).
- Always keeps the higher-quality copy (higher pixel area, has text, has alpha, earlier ID).

Examples:
    python3 scripts/dedup.py --audit
    python3 scripts/dedup.py --apply
    python3 scripts/dedup.py --build-index
    python3 scripts/dedup.py --check /path/to/new_batch_folder
"""

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack_federation as pf

ROOT = Path(__file__).resolve().parent.parent
IMG_CATALOG = ROOT / "data" / "catalog.json"
SFX_CATALOG = ROOT / "data" / "sfx-catalog.json"
DEDUP_INDEX = ROOT / "data" / "dedup-index.json"

MEDIA_EXTS = {".gif", ".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXTS = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}


def dhash_256(img: Image.Image) -> int:
    """Compute a 256-bit (16x16) difference hash for high-precision near-duplicate detection."""
    gray = img.convert("L").resize((17, 16), Image.Resampling.BILINEAR)
    px = list(gray.get_flattened_data() if hasattr(gray, "get_flattened_data") else gray.getdata())
    bits = 0
    for row in range(16):
        off = row * 17
        for col in range(16):
            bits = (bits << 1) | (1 if px[off + col] > px[off + col + 1] else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def normalize_caption(text: str) -> str:
    s = (text or "").strip().lower()
    # Ignore placeholder numeric/ID labels
    if re.fullmatch(r"(my meme|dot naiwa|funny cat action|大熊猫日常萌照|可爱大熊猫动态瞬间|tumblr|meme)[_\s#\-\da-z]*", s, re.I):
        return ""
    s = re.sub(r"[\s_\-—.,，。！!？?~～、：:()（）\[\]#]+", "", s)
    return s


def fingerprint_visual(fp: Path) -> dict | None:
    if not fp.is_file():
        return None
    data = fp.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    try:
        with Image.open(fp) as im:
            w, h = im.size
            is_anim = bool(getattr(im, "is_animated", False))
            n_frames = int(getattr(im, "n_frames", 1))
            h0 = dhash_256(im)
            h_mid = h0
            if is_anim and n_frames >= 3:
                try:
                    im.seek(n_frames // 2)
                    h_mid = dhash_256(im)
                except Exception:
                    h_mid = h0
    except Exception:
        return None
    return {
        "sha256": sha,
        "dhash0": f"{h0:064x}",
        "dhash_mid": f"{h_mid:064x}",
        "width": w,
        "height": h,
        "ratio": round(w / float(max(1, h)), 3),
        "is_animated": is_anim,
        "n_frames": n_frames,
    }


def fingerprint_audio(fp: Path) -> dict | None:
    if not fp.is_file():
        return None
    data = fp.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}


def quality_rank(item: dict) -> tuple:
    """Higher tuple = better copy to KEEP."""
    cap_norm = normalize_caption(item.get("text", ""))
    return (
        1 if item.get("is_animated") else 0,
        1 if cap_norm else 0,
        item.get("width", 0) * item.get("height", 0),
        1 if item.get("has_alpha") else 0,
        item.get("n_frames", 1),
        -int(item["category"][:2]) if item["category"][:2].isdigit() else 0,
    )


def find_visual_duplicates(items: list[dict], fps: dict[str, dict], max_hamming: int = 20) -> list[dict]:
    """
    Find exact SHA-256 duplicates, same-type 256-bit perceptual near-duplicates,
    and cross-format static-thumbnail copies of existing animated GIFs.
    """
    dropped_ids = set()
    dup_records = []

    # Pass 1: Exact SHA-256 byte duplicates
    by_sha = defaultdict(list)
    for x in items:
        f = fps.get(x["id"])
        if f:
            by_sha[f["sha256"]].append(x)

    for sha, group in by_sha.items():
        if len(group) > 1:
            group.sort(key=lambda x: (quality_rank(x), -len(x["id"])), reverse=True)
            keeper = group[0]
            for d in group[1:]:
                dropped_ids.add(d["id"])
                dup_records.append({
                    "keep_id": keeper["id"],
                    "keep_path": keeper["path"],
                    "keep_text": keeper.get("text", ""),
                    "drop_id": d["id"],
                    "drop_path": d["path"],
                    "drop_text": d.get("text", ""),
                    "reason": "exact_sha256",
                    "distance": 0,
                })

    # Pass 2: Same-type 256-bit perceptual dHash near-duplicates
    alive = [x for x in items if x["id"] not in dropped_ids and x["id"] in fps]
    alive.sort(key=lambda x: (quality_rank(x), x["id"]), reverse=True)

    buckets = defaultdict(list)
    for x in alive:
        f = fps[x["id"]]
        h0_int = int(f["dhash0"], 16)
        hm_int = int(f["dhash_mid"], 16)
        cap_n = normalize_caption(x.get("text", ""))
        if h0_int.bit_count() < 12 or h0_int.bit_count() > 244:
            continue
        bkey = (f["is_animated"], round(f["ratio"] * 4))
        entry = (x, f, h0_int, hm_int, cap_n)

        matched_keeper = None
        best_dist = 999
        for adj in (bkey[1] - 1, bkey[1], bkey[1] + 1):
            for kx, kf, kh0, khm, kcap in buckets.get((bkey[0], adj), []):
                if abs(f["ratio"] - kf["ratio"]) > 0.08:
                    continue
                d0 = hamming(h0_int, kh0)
                if d0 > max_hamming:
                    continue
                dm = hamming(hm_int, khm)
                if f["is_animated"] and dm > max_hamming + 4:
                    continue
                if cap_n and kcap and cap_n != kcap:
                    if cap_n not in kcap and kcap not in cap_n:
                        continue
                total_d = d0 if not f["is_animated"] else (d0 + dm) // 2
                if total_d < best_dist:
                    best_dist = total_d
                    matched_keeper = kx

        if matched_keeper is not None:
            dropped_ids.add(x["id"])
            dup_records.append({
                "keep_id": matched_keeper["id"],
                "keep_path": matched_keeper["path"],
                "keep_text": matched_keeper.get("text", ""),
                "drop_id": x["id"],
                "drop_path": x["path"],
                "drop_text": x.get("text", ""),
                "reason": "perceptual_dhash256",
                "distance": best_dist,
            })
        else:
            buckets[bkey].append(entry)

    # Pass 3: Cross-format check — drop static image copies that are frame-0 thumbnails of a kept animated GIF
    anim_buckets = {k[1]: v for k, v in buckets.items() if k[0] is True}
    static_alive = [x for x in alive if x["id"] not in dropped_ids and not fps[x["id"]]["is_animated"]]
    for x in static_alive:
        f = fps[x["id"]]
        h0_int = int(f["dhash0"], 16)
        if h0_int.bit_count() < 12 or h0_int.bit_count() > 244:
            continue
        cap_n = normalize_caption(x.get("text", ""))
        rb = round(f["ratio"] * 4)
        matched_gif = None
        best_d = 999
        for adj in (rb - 1, rb, rb + 1):
            for gx, gf, gh0, ghm, gcap in anim_buckets.get(adj, []):
                if abs(f["ratio"] - gf["ratio"]) > 0.08:
                    continue
                d0 = hamming(h0_int, gh0)
                dm = hamming(h0_int, ghm)
                d_min = min(d0, dm)
                if d_min > min(max_hamming, 16):
                    continue
                if cap_n and gcap and cap_n != gcap:
                    if cap_n not in gcap and gcap not in cap_n:
                        continue
                if d_min < best_d:
                    best_d = d_min
                    matched_gif = gx
        if matched_gif is not None:
            dropped_ids.add(x["id"])
            dup_records.append({
                "keep_id": matched_gif["id"],
                "keep_path": matched_gif["path"],
                "keep_text": matched_gif.get("text", ""),
                "drop_id": x["id"],
                "drop_path": x["path"],
                "drop_text": x.get("text", ""),
                "reason": "static_copy_of_gif",
                "distance": best_d,
            })

    return dup_records


def build_and_save_index(visual_items: list[dict], v_fps: dict[str, dict], sfx_items: list[dict], s_fps: dict[str, dict]) -> None:
    payload = {
        "version": 1,
        "algorithm": "sha256 + 256-bit dual-frame dHash",
        "visual_count": len(visual_items),
        "sfx_count": len(sfx_items),
        "visuals": [
            {
                "id": x["id"],
                "path": x["path"],
                "text": x.get("text", ""),
                "source_key": f"{x.get('source_repo', '')}::{x.get('source_path', '')}",
                **v_fps[x["id"]],
            }
            for x in visual_items
            if x["id"] in v_fps
        ],
        "sfx": [
            {
                "id": x["id"],
                "path": x["path"],
                "text": x.get("text", ""),
                "source_key": f"{x.get('source_repo', '')}::{x.get('source_path', '')}",
                **s_fps[x["id"]],
            }
            for x in sfx_items
            if x["id"] in s_fps
        ],
    }
    DEDUP_INDEX.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def check_incoming_dir(target_dir: Path, max_hamming: int = 8) -> None:
    visuals_idx, sfx_idx, pack_roots = pf.load_federated_dedup_indexes(ROOT)
    if not visuals_idx and not sfx_idx:
        if not DEDUP_INDEX.exists():
            print("Error: data/dedup-index.json not found in any pack. Run `python3 scripts/dedup.py --build-index` first.")
            sys.exit(1)
    pack_names = ", ".join(r.name for r in pack_roots)
    print(f"Loaded federated dedup registry: {len(visuals_idx)} visuals + {len(sfx_idx)} SFX across {len(pack_roots)} pack(s) ({pack_names})")

    known_v_sha = {v["sha256"]: v for v in visuals_idx}
    known_s_sha = {s["sha256"]: s for s in sfx_idx}
    known_v_hashes = [
        (v, int(v["dhash0"], 16), int(v["dhash_mid"], 16))
        for v in visuals_idx
    ]

    files = sorted(p for p in target_dir.rglob("*") if p.is_file())
    dups = 0
    unique = 0
    for fp in files:
        ext = fp.suffix.lower()
        if ext in MEDIA_EXTS:
            info = fingerprint_visual(fp)
            if not info:
                continue
            if info["sha256"] in known_v_sha:
                dups += 1
                m = known_v_sha[info["sha256"]]
                print(f"[DUP sha256] {fp} == {m.get('_pack_name', ROOT.name)}/{m['id']} ({m['path']})")
                continue
            h0 = int(info["dhash0"], 16)
            hm = int(info["dhash_mid"], 16)
            found = None
            for kv, kh0, khm in known_v_hashes:
                if kv["is_animated"] != info["is_animated"]:
                    continue
                if abs(kv["ratio"] - info["ratio"]) > 0.08:
                    continue
                d0 = hamming(h0, kh0)
                if d0 <= max_hamming and (not info["is_animated"] or hamming(hm, khm) <= max_hamming + 4):
                    found = (kv, d0)
                    break
            if found:
                dups += 1
                print(f"[DUP visual d={found[1]}] {fp} ~= {found[0].get('_pack_name', ROOT.name)}/{found[0]['id']} ({found[0]['path']})")
            else:
                unique += 1
        elif ext in AUDIO_EXTS:
            info = fingerprint_audio(fp)
            if info and info["sha256"] in known_s_sha:
                dups += 1
                m = known_s_sha[info["sha256"]]
                print(f"[DUP audio] {fp} == {m.get('_pack_name', ROOT.name)}/{m['id']} ({m['path']})")
            else:
                unique += 1

    print(f"\nIncoming check summary ({target_dir}): unique={unique}, duplicates={dups}")


def main():
    ap = argparse.ArgumentParser(description="Deduplication engine and persistent fingerprint registry for joy-gif-gallery.")
    ap.add_argument("--audit", action="store_true", help="Dry-run scan across the entire repo and report duplicates.")
    ap.add_argument("--apply", action="store_true", help="Remove verified duplicates from disk & manifest, then rebuild dedup-index.json.")
    ap.add_argument("--build-index", action="store_true", help="Rebuild data/dedup-index.json without deleting files.")
    ap.add_argument("--check", default="", help="Check an incoming directory of new assets against federated data/dedup-index.json.")
    ap.add_argument("--max-hamming", type=int, default=8, help="Max 256-bit Hamming distance for near-duplicates (default: 8, ~3%).")
    ap.add_argument("--manifest", default="", help="Optional raw_manifest.json path to also prune when running --apply.")
    args = ap.parse_args()

    if args.check:
        check_incoming_dir(Path(args.check), max_hamming=args.max_hamming)
        return

    img_cat = json.loads(IMG_CATALOG.read_text(encoding="utf-8")) if IMG_CATALOG.exists() else {"items": []}
    sfx_cat = json.loads(SFX_CATALOG.read_text(encoding="utf-8")) if SFX_CATALOG.exists() else {"items": []}
    visuals = img_cat.get("items", [])
    sfxs = sfx_cat.get("items", [])

    print(f"Fingerprinting {len(visuals)} visuals + {len(sfxs)} SFX (SHA-256 + 256-bit dual-frame dHash)...", flush=True)
    v_fps = {}
    for x in visuals:
        fp = fingerprint_visual(ROOT / x["path"])
        if fp:
            v_fps[x["id"]] = fp

    s_fps = {}
    for x in sfxs:
        fp = fingerprint_audio(ROOT / x["path"])
        if fp:
            s_fps[x["id"]] = fp

    # Check audio sha256 duplicates
    s_by_sha = defaultdict(list)
    for x in sfxs:
        if x["id"] in s_fps:
            s_by_sha[s_fps[x["id"]]["sha256"]].append(x)
    audio_dups = [g[1:] for g in s_by_sha.values() if len(g) > 1]

    v_dups = find_visual_duplicates(visuals, v_fps, max_hamming=args.max_hamming)

    print(f"\nAudit results (max_hamming={args.max_hamming}/256):")
    print(f"  Visual duplicates found : {len(v_dups)}")
    print(f"    - exact SHA-256       : {sum(1 for d in v_dups if d['reason'] == 'exact_sha256')}")
    print(f"    - perceptual near-dup : {sum(1 for d in v_dups if d['reason'] == 'perceptual_dhash256')}")
    print(f"  Audio duplicates found  : {sum(len(g) for g in audio_dups)}")

    for d in v_dups[:40]:
        print(f"  [{d['reason']} d={d['distance']:2d}] KEEP {d['keep_id']} ({d['keep_text'][:22]}) | DROP {d['drop_id']} ({d['drop_text'][:22]})")
    if len(v_dups) > 40:
        print(f"  ... and {len(v_dups) - 40} more")

    if args.apply:
        drop_ids = {d["drop_id"] for d in v_dups}
        reclaimed = 0
        kept_visuals = []
        for x in visuals:
            if x["id"] in drop_ids:
                p = ROOT / x["path"]
                if p.exists():
                    reclaimed += p.stat().st_size
                    p.unlink()
            else:
                kept_visuals.append(x)

        # Also update scratch raw_manifest.json if specified
        if args.manifest and Path(args.manifest).exists():
            m_items = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
            m_items = [x for x in m_items if x["id"] not in drop_ids]
            Path(args.manifest).write_text(json.dumps(m_items, ensure_ascii=False, indent=2), encoding="utf-8")

        build_and_save_index(kept_visuals, v_fps, sfxs, s_fps)
        print(f"\nApplied deduplication: removed {len(drop_ids)} duplicate visuals ({reclaimed / (1024*1024):.1f} MB reclaimed). Remaining: {len(kept_visuals)} visuals + {len(sfxs)} SFX.")
        print(f"Updated persistent fingerprint registry: {DEDUP_INDEX}")
    elif args.build_index:
        build_and_save_index(visuals, v_fps, sfxs, s_fps)
        print(f"Built persistent fingerprint registry: {DEDUP_INDEX}")


if __name__ == "__main__":
    main()
