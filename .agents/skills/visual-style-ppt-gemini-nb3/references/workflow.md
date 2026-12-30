# 风格驱动 PPT 工作流（Gemini / Antigravity / gemini-nano-banana-3）

## 最高优先级硬规则：只允许 `gemini-nano-banana-3` 出图

本 Skill 的所有最终幻灯片图片、缩略图板、视觉页、信息图、文章配图和 PPT 页面图片，必须由官方正式版 **`gemini-nano-banana-3`**（Nano Banana 3，2026 年 12 月 8 日 GA，**仅限付费层级，无 Free 层级**）生成。`"nano-banan-3"` 仅为拼写错误，不是有效模型 ID；同时拒绝非官方 `-layers` / `-transparent` 后缀模型名（图层与透明背景均为 `gemini-nano-banana-3` 的参数/提示词能力）。

### 双模式执行路径

| 模式 | 适用环境 | 调用方式 | 关键说明 |
| :--- | :--- | :--- | :--- |
| **Path A：内置子代理** | Google Antigravity App / IDE / CLI（个人 Google 账号） | 调用内置 `image-generator` 子代理 | 底层使用 Nano Banana 3，无需 API key，独立滚动额度，内部最多自动尝试 3 次。**SDK 陷阱**：Python SDK `BuiltinTools.GENERATE_IMAGE` 默认仍为 `gemini-3.1-flash-lite-image`，须显式覆盖。 |
| **Path B：直连 API / CLI / 企业版** | Gemini CLI、脚本自动化、Remote 或企业账号 | 运行 [scripts/generate_slides.py](../scripts/generate_slides.py)（`google-genai >= 3.8.0`，建议 `>= 3.12.0`，Interactions API `v1beta`）、`gemini-api image` CLI 或 Vertex AI (`enterprise=True, location="global"`, `v1beta1`) | 付费 `GEMINI_API_KEY`（SDK 若同时存在 `GOOGLE_API_KEY` 则优先后者；`gemini-api` CLI 仅读取 `GEMINI_API_KEY`）。`timeout=300_000` 毫秒。 |

### 严禁事项 vs 允许的后处理工具

| 类别 | 状态 | 范围说明 |
| :--- | :--- | :--- |
| HTML/CSS 页面、浏览器截图、手写 SVG/HTML mockup、canvas 渲染、`PIL`/Pillow 绘页、本地脚本仿制视觉稿 | **严禁使用** | 禁止作为最终或中间图片输出。`gemini-nano-banana-3` 或 `image-generator` 不可用时，**不得改用 HTML 兜底**，必须停止并说明需要模型访问权限或付费账单。 |
| `gemini-nano-banana-3` 的 `task="svg_layering"` | **允许（模型原生）** | 仅在用户显式要求可编辑分层 SVG 时使用（单轮生成、禁用工具、拒绝 `thinking_level="minimal"`、内嵌位图上限 `2K`，产出 `.svg` + PNG 预览）。 |
| `Pillow`（`PIL`）**只读元数据检查** | **允许（辅助工具）** | 读取宽高、比例、EXIF 方向、颜色模式、Alpha 通道范围，用于硬蒙版校验与 PPTX 组装前检查；绝不绘制画面内容。 |
| 对**模型生成**拼图的无损网格裁切 | **仅作次选兜底** | 仅当模型意外返回多页合并图且无法重生成时使用；**始终优先 Pass B 逐页独立重生成**。 |
| `python-pptx` 满版插图（[scripts/assemble_pptx.py](../scripts/assemble_pptx.py)） | **允许（容器）** | 空白版式（`slide_layouts[6]`）全屏铺图，零文本框、零形状、零绘制叠层。 |
| 打包与校验脚本（[scripts/package_delivery.py](../scripts/package_delivery.py)、[scripts/validate_skill.py](../scripts/validate_skill.py)） | **允许（辅助工具）** | 安全 `.zip` 打包、`testzip()` 校验、路径穿越拦截、技能格式检查。 |
| 用户提供的固定 Logo 后期叠加 | **允许（后期工序）** | 在 PowerPoint / Google Slides / 图像编辑器中手动叠加固定栅格 Logo，不由脚本合成仿制页。 |

