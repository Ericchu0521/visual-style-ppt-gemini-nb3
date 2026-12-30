# 跨平台安装、环境配置与可选封装模板

本 Skill 采用单一真源的 `agentskills.io` 开放规范结构，目录位于 `.agents/skills/visual-style-ppt-gemini-nb3/`，同时适配 **Google Antigravity**、**Gemini CLI**、**Gemini Apps Skills** 以及独立 **`gemini-api` CLI / Python 直连模式**。

---

## 1. 跨平台目录发现与优先级矩阵

| 平台 | 工作区路径 | 全局 / 用户路径 | 优先级与关键约束 |
| :--- | :--- | :--- | :--- |
| **Google Antigravity App / IDE** | `<repo>/.agents/skills/<name>/SKILL.md`（兼容 `.agent/`、`_agents/`、`_agent/`；向上回溯至 `.git` / 非共置 `.jj` 根；仅扫 `skills/` 下 1 层） | `~/.gemini/config/skills/<name>/`（**高于** `~/.agents/skills/<name>/`）；插件 `~/.gemini/config/plugins/<plugin>/skills/` | **不读取** `~/.gemini/antigravity-cli/skills/` 或 `~/.gemini/skills/`。更深路径需用 `skills.json` 声明。 |
| **Google Antigravity CLI (`agy`)** | 同 App / IDE | 同 App / IDE，额外读取 `~/.gemini/antigravity-cli/skills/` 与 `~/.gemini/skills/` | 工作区层次目录优先于 `skills.json`，其次全局目录（`~/.gemini/config/` > `~/.agents/skills/`），再其次内置与全局 JSON。 |
| **Google Antigravity Remote Agents** | **仅限**提交到绑定仓库的 `<repo>/.agents/skills/<name>/SKILL.md`，或通过 `Plugins > Skills` 上传 | 不加载本机全局技能 | 适合将 `.agents/skills/visual-style-ppt-gemini-nb3/` 直接纳入项目仓库。 |
| **Gemini CLI (`@google/gemini-cli`)** | `.agents/skills/<name>/` > `.gemini/skills/<name>/` | `~/.agents/skills/<name>/` > `~/.gemini/skills/<name>/` | 层级：内置 → 扩展 → 用户 → 工作区；同层内 `.agents/skills/` 优先。**无内置生图工具**，须调用 `scripts/generate_slides.py` 或 `gemini-api image`。 |
| **Gemini Apps Skills** | Web 上传 `.zip` 或文件夹（`SKILL.md` 位于**压缩包根目录**） | 账号级启用（`/` 触发，后续 `@`，可叠加） | 总大小 `≤ 100 MB`；严格白名单后缀（见 § 5）。 |

---

## 2. 平台 1：Google Antigravity（App / IDE / CLI `agy` / Remote）

1. **安装**：将 `visual-style-ppt-gemini-nb3/` 放入仓库 `<repo>/.agents/skills/visual-style-ppt-gemini-nb3/`（团队共享与 Remote 推荐），或本机 `~/.gemini/config/skills/visual-style-ppt-gemini-nb3/`。
2. **个人 Google 账号内置生图**：App / IDE / CLI 均内置 **`image-generator` 子代理**，底层已接入 **Nano Banana 3**（2026-12-08 推出）：
   - 无需配置 `GEMINI_API_KEY`。
   - 使用独立滚动额度（不计入 AI Credits 超额）。
   - 内置结果核验与最多 `3` 次自动尝试，图片保存至对话 artifact 目录并返回路径。
3. **企业 / Cloud / PAYG 网络约束**：仅支持 **`global` 部署端点**。
4. **CRITICAL SDK 警告**：若使用 Google Antigravity Python SDK，其 `BuiltinTools.GENERATE_IMAGE` 默认模型是 **`gemini-3.1-flash-lite-image`**（并非 `gemini-nano-banana-3`！）。如需 NB3 质量与独占功能，须显式覆盖为 `ModelTarget(name="gemini-nano-banana-3", types=[ModelType.IMAGE], endpoint=...)`（具体导入路径请以所用 SDK 版本文档为准），或直接调用本 Skill 的 [scripts/generate_slides.py](../scripts/generate_slides.py)（基于 `google-genai >= 3.8.0`）。
5. **伴随规则预算提示**：若在项目内另建 `AGENTS.md` / `GEMINI.md` / `.agents/rules/*.md`，单文件上限 `24,000 bytes`，汇总上限 `20,000 tokens`；`globs` 以 `*` 开头时须加引号（如 `globs: "*.py, *_test.py"`）。
6. **旧版 workflows 说明**：旧版 workflows 已逐步弃用，Antigravity App 提供 `/migrate-workflows` 迁移为标准技能。

