# 输出包规范

## 最高优先级硬规则：只允许 `gemini-nano-banana-3` 出图

所有图片页、缩略图板、信息图、文章配图和 PPT 页面图片必须由官方 **`gemini-nano-banana-3`**（Nano Banana 3，付费层级，无 Free 层级；`"nano-banan-3"` 仅为拼写错误）生成。在 Google Antigravity 个人账号中可由内置 `image-generator` 子代理调用；直连 API/CLI/企业场景通过 [scripts/generate_slides.py](../scripts/generate_slides.py) 或 `gemini-api image` 调用。

| 类别 | 状态 | 说明 |
| :--- | :--- | :--- |
| HTML/CSS、浏览器截图、手写 SVG/HTML mockup、canvas、`PIL`/Pillow 绘页、本地脚本仿制图 | **严禁使用** | 禁止作为最终或中间图片输出；模型不可用时必须停止并说明需要访问权限/付费账单，绝不兜底。 |
| `gemini-nano-banana-3` `task="svg_layering"` | **允许（模型原生）** | 仅在用户显式需要可编辑分层 SVG 时使用（单轮、无工具、拒绝 `thinking_level="minimal"`、内嵌位图上限 `2K`）。 |
| `Pillow` 只读校验 / 异常拼图无损裁切（次选兜底）/ `python-pptx` 满版插图 / `zipfile` 打包 | **允许（非绘页工具）** | 仅承担检查、容器组装与归档职责，绝不绘制幻灯片内容。 |
| 用户提供的固定 Logo 后期叠加 | **允许（后期工序）** | 在 PowerPoint / Google Slides / 图像编辑器中手动叠加固定栅格资产，不交给模型生成或由脚本绘页。 |

---

## 输出路线

本 Skill 只用 `gemini-nano-banana-3` 生成完整图片页，再可选把图片页装进 `deck.pptx`。PPTX 只是图片容器，不承担可编辑排版。

### A. 图片序列

适合追求视觉统一、社交传播、文章配图、海报式 PPT、信息图和视觉稿的场景。

制作原则：

- 每一页先按 [page-types.md](./page-types.md) 选定页型并写 `gemini-nano-banana-3` 提示词（正向语义约束，显式 `aspect_ratio`、`image_size`、`mime_type="image/png"`）。
- 多页且重视一致性时，推荐先做 Pass A `thumbnail-board.png`（置于项目根目录，勿放入 `images/`），再 Pass B 逐页生成完整视觉图。
- 图片中可以包含短标题、短标签、模块文字，但必须遵守 [workflow.md](./workflow.md) § 4 的统一低密度规则。
- 交付 `images/slide-01.png`、`slide-02.png`……（≥100 页扩展为 `%03d` 补零），必要时附带 `prompts.md`。

### B. 图片版 PPTX

适合用户需要 PPT 文件，但不需要改字、改图表或编辑对象的场景。

制作原则：

- 先完成图片序列（通过 Gate 2 图片确认，或用户明确要求跳过确认）。
- 运行 [scripts/assemble_pptx.py](../scripts/assemble_pptx.py) 把每张图片按页面比例全屏铺入空白版式（`slide_layouts[6]`，零文本框/形状/绘制叠层；画布默认取首张图比例，显式 `16:9` 为 `13.333 × 7.5 in`，`4:3` 为 `10.0 × 7.5 in`）。
- 交付 `deck.pptx`。这个 PPTX 本质是图片容器，视觉稳定，文字不可编辑。

### C. 最终确认与完整输出包（`.zip`）

适合多页项目、可复用项目或后续可能返修的场景。

制作原则：