这条规则优先级高于本文档内所有其它流程、快捷方式、交付规则或实现便利。PPTX 只能在 `gemini-nano-banana-3` 生成并经用户确认页面图片之后，作为图片容器组装。

---

## 1. 风格提炼

从用户提供的图片、PPT、网页、海报、截图或文字描述中提炼可复用风格资产（访谈流程见 [style-interview.md](./style-interview.md)）。输出时覆盖：

- 风格定位：适合什么内容、气质是什么、不适合什么。
- 颜色系统：背景色、主色、辅色、文字色、边框色、强调色（附 hex 与大致占比）。
- 字体气质：标题、正文、数字、标签的感觉（相对层级比例，不硬编码像素字号）。
- 构图语言：封面、内容页、比较页、流程页、结论页的排版倾向。
- 图形元素：线框、卡片、图标、纹理、照片、插画、材质、光影及统一容器规则。
- 信息密度：每页/每图适合多少文字、多少模块（对齐统一低密度标准）。
- PPT 适配：哪些元素适合直接生成在整页图片中，哪些页面需要更少文字以保证 `gemini-nano-banana-3` 中文可读性。
- 提示词骨架：可替换主题、标题、模块、视觉锚点、比例、分辨率与正向语义避坑描述。
- 负面约束（语义化描述）：明确禁止的风格偏移（不含外缘画布边框）。
- 风格隔离：明确本风格不能混入哪些之前见过的风格、材质、构图或装饰语言。

提炼后询问用户是否保存。保存时写入 `styles/{kebab-case-name}.md`（绝不覆盖 `SKILL.md`），并给出可调用别名。

保存后，下次开始做 PPT 时先询问或判断：

- 是否调用已有风格模板。
- 是否基于用户提供的新图片提取风格 DNA 并生成新模板。
- 是否从默认风格开始（[terminal-tech-magazine.md](../styles/terminal-tech-magazine.md)）。

## 2. 风格资产库

风格文件是可替换资产，不是 Skill 本体。每个风格文件须遵循统一规范结构（见 [style-interview.md](./style-interview.md)），包含：

- 风格名称与别名（任何历史昵称如“CodeBuddy 风格”或“Sezane 风格”须明确标注仅为**历史视觉风格昵称**，非平台/商标依赖）。
- 适用场景与视觉 DNA。
- `Style Lock`：该风格专属的跨页控制系统（含外缘画布无边框、页眉编号与例外、Logo 默认关闭、缩略图板两阶段、风格隔离、语言规则、日期规则）。
- 色彩系统、页面类型适配、排版与信息密度、构图与边框规则。
- 默认输出参数（`gemini-nano-banana-3`）、时间与日期规则。
- `Reuse Prompt Prefix`、提示词骨架、语义化负面约束、质量检查清单。

当用户说“调用某个风格”时，先在 `styles/` 中匹配文件名、中文名、别名或明显语义。“CodeBuddy 风格”仅作为 `terminal-tech-magazine` 的历史视觉别名保留，不代表任何平台或工具依赖。

生成多页图片版 PPT 时，必须先从所选风格文件中提取 `Style Lock`（与 `Reuse Prompt Prefix`），并把它作为每一页 `gemini-nano-banana-3` prompt 的共享前缀。不要使用通用 `Style Lock` 替代风格专属 `Style Lock`。

风格隔离是硬规则：一套 PPT 只能使用一个已选 style source 和一个 `Style Lock`。不要把当前网页/图片提取出的风格，与之前任务里的古典、终端、海报、拼贴、杂志或其它视觉 DNA 混合，除非用户明确要求 hybrid style。

## 3. 文档理解

读取用户提供的 Markdown、TXT、PDF、Word、PPT、网页或大纲路径后，先做内容结构化：