---

## 3. 平台 2：Gemini CLI（`@google/gemini-cli`）

> **重要变更通告（2026-06-18）**：个人账号（Free / Pro / Ultra）在 **2026 年 6 月 18 日**起访问 Gemini CLI 会返回 `410 Gone`，个人用户须迁移至 **Antigravity CLI (`agy`)**。Gemini CLI 目前仍适用于**付费 Gemini API Key** 与 **Gemini Code Assist Standard / Enterprise** 账号。

常用技能命令：

```text
/skills list [all] [nodesc]
/skills link <path> [--scope user|workspace]
/skills enable <name>
/skills disable <name>
/skills reload
```

- 触发技能时，`activate_skill` 会要求用户交互确认授权。
- 因 Gemini CLI 不提供原生 `generate_image` 工具，请配合付费 `GEMINI_API_KEY` 运行 [scripts/generate_slides.py](../scripts/generate_slides.py) 或安装独立 `gemini-api` CLI（见 § 4）。

---

## 4. 平台 3：`gemini-api` 独立 CLI

`google-gemini/gemini-api-cli` 是无状态原生命令行工具（**与交互式 `@google/gemini-cli` 不同**），其 `image` 子命令默认模型已指向 **`gemini-nano-banana-3`**：

```bash
# macOS / Linux 安装（可通过 GEMINI_VERSION=<tag> 固定版本）
curl -fsSL https://raw.githubusercontent.com/google-gemini/gemini-api-cli/main/scripts/install.sh | bash

export GEMINI_API_KEY="your-paid-tier-key"   # 注意：会忽略 GOOGLE_API_KEY！
gemini-api whoami                             # 核查当前生效的计费凭据来源

gemini-api image "16:9 终端科技杂志风格封面，主标题「AI 战略规划」，无外边框" \
  --model gemini-nano-banana-3 \
  --aspect-ratio 16:9 \
  --image-size 2K \
  --output-mime-type image/png \
  --thinking-level medium \
  --out ./images/slide-01.png
```

- 工作站登录：`gemini-api configure --api-key "..."`（无桌面钥匙串的 Linux 环境可加 `--no-keyring` 或设置 `GEMINI_NO_KEYRING=true`）。
- 环境变量计费防踩坑：导出的 `GEMINI_API_KEY` 会覆盖钥匙串与 `~/.config/gemini-api/config.yaml`；且 SDK（`generate_slides.py`）在同时存在 `GOOGLE_API_KEY` 与 `GEMINI_API_KEY` 时优先 `GOOGLE_API_KEY`，与 `gemini-api` 行为相反。
- 退出码：`0` 成功、`1` 运行/API 错误、`2` 用法/参数错误、`3` 认证错误。

---

## 5. 平台 4：Gemini Apps Skills（Gems → Skills 过渡）

Google 自 **2026 年 11 月**（个人 18+ 账号）与 **2027 年**（工作/学校账号）起推动 Gems 向 **Skills** 过渡，支持上传符合以下规则的 `.zip` 压缩包（通过 `/` 触发，后续支持 `@` 与多技能叠加）：

- **根目录要求**：`SKILL.md` 必须直接位于 `.zip` 根目录（不可多套一层外层目录）。
- **体积上限**：总计 **`≤ 100 MB`**。
- **元数据限制**：`name` 为小写 kebab-case（`≤ 64` 字符，与文件夹一致），`description` **`≤ 1,024` 字符**，`compatibility` **`≤ 500` 字符**。
- **允许扩展名**：`.md`、`.markdown`、`.txt`、`.pdf`、`.docx`、`.pptx`、`.xlsx`、`.csv`、`.jpg`、`.png`、`.svg`、`.gif`、`.webp`、`.heic`、`.ico`、`.tif`、`.py`、`.sh`、`.ipynb`、`.js`、`.css`、`.html`、`.htm`、`.json`、`.toml`、`.xml`、`.yaml`、`.yml`、`.env`、`.rtf`、`.tex`、`.log`、`.rst`、`.odt`、`.ods`、`.odp`。（*安全提示*：虽允许 `.env` 后缀，但**切勿**将包含真实 `GEMINI_API_KEY` 或任何密钥的 `.env` 打包上传至 Skill `.zip` 或提交至仓库。）
- **禁止上传（会导致失败）**：`Makefile`、`__pycache__/`、`.pyc`、可执行二进制、`.ts`、`.sql`、嵌套 `.zip`、旧版 `.doc`/`.xls`/`.ppt`、`.raw`、音频、视频。

