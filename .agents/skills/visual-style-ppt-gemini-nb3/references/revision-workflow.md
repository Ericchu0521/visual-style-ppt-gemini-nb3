# 后期修改流程

用于用户对已生成图片版 PPTX、图片序列或完整输出包提出局部修改时。

## 修改原则

- 默认只修改用户点名的页/图，不重做整套。
- 保持原项目的比例、尺寸、风格文件、页型、命名规则、页眉编号与输出目录。
- 修改文本/日期/Logo 仍须遵守：中文优先、日期默认关闭（启用须确认真实日期）、Logo 默认关闭（若用户显式 opt-in 要求模型绘制须提示跨页漂移风险；Logo 改动优先走后期固定资产层）。
- 修改后同步更新相关交付物：单张图片、图片版 PPTX 或完整输出包。
- 重新打包最终 `.zip` 前，须再次展示修改后页面并获得用户确认（除非用户明确要求跳过确认、直接重新打包，此时须在交付说明中标注“未经人工逐页复核，支持后续按页返修”）。
- 如果用户只说“第 3 张不好看”，先用模板追问具体修改方向。
- 如果用户说“保持风格，只改文字/构图/配色/视觉锚点”，严格保留未提到的内容。

## 修改类型

### 1. 图片版幻灯片或图片序列

适用：`slide-03.png` 不满意、某张配图要重做、图片中文字/构图/色彩不对。

处理：

- 找到原图、原提示词、原页型和使用的 `styles/*.md` 文件。
- 根据用户修改意见选择合适的 NB3 局部修改机制并重写提示词。
- 重新生成或局部编辑该页图片，备份旧图到 `versions/v1/`（复杂项目）。
- 替换 `images/slide-XX.png`。
- 如果存在 `deck.pptx`，同步替换对应页图片并重新导出。

### 2. 图片版 PPTX

适用：PPT 文件里某一页要改标题、正文、构图、颜色、视觉主体或图表表现。

处理：

- 找到该页对应的图片和提示词。
- 根据用户修改意见重写该页 `gemini-nano-banana-3` 提示词。
- 重新生成或编辑该页图片。
- 替换 PPTX 中对应页的整页图片（调用 [scripts/assemble_pptx.py](../scripts/assemble_pptx.py) 重建）。
- 修改后导出新的 PPTX，保留页数、顺序和未修改页面。

---

## 三种 `gemini-nano-banana-3` 局部修改机制（含 Antigravity 子代理路径）

| 机制 | 适用场景 | 关键约束与注意事项 |
| :--- | :--- | :--- |
| **1. 多轮状态续接**<br>（`--previous-interaction-id` / API 字段 `previous_interaction_id`） | 微调措辞、配色、留白、发光强度等小幅迭代，不重传原图 | 依赖服务端 **`store=True`**（2026-10-26 起付费项目默认开启；若曾传 `--no-store` 则不可续接）。**`response_format`、`aspect_ratio`、`image_size`、`mime_type`、`background`、`generation_config`（含 `thinking_level`）、`system_instruction`、`tools` 为 turn-scoped，每轮都必须重新显式传入！** `interaction_id` 取自 `generation-log.json`。**与 `task="svg_layering"` 互斥。** |
| **2. 参考图重生成**<br>（`--ref`） | 改页型/重构图、纠偏风格漂移、多轮退化后重置、或缺少 `interaction_id`；亦适用于 **Antigravity 内置 `image-generator` 子代理** | 传入 `thumbnail-board.png` 或旧页作为参考（API 模式最多 `14` 张，内联 HTTP 请求体 `≤ 20 MB` / 原始图片约 `~14 MB`）+ 完整 `Style Lock` + 新提示词。 |
| **3. 硬蒙版（hard-mask）局部编辑**<br>（`v1beta` `--base-image` + `--mask`） | 精准重绘指定局部区域，同时锁定其余像素 | 仅限 Developer API **`v1beta`**（或 Vertex AI `enterprise=True, location="global", v1beta1`）：<br>• `--base-image` 与 `--mask` **必须成对传入**。<br>• `base_image`：不透明原图（`512×512` 至 `2K`，宽高比 `1:8`–`8:1`）。**输出尺寸锁定 `base_image`，须省略 `--aspect-ratio`**（`generate_slides.py` 若收到显式 `--aspect-ratio` 会将其从请求体剔除，并仅在显式 `--aspect-ratio` 与 `base_image` 比例偏差 `>2%` 时告警）。<br>• `mask`：**无损二进制 `image/png`**，禁 JPEG、禁 Alpha 通道（含 `L`/`RGB`/`P` PNG 的 `tRNS` 色键透明块检查）、禁全黑（至少 1 个白像素）；白色（`>127`）= 可编辑，黑色（`<=127`）= 保留，**避免非二进制抗锯齿灰度像素（`1..254`）**。<br>• **EXIF 方向校验**：先对含 EXIF 旋转的原图做方向校正，再生成同尺寸蒙版。<br>• **分辨率上限仅 `1K`/`2K`**（禁 `4K`/`8K`；若需更高分辨率，先 `2K` 编辑再单独 `--task upscale` 且不传文本与 `--aspect-ratio`）。<br>• 与 `--task upscale` / `--task svg_layering` **互斥**。 |