- 主题与一句话主张。
- 目标受众与使用场景。
- 3 到 6 个核心观点。
- 可以视觉化的对象：流程、对比、框架、时间线、清单、案例、数据。
- 建议页数或图片数量。
- 每页/每图的标题与主要信息。

长文档不要照搬。每页只表达一个主判断，正文压缩成短句、标签、数据或关系图。

**默认语言规则（中文优先）**：以中文为主，尤其是页面标题、章节标题、模块标题、结论句和说明文字。所有输出文档也以中文为主，包括 `outline.md`、`prompts.md`、`style-used.md`、`revision-log.md` 和最终交付说明。英文只保留在产品名、模型名、品牌名、代码/API 术语、专有名词、源文引用或翻译后更不清晰的领域词里，例如 `Gemini`、`Antigravity`、`Nano Banana 3`、`gemini-nano-banana-3`、`API`、`SDK`、`PPTX`、`XML/JSON`。双语输出时也优先中文在前、英文为辅。

## 4. 生成前参数确认

如果用户未提供且会影响结果，开始生成前确认以下关键参数（不机械追问已明确的信息）：

- **输出类型**：图片序列（Mode A）、图片版 PPTX（Mode B），或完整 `.zip` 输出包（Mode C）。用户说“做 PPT”时默认组装图片版 PPTX，**不要追问是否可编辑**。
- **页数**：直接询问用户需要多少页；若用户说“你来定”，则根据文档长度建议页数并在计划中说明。
- **比例**：默认 `16:9`（API 调用中**必须显式传入**，避免 AI Studio 默认 `1:1` 与 Cloud 默认 `16:9` 漂移）。
  - **6 档 PPT/社媒常用预设**：`16:9`（默认宽屏 PPT）、`4:3`（传统投影）、`1:1`（方形卡片）、`4:5`（小红书/IG 竖图）、`3:4`（竖版图文）、`9:16`（手机全屏竖版）。
  - **全部 14 档官方 NB3 比例**：`1:1`、`1:4`、`1:8`、`2:3`、`3:2`、`3:4`、`4:1`、`4:3`、`4:5`、`5:4`、`8:1`、`9:16`、`16:9`、`21:9`。
- **分辨率与输出参数**：默认 `image_size="2K"`（可选 `1K` / `2K` / `4K` / `8K`，**不支持 `512px` / `0.5K`**；`task="upscale"` 拒绝 `1K`，仅允许 `2K`/`4K`/`8K`）、显式 `mime_type="image/png"`（`opaque` 省略默认输出 JPEG）、`background="opaque"`（透明仅 `image/png`）、`thinking_level="medium"`（复杂中文排版可选 `"high"`，**禁用 `"low"`**；`task="svg_layering"` 拒绝 `"minimal"`）。
- **语言**：默认中文优先；除非用户明确要求英文或双语，不额外追问。
- **文字密度（统一口径）**：默认低密度（详见下表）。
- **日期、作者、品牌名、水印、Logo**：日期与 Logo **均默认关闭**。Logo/固定字标默认不交给 `gemini-nano-banana-3` 生成，仅预留干净角落供后期叠加；若用户显式 opt-in 要求模型绘制，须先提示跨页字形/Logo 漂移风险。
- **大纲与提示词门控（Gate 1）**：是否先输出 `outline.md` 和 `prompts.md` 供确认。

**Gate 1 硬规则**：在生成图片前必须先输出 `outline.md` 和 `prompts.md`（包含完整 `Style Lock`、Pass A 缩略图板提示词与全部 Pass B 单页提示词）并等待用户确认，**除非用户明确要求跳过确认、直接生成**。

### 统一文字密度规则（跨文件同步）