- 多页项目推荐采用两阶段流程：**Pass A** 生成 `thumbnail-board.png`（`4`/`6`/`9`/`16` 格，瓦片比例与最终比例严格一致，多余格作风格/系统参考格；6 格矩形排布注意留白防拉伸或优先 9 格）并尽量给用户过目（除非用户明确跳过确认）；**Pass B** 带板逐页生成全尺寸图片。
- **Gate 2 确认**：`gemini-nano-banana-3` 生成完图片后，先展示或列出全部图片并等待用户确认全部通过，再组装并打最终 `.zip` 包；**除非用户明确要求跳过图片确认、直接组装并打包**（此时必须在交付说明中标注“未经人工逐页复核，支持后续按页返修”）。
- 最终 `.zip` 始终先写入主归档位置 `outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip`，包含必需文件与当前项目实际生成的条件文件（见下表）。
- 返修时只重生成目标页图片，再替换 `deck.pptx` 对应页并重新经 Gate 2 确认打包。

---

## 推荐输出目录

```text
outputs/YYYY-MM-DD-project-title/
├── YYYY-MM-DD-project-title.zip   # 主归档压缩包（Gate 2 通过或显式跳过后生成）
├── deck.pptx                      # 模式 B/C：全屏纯图片 PPTX 容器
├── thumbnail-board.png            # 条件文件：Pass A 缩略图板（置于根目录，勿放入 images/）
├── thumbnail-board-search-suggestions.html  # 条件文件：Pass A 启用 Image Search 时的 Google ToS 伴随文件
├── generation-log.json            # 条件文件：直连 API 审计日志（须显式传 --log 到此处）
├── outline.md                     # 页面大纲、页型、页面角色、页眉编号
├── prompts.md                     # 完整 Style Lock + Pass A & Pass B 提示词
├── style-used.md                  # 条件文件：本次使用或提炼的风格文件副本
├── revision-log.md                # 条件文件：修改记录（仅发生返修时生成）
├── images/
│   ├── slide-01.png               # 两位补零（≥100 页扩展为 %03d）
│   ├── slide-02.png
│   ├── slide-01-search-suggestions.html  # 条件文件：启用 Image Search 时的 Google ToS 伴随文件
│   └── ...
└── versions/                      # 可选：返修版本快照（默认不打包，--include-versions 包含）
    ├── v1/
    └── v2/
```

### 必需 vs 条件文件矩阵

| 文件 / 目录 | 模式 A（图片序列） | 模式 B（图片版 PPTX） | 模式 C（完整 `.zip` 包） |
| :--- | :--- | :--- | :--- |
| `images/slide-XX.png`（亦支持 `.jpg` / `.jpeg` / `.webp` / `.svg` 及多输出伴随文件 `images/slide-*-preview.(png|jpg|jpeg|webp)`、`images/slide-*-layer-*.(png|jpg|jpeg|webp|svg)` 与 Google Image Search ToS 伴随文件 `images/slide-<N>*-search-suggestions.html` / `images/thumbnail-board*-search-suggestions.html` [匹配 `package_delivery.py` 的 `SLIDE_SEARCH_SUGGESTIONS_RE` 与 `generate_slides.py` 的 `<stem>-search-suggestions.html` 命名；**不含**任意其他 `.html` 或无关的 `*-search-suggestions.html`]） | 必需 | 必需 | 必需（`images/generation-log.json` 若存在也会纳入） |
| `deck.pptx` | 不生成 | 必需 | 需要 PPTX 时必需（加 `--require-pptx` 校验；模式 A 纯图片项目省略） |
| `outline.md` | 可选 | 可选 | 必需（`package_delivery.py` 默认打包） |
| `prompts.md` | 推荐 | 推荐 | 必需（`package_delivery.py` 默认打包） |
| `style-used.md` | 可选 | 可选 | 存在时纳入（使用/提炼风格时推荐保存） |
| `thumbnail-board.png`（及启用 Image Search 时的根目录 `thumbnail-board*-search-suggestions.html`） | 多页可选 | 多页可选 | 存在时纳入（执行 Pass A 时；匹配 `ROOT_THUMBNAIL_SEARCH_SUGGESTIONS_RE`） |
| `revision-log.md` | 仅返修时 | 仅返修时 | 存在时纳入（发生返修时） |
| `generation-log.json` | API 模式可选 | API 模式可选 | 存在时纳入（直连 API 传 `--log <项目根目录>/generation-log.json`；`file_sha256` 单文件为 `str`，多文件如 `svg_layering` 为 `dict[path, sha256]`） |
| `manifest.json` | API 辅助输入 | API 辅助输入 | 仅作本地工作输入（**会被 `package_delivery.py` 白名单排除，不打入 `.zip`**） |
| `versions/` | 可选 | 可选 | 默认排除（加 `--include-versions` 时纳入） |

