#!/usr/bin/env python3
"""
Federated multi-pack discovery for joy-gif-gallery + sibling packs (joy-gif-gallery-pack2, ...).
Allows unified search, AI video-editing asset picking, and cross-pack deduplication while keeping
each GitHub repository safely under GitHub's 1 GB soft size limit.
"""

import json
from pathlib import Path


def discover_pack_roots(current_root: Path) -> list[Path]:
    """Return sorted list of current repo + any sibling joy-gif-gallery* repos."""
    cur = current_root.resolve()
    parent = cur.parent
    roots = []
    if parent.is_dir():
        for p in sorted(parent.iterdir()):
            if not p.is_dir():
                continue
            if p.name == "joy-gif-gallery" or p.name.startswith("joy-gif-gallery-pack"):
                if (p / "data" / "catalog.json").exists() or (p / "data" / "pack-config.json").exists():
                    roots.append(p.resolve())
    if cur not in roots:
        roots.insert(0, cur)
    return roots


def load_federated_visuals(current_root: Path) -> tuple[list[dict], dict[str, dict], list[Path]]:
    roots = discover_pack_roots(current_root)
    all_items = []
    all_cats = {}
    for r in roots:
        cat_p = r / "data" / "catalog.json"
        if not cat_p.exists():
            continue
        data = json.loads(cat_p.read_text(encoding="utf-8"))
        for ck, cv in data.get("categories", {}).items():
            if ck not in all_cats:
                all_cats[ck] = dict(cv)
            else:
                all_cats[ck]["count"] = all_cats[ck].get("count", 0) + cv.get("count", 0)
        for item in data.get("items", []):
            rec = dict(item)
            rec["_pack_root"] = str(r)
            rec["_pack_name"] = r.name
            all_items.append(rec)
    return all_items, all_cats, roots


def load_federated_sfx(current_root: Path) -> tuple[list[dict], dict[str, dict]]:
    roots = discover_pack_roots(current_root)
    all_sfx = []
    all_cats = {}
    for r in roots:
        sfx_p = r / "data" / "sfx-catalog.json"
        if not sfx_p.exists():
            continue
        data = json.loads(sfx_p.read_text(encoding="utf-8"))
        for ck, cv in data.get("categories", {}).items():
            if ck not in all_cats:
                all_cats[ck] = dict(cv)
        for item in data.get("items", []):
            rec = dict(item)
            rec["_pack_root"] = str(r)
            rec["_pack_name"] = r.name
            all_sfx.append(rec)
    return all_sfx, all_cats


def load_federated_dedup_indexes(current_root: Path) -> tuple[list[dict], list[dict], list[Path]]:
    roots = discover_pack_roots(current_root)
    visuals, sfxs = [], []
    for r in roots:
        idx_p = r / "data" / "dedup-index.json"
        if not idx_p.exists():
            continue
        data = json.loads(idx_p.read_text(encoding="utf-8"))
        for v in data.get("visuals", []):
            rec = dict(v)
            rec["_pack_name"] = r.name
            visuals.append(rec)
        for s in data.get("sfx", []):
            rec = dict(s)
            rec["_pack_name"] = r.name
            sfxs.append(rec)
    return visuals, sfxs, roots
