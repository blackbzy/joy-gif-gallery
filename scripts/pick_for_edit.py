#!/usr/bin/env python3
"""
AI-Agent-First Asset Picker for automated video editing (Premiere Pro / CapCut / DaVinci / FFmpeg).

Given a script line, editing beat, or keywords, deterministically selects the best matching
visual assets (GIF/PNG/JPG) AND paired sound effects (WAV/MP3) with NLE-ready metadata,
copyright filtering, resolution filtering, and anti-repeat support.

Examples:
    python3 scripts/pick_for_edit.py --beat shock --min-res 300 --animated --with-sfx --json
    python3 scripts/pick_for_edit.py --script-line "结果代码一上线直接报错崩溃了" --with-sfx --json
    python3 scripts/pick_for_edit.py --query "猫" --alpha --no-high-copyright -n 5
    python3 scripts/pick_for_edit.py --list-beats
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack_federation as pf
IMG_CATALOG_PATH = ROOT / "data" / "catalog.json"
SFX_CATALOG_PATH = ROOT / "data" / "sfx-catalog.json"
COMBOS_PATH = ROOT / "data" / "combos.json"

BEAT_TRIGGERS = {
    "shock": ["震惊", "没想到", "竟然", "居然", "离谱", "惊了", "反转", "吓", "目瞪口呆", "瞳孔", "boom", "shock", "wow", "omg"],
    "laugh": ["笑", "哈哈", "滑稽", "沙雕", "乐", "搞笑", "幽默", "funny", "laugh", "lol"],
    "cute": ["可爱", "萌", "猫", "熊猫", "狗", "汪", "鸭", "企鹅", "比心", "治愈", "乖", "cute", "panda", "cat", "dog"],
    "praise": ["赞", "棒", "厉害", "强", "大佬", "鼓掌", "佩服", "优秀", "夸", "瑞思拜", "牛", "noice", "clap", "applause"],
    "speechless": ["无语", "尴尬", "冷场", "敷衍", "沉默", "行吧", "白眼", "没眼看", "麻了", "无奈", "bruh", "awkward"],
    "fail": ["翻车", "崩溃", "破防", "完蛋", "凉了", "委屈", "哭", "难过", "倒霉", "错", "失败", "扎心", "心碎", "报错", "崩了", "fail", "wasted"],
    "question": ["问号", "疑问", "迷茫", "不懂", "啥", "什么", "为什么", "干嘛", "啊这", "尊嘟假嘟", "huh", "confused", "？", "?"],
    "work": ["上班", "下班", "加班", "打工", "搬砖", "摸鱼", "代码", "bug", "程序员", "需求", "背锅", "辞职", "工资", "老板", "面试", "ai", "上线"],
    "celebrate": ["庆祝", "欢呼", "拜年", "新年", "春节", "红包", "发财", "钱", "胜利", "通关", "撒花", "干杯", "搞钱"],
    "cozy": ["吃", "干饭", "奶茶", "可乐", "睡", "困", "哈欠", "躺平", "咸鱼", "吃瓜", "看戏", "喝茶"],
    "bye_run": ["溜了", "跑路", "撤回", "告辞", "再见", "拜拜", "鸽", "放鸽子", "逃避", "下线", "转场"],
    "cta": ["三连", "点赞", "关注", "收藏", "投币", "重点", "提示", "弹出", "提醒", "总结", "下期"],
    "outdoor": ["爬山", "徒步", "登山", "露营", "户外", "山顶", "下山", "腿抖", "腿软", "帐篷", "冲锋衣", "旅行", "旅游", "天气", "下雨", "暴晒", "防晒", "蚊子", "山野", "练腿", "拉伸", "hike", "hiking", "camp", "camping", "mountain", "trail", "outdoor"],
    "art": ["画画", "绘画", "插画", "画师", "画手", "手绘", "板绘", "简笔画", "涂鸦", "草图", "像素画", "油画", "鲍勃罗斯", "漫画", "图层", "改稿", "水平翻转", "忘保存", "笔刷", "灵魂画手", "draw", "drawing", "art", "paint", "sketch", "doodle", "pixel", "comic"],
}


def detect_beats_from_line(line: str) -> list[str]:
    low = line.lower()
    scored = []
    for beat, kws in BEAT_TRIGGERS.items():
        hits = sum(1 for k in kws if k in low)
        if hits > 0:
            scored.append((hits, beat))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [b for _, b in scored]


def tokenize_query(q: str) -> list[str]:
    # Split on spaces/punctuation and also keep 2+ char Chinese chunks
    parts = [p.strip().lower() for p in re.split(r"[\s,，。！!？?、；;]+", q) if p.strip()]
    return parts


def score_item(item: dict, tokens: list[str], target_beats: list[str], prefer_animated: bool) -> float:
    hay = " ".join([
        item.get("text", ""),
        item.get("scene", ""),
        item.get("subcategory", ""),
        item.get("mood", ""),
        " ".join(item.get("tags", [])),
    ]).lower()

    score = 0.0
    for t in tokens:
        if t in item.get("text", "").lower():
            score += 35.0
        elif t in hay:
            score += 18.0

    item_beats = set(item.get("beats", []))
    for idx, b in enumerate(target_beats):
        if b in item_beats:
            score += 30.0 / (idx + 1)

    if item.get("media_type") != "audio":
        if item.get("resolution_tier") == "hd":
            score += 12.0
        elif item.get("resolution_tier") == "medium":
            score += 6.0
        if prefer_animated and item.get("is_animated"):
            score += 10.0
        if item.get("has_alpha"):
            score += 4.0
        if item.get("copyright_tier") == "medium":
            score += 4.0
        elif item.get("copyright_tier") == "low":
            score += 8.0
    else:
        if item.get("copyright_tier") == "low":
            score += 10.0
        elif item.get("copyright_tier") == "medium":
            score += 5.0
        dur = item.get("duration_sec", 0) or 0
        if 0.15 <= dur <= 4.0:
            score += 6.0

    return score


def main():
    p = argparse.ArgumentParser(description="AI-Agent deterministic asset picker for video editing.")
    p.add_argument("--beat", default="", help="Editing beat (shock, laugh, cute, praise, speechless, fail, question, work, celebrate, cozy, bye_run, cta, outdoor, art).")
    p.add_argument("--query", default="", help="Space-separated search keywords.")
    p.add_argument("--script-line", default="", help="Raw transcript/script line to auto-detect editing beats & pick assets.")
    p.add_argument("--min-res", type=int, default=0, help="Minimum max(width,height) in pixels (e.g. 300 or 500).")
    p.add_argument("--aspect", choices=["landscape", "portrait", "square"], default="", help="Filter visual aspect class.")
    p.add_argument("--alpha", action="store_true", help="Only return transparent-background visuals.")
    p.add_argument("--animated", action="store_true", help="Only return animated GIFs.")
    p.add_argument("--static", action="store_true", help="Only return static images.")
    p.add_argument("--no-text", action="store_true", help="Only return clean visuals without mapped caption text.")
    p.add_argument("--with-text", action="store_true", help="Only return visuals with mapped caption text.")
    p.add_argument("--no-high-copyright", action="store_true", help="Exclude high-copyright IP (TV dramas, anime IPs, pop-culture movie clips).")
    p.add_argument("--exclude-ids", default="", help="Comma-separated IDs already used in current timeline (anti-repeat).")
    p.add_argument("--with-sfx", action="store_true", help="Include paired matching sound effects.")
    p.add_argument("--sfx-limit", type=int, default=3, help="Number of paired SFX to return (default: 3).")
    p.add_argument("-n", "--limit", type=int, default=5, help="Number of visual assets to return (default: 5).")
    p.add_argument("--abs-path", action="store_true", help="Include absolute filesystem paths in output.")
    p.add_argument("--json", action="store_true", help="Output structured JSON for agent consumption.")
    p.add_argument("--list-beats", action="store_true", help="List all 12 standardized editing beats and exit.")
    args = p.parse_args()

    if args.list_beats:
        combos_p = COMBOS_PATH
        if not combos_p.exists():
            for r in pf.discover_pack_roots(ROOT):
                if (r / "data" / "combos.json").exists():
                    combos_p = r / "data" / "combos.json"
                    break
        combos = json.loads(combos_p.read_text(encoding="utf-8"))["beats"]
        for k, v in combos.items():
            print(f"{k:12s} | {v['zh']:20s} | visuals={v['total_visuals']:4d} | sfx={v['total_sfx']:3d} | default={v['default_overlay_sec']}s")
        return

    visuals, _, pack_roots = pf.load_federated_visuals(ROOT)
    sfxs, _ = pf.load_federated_sfx(ROOT)
    exclude = {x.strip() for x in args.exclude_ids.split(",") if x.strip()}

    target_beats = []
    if args.beat:
        target_beats.extend([b.strip().lower() for b in args.beat.split(",") if b.strip()])
    if args.script_line:
        for b in detect_beats_from_line(args.script_line):
            if b not in target_beats:
                target_beats.append(b)

    tokens = tokenize_query(args.query)
    if args.script_line and not tokens:
        # Extract matched trigger keywords from script line as extra tokens
        low_line = args.script_line.lower()
        for kws in BEAT_TRIGGERS.values():
            for k in kws:
                if len(k) >= 2 and k in low_line and k not in tokens:
                    tokens.append(k)

    # Filter visuals
    v_scored = []
    for v in visuals:
        if v["id"] in exclude:
            continue
        if args.min_res and max(v["width"], v["height"]) < args.min_res:
            continue
        if args.aspect and v.get("aspect_class") != args.aspect:
            continue
        if args.alpha and not v.get("has_alpha"):
            continue
        if args.animated and not v.get("is_animated"):
            continue
        if args.static and v.get("is_animated"):
            continue
        if args.no_text and v.get("has_text"):
            continue
        if args.with_text and not v.get("has_text"):
            continue
        if args.no_high_copyright and v.get("copyright_tier") == "high":
            continue

        sc = score_item(v, tokens, target_beats, prefer_animated=True)
        # Must match at least one token or beat if any filter was supplied
        if (tokens or target_beats) and sc < 18.0:
            continue
        v_scored.append((sc, v))

    v_scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    picked_visuals = [v for _, v in v_scored[: args.limit]]

    picked_sfx = []
    if args.with_sfx:
        s_scored = []
        for s in sfxs:
            if s["id"] in exclude:
                continue
            if args.no_high_copyright and s.get("copyright_tier") == "high":
                continue
            sc = score_item(s, tokens, target_beats, prefer_animated=False)
            if (tokens or target_beats) and sc < 15.0:
                continue
            s_scored.append((sc, s))
        s_scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        picked_sfx = [s for _, s in s_scored[: args.sfx_limit]]

    def fmt_out(x):
        pack_root = Path(x.get("_pack_root", str(ROOT)))
        out = {
            "id": x["id"],
            "pack": x.get("_pack_name", ROOT.name),
            "path": x["path"],
            "text": x.get("text", ""),
            "category": x["category"],
            "subcategory": x["subcategory"],
            "format": x["format"],
            "duration_sec": x.get("duration_sec", 0.0),
            "copyright_tier": x.get("copyright_tier", "medium"),
            "beats": x.get("beats", []),
        }
        if x.get("media_type") == "audio":
            out["scene"] = x.get("scene", "")
        else:
            out.update({
                "width": x["width"],
                "height": x["height"],
                "is_animated": x["is_animated"],
                "resolution_tier": x.get("resolution_tier"),
                "aspect_class": x.get("aspect_class"),
                "has_alpha": x.get("has_alpha"),
                "recommended_placement": x.get("recommended_placement"),
            })
        if args.abs_path:
            out["abs_path"] = str((pack_root / x["path"]).resolve())
        return out

    payload = {
        "packs": [r.name for r in pack_roots],
        "detected_beats": target_beats,
        "query_tokens": tokens,
        "visuals": [fmt_out(v) for v in picked_visuals],
        "sfx": [fmt_out(s) for s in picked_sfx],
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Packs: {', '.join(payload['packs'])} | Detected beats: {target_beats} | Tokens: {tokens}\n")
        print(f"=== Visual Picks ({len(picked_visuals)}) ===")
        for v in payload["visuals"]:
            anim = f"GIF({v['duration_sec']}s)" if v["is_animated"] else v["format"]
            alpha = "ALPHA" if v["has_alpha"] else "OPAQUE"
            target_p = v.get("abs_path", f"{v['pack']}/{v['path']}")
            print(f"  [{v['id']}] {anim:11s} {v['width']}x{v['height']} ({v['resolution_tier']}/{v['recommended_placement']}/{alpha}/cr:{v['copyright_tier']}) -> {target_p}")
            if v["text"]:
                print(f"      text: {v['text']}")
        if args.with_sfx:
            print(f"\n=== Paired SFX Picks ({len(picked_sfx)}) ===")
            for s in payload["sfx"]:
                target_p = s.get("abs_path", f"{s['pack']}/{s['path']}")
                print(f"  [{s['id']}] {s['format']} {s['duration_sec']}s (cr:{s['copyright_tier']}) -> {target_p}")
                print(f"      {s['text']} | 场景: {s['scene']}")


if __name__ == "__main__":
    main()