简单单图任务可直接交付用户明确要求的文件，不必强行生成完整项目目录或调用 `package_delivery.py`。多页 PPT / 多页项目默认走完整 `.zip` 交付包。

> **符号链接安全规则**：`package_delivery.py` 会拒绝 `--project-dir` 内任何位置（根目录、`images/`、`versions/`，包含从根目录指向 `versions/` 的符号链接）中指向项目目录外部的符号链接或损坏符号链接，并排除嵌套 `.zip`、`__pycache__`/`.pyc`/`.DS_Store` 等非交付文件。
>
> **规则适用范围说明**：Gemini Apps Skills 的 `.zip` 扩展名白名单/禁用规则仅适用于技能包 `dist/visual-style-ppt-gemini-nb3.zip`，**不适用于**用户幻灯片交付 `.zip`；用户交付包仅按白名单放行匹配 `package_delivery.py` `SLIDE_SEARCH_SUGGESTIONS_RE` / `ROOT_THUMBNAIL_SEARCH_SUGGESTIONS_RE` 与 `generate_slides.py` 命名的 `images/slide-<N>*-search-suggestions.html`、`images/thumbnail-board*-search-suggestions.html` 与根目录 `thumbnail-board*-search-suggestions.html`（Google Image Search ToS 伴随文件），仍排除任意其他 `.html` 及无关的 `*-search-suggestions.html`。

---

## 跨平台 `.zip` 保存路径规则

1. **主归档唯一标准路径**：始终在当前工作区或输出目录创建 `outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip`（Antigravity Remote 环境中保留在工作区/artifact 目录并直接提供路径/链接）。
2. **可选二级副本（`--copy-to <目录>`）**：仅当用户明确指定额外保存位置或要求存入系统下载目录时使用，且语义严格为**复制（COPY），绝不移动**，保持主归档完整。目标目录**必须已存在且可写**（脚本不提供自动建目录开关）：
   - macOS / Linux 桌面：用户 `Downloads` 目录（如 `"$HOME/Downloads"`，仅在目录已存在且可写时使用）
   - Windows 桌面：`%USERPROFILE%\Downloads`（仅在目录已存在且可写时使用）
   - 无桌面目录的远程/无头沙盒：不假定系统下载目录存在，直接交付工作区主归档路径。

---

## 生成前必须确认

如果用户没有说明且会影响结果，先问：

- 需要多少页？
- 要图片序列（A）、图片版 PPTX（B），还是完整 `.zip` 包（C）？
- 比例是否用默认 `16:9`？（6 档常用预设：`16:9` / `4:3` / `1:1` / `4:5` / `3:4` / `9:16`；完整支持 14 档 NB3 比例：`1:1`, `1:4`, `1:8`, `2:3`, `3:2`, `3:4`, `4:1`, `4:3`, `4:5`, `5:4`, `8:1`, `9:16`, `16:9`, `21:9`。）
- 分辨率与格式是否用默认 `2K` + `image/png` + `opaque` + `thinking_level="medium"`？（可选 `1K` / `2K` / `4K` / `8K`，不支持 `512px`；`task="upscale"` 拒绝 `1K`，仅允许 `2K`/`4K`/`8K`。）
- 是否需要日期、作者、品牌名、水印或 Logo？**日期与 Logo 均默认关闭**；Logo/固定字标默认不由 `gemini-nano-banana-3` 生成，建议后期用固定资产统一叠加（如用户显式 opt-in 要求模型绘制，须提示跨页漂移风险）。

若用户说“你来定”，则根据文档长度决定页数和路线，并在 `outline.md` / 执行计划中说明。

---

## PPTX 决策规则