| 页面类型 | 默认上限 | 说明 |
| :--- | :--- | :--- |
| 封面页 | `1` 大标题 + `1` 短副标题 + `1` 强视觉锚点 | 可选作者/日期仅限显式确认后启用 |
| 普通内页（核心观点、双栏、三栏、案例、结论） | `1` 标题 + `1` 短副标题/结论 + **`≤ 2–3` 个核心信息点** | 每点优先 `1` 行，最多 `2` 行；严禁长段落 |
| 目录页（结构化例外） | `3–6` 个章节入口 | 推荐 `3–5` 个；极短编号 + 标题 |
| 流程页（结构化例外） | `3–5` 个步骤（上限 `6`） | 每步短词节点；超 `6` 步拆页 |
| 框架页（结构化例外） | 中心概念 + `2–4`（上限 `5`）个模块或 `2×2` 矩阵 | 极短词组，留足空白 |
| 时间线页（结构化例外） | `3–5` 个节点（上限 `6`） | 仅限真实/已确认时间节点 + 短句 |
| 数据页（结构化例外） | `1` 主图表/核心指标 + `2–3` 个解释点 | 极小标签上限 `4` 个；严禁编造数据 |
| 清单页（结构化例外） | `4–6` 条单行清单项 | 超 `6` 条拆页；严禁段落 |
| 视觉图片网格（如产品系列） | `2–5` 张**图片**槽位 | 图片卡可多于 3 张，文字仍 `≤ 2–3` 短点/极短标签 |
| 文章插图 | `1` 标题 + `1` 概念视觉 + `1–3` 短标签 | 放大锚点、留白充足 |
| 显式密集模式（用户指定“信息图/留存阅读型报告”） | 最多 `5` 个模块化信息区 | 仍保持大边距模块化，严禁文字墙 |

## 5. 日期与时间

可见日期、时间、今天、日报、周报、月报、版本日、日志日、发布时间或时间戳**默认关闭**。只有源文档明确要求、用户明确提出，或主题本身具有时效性时才启用；系统导出时间或文件创建时间不能作为在幻灯片上添加日期的理由。

启用前核验优先级：

1. 用户明确提供的日期。
2. 当前会话环境日期。
3. 本地系统时间或可靠时间工具。
4. 如果无法确认，向用户询问。

未确认前严禁写入图片提示词或 PPT 页面。格式优先：中文 `<YYYY年M月D日>`、技术图 / 日志 `<YYYY-MM-DD>`、英文设计专用 `<MMM DD, YYYY>`。*（注：`generation-log.json` 与 `revision-log.md` 中的操作时间戳属于不可见技术审计元数据，不受可见日期禁令限制。）*

## 6. Outline / Prompt / Thumbnail-First / `gemini-nano-banana-3` 路线

标准顺序：

1. **选择或提取风格**：确定唯一风格文件并提取 `Style Lock`。
2. **生成 `outline.md`**：每页页型、页面角色（`cover` / `inner` / `divider` / `thank-you`）、页眉编号（封面/目录/过渡/致谢省略且不占编号）、标题、副标题、信息块、视觉锚点。
3. **生成 `prompts.md`**：完整 `Style Lock` + `Reuse Prompt Prefix` + Pass A 缩略图板提示词 + 全部 Pass B 单页 `gemini-nano-banana-3` 提示词（使用**正向语义化约束**，不写 `negative_prompt` API 参数）。若走直连 API 批处理，可同步整理可选的 `manifest.json`（JSON 列表或 `{defaults, slides}`）。
4. **Gate 1 确认**：在生成图片前停下来等待用户确认 `outline.md` 与 `prompts.md`，**除非用户明确要求跳过确认、直接生成**。
5. **Pass A — 生成缩略图板 `thumbnail-board.png`（多页默认推荐）**：
   - 将缩略图板保存在**项目根目录** `outputs/YYYY-MM-DD-project-title/thumbnail-board.png`（不要放进 `images/`，防止被误当作幻灯片；`assemble_pptx.py` 也会自动忽略 `thumbnail-board.*`）。
   - **格数规则**：优先使用 `4`（`2×2`）、`6`（`3×2` 或 `2×3`）、`9`（`3×3`）或 `16`（`4×4`）格，选择能容纳计划页数的最小优选网格（例如 8 页 → 9 格，第 9 格用作风格/系统参考格）。
   - **瓦片比例与 6 格几何提示**：每个缩略图瓦片必须与最终成图比例**严格一致**（如 `16:9` → `16:9`）。方形网格（`2×2`、`3×3`、`4×4`）在同比例画布上天然不拉伸；而 `6` 格矩形布局（如 `3×2` 排列 `16:9` 瓦片整体约 `8:3 ≈ 2.67:1`，`2×3` 约 `1.19:1`）须在提示词中明确留白居中排布（或优先改用 `9` 格 `3×3` 避免比例畸变）。
   - **画布外缘禁令**：缩略图板同样禁止黑色外框、深色/发光整页描边。
   - **过目确认**：尽量先将 `thumbnail-board.png` 给用户过目确认；**除非用户明确要求跳过确认并直接继续**，此时直接将其作为视觉连续性参考进入 Pass B。（单图任务或用户明确要求跳过缩略图板时可跳过 Pass A。）