因此，运行本仓库任何 Python 脚本验证时均须加 **`PYTHONDONTWRITEBYTECODE=1`**，并在打包前用 [scripts/validate_skill.py](../scripts/validate_skill.py) 体检：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/validate_skill.py \
  --skill-dir .agents/skills/visual-style-ppt-gemini-nb3 \
  --check-gemini-apps \
  --json
```

---

## 6. 可选外部封装模板（切勿放入 `.agents/skills/visual-style-ppt-gemini-nb3/` 内部！）

如需以插件或扩展形式分发，请在技能目录**外部**创建以下包装文件，切勿将其直接写入 `.agents/skills/visual-style-ppt-gemini-nb3/`（否则会破坏纯技能目录规范）。

### A. 可选 Antigravity Plugin 封装

```text
visual-style-ppt-gemini-nb3-plugin/
├── plugin.json
├── hooks.json           # 可选：必须位于插件根目录（不可放进 hooks/hooks.json！）
├── rules/
│   └── AGENTS.md        # 可选
└── skills/
    └── visual-style-ppt-gemini-nb3/
        └── SKILL.md     # 复制或链接规范技能目录
```

```json
{
  "name": "visual-style-ppt-gemini-nb3",
  "displayName": "视觉风格 PPT",
  "version": "2.0.0",
  "description": "Style-driven PPT skill powered by gemini-nano-banana-3 for image-first slide generation and image-only PPTX assembly.",
  "suggestedPrompts": [
    "调用终端科技风格，把这篇文章做成 8 页 16:9 图片版 PPT",
    "提炼这张参考图的风格，保存成可复用 PPT 风格文件",
    "列出现在可用的 PPT 风格"
  ],
  "author": {
    "name": "Adapted from irenerachel/visual-style-ppt-skill"
  },
  "repository": {
    "type": "git",
    "url": "https://github.com/irenerachel/visual-style-ppt-skill"
  },
  "keywords": ["ppt", "presentation", "visual-style", "gemini-nano-banana-3", "slides"]
}
```

> **关键陷阱**：原生 Antigravity 插件不执行子目录钩子暂存，若包含生命周期钩子，**必须将 `hooks.json` 放在插件根目录**（放在 `hooks/hooks.json` 会被静默忽略）。此外，`plugin.json` 中**不要**虚构 `"license": "MIT"`（上游仓库无 LICENSE 文件）。启停状态由 `config.json` 的 `plugins.<dir>.enabled` 控制。

### B. 可选 Gemini CLI Extension 封装（付费 API / Code Assist Standard & Enterprise）

```text
visual-style-ppt-gemini-nb3/
├── gemini-extension.json
├── GEMINI.md            # 可选扩展上下文
└── skills/
    └── visual-style-ppt-gemini-nb3/
        └── SKILL.md