- 用户说“做 PPT”“PPTX”“演示文稿”：默认图片版 PPTX（模式 B 或多页默认模式 C）。
- 用户说“像图片一样漂亮”“海报式”“小红书”“文章配图”“视觉稿”“信息图”：默认图片序列（模式 A）。
- 用户同时要图片和 PPT：生成图片序列并组装 `deck.pptx`。
- 用户说“可编辑”：说明本 Skill 默认交付不可编辑的整页图片与图片版 PPTX；如需可编辑演示文稿，提供两条明确替代路径：（1）在直连 API 模式下显式使用 `gemini-nano-banana-3` 的 `task="svg_layering"`（单轮生成、不含工具调用、输出含实时 `<text>` 的分层 `.svg` 与 PNG 预览图，内嵌位图上限 `2K`），适合需要保留图层与文字的矢量稿；或（2）改用独立的可编辑演示文稿工具/Skill（如 Google Slides / PowerPoint 原生编辑或专门生成可编辑 PPTX 的 Skill）。仅当用户确认接受图片版时，才继续本 Skill 的图片版 PPTX 流程。
- 多页项目的最终交付不是散文件，而是在用户确认图片后（或用户明确跳过确认后）生成 `.zip`：包含全部最终图片、由图片组成的 `deck.pptx`（如选 B/C）、`prompts.md`、`outline.md` 和适用的风格/缩略图板/日志/修订记录。

---

## 后期修改交付

当用户只修改某一页或某一张图：

- 只重新生成或编辑对应资产（方法见 [revision-workflow.md](./revision-workflow.md)）。
- 保持其他页面和图片不变。
- 如果有 `deck.pptx`，替换对应页图片后重新导出（可运行 [scripts/assemble_pptx.py](../scripts/assemble_pptx.py) 重建）。
- 复杂项目记录到 `revision-log.md` 并在 `versions/v1/`、`v2/` 备份；简单项目至少在最终回复中说明修改范围。
- 返修完成后仍需等待用户确认全部图片，再重新生成最终 `.zip`（除非用户明确要求跳过确认、直接重新打包，此时在交付说明中标注“未经人工逐页复核，支持后续按页返修”）。

---

## 打包与组装命令参考

始终前置 `PYTHONDONTWRITEBYTECODE=1`，防止 `.agents/skills/visual-style-ppt-gemini-nb3/` 内产生 `__pycache__`。

```bash
# 1) 组装前校验（无需 python-pptx；自动跳过 thumbnail-board.*）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/assemble_pptx.py \
  --images-dir outputs/YYYY-MM-DD-project-title/images \
  --aspect-ratio 16:9 \
  --out outputs/YYYY-MM-DD-project-title/deck.pptx \
  --dry-run

# 2) 组装纯图片全屏 PPTX（16:9 → 13.333 × 7.5 in；4:3 → 10.0 × 7.5 in）
#    可选参数：--images <img1 img2 ...>（替代 --images-dir 显式指定顺序）、
#              --allow-mixed-ratios（允许 >2% 比例偏差并居中留边适配）、
#              --strict-naming（强制 ^slide-[0-9]+\.(png|jpg|jpeg|webp)$ 且禁重号）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/assemble_pptx.py \
  --images-dir outputs/YYYY-MM-DD-project-title/images \
  --aspect-ratio 16:9 \
  --out outputs/YYYY-MM-DD-project-title/deck.pptx

# 3) 打包预览（纯标准库，列出将被打包的全部文件与总大小；模式 A 纯图片项目省略 --require-pptx）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/package_delivery.py \
  --project-dir outputs/YYYY-MM-DD-project-title \
  --require-pptx \
  --dry-run

# 4) 生成最终 .zip（内置 testzip 校验；排除嵌套 .zip/manifest.json/__pycache__/.pyc/.DS_Store；模式 A 省略 --require-pptx）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/package_delivery.py \
  --project-dir outputs/YYYY-MM-DD-project-title \
  --require-pptx \
  --out outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip
# 如需同时复制副本到已存在目录，可追加：--copy-to <已存在目录>
# 如需一并包含返修快照 versions/，可追加：--include-versions
```