6. **Pass B — 逐页生成全尺寸成品图**：
   - 使用 `gemini-nano-banana-3` **逐页单独生成** `images/slide-01.png`、`slide-02.png`……（≥100 页时自动扩展为 `%03d` 补零）。
   - 将已确认的 `thumbnail-board.png` 作为连续性参考图传入（API 模式用 `--ref`，上限 14 张参考图，内联 HTTP 请求体 `≤20 MB` / 原始图片约 `~14 MB`；Antigravity 模式在 `image-generator` 调用中附上参考图路径），同时完整携带 `Style Lock` 与单页提示词。
   - `thumbnail-board.png` 仅为规划/参考产物，**绝不能**作为最终幻灯片交付。
7. **Gate 2 — 展示全部图片并等待确认**：列出或预览全部已生成图片，等待用户确认全部通过，**除非用户明确要求跳过图片确认、直接组装并打包**（此时必须在交付说明中标注“未经人工逐页复核，支持后续按页返修”）。
8. **局部返修（如有）**：按 [revision-workflow.md](./revision-workflow.md) 仅修改点名页并保留未修改页，直到通过 Gate 2。
9. **组装图片版 `deck.pptx`**（模式 B/C）：调用 [scripts/assemble_pptx.py](../scripts/assemble_pptx.py) 将已确认图片全屏铺入 `deck.pptx`（空白版式、零文本框/形状）。
10. **打包 `.zip` 并按跨平台规则保存**（模式 C）：调用 [scripts/package_delivery.py](../scripts/package_delivery.py) 生成主归档 `outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip`。如用户需要额外拷贝（如桌面下载目录），通过 `--copy-to <已存在目录>` **复制**一份（保留主归档不变，绝不假设特定操作系统路径必然存在）。
11. **交付后询问风格保存**：若本次提炼或迭代了新风格，询问是否保存为 `styles/{kebab-case-name}.md` 供下次调用。

`outline.md` 和 `prompts.md` 文档正文与可见文案默认使用中文。标题可采用“中文标题 + 必要英文术语”，例如 `选择合适的 Gemini 模型`。

交付模式快速判定：
- **模式 A（图片序列）**：用户只要“几张图 / 信息图 / 文章配图 / 小红书卡片”，交付 `images/slide-XX.png`（必要时附 `prompts.md`）。
- **模式 B（图片版 PPTX）**：用户说“做 PPT / PPTX / 演示文稿”，先生成图片序列，再组装全屏 `deck.pptx`。
- **模式 C（完整输出包）**：多页项目默认交付 `.zip` 完整包（见 [output-package.md](./output-package.md)）。

## 7. `gemini-nano-banana-3` 制作规则