```

```json
{
  "name": "visual-style-ppt-gemini-nb3",
  "version": "2.0.0",
  "description": "Style-driven PPT skill using gemini-nano-banana-3 for image-first slides and image-only PPTX assembly.",
  "contextFileName": "GEMINI.md",
  "settings": [
    {
      "name": "Gemini API Key",
      "description": "Paid-tier GEMINI_API_KEY for gemini-nano-banana-3 image generation via scripts/generate_slides.py.",
      "envVar": "GEMINI_API_KEY",
      "sensitive": true
    }
  ]
}
```

> **目录匹配与环境变量消毒陷阱**：Gemini CLI 要求 `gemini-extension.json` 的 `"name"` 字段（仅小写字母、数字、短横线）必须与扩展目录名**完全一致**（如上例目录名与 `"name"` 均为 `visual-style-ppt-gemini-nb3`）。此外，Gemini CLI 会剥离未声明的 shell 环境变量（仅保留 `HOME`/`PATH`/`TMPDIR` 等基础变量）。若脚本需读取 `GEMINI_API_KEY`，**必须**在 `gemini-extension.json` 的 `settings[]` 中声明 `"envVar": "GEMINI_API_KEY"`。（注：`name`/`description`/`sensitive` 等子字段请以最新 Gemini CLI 官方文档为准。）扩展策略（`policies/*.toml`）运行在 tier 2，不能授予 `allow`/`yolo`。

---

## 7. 从上游元数据迁移对照

| 上游 retired 代理元数据字段（`agents/` 下旧清单） | Gemini / Antigravity / `agentskills.io` 映射 |
| :--- | :--- |
| `interface.display_name`（`"视觉风格 PPT"`） | `SKILL.md` 标题 + 可选 `plugin.json` `displayName`；规范标识 `name: visual-style-ppt-gemini-nb3` |
| `interface.short_description`（原指向旧图像模型占位名） | `SKILL.md` frontmatter `description`（双语触发描述，`≤ 1,024` 字符，已更新为 `gemini-nano-banana-3`） |
| `interface.default_prompt`（原使用旧 `$` 前缀调用与旧模型） | 可选 `plugin.json` `suggestedPrompts` 与自然语言 / `/visual-style-ppt-gemini-nb3` 调用（改用 `gemini-nano-banana-3`） |
| `policy.allow_implicit_invocation: true` | `agentskills.io` 默认语义发现与触发（不在 `SKILL.md` 顶层添加非标准键） |

---

## 8. 适用与不适用场景、使用示例与维护规范

### 定位与核心声明

把视觉风格当成可复用资产。它不追求可编辑 PPT 排版，而是把每页幻灯片视为一张高完成度视觉图片，再用 PPTX 作为最终交付容器。**PPTX 是交付容器，不是可编辑排版源文件；真正的视觉结果以逐页图片为准。**

### 适用场景

- 文章 / Markdown / 文档转图片版 PPT
- 从截图 / 参考图 / 网页 / 已有 deck 提炼风格并维护风格库
- 小红书信息图、文章配图、视觉化报告页等风格统一的页面资产

### 不适用场景

1. 需要高度可编辑的 PPT 源文件（每个文本框、图表和形状都要可单独修改；如确需可编辑矢量图层，可显式评估 `task="svg_layering"` 或改用原生可编辑演示文稿工具）。
2. 需要严格品牌 Logo 复现，并要求模型在每页图片中稳定绘制相同 Logo（推荐后期用固定资产叠加）。
3. 需要大量表格、长段落、报告正文堆叠在单页里。
4. 需要自动加入今天日期、导出时间或时间戳，但来源没有明确要求。

### 常见调用示例

- `调用终端风格，把这篇文章做成 8 页 PPT`
- `用 CodeBuddy 那种科技杂志风格，把这个 Markdown 做成图片版 PPT，16:9` *（注：`CodeBuddy` 仅作为 `terminal-tech-magazine` 历史视觉风格昵称，非平台依赖。）*
- `提炼这张图的风格，保存成一个可复用 PPT 风格`
- `列出现在可用的 PPT 风格`
- `用保存的 terminal-tech-magazine 风格，先给我 outline 和 prompts，我确认后再生成图片`

### 新增自定义风格与维护规范

- 在 `styles/` 下新建 kebab-case Markdown 文件（例如 `styles/{kebab-case-name}.md`，如自定义品牌汇报风格），遵循 [style-interview.md](./style-interview.md) 的统一规范模板。
- **只新增 `styles/*.md`，不要为了改风格重写 `SKILL.md`。**
- 避免写入一次性项目内容，确保风格可跨项目复用。
- 图片统一采用 `images/slide-01.png` 两位补零命名（`≥100` 页扩为 `%03d`）；文档名保持稳定（`outline.md`、`prompts.md`、`style-used.md`、`thumbnail-board.png`、`deck.pptx`、`revision-log.md`、`generation-log.json`、主 `.zip`）。每个项目独立输出目录，避免图片混淆。
- 修改工作流时同步更新 `SKILL.md` 与 `references/`，并运行 `validate_skill.py --check-gemini-apps`。

---

## 9. 上游来源、版权声明与沙盒验证边界

- **上游来源**：`https://github.com/irenerachel/visual-style-ppt-skill` @ commit `71224618a2049dc47c3f32b01e1fff119dc03f45`
- **版权说明**：上游仓库**没有 `LICENSE` 文件**（`licenseInfo: null`），按个人 Skill 仓库维护。本适配版保留原作者署名与溯源信息，**绝不虚构 MIT / Apache 等开源协议**；如后续公开分发，建议上游先行补充正式开源协议。
- **当前环境验证边界（`2026-12-28` 构建环境验证快照，非最低运行要求）**：检查时该沙盒预装 `python3 3.12.16`、`Pillow 13.0.0`、`uv 0.13.9`、`node v22.23.5`、`gh 2.103.3`、`git 2.56.1`、`jq 1.7`；**未安装** `gemini`、`agy`、`pdftoppm`、`libreoffice`、`gs`、`magick`、`ffmpeg`、`google-genai`、`python-pptx`、`PyYAML`，且**未设置** `GEMINI_API_KEY` / `GOOGLE_API_KEY`。因此本地已完成离线校验与打包测试（`generate_slides.py` / `assemble_pptx.py` / `package_delivery.py` 的 `--dry-run` 模式，以及 `validate_skill.py`——后者无 `--dry-run` 开关），但**未执行付费 `gemini-nano-banana-3` 实时生图 API 调用**。首次生产调用前请自备付费密钥与依赖并执行小规模联调。