> 所有 NB3 修改均须遵守参数卫生：禁止 `negative_prompt`、`seed`、`temperature`、`top_p`、`top_k`、`max_output_tokens` 与 `512px`，使用正向语义描述，建议 `--timeout-ms 300000`。修改前可先加 `--dry-run` 离线校验参数、蒙版尺寸与预估费用（无需 API key）。

---

## 脚本调用示例

脚本位于 `.agents/skills/visual-style-ppt-gemini-nb3/scripts/`；执行时始终前置 `PYTHONDONTWRITEBYTECODE=1`：

```bash
# 1) 多轮状态续接（示例写入独立单页修订日志；脚本对有效 JSON 日志默认追加，独立路径可避免混写初始全量日志）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt-file outputs/YYYY-MM-DD-project-title/versions/v2/slide-03-prompt.txt \
  --previous-interaction-id "<interaction_id>" \
  --aspect-ratio 16:9 --image-size 2K --mime-type image/png \
  --background opaque --thinking-level medium --timeout-ms 300000 \
  --out outputs/YYYY-MM-DD-project-title/images/slide-03.png \
  --log outputs/YYYY-MM-DD-project-title/versions/v2/slide-03-log.json

# 2) 参考图重生成
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt-file outputs/YYYY-MM-DD-project-title/versions/v2/slide-06-prompt.txt \
  --ref outputs/YYYY-MM-DD-project-title/thumbnail-board.png \
  --aspect-ratio 16:9 --image-size 2K --mime-type image/png \
  --background opaque --thinking-level medium --timeout-ms 300000 \
  --out outputs/YYYY-MM-DD-project-title/images/slide-06.png \
  --log outputs/YYYY-MM-DD-project-title/versions/v2/slide-06-log.json

# 3) v1beta 硬蒙版局部编辑（1K/2K 上限，省略 --aspect-ratio；可先加 --dry-run 校验蒙版）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "将白色蒙版区域替换为简洁的青绿折线趋势图，保持周围背景和排版一致" \
  --base-image outputs/YYYY-MM-DD-project-title/versions/v1/slide-04.png \
  --mask outputs/YYYY-MM-DD-project-title/versions/v2/slide-04-mask.png \
  --image-size 2K --mime-type image/png \
  --background opaque --thinking-level medium --timeout-ms 300000 \
  --out outputs/YYYY-MM-DD-project-title/images/slide-04.png \
  --log outputs/YYYY-MM-DD-project-title/versions/v2/slide-04-log.json

# 4) 重新组装纯图片 deck.pptx（自动跳过 thumbnail-board.*，比例偏差 <=2%）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/assemble_pptx.py \
  --images-dir outputs/YYYY-MM-DD-project-title/images \
  --out outputs/YYYY-MM-DD-project-title/deck.pptx \
  --aspect-ratio 16:9

# 5) Gate 2 通过（或显式跳过）后重新打包 .zip（模式 A 纯图片项目省略 --require-pptx）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/package_delivery.py \
  --project-dir outputs/YYYY-MM-DD-project-title \
  --out outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip \
  --require-pptx
# 仅当希望一并打包 versions/ 快照时追加：--include-versions
# 如需同时复制副本到已存在目录，可追加：--copy-to <已存在目录>
```

> 企业版（Vertex AI / Gemini Platform）调用时追加 `--enterprise --project "$GOOGLE_CLOUD_PROJECT" --location global`（自动走 `v1beta1`）。