1. **页型驱动**：每页从 [page-types.md](./page-types.md) 选择 1 种页型（封面、目录、核心观点、三栏对比、双栏对照、流程、框架、时间线、数据、案例、清单、结论；多章长 deck 可辅以章节过渡与致谢结尾页）。
2. **统一低密度**：遵循 § 4 密度表；普通内页 `≤ 2–3` 个短信息点；不塞长段落，先改写为演示语言。
3. **中文优先**：标题、模块名、结论句优先中文，必要英文术语置于中文语境；把最终定稿中文用引号准确写入提示词。
4. **角色分离**：封面页可强视觉、有海报感；内页必须信息优先、背景低对比克制、装饰元素退到边缘。每页提示词须显式声明 `cover` 或 `inner slide`（内页含“information-first, quiet background, restrained ornaments, readable text hierarchy”或等价中文约束）。
5. **不连续海报化**：严禁每页都像封面海报或插画集。
6. **提示词必填项**：显式比例、分辨率（默认 `2K`）、页型、页面角色、页眉编号（或省略说明）、标题、副标题、短模块文字、视觉锚点、`Style Lock`、hex 色号、正向语义约束。
7. **统一组件系统**：全套继承同一套边框、容器、分割线、圆角/直角、线宽、箭头与页脚规则。
8. **严禁外缘画布边框**：成图与 `thumbnail-board.png` 四周均不得出现贴边黑框、深色矩形框或霓虹青绿外框；内部网格与 HUD 线框必须内缩于安全边距内。
9. **页眉编号与例外**：普通内页顶部固定位置统一使用 `01  标题`（两位数字 + 双空格 + 短标题）或 `PART 1`；封面、目录、过渡、致谢省略且**不消耗编号**（区别于可选页脚物理页码如 `03 / 12`）。
10. **Logo/字标排除**：默认不让 `gemini-nano-banana-3` 绘制 Logo、品牌字标、水印或重复页眉标识（仅预留干净角落）；仅用户显式 opt-in 时启用并提示跨页漂移风险。
11. **风格隔离**：每页提示词显式申明仅使用当前唯一风格，绝不混入历史任务风格。
12. **禁止 HTML/本地脚本绘页**：所有画面由 `gemini-nano-banana-3` 直接生成（见顶部表格）。
13. **中文过密先拆页**：文字过多时优先压缩或拆页，不把密集段落硬塞给生图模型。
14. **NB3 参数卫生（详见 [nano-banana-3-api.md](./nano-banana-3-api.md)）**：
    - 用**正向语义描述**替代负面参数（如写“四周画布干净延伸无外框”）。
    - **严禁传入** `negative_prompt`、`seed`、`temperature`、`top_p`、`top_k`、`max_output_tokens`、`logprobs`、`responseSchema`、`candidateCount` 等禁用参数。
    - 始终显式传 `aspect_ratio`、`mime_type="image/png"`、`background="opaque"`、`thinking_level="medium"`（复杂中文排版可升 `"high"`，**禁用 `"low"`**）、`timeout=300_000` ms。
    - 响应提取须遍历 `interaction.steps[]`（不要仅依赖 `interaction.output_image`）；多轮续接须确保 `store=True` 且每轮重传 turn-scoped 参数。
    - `≤14` 张参考图（内联 HTTP 体 `≤20 MB`，原始图片约 `~14 MB`）；生成图默认含不可关闭的 **SynthID** 水印（Cloud 另含 **C2PA**）。
    - 启用 Search Grounding 时遵守 Google ToS（Image Search 返回的 `search_suggestions` HTML 须展示给终端用户）。
    - 注意旧模型陷阱：`imagen-*` 与 `*-image-preview` 已停服；`gemini-2.5-flash-image` 将于 2027-03-15 停服；`gemini-3.1-flash-image`（已弃用）图像 tok 单价为 NB3 的 2×（1K/2K 约 2×，4K 约 1.33×）；`gemini-3-pro-image` 图像 tok 单价为 NB3 的 4×（1K 约 4×，2K 约 2.66×，4K 约 2.12×）。

## 8. 图片与配图规则

默认 `16:9`、`gemini-nano-banana-3`、`2K`、`image/png`。多图输出时：

- 保持同一个风格文件的视觉 DNA。
- 每张图切换不同页面类型（封面型、框架型、对比型、流程型、结论型等）。
- 默认不超过 `3` 个信息区（目录/流程/框架/时间线/数据/清单等结构化列表例外见 § 4）；仅用户显式要求信息图时可增至 `5` 个模块化信息区。
- 中文短句优先，避免小字和密集段落。
- 明确画面比例、主标题、副标题、模块、视觉锚点与正向语义约束。

