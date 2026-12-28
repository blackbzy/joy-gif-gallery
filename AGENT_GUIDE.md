# 🤖 AI Video-Editing Agent Guide (`joy-gif-gallery`)

本仓库采用 **Git-Native + 结构化 JSON + 零重型软件依赖** 架构，专为 **AI 剪辑 Agent（如 Premiere Pro XML / 剪映 / DaVinci / FFmpeg 自动化剪辑工作流）** 直接检索和调用素材而设计，同时兼顾人类创作者用浏览器或轻量本地工具（`Everything + QuickLook` / `Finder`）快速抽查预览。

## 1. 核心数据入口（Agent 优先读取，无需遍历目录）

| 文件 | 用途 |
|---|---|
| `data/catalog.json` | 全部 **~6,500** 张图片/GIF 元数据（含精确分辨率、`duration_sec` 动图循环时长、`has_alpha` 透明底、`resolution_tier`、`aspect_class`、`copyright_tier`、`recommended_placement`、`beats` 14 维剪辑节拍、对应文字） |
| `data/sfx-catalog.json` | 全部 **100** 个剪辑高频音效（50 WAV + 50 MP3，含 `duration_sec`、`sample_rate`、`scene` 适用场景、`copyright_tier`、`beats`） |
| `data/combos.json` | 14 大标准剪辑节拍（`shock` / `laugh` / `cute` / `praise` / `speechless` / `fail` / `question` / `work` / `celebrate` / `cozy` / `bye_run` / `cta` / `outdoor` / `art`）的「高分画面 + 配套音效」预配组合包 |
| `data/outdoor-comedy-playbook.md` | ⛰️ **爬山 & 户外来源搞笑机制拆解 + 12 套 X/短视频灵感模板**（配套 JSON：`data/outdoor-inspiration.json`） |
| `data/art-comedy-playbook.md` | 🎨 **绘画 & 画师来源搞笑机制拆解 + 12 套 X/短视频灵感模板**（配套 JSON：`data/art-inspiration.json`） |

## 2. 一行命令智能选素材（`scripts/pick_for_edit.py`）

剪辑脚本/Agent 可直接通过命令行获取结构化 JSON（含绝对路径、时长、推荐摆放位置与配套音效）：

```bash
# 1. 根据口播/字幕台词自动识别节拍（支持 outdoor 户外 & art 绘画），返回高分动图 + 配套音效
python3 scripts/pick_for_edit.py --script-line "画了两小时一水平翻转瞬间破防" --with-sfx --abs-path --json

# 2. 按标准节拍 + 清晰度 + 动图 + 防重复 ID 筛选
python3 scripts/pick_for_edit.py --beat art --min-res 256 --animated --with-sfx --exclude-ids 12-0001,12-0002 --json

# 3. 只要透明底角标贴纸（不遮挡主画面），且排除高版权风险 IP
python3 scripts/pick_for_edit.py --beat cute --alpha --no-high-copyright --with-sfx --json

# 4. 查看全部 14 种剪辑节拍与素材存量
python3 scripts/pick_for_edit.py --list-beats
```

## 3. NLE 剪辑兼容性与防踩坑约定

- **100% 剪辑软件原生格式**：全库已将所有 `.webp` 转为无损 `.png` / 动画 `.gif` / 高清 `.jpg`，全部 **~6,500 张视觉素材（JPG/PNG/GIF）+ 100 个音效（WAV/MP3）** 可直接拖入或 XML 导入 Premiere Pro / 剪映 / DaVinci / FFmpeg。
- **清晰度摆放规则（`recommended_placement`）**：
  - `fullscreen`（`≥500px` 横/竖屏）：适合切镜全屏或半屏展示；
  - `pip`（`300–499px` 或方形高清）：适合画中画弹出；
  - `corner_sticker`（`has_alpha: true` 或 `<300px`）：适合放在画面四角当轻贴纸，避免拉大变糊。
- **版权风险分级（`copyright_tier`）**：
  - `low`：MIT / 开源录音棚音效（共 76 个音效），商单/全平台友好；
  - `medium`：社区开源通用梗图/萌宠/贴纸，常规娱乐自媒体友好；
  - `high`：影视剧截图（武林外传/甄嬛传）、知名动漫 IP（猫和老鼠/哆啦A梦/皮卡丘/海绵宝宝等）与流行文化音效切片，**接商单或海外变现视频请加 `--no-high-copyright` 自动过滤**。
- **防复读机制**：同一条视频剪辑过程中，将已插入时间线的素材 ID 传给 `--exclude-ids`，确保同一视频内绝不重复出现同一张表情包或音效。

## 4. 后续持续扩充去重规范（`scripts/dedup.py` + `data/dedup-index.json`）

仓库已建立永久指纹库 `data/dedup-index.json`（记录每个素材的 `SHA-256` 字节哈希 + `256-bit` 双帧感知哈希 `dHash` + 来源键）。后续每次搜集新批次素材时：

```bash
# 1. 入库前预检：对比新素材目录与永久指纹库，提前揪出字节重复与重编码近似重复
python3 scripts/dedup.py --check /path/to/new_batch_folder

# 2. 全库体检（只读，不删文件）
python3 scripts/dedup.py --audit --max-hamming 20

# 3. 执行 3 轮去重（精确 SHA-256 + 256位双帧感知近似 + 动图的静态缩略图冗余副本）并刷新指纹库
python3 scripts/dedup.py --apply --max-hamming 20
```

## 5. 多仓联邦分包架构（Pack 1 + Pack 2+）

当单个仓库接近 GitHub 1 GB 推荐体积上限时，新波次素材会放入同级分包仓库（例如 [`blackbzy/joy-gif-gallery-pack2`](https://github.com/blackbzy/joy-gif-gallery-pack2)），保持 Pack 1 已有链接永久稳定不变：

- 只要将 `joy-gif-gallery` 与 `joy-gif-gallery-pack2`（及后续 `pack3`…）放在同一个父目录下，`scripts/pack_federation.py` 会自动发现全部兄弟分包。
- `scripts/search.py`、`scripts/pick_for_edit.py` 与 `scripts/dedup.py --check` 均默认开启**跨仓联邦模式**——在任意分包内运行，都能一次性检索全库视觉/音效素材、返回准确的 `--abs-path` 绝对路径，并在入库新素材时自动校验不与 Pack 1 重复。