---

## 修改请求模板

当用户想修改某一页或某一张图时，引导其按下面格式填写；用户没有完整填写时，也可根据已有信息继续推进。

```text
我要修改：第 __ 页 / 第 __ 张图

当前问题：
（例如：标题不够醒目、文字太多、构图太满、颜色太亮、风格偏了、主体不清楚、中文不准、图标不好看）

希望怎么改：
（例如：更简约、保留标题但换视觉主体、减少文字、改成三栏对比、加强科技感、降低发光、改成流程图）

修改机制：
（自动选择 / 多轮续接 / 参考图重生成 / 硬蒙版局部编辑）

需要保留：
（例如：整体风格、标题、配色、版式、某些文字；默认不加日期和 Logo）

需要替换/新增的文字：
（如没有文字改动，写“无”）

输出要求：
（只要单张图 / 更新图片版 PPTX / 更新整套输出包）
```

## 快速修改短句

也支持用户用短句直接修改：

- “第 3 页文字太密，帮我改简约一点。”
- “第 5 张图风格偏海报了，拉回高级科技杂志感。”
- “第 2 页标题保留，视觉主体换成流程节点。”
- “第 4 页中文不准，按原风格重做这一页。”
- “把第 6 页改成三栏对比页，并更新 PPTX。”
- “基于上一轮微调第 3 页配色，不要改文字。”
- “只重绘第 4 页右侧配图区域（硬蒙版），其他部分保持不动。”

## 修改确认规则

需要追问的情况：

- 用户没有说第几页/哪张图。
- 用户只说“不好看”，没有说明问题方向。
- 用户要求改日期但未提供或无法确认真实日期。
- 用户要求新增或保留模型绘制的 Logo / 品牌字标（须确认显式 opt-in 并提示跨页漂移风险）。
- 用户要求大改风格，可能影响整套一致性。

不需要追问的情况：

- 用户明确页码、问题和修改方向。
- 用户要求只改文字且提供了新文字。
- 用户要求按原风格重做某一页。

## 版本管理

修改后建议保存新版本（与 [output-package.md](./output-package.md) 及 [workflow.md](./workflow.md) § 10 目录完全一致）：

```text
outputs/YYYY-MM-DD-project-title/
├── YYYY-MM-DD-project-title.zip   # 主归档压缩包（Gate 2 确认或显式跳过后生成）
├── deck.pptx                      # 模式 B/C：全屏纯图片 PPTX
├── thumbnail-board.png            # 可选：Pass A 缩略图板（勿放入 images/）
├── thumbnail-board-search-suggestions.html  # 条件文件：Pass A 启用 Image Search 时的 Google ToS 伴随文件
├── generation-log.json            # 可选：直连 API 全量生成日志
├── outline.md                     # 页面大纲
├── prompts.md                     # 完整 Style Lock 与提示词
├── style-used.md                  # 本次使用或提炼的风格副本
├── revision-log.md                # 修订日志（发生修改后更新）
├── images/
│   ├── slide-01.png               # 两位补零（≥100 页扩为 %03d）
│   ├── slide-02.png
│   ├── slide-01-search-suggestions.html  # 条件文件：启用 Image Search 时的 Google ToS 伴随文件
│   └── ...
└── versions/                      # 可选版本快照（默认不打包，加 --include-versions 包含）
    ├── v1/
    └── v2/
```

> **符号链接安全规则**：使用 `versions/` 管理修订备份时，请直接存储普通文件快照；`package_delivery.py` 会拒绝项目目录内任何位置（根目录、`images/`、`versions/`，包含根目录指向 `versions/` 的符号链接）中指向 `--project-dir` 外部的符号链接或损坏符号链接。

`revision-log.md` 记录：

- 修改时间（系统实际操作时间，**不会**自动写入幻灯片画面）。
- 修改对象：第几页/哪张图。
- 用户修改要求与修改方式（多轮续接 / 参考图重生成 / 硬蒙版编辑 / Antigravity 子代理）。
- 新旧 `interaction_id`（如直连 API）。
- 修改了哪些资产，以及是否同步更新了 `thumbnail-board.png` / `prompts.md`。
- 是否重新导出 `deck.pptx` 与 `.zip`。

简单任务可不建立版本目录，但至少在最终回复中说明修改了哪一页和交付了哪个文件。