## 9. 后期修改

用户对单张图、某页 PPT 或局部不满意时，进入 [revision-workflow.md](./revision-workflow.md)：

- 先确认修改对象（第几页/第几张图）与方向（文字、构图、颜色、风格、视觉主体、页型、日期、Logo 或图表）。Logo 变更优先走后期固定资产层。
- 默认只改点名页，不重做整套；保持未修改页不变。
- NB3 支持 3 种局部修改路径：**多轮状态续接**（`--previous-interaction-id`，须 `store=True` 并重传 turn-scoped 参数）、**参考图重生成**（`--ref`）、**`v1beta` 硬蒙版（hard-mask）局部编辑**（`--base-image` + 无损二进制 PNG `--mask`，`1K`/`2K` 上限，省略 `aspect_ratio` 因输出锁定 `base_image` 尺寸）。
- 同步替换 `deck.pptx` 对应页并重新导出；在 `versions/v1/`、`v2/` 备份并在 `revision-log.md` 记录变更；重新打包 `.zip` 前仍须经过 Gate 2 确认（含一致跳过措辞）。

## 10. 交付组织与脚本调用

多页项目统一采用如下目录结构（与 [output-package.md](./output-package.md) 及 [revision-workflow.md](./revision-workflow.md) 严格一致）：

```text
outputs/YYYY-MM-DD-project-title/
├── YYYY-MM-DD-project-title.zip   # 主归档压缩包（优先在此生成）
├── deck.pptx                      # 模式 B/C：全屏纯图片 PPTX 容器
├── thumbnail-board.png            # 可选：Pass A 缩略图板（位于根目录，勿放入 images/）
├── thumbnail-board-search-suggestions.html  # 条件文件：Pass A 启用 Image Search 时的 Google ToS 伴随文件
├── generation-log.json            # 可选：直连 API 审计日志（须显式传 --log 到此处）
├── outline.md                     # 页面大纲、页型、页面角色、页眉编号
├── prompts.md                     # 完整 Style Lock + Pass A & Pass B 提示词
├── style-used.md                  # 本次使用或提炼的风格文件副本（适用时）
├── revision-log.md                # 修订日志（仅发生返修时生成）
├── images/
│   ├── slide-01.png               # 两位补零（≥100 页扩展为 %03d）
│   ├── slide-02.png
│   ├── slide-01-search-suggestions.html  # 条件文件：启用 Image Search 时的 Google ToS 伴随文件
│   └── ...
└── versions/                      # 可选：返修快照（默认不打入 .zip，加 --include-versions 包含）
    ├── v1/
    └── v2/
```

**跨平台 `.zip` 保存规则**：主归档始终写入当前工作区/输出目录 `outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip`。仅当用户要求额外拷贝到其他目录（例如 macOS/Linux 下的 `$HOME/Downloads`、Windows 下的 `%USERPROFILE%\Downloads`，且该目录已存在可写）时，使用 `--copy-to <目录>` **复制**副本，绝不移动主归档；在 Antigravity Remote 等无桌面目录环境中直接交付工作区/artifact 路径即可。

### 常用脚本命令示例（始终带 `PYTHONDONTWRITEBYTECODE=1`）

