# visual-style-ppt-gemini-nb3（Gemini & Google Antigravity 适配版）

**版本 / Version**：`2.0.0` · **目标模型 / Image Model**：`gemini-nano-banana-3` · **API**：`interactions-v1beta`

将可复用的视觉风格（`Style Lock`）资产化，强制通过 Google 官方 **`gemini-nano-banana-3`**（Nano Banana 3，付费层级，无 Free 层级）逐页生成高质量幻灯片图片，并可选组装为纯图片满版 `deck.pptx` 与安全验证的 `.zip` 交付包。

> 本项目基于 **[阿真Irene](https://github.com/irenerachel)** 原创的 **[`visual-style-ppt-skill`](https://github.com/irenerachel/visual-style-ppt-skill)** 改造适配而来，特别感谢 **阿真Irene** 与 `visual-style-ppt-skill` 提供的核心方法论、风格体系与完整工作流灵感！

> **English Overview** — A cross-platform, `agentskills.io`-compliant adaptation of **[`irenerachel/visual-style-ppt-skill`](https://github.com/irenerachel/visual-style-ppt-skill)** (created by **[阿真Irene / @irenerachel](https://github.com/irenerachel)**) for **Google Antigravity** (App / IDE / CLI `agy` / Remote), **Gemini CLI** (paid API keys / Code Assist Standard & Enterprise), **Gemini Apps Skills** (uploadable root-`SKILL.md` ZIP), **Direct Python** (`google-genai >= 3.8.0`, recommended `>= 3.12.0`, Interactions API `v1beta`), **`gemini-api image` CLI**, and **Vertex AI / Gemini Platform** (`enterprise=True, location="global"`, `v1beta1`). Every slide image, thumbnail board, and visual asset is generated exclusively with **`gemini-nano-banana-3`** (GA Dec 8, 2026; paid tier only). HTML/CSS/SVG/canvas/Pillow-drawn slide generation is strictly forbidden.

---

## 核心特性 / Key Features

- **单一模型硬约束（`gemini-nano-banana-3` Only）**：严禁使用 HTML/CSS、浏览器截图、手写 SVG/HTML mockup、canvas 或 `Pillow` 绘制幻灯片内容（最终或中间稿均禁止）；`Pillow` 仅用于只读校验，`python-pptx` 仅作空白版式（`slide_layouts[6]`）纯图片满版容器，模型不可用时直接停机报错。
- **双模式出图架构（Dual-Mode Architecture）**：支持 Antigravity 内置 `image-generator` 子代理（个人 Google 账号，无需 API key），以及直连 API / CLI / Vertex AI `global` 脚本（`scripts/generate_slides.py`）。
- **两阶段缩略图先行（Pass A → Pass B）**：多页项目默认先生成 `thumbnail-board.png`（4 / 6 / 9 / 16 格，瓦片比例与成品一致，多余格作风格/系统参考格），经确认后再逐页生成高分辨率成品（`images/slide-01.png`…，`≥100` 页扩为 `%03d`）。
- **风格库与严格隔离（Style Library & Isolation）**：内置 3 套规范化 11 节 `Style Lock` 风格文件，每次交付仅锁定单一风格（除非用户显式要求混搭），统一禁止画布外边框，默认关闭日期与模型绘制 Logo/字标。
- **中文优先与协调密度策略**：默认中文输出（保留必要英文专有名词/模型 ID/API 字段），内页默认 `≤2–3` 个短要点，目录/流程/框架/时间线/数据/清单页型有明确简洁上限。
- **双确认门禁与定向返修**：`outline.md` + `prompts.md` 确认门（Gate 1）与成图打包前确认门（Gate 2）均支持一致的显式跳过语义；返修支持多轮续接（`previous_interaction_id`）、参考图重绘与 `v1beta` 硬蒙版（`base_image` + 无损二值 PNG `mask`）局部编辑，并记录 `versions/v1/`、`v2/` 与 `revision-log.md`。
- **自动化校验与安全打包**：提供零外部依赖的 `validate_skill.py`（支持 `--check-gemini-apps`）与纯标准库 `package_delivery.py`（路径穿越与符号链接拦截、`testzip()` 完整性校验、原子写入）。

---

## 目录结构 / Package Structure

技能主体位于单一真源目录 `.agents/skills/visual-style-ppt-gemini-nb3/`（共 **16 个文件**，`493,110 B` / 约 `493 KB`，严格满足 `agentskills.io` 与 Gemini Apps Skills 约束）：

```text
visual-style-ppt-gemini-nb3/
├── README.md                                        # 本说明文件（中英双语）
├── dist/
│   └── visual-style-ppt-gemini-nb3.zip             # Gemini Apps Skills 上传包（SKILL.md 位于 ZIP 根目录）
└── .agents/
    └── skills/
        └── visual-style-ppt-gemini-nb3/                        # 单一真源技能包（16 个文件）
            ├── SKILL.md                             # 核心工作流（189 行，<500 行目标；6 键严格 frontmatter）
            ├── requirements.txt                     # 可选 Python 依赖（google-genai、python-pptx、Pillow、PyYAML）
            ├── references/                          # 7 份按需加载参考文档
            │   ├── workflow.md                      # 完整中文 SOP（Pass A/B、密度、门禁、质检）
            │   ├── nano-banana-3-api.md             # gemini-nano-banana-3 API、14×4 像素矩阵、定价与陷阱
            │   ├── output-package.md                # 3 种交付模式、目录树、跨平台 PPTX 与 ZIP 规则
            │   ├── page-types.md                    # 12 类核心页型 + 配套分隔/致谢页与密度规则
            │   ├── revision-workflow.md             # 定向返修（多轮、参考图、硬蒙版、版本留档）
            │   ├── style-interview.md               # 风格提炼、8 问访谈与 11 节规范模板
            │   └── platform-setup.md                # Antigravity / Gemini CLI / Apps / SDK 安装与可选外部封装模板
            ├── styles/                              # 3 套内置规范化风格文件
            │   ├── terminal-tech-magazine.md        # 默认：终端科技杂志风（深色 HUD）
            │   ├── impact-grid-editorial.md         # 咨询报告黑线网格编辑风
            │   └── french-editorial-commerce.md     # 暖调复古法式电商杂志风
            └── scripts/                             # 4 个可执行脚本（0o755）
                ├── generate_slides.py               # Interactions API v1beta / Vertex v1beta1 生图 CLI
                ├── assemble_pptx.py                 # 空白版式纯图片满版 PPTX 组装器
                ├── package_delivery.py              # 纯标准库安全 .zip 交付打包器
                └── validate_skill.py                # 离线技能包与 Gemini Apps 规则校验器
```

---

## 致谢与来源溯源 / Acknowledgements & Provenance

### 特别感谢 / Special Thanks

衷心感谢 **[阿真Irene（`@irenerachel`）](https://github.com/irenerachel)**（公众号：`@阿真Irene`）原创并分享了优秀的 **[`visual-style-ppt-skill`](https://github.com/irenerachel/visual-style-ppt-skill)**（*「【Skill】视觉风格 PPT 生成工作流」*）！

本项目正是基于阿真Irene 的原版 Skill 理念与文档体系改造而来。原版最打动人、也是本适配版完整保留的核心设计包括：

- **视觉风格资产化（`Style Lock`）**：不追求堆砌可编辑文本框，而是把每页幻灯片视为高完成度视觉图片，将字体气质、配色比例、网格边框、页眉页脚与负面约束沉淀为可跨项目复用的风格文件，再用 PPTX 作为最终交付容器。
- **稳定完整的 SOP 工作流**：从任务分类、风格提炼/访谈、故事弧提纲（`outline.md`）与提示词生成（`prompts.md`），到**缩略图先行（Pass A → Pass B）**、逐页出图（一页一图）、定向返修留档，再到 `deck.pptx` 与 `.zip` 打包交付。
- **三套经典内置视觉风格**：`terminal-tech-magazine.md`（终端科技杂志风）、`impact-grid-editorial.md`（高冲击编辑网格风）、`french-editorial-commerce.md`（法式电商杂志风）。
- **克制且实用的创作原则**：风格隔离、无画布外边框、低信息密度、中文优先、不自动加日期，以及出图前与打包前的双确认门禁。

在此基础上，本适配版（`visual-style-ppt-gemini-nb3`）完成了面向 **Google Antigravity / Gemini CLI / Gemini Apps** 的跨平台规范化改造、生图模型迁移至 **`gemini-nano-banana-3`**、配套 4 个可执行 Python 脚本（生图 / 组装 PPTX / 安全打包 / 合规校验）、上游 14 项细节对齐修复，以及 103 项离线/模拟自动化测试与对抗式审查。

> **English Acknowledgements** — Sincere thanks to **[阿真Irene (`@irenerachel`)](https://github.com/irenerachel)** (WeChat Official Account: `@阿真Irene`) for creating and sharing **[`visual-style-ppt-skill`](https://github.com/irenerachel/visual-style-ppt-skill)** (*Style-driven Codex Skill for turning documents, articles, and visual references into image-first presentation decks*). This repository builds directly upon her original core ideas—treating visual style as a reusable `Style Lock` asset, image-first slides with PPTX as a delivery container, thumbnail-first two-pass workflow, style isolation, no outer borders, low text density, Chinese-first defaults, no automatic dates, and her three built-in style files (`terminal-tech-magazine.md`, `impact-grid-editorial.md`, `french-editorial-commerce.md`)—while adapting the package for **Google Antigravity**, **Gemini CLI**, **Gemini Apps Skills**, and **`gemini-nano-banana-3`**, adding executable Python scripts, documentation reconciliation, and automated verification.

### 上游来源与许可说明 / Upstream Source & License Transparency

- **原作者主页 / Original Author**：[阿真Irene (`https://github.com/irenerachel`)](https://github.com/irenerachel) · 公众号 `@阿真Irene`
- **上游仓库 / Upstream Repository**：`https://github.com/irenerachel/visual-style-ppt-skill`
- **基准提交 / Base Commit**：`71224618a2049dc47c3f32b01e1fff119dc03f45`（上游共 11 个纯文本文档，0 脚本，0 二进制文件）
- **许可说明 / License Status**：上游仓库**没有 `LICENSE` 文件**（GitHub `licenseInfo: null`）。本适配版**不声明、不虚构 MIT / Apache / BSD 或任何开源许可证**；保留原作者个人署名与来源溯源，相关权利与再分发约束以上游仓库条款为准。
- **No `LICENSE` file exists upstream (`licenseInfo: null`). Do NOT assume MIT/Apache/BSD licensing. Original author attribution is retained and upstream terms apply.**

---

## 模型迁移：`nano-banan-3` → `gemini-nano-banana-3`

### 拼写纠正与官方模型 ID

用户在原始需求中输入的 **`"nano-banan-3"`** 经核验为拼写笔误（Google 官方 API、SDK 与文档中均无任何记录）。官方正式版模型 ID 为：

- **`gemini-nano-banana-3`**（营销名 **Nano Banana 3**，**2026-12-08** 发布 GA，基于 Gemini 3.6 Flash 改编）
- **计费层级**：**仅限付费层级（Paid tier only — 无 Free tier）**
- **默认输出策略**：显式 `aspect_ratio="16:9"`（支持全部 14 档 NB3 比例）、`image_size="2K"`（`1K`/`2K`/`4K`/`8K`，**不支持 `512px`**）、显式 `mime_type="image/png"`（`opaque` 省略时默认 JPEG）、`background="opaque"`（`transparent` 需配 PNG）、`thinking_level="medium"`（`minimal`/`medium`/`high`，**禁用 `low`**）、`timeout_ms=300000`（300 秒；单位是**毫秒**）
- **Token 与定价参考**（图像输出 `$30/1M` tok；Batch 5 折）：`1K` 1,120 tok（`$0.0336`）、`2K` 1,680 tok（`$0.0504`）、`4K` 3,780 tok（精确 `$0.1134`，文档舍入 `$0.113`）、`8K` 11,340 tok（`$0.3402`）；输入 `$1.50/1M`，文本/思考 `$7.50/1M`。详见 [.agents/skills/visual-style-ppt-gemini-nb3/references/nano-banana-3-api.md](.agents/skills/visual-style-ppt-gemini-nb3/references/nano-banana-3-api.md)。
- **语义化负面约束**：NB3 不支持 `negative_prompt` 等参数；`generate_slides.py` 硬拦截 `20` 个禁用键（`15` 个核心禁用键如 `negative_prompt`/`seed`/`temperature`/`top_p`/`top_k`/`max_output_tokens` 等 + `5` 个旧版/Imagen 陷阱键），负向要求须写成提示词中的自然语义描述。

### 已停服、弃用、高成本或无效模型警告

| 模型 / 标识符 | 状态 | 说明与处理方式 |
| :--- | :--- | :--- |
| `nano-banan-3` / `nano-banana-3` | 无效 / 拼写错误 | 任何情况下均被 `generate_slides.py` 拒绝 |
| `gemini-nano-banana-3-layers`、`gemini-nano-banana-3-transparent` | 非官方（不存在） | 图层分解与透明背景是参数/提示词能力，不是独立模型 ID；一律拒绝 |
| `google/gemini-nano-banana-3`、`google/nano-banana-3` | 第三方聚合商路由 | OpenRouter / fal.ai / Replicate ID，切勿发往 Google 官方端点 |
| `imagen-*`（含 `imagen-4.0-*`、`imagen-3.0-generate-002`） | 已全部停服 | Gemini API 中已全面停服（`imagen-4.0-*` 于 `2026-08-17` 停服）→ 迁移至 `gemini-nano-banana-3` |
| `*-preview`（`gemini-3.1-flash-image-preview`、`gemini-3-pro-image-preview`、`gemini-2.5-flash-image-preview`、`gemini-2.0-flash-preview-image-generation`） | 已停服 | 分别于 `2026-06-25` / `2026-01-15` / `2025-11-14` 停服；一律拒绝 |
| `gemini-2.5-flash-image` | 旧版即将停服 | 将于 **`2027-03-15`** 停服（仅在显式 `--allow-legacy-model` 时发出警告放行） |
| `gemini-3.1-flash-image` | 已弃用（`2026-10-06`） | **图像 tok `2×`**（`$60/1M`；1K/2K 约 `2×`，4K 约 `1.33×`）→ 迁移至 `gemini-nano-banana-3` |
| `gemini-3-pro-image` | 旧工作室模型 | **图像 tok `4×`**（`$120/1M`；1K 约 `4×`，2K 约 `2.66×`，4K 约 `2.12×`；`1K/2K` `$0.134`/张、`4K` `$0.24`/张） |
| `BuiltinTools.GENERATE_IMAGE`（Antigravity Python SDK 默认） | **默认模型陷阱** | 默认指向 **`gemini-3.1-flash-lite-image`**（非 NB3！）；须显式覆盖为 `gemini-nano-banana-3` 或改调 `scripts/generate_slides.py` |

*注：上游文档中的旧版 `Image 2.5` / `Image2.5` / `image2.5` / `IMAGE2.5` 占位表述（共 80 处、4 种大小写变体：34 / 43 / 2 / 1）及 `terminal-tech-magazine.md` 页脚硬编码占位名已全部移除并迁移至 `gemini-nano-banana-3`。*

---

## 平台安装与使用指南 / Platform Install & Usage Guides

完整目录发现优先级与可选外部 `plugin.json` / `gemini-extension.json` 封装模板请参阅 [.agents/skills/visual-style-ppt-gemini-nb3/references/platform-setup.md](.agents/skills/visual-style-ppt-gemini-nb3/references/platform-setup.md)（切勿将包装文件放进 `.agents/skills/visual-style-ppt-gemini-nb3/` 内部）。

### 1. Google Antigravity（App / IDE / CLI `agy` / Remote）

- **安装**：
  - 项目级 / Remote 推荐：保留在仓库 `<repo>/.agents/skills/visual-style-ppt-gemini-nb3/`（Remote Agents 仅加载绑定仓库中的该目录或通过 `Plugins > Skills` 上传）。
  - 本机全局：复制到 `~/.gemini/config/skills/visual-style-ppt-gemini-nb3/`（优先级高于 `~/.agents/skills/`）。
  - 从本仓库一键安装到全局（macOS / Linux）：
    ```bash
    git clone --depth=1 https://github.com/Ericchu0521/visual-style-ppt-gemini-nb3.git /tmp/vs-ppt-nb3 && \
    mkdir -p ~/.gemini/config/skills && \
    rm -rf ~/.gemini/config/skills/visual-style-ppt-gemini-nb3 && \
    cp -R /tmp/vs-ppt-nb3/.agents/skills/visual-style-ppt-gemini-nb3 ~/.gemini/config/skills/ && \
    rm -rf /tmp/vs-ppt-nb3
    ```
- **生图执行**：个人 Google 账号内置 **`image-generator` 子代理**（底层已接入 Nano Banana 3）：无需配置 API key，使用独立滚动额度，内置结果核验与最多 `3` 次自动尝试。企业/Cloud 网络仅支持 **`global` 部署端点**。
- **SDK 警示**：若通过 Antigravity Python SDK 调用 `BuiltinTools.GENERATE_IMAGE`，请显式覆盖默认模型 `gemini-3.1-flash-lite-image`。

### 2. Gemini CLI（`@google/gemini-cli`）

- **账号变更通告（2026-06-18）**：个人账号（Free / Pro / Ultra）自 **2026 年 6 月 18 日**起访问 Gemini CLI 会返回 `410 Gone`，须迁移至 **Antigravity CLI (`agy`)**。Gemini CLI 仍适用于**付费 Gemini API Key** 与 **Gemini Code Assist Standard / Enterprise**。
- **加载**：放在 `.agents/skills/visual-style-ppt-gemini-nb3/` 或 `~/.agents/skills/visual-style-ppt-gemini-nb3/`，通过 `/skills list`、`/skills reload` 管理。
- **生图方式**：Gemini CLI 无内置生图工具，须搭配付费 `GEMINI_API_KEY` 调用 `scripts/generate_slides.py` 或 `gemini-api image` CLI。若以扩展封装，须在外部 `gemini-extension.json` 的 `settings[]` 中声明 `"envVar": "GEMINI_API_KEY"`（未声明的环境变量会被剥离）。

### 3. Gemini Apps Skills（Web 上传 `.zip`）

- 直接上传本项目构建的预打包压缩包：**[`dist/visual-style-ppt-gemini-nb3.zip`](dist/visual-style-ppt-gemini-nb3.zip)**（`162,563 B`；SHA-256：`39da1824e38c84209c904cfefb3a4b14f74c5c5da105a6c72a7ea347208baebf`）。
- 硬性合规约束：`SKILL.md` 位于 **ZIP 根目录**（无外层多余文件夹）、总体积 `≤ 100 MiB`、仅含白名单扩展名（36 种允许后缀，如 `.md`/`.py`/`.txt` 等），零 `__pycache__`/`.pyc`/`.DS_Store`/`.ts`/`.sql`/`Makefile`/嵌套 `.zip`/音频/视频/`.raw`/旧版 `.doc`/`.xls`/`.ppt`。
- 启用后在聊天中通过 `/`（后续支持 `@` 与多技能叠加）触发。

### 4. Direct Python、`gemini-api image` CLI 与 Vertex AI（Gemini Platform）

- **安装可选依赖**（推荐在隔离虚拟环境中安装；`generate_slides.py --dry-run`、`package_delivery.py` 与 `validate_skill.py` 为纯标准库，`assemble_pptx.py --dry-run` 需 `Pillow`、无需 `python-pptx`）：
  ```bash
  pip install -r .agents/skills/visual-style-ppt-gemini-nb3/requirements.txt
  # 含 google-genai>=3.8.0（建议 >=3.12.0，要求 Python 3.11+）、python-pptx、Pillow>=12.3.0（修复 CVE-2026-54058）、PyYAML
  # 切勿安装已于 2025-11-30 弃用的 google-generativeai！
  ```
- **认证环境变量优先级陷阱**：
  - **`google-genai` / `@google/genai` SDK**：若同时设置 `GOOGLE_API_KEY` 与 `GEMINI_API_KEY`，**`GOOGLE_API_KEY` 优先覆盖 `GEMINI_API_KEY`**。
  - **`gemini-api` 独立 CLI**（`google-gemini/gemini-api-cli`，不同于 `@google/gemini-cli`）：**仅读取 `GEMINI_API_KEY`**（忽略 `GOOGLE_API_KEY`！）。可用 `gemini-api whoami` 排查。
  - **`401` / `403` 排查**：AI Studio 新建 auth key 可能需等待**约 1 分钟**才生效（脚本遇 `401` 会快速失败返回退出码 `3` 并提示等待约 1 分钟后重试）；**`403`**（退出码 `3`）通常表示 Free 层级、未绑定付费账单或无限制旧 key。
- **`gemini-api image` CLI 示例**：
  ```bash
  export GEMINI_API_KEY="your-paid-tier-key"
  gemini-api image "16:9 终端科技杂志风格封面，主标题「AI 战略规划」，无外边框" \
    --model gemini-nano-banana-3 --aspect-ratio 16:9 --image-size 2K \
    --output-mime-type image/png --thinking-level medium --out ./images/slide-01.png
  ```
- **Vertex AI / Gemini Platform（企业 ADC）**：必须传入 `--enterprise --project "$GOOGLE_CLOUD_PROJECT" --location global`（仅支持 `global`，区域端点返回 `400`/`404`；脚本使用 Interactions API **`v1beta1`**，严禁传裸 `v1beta`）。

---

## 脚本 CLI 参考 / Script CLI Reference

> **重要提示**：运行任何脚本前均须前置 **`PYTHONDONTWRITEBYTECODE=1`**，避免在 `.agents/skills/visual-style-ppt-gemini-nb3/` 内生成 `__pycache__`/`.pyc`（会违反 Gemini Apps Skills 打包规范）。

### 1. `scripts/generate_slides.py`（Interactions API `v1beta` / Vertex `v1beta1`）

- **退出码**：`0` 成功（含 `--dry-run`）、`1` 运行/API/依赖错误（`400`/`402`/`404`、安全拦截、重试耗尽）、`2` 参数/校验错误、`3` 认证/缺少密钥/权限错误（`401`/`403`）。
- **已核验参数与默认值（与 `--help` 一致）**：
  - 输入（互斥）：`--prompt TEXT` | `--prompt-file PATH` | `--manifest PATH`（JSON 列表或 `{"defaults", "slides"}`）
  - 输出：`--out PATH`（单任务） | `--out-dir DIR`（默认 `./images`）
  - 模型与参数：`--model ID`（默认 `gemini-nano-banana-3`）、`--allow-legacy-model`、`--aspect-ratio RATIO`（默认 `16:9`；`upscale`/硬蒙版自动省略）、`--image-size SIZE`（`1K`/`2K`/`4K`/`8K`，默认 `2K`）、`--mime-type MIME`（`image/png`/`image/jpeg`，默认 `image/png`）、`--background BG`（`auto`/`opaque`/`transparent`，默认 `opaque`）、`--thinking-level LVL`（`minimal`/`medium`/`high`，默认 `medium`）、`--task TASK`（`upscale` | `svg_layering`）
  - 参考图、修订与工具：`--ref PATH`（可重复，最多 `14` 张）、`--base-image PATH` + `--mask PATH`（无损二值 PNG，无 Alpha 通道）、`--previous-interaction-id ID`（需 `store=True`）、`--search`、`--search-types web_search,image_search`、`--no-store`、`--clean-alpha`
  - 企业与网络：`--enterprise`、`--project ID`、`--location global`、`--timeout-ms INT`（`>=1000`，默认 `300000`）、`--max-retries INT`（默认 `3`）
  - 日志与预览：`--log PATH`（manifest 模式默认 `<out-dir>/generation-log.json`）、`--batch-estimate`（在 `--dry-run` 中输出 5 折 Batch 预估）、`--dry-run`（纯标准库，无需 SDK 或密钥）
- **`generation-log.json` 与 Search Grounding ToS**：
  - `file_sha256`：单文件输出为 64 位 hex `str`；多文件输出（如 `task="svg_layering"`）为 `dict[path, sha256]`。不含任何 API 密钥。
  - `google_search_result` 位于 `interaction.steps[]` **顶层**（与 `model_output` 同级，不在 `model_output.content[]` 内）；启用 Image Search 并返回 `search_suggestions`（或 `rendered_content` 回退字段）时，脚本将其原子写入 `<stem>-search-suggestions.html` 伴随文件并写入日志以符合 Google ToS。

```bash
# 离线校验 + 像素尺寸 + 费用预估（含 Batch 5 折）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "深色科技杂志风 16:9 封面，主标题「AI 战略规划」，无外边框" \
  --aspect-ratio 16:9 --image-size 2K --mime-type image/png \
  --background opaque --thinking-level medium --timeout-ms 300000 \
  --out outputs/2026-12-29-demo/images/slide-01.png --batch-estimate --dry-run
```

### 2. `scripts/assemble_pptx.py`（纯图片满版 PPTX 组装器）

- **退出码**：`0` 成功（含 `--dry-run`）、`1` 运行/IO/缺失依赖错误、`2` 校验/用法错误（空目录、损坏图片、比例/命名冲突）。
- **已核验参数**：`--images-dir DIR` | `--images PATH [PATH ...]`（二选一必填）、`--out PATH`（默认 `./deck.pptx`）、`--aspect-ratio RATIO`（默认 `auto`，或 `W:H`，如 `16:9` → `13.333 × 7.5 in`、`4:3` → `10.0 × 7.5 in`）、`--allow-mixed-ratios`（允许 `>2%` 偏差并居中留边适配）、`--strict-naming`（强制 `^slide-[0-9]+\.(png|jpg|jpeg|webp)$` 且禁重号）、`--dry-run`（需 Pillow，无需 `python-pptx`）。严格采用空白版式 `slide_layouts[6]`，零文本框/形状/叠层。

### 3. `scripts/package_delivery.py`（纯标准库安全交付 `.zip` 打包器）

- **退出码**：`0` 成功、`1` 运行/IO/ZIP 完整性错误、`2` 校验/安全/用法错误。
- **已核验参数**：`--project-dir DIR`（必填）、`--out PATH`（默认 `<project-dir>/<name>.zip`）、`--copy-to DIR`（可选，**复制**副本到已存在目录，绝不移动）、`--include-versions`（包含 `versions/`，默认排除）、`--require-pptx`（模式 B/C 校验 `deck.pptx` 存在且非空）、`--dry-run`。
- **用户交付 `.zip` 规则 vs Gemini Apps 技能 `.zip` 规则**：
  - **用户幻灯片交付 `.zip`（本脚本）**：放行 `images/slide-<N>.(png|jpg|jpeg|webp|svg)`、`-preview.(png|jpg|jpeg|webp)` 与 `-layer-<K>.(png|jpg|jpeg|webp|svg)` 伴随文件，以及匹配 `SLIDE_SEARCH_SUGGESTIONS_RE` / `ROOT_THUMBNAIL_SEARCH_SUGGESTIONS_RE` 的 Google Image Search ToS 伴随文件（`images/slide-<N>*-search-suggestions.html`、`images/thumbnail-board*-search-suggestions.html` 与根目录 `thumbnail-board*-search-suggestions.html`）；**仍严格排除**任意其他 `.html`、无关的 `*-search-suggestions.html`、`manifest.json`、嵌套 `.zip`、`__pycache__`/`.pyc`/`.DS_Store`，并拒绝任何逃逸项目根目录或损坏的符号链接，以及通过 `--out` / `--copy-to` 覆盖项目内非自身归档文件（含 `--out` 在外部时 `--copy-to <proj>` 试图覆盖的无关根 `*.zip`）。
  - **Gemini Apps 技能 `.zip`（`dist/visual-style-ppt-gemini-nb3.zip`）**：规则更严格——`SKILL.md` 必须位于 ZIP 根目录、`≤ 100 MiB`、严格 36 种允许后缀白名单，禁止 `__pycache__`/`.pyc`/`.ts`/`.sql`/`Makefile`/嵌套 `.zip`/音频/视频/`.raw`/旧版 `.doc`/`.xls`/`.ppt`。

### 4. `scripts/validate_skill.py`（离线技能包与 Gemini Apps 合规校验器）

- **退出码**：`0` 通过（允许警告）、`1` 发现校验错误、`2` CLI 参数错误。
- **已核验参数**：`--skill-dir DIR`（默认 `.agents/skills/visual-style-ppt-gemini-nb3`）、`--check-gemini-apps`（强制 `≤ 100 MiB`、36 后缀白名单与禁目录/禁文件检查）、`--json`（输出结构化 JSON 报告）。纯标准库运行，若安装可选 `PyYAML` 则启用完整 YAML 解析核验。

```bash
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/validate_skill.py \
  --skill-dir .agents/skills/visual-style-ppt-gemini-nb3 --check-gemini-apps --json
```

---

## 变更记录 / Upstream Defect Changelog

下表记录针对上游提交 `71224618a2049dc47c3f32b01e1fff119dc03f45` 已定位并修复的全部 **14 项**原始缺陷与矛盾（对应 `PROJECT.md` § Upstream Defect Reconciliation Checklist）：

| # | 上游缺陷 / 矛盾（Upstream Defect） | 修复方案与现状（Resolution） |
| :--- | :--- | :--- |
| #1 | `references/output-package.md` 原第 89–90 行存在重复说明行 | 已去重并重写为清晰统一的交付规范与必需/条件文件矩阵 |
| #2 | 文案密度规则冲突（多处混用 `≤2–3`、`2–4`、`3–5`、`≤5`） | 已在 `SKILL.md`、`workflow.md`、`page-types.md` 及 3 套风格中统一：默认内页 `≤2–3` 短要点，结构化列表页型设明确上限（如清单 `4–6`、流程/时间线 `3–5` 最多 `6`） |
| #3 | `workflow.md` 与 `output-package.md` 缺失两阶段缩略图先行（Pass A）流程 | 已在 `SKILL.md`、`workflow.md`、`output-package.md`、`revision-workflow.md` 全链路同步 Pass A `thumbnail-board.png`（4/6/9/16 格）→ Pass B 逐页生图 |
| #4 | 全局禁画 Logo 规则与 `french-editorial-commerce.md` 品牌字标要求冲突 | 默认全局**关闭**模型绘制 Logo/字标/水印（预留干净角落供后期固定叠加）；`french-editorial-commerce.md` 改为显式 opt-in 并提示跨页漂移风险 |
| #5 | 原 `SKILL.md:12` 缺 `PIL` 说明且与“裁切（crop）”/脚本组装边界自相矛盾 | 已明确禁止用 HTML/CSS/SVG/canvas/`Pillow` 绘页，同时界定允许的非绘页工具：`Pillow` 只读校验、异常拼图无损裁切（次选兜底）、`python-pptx` 满版容器与 `zipfile` 打包 |
| #6 | 上游未指定官方模型 ID，且混用旧版 `Image 2.5` / `Image2.5` / `image2.5` / `IMAGE2.5` 占位表述（4 种大小写变体，共 80 处：34 / 43 / 2 / 1） | 已全部替换为官方 GA **`gemini-nano-banana-3`**，提供完整 `references/nano-banana-3-api.md` 与可执行 `scripts/generate_slides.py`，并显式辨析 `"nano-banan-3"` 拼写错误 |
| #7 | 3 套 `styles/*.md` 与 `style-interview.md` 模板结构漂移、缺少外边框禁令 | 已统一为规范 11 节 schema（`Style Lock` → `质量检查`），全部补齐无外画布边框、页眉编号例外、语言与日期规则及语义化负面约束 |
| #8 | `terminal-tech-magazine.md` 原第 35 行页脚硬编码旧模型名占位符 | 已彻底移除页脚硬编码模型名，并禁止模型在幻灯片页脚绘制模型名称 |
| #9 | 上游混杂旧版外部平台术语与旧式代理清单（`agents/` 下 retired 清单） | 已迁移为纯粹的 `agentskills.io` 6 键 frontmatter（`SKILL.md`），清除平台锁定术语，提供 Antigravity / Gemini CLI / Gemini Apps 跨平台指南与可选外部封装模板 |
| #10 | 原 `output-package.md:80` 引用了未定义的“普通 presentations workflow” | 已替换为明确可执行的替代路径：直连 API 下显式 `task="svg_layering"`（分层 SVG + PNG 预览），或改用独立原生可编辑演示工具（如 Google Slides / PowerPoint） |
| #11 | 各文档可选画幅比例列表不一致 | 已统一高亮 6 档 PPT/社媒常用预设（`16:9`、`4:3`、`1:1`、`4:5`、`3:4`、`9:16`），并在文档与脚本中完整支持全部 14 档官方 NB3 比例 |
| #12 | 最终 `.zip` 确认门（Gate 2）缺失与 Gate 1 对等的“显式跳过确认”说明 | 已统一 Gate 1 与 Gate 2 的显式跳过语义；跳过图片确认直接打包时必须在交付说明中标注“未经人工逐页复核” |
| #13 | `.zip` 双位置歧义、macOS 专属下载路径、`style-used.md`/`revision-log.md` 条件不一致及 `revision-workflow.md` 目录树缺漏 | 已固定唯一主归档路径 `outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip`、跨平台可选 `--copy-to`（复制非移动）、统一条件文件矩阵并同步目录树与 `SLIDE_SEARCH_SUGGESTIONS_RE` / `ROOT_THUMBNAIL_SEARCH_SUGGESTIONS_RE` 伴随文件规则 |
| #14 | `terminal-tech-magazine.md` 原第 109–111 行硬编码示例日期、上游缺 `LICENSE`、像素字号与相对字号表述混用 | 已移除硬编码示例日期（改占位符 `<YYYY年M月D日>`/`<YYYY-MM-DD>`），明确声明上游无 `LICENSE` 文件（不虚构 MIT），并将排版字号统一为跨 `1K`–`8K` 自适应的相对比例标尺 |

---

## 验证状态说明（诚实声明）/ Honest Verification Status

**中文声明**：
- 本构建沙盒环境**未配置** `GEMINI_API_KEY` / `GOOGLE_API_KEY`，因此**未执行任何**付费 `gemini-nano-banana-3` 实时 API 调用；仓库中**不包含**示例生成图片，也**不包含**任何真实线上调用结果。
- 当前验证基于：
  1. 离线 `--dry-run`（`generate_slides.py`、`assemble_pptx.py`、`package_delivery.py` 纯标准库/Pillow 校验与费用估算）；
  2. `validate_skill.py --check-gemini-apps --json`（技能目录与 `dist/visual-style-ppt-gemini-nb3.zip` 解压回环 SHA-256 及合规校验）；
  3. 隔离临时 `uv venv` 中使用真实 `PyYAML`、`python-pptx`、`Pillow` 进行的构建与边界测试；
  4. 隔离模拟 `google.genai` SDK 子进程进行的 API 契约、重试/错误码、硬蒙版与 Search Grounding 逻辑测试。
- M3 交付物已完成上述离线/模拟核验，**尚未宣称最终端到端全量通过（Final 独立全量验收与对抗式审查将在后续收尾阶段完成）**。首次用于生产环境前，请在具备付费账单的环境中先以小规模单页联调验证。

**English Disclosure**:
- **No live paid `gemini-nano-banana-3` API calls** were executed in this sandbox (no `GEMINI_API_KEY` / `GOOGLE_API_KEY` is configured here). No generated sample images are included, and no live remote results are claimed.
- Verification performed so far relies strictly on:
  1. Offline `--dry-run` runs (`generate_slides.py`, `assemble_pptx.py`, `package_delivery.py`);
  2. `validate_skill.py --check-gemini-apps --json` against both the live skill directory and a round-trip extraction of `dist/visual-style-ppt-gemini-nb3.zip` (with byte-for-byte SHA-256 verification of all 16 files);
  3. Isolated temporary `uv venv` runs with real `PyYAML`, `python-pptx`, and `Pillow`;
  4. Isolated mocked `google.genai` SDK subprocess tests.
- M3 artifacts are verified offline/mocked and ready for the independent Final verification and adversarial audit wave (this README does **not** claim final full E2E pass yet). Run a small paid-tier smoke test before production use.

---

## 常见调用示例 / Quick Invocation Examples

- `"调用终端风格，把这篇文章做成 8 页 16:9 图片版 PPT"`
- `"用 CodeBuddy 那种风格，把这个文档做成 PPT"` *（`CodeBuddy` 仅作 `terminal-tech-magazine` 历史视觉风格昵称，非平台依赖）*
- `"提炼这张参考图的风格，保存成一个可复用风格"`
- `"列出现在可用的 PPT 风格"`
- `"先给我 outline.md 和 prompts.md，我确认后再用 gemini-nano-banana-3 生成"`
- `"先跑 generate_slides.py --dry-run 校验 prompt、像素尺寸和费用预估，不要调用付费 API"`