```bash
# 离线 dry-run 校验与费用估算（纯标准库，无需 API key）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "封面页：深色科技杂志风，标题「AI 战略规划」，无外边框" \
  --model gemini-nano-banana-3 --aspect-ratio 16:9 --image-size 2K \
  --mime-type image/png --background opaque --thinking-level medium \
  --timeout-ms 300000 --out outputs/YYYY-MM-DD-project-title/images/slide-01.png \
  --batch-estimate --dry-run

# Pass B 批量生成（显式将 --log 指向项目根目录；注意单页 "refs" 会覆盖而非合并 CLI --ref！）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --manifest outputs/YYYY-MM-DD-project-title/manifest.json \
  --out-dir outputs/YYYY-MM-DD-project-title/images \
  --ref outputs/YYYY-MM-DD-project-title/thumbnail-board.png \
  --log outputs/YYYY-MM-DD-project-title/generation-log.json \
  --max-retries 3 --timeout-ms 300000

# 组装纯图片 PPTX（自动忽略 thumbnail-board.*）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/assemble_pptx.py \
  --images-dir outputs/YYYY-MM-DD-project-title/images \
  --aspect-ratio 16:9 --out outputs/YYYY-MM-DD-project-title/deck.pptx

# 安全打包 .zip（模式 A 纯图片项目省略 --require-pptx；可选加 --copy-to <已存在目录> 复制副本）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/package_delivery.py \
  --project-dir outputs/YYYY-MM-DD-project-title --require-pptx \
  --out outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip
```

*(单页硬蒙版（hard-mask）编辑 `--base-image`/`--mask`［省略 `--aspect-ratio`］、多轮 `--previous-interaction-id`、放大 `--task upscale`、分层 SVG `--task svg_layering` 及企业版 `--enterprise --project ID --location global` 示例见 [nano-banana-3-api.md](./nano-banana-3-api.md) 与 [revision-workflow.md](./revision-workflow.md)。)*

最终回复给出主 `.zip` 路径/链接，简述页数、风格、生成模式，以及（若用户跳过 Gate 2）是否“未经人工逐页复核”。详见 [output-package.md](./output-package.md)。

## 11. 质量检查

交付前逐项核验：

- [ ] 风格是否与选定 `styles/*.md` 唯一一致（无跨历史风格混入）。
- [ ] 所有图片是否严格由 `gemini-nano-banana-3` / Antigravity `image-generator` 生成（零 HTML/PIL/SVG 仿制图）。
- [ ] 参数是否合规且显式传入（`aspect_ratio`、`image_size` 默认 `2K`、`mime_type="image/png"`、`background`、`thinking_level`）。
- [ ] 页数是否符合用户确认；是否保持“每页一张独立成图”（缩略图板未混入 `images/`）。
- [ ] 每页是否已匹配 [page-types.md](./page-types.md) 页型与 `cover` / `inner` 角色。
- [ ] `zh-CN` 中文字形是否锐利清晰、无乱码/变形/错字（建议目视或 OCR 抽查）。
- [ ] 标题是否一眼读懂，是否存在多个同等重量框体抢焦点。
- [ ] 信息密度是否符合 § 4 统一规则（普通内页 `≤ 2–3` 短点，无段落墙）。
- [ ] 边框、容器、分割线、箭头、圆角/直角与线宽是否全套统一。
- [ ] **成图与 `thumbnail-board.png` 四周是否均无黑色、深色或发光霓虹外缘画布边框。**
- [ ] 页眉编号是否统一（`01  标题` / `PART 1`），且封面/目录/过渡/致谢省略且未消耗编号。
- [ ] 内页是否信息优先、无“每页都像封面海报”现象。
- [ ] 是否未出现未确认的日期/时间/导出信息，页脚无硬编码模型名。
- [ ] 是否未出现模型绘制的 Logo/水印漂移（或已按 opt-in 提示风险）。
- [ ] 是否认知并保留 SynthID/C2PA 溯源信息；`generation-log.json`（如有）不含任何 API key 或密钥。
- [ ] `deck.pptx` 是否仅为纯图片全屏容器（零可编辑叠层），比例偏差合规。
- [ ] `.zip` 是否完整包含必需与适用文件并通过 `testzip()`，跨平台拷贝（如有）是否为复制而非移动。
- [ ] 若修改了 Skill 本身，是否已运行 `PYTHONDONTWRITEBYTECODE=1 python3 scripts/validate_skill.py --check-gemini-apps` 且无 `__pycache__`。
- [ ] 若用户跳过 Gate 2 确认，交付说明是否明确标注“未经人工逐页复核，支持后续按页返修”。
