# `gemini-nano-banana-3` 官方 API、SDK、CLI 与参数规范

> 本文件为 `visual-style-ppt-gemini-nb3` 的单一权威模型参考文档，信息基于 `2026-12-28` 检索核验的 Google AI Studio 与 Google Cloud 官方文档。所有参数、限制、价格与陷阱均与 [scripts/generate_slides.py](../scripts/generate_slides.py) 严格对齐。

---

## 1. 适用范围

本 Skill 强制使用官方正式版 **`gemini-nano-banana-3`**（Nano Banana 3）生成所有幻灯片图片、缩略图板与配图。推荐在新建脚本与自动化流程中统一采用 **Interactions API (`v1beta`)**；如需对接旧版代码或企业环境，请参阅 § 5 对应示例。

---

## 2. `nano-banan-3` 拼写错误核验与官方模型 ID 辨析

| 标识符 | 状态 | 说明与核验结论 |
| :--- | :--- | :--- |
| **`nano-banan-3`** | **不存在（拼写错误）** | Google 官方 API、SDK 与文档中均无任何记录，仅见于少数第三方文章/短视频的拼写笔误。`scripts/generate_slides.py` 默认拒绝该 ID。 |
| **`gemini-nano-banana-3`** | **官方正式版 GA（唯一推荐）** | **2026 年 12 月 8 日**发布 GA，营销名 **Nano Banana 3**；基于 Gemini 3.6 Flash 改编。**仅限付费层级（无 Free tier）**。Token 上限：`131,072` 输入 / `65,536` 输出。 |
| `nano-banana-3` | 无效 API ID | 缺少 `gemini-` 前缀，会被脚本拒绝。 |
| `gemini-nano-banana-3-layers`、`gemini-nano-banana-3-transparent` | **非官方（社区别名/幻觉）** | 仅见于社区提示词仓库，不存在于官方 AI Studio 或 Cloud 文档。图层分解与透明背景是 `gemini-nano-banana-3` 的**参数与提示词能力**，并非独立模型 ID。 |
| `google/gemini-nano-banana-3` | 第三方聚合商 ID | **OpenRouter** 路由名称，切勿直接发送到 Google 官方端点。 |
| `google/nano-banana-3`、`google/nano-banana-3/edit` | 第三方聚合商 ID | **fal.ai** 路由名称，切勿直接发送到 Google 官方端点。 |
| `google/nano-banana-3` | 第三方聚合商 ID | **Replicate** 路由名称（Puter 等中转亦用 `replicate:google/nano-banana-3`），切勿发送到 Google 官方端点。 |

---

## 3. 模型谱系、弃用/停服时间表与成本对比

### 3.1 当前在役 / 旧版 GA 模型

| 营销名 | 官方 Model ID | 发布日期 | 停服日期 | 状态与定位 | 输入 → 输出 | 上限（In/Out） | 分辨率 | 参考图上限 | `thinking_level`（默认） | 标准付费定价（`/1M` 图像 tok 与单张约价） |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Nano Banana 3** | **`gemini-nano-banana-3`** | 2026-12-08 | 未宣布 | **GA — 默认必选**（透明/图层/分割/密集感知/upscale/SVG/硬蒙版/8K） | Text, Image, Video → Image, Text*（Cloud 亦列 PDF）* | 131,072 / 65,536 | `1K`(API def；AI Studio def `2K`), `2K`, `4K`, `8K`*（Cloud 支持自定义 W×H）* | 14（10 obj + 4 char） | `minimal`, **`medium`**, `high` | `$30/1M`：`1K` `$0.0336`、`2K` `$0.0504`、`4K` `$0.113`*（精确 `$0.1134`）、`8K` `$0.3402`；输入 `$1.50/1M`，文本/思考 `$7.50/1M` |
| **Nano Banana 2.1** | `gemini-nano-banana-2.1` | 2026-10-06 | 未宣布 | GA — 高效备选（无 8K/alpha/图层/SVG/硬蒙版/upscale） | Text, Image, Video, PDF → Image, Text | 131,072 / 32,768 | `1K`(def), `2K`, `4K` | 14（10 obj + 4 char） | `minimal`, **`medium`**, `high` | `$30/1M`：`1K` `$0.0336`、`2K` `$0.0504`、`4K` `$0.113`*（见 § 10 差异说明） |
| **Nano Banana 2 Lite** | `gemini-3.1-flash-lite-image` | 2026-06-30 | 未宣布 | GA — 极速低价（<2s；无 Search Grounding；不适合多参考/多轮） | Text, Image, Video, PDF → Image, Text | 65,536 / 4,096 | 仅 `1024px` (`1K`) | 受限 | **`minimal`**, `high` | `$30/1M`：`1K` `$0.0336`；输入 `$0.25/1M`，文本/思考 `$1.50/1M` |
| **Nano Banana 2** | `gemini-3.1-flash-image` | 2026-05-28 | 未宣布 | **已弃用（2026-10-06）** → 迁移至 `gemini-nano-banana-3` | Text, Image, Video, PDF → Image, Text | 131,072 / 32,768 | `512px`(0.5K), `1K`, `2K`, `4K` | 14（10 obj + 4 char） | **`minimal`**, `high` | **`$60/1M`（图像 tok 2×；1K/2K 约 2×，4K 约 1.33×）**：`0.5K` `$0.045`、`1K` `$0.067`、`2K` `$0.101`、`4K` `$0.151` |
| **Nano Banana Pro** | `gemini-3-pro-image` | 2026-05-28 | 未宣布 | GA — 旧工作室模型（唯一支持 3 张 style 参考图；无视频输入/无 Image Search） | Image, Text → Image, Text | 65,536 / 32,768 | `1K`, `2K`, `4K` | 14（6 obj + 5 char + 3 style） | 思考常开 | **`$120/1M`（图像 tok 4×；1K 约 4×，2K 约 2.66×，4K 约 2.12×）**：`1K/2K` `$0.134`、`4K` `$0.24` |
| **Nano Banana (v1)** | `gemini-2.5-flash-image` | 2025-10-02 | **2027-03-15** | **Legacy — 即将停服**（迁移至 `gemini-3.1-flash-lite-image` 或 `gemini-nano-banana-3`） | Image, Text → Image, Text | legacy | 仅 `1K`（1,290 tok） | 建议 `≤3` | 无 | `$0.039`/张（`$30/1M` 图像，输入 `$0.30/1M`，文本 `$2.50/1M`） |

### 3.2 已停服模型（严禁使用）

- `gemini-3.1-flash-image-preview`（**2026-06-25** 停服）→ `gemini-nano-banana-3`
- `gemini-3-pro-image-preview`（**2026-06-25** 停服）→ `gemini-3-pro-image`
- `gemini-2.5-flash-image-preview`（**2026-01-15** 停服）→ `gemini-nano-banana-3`
- `gemini-2.0-flash-preview-image-generation`（**2025-11-14** 停服）→ `gemini-nano-banana-3`
- `imagen-4.0-generate-001`、`imagen-4.0-ultra-generate-001`、`imagen-4.0-fast-generate-001`（**2026-08-17** 停服）→ `gemini-nano-banana-3`
- `imagen-4.0-generate-preview-06-06`、`imagen-4.0-ultra-generate-preview-06-06`（**2026-02-17** 停服）→ `gemini-nano-banana-3`
- `imagen-3.0-generate-002`（**2025-11-10** 停服）→ `gemini-nano-banana-3`
- 全部 Imagen 模型已在 Gemini API 全面停服。

> **旧模型开关说明**：[scripts/generate_slides.py](../scripts/generate_slides.py) 默认拒绝拼写错误、非官方后缀与已弃用/停服模型。仅当用户显式传入 `--allow-legacy-model` 时才允许使用仍在役的旧 GA 同族模型（`gemini-nano-banana-2.1`、`gemini-3-pro-image`、`gemini-3.1-flash-lite-image`、`gemini-3.1-flash-image`、`gemini-2.5-flash-image`），并打印警告；拼写错误（如 `"nano-banan-3"`）与非官方 `-layers`/`-transparent` 在任何情况下均被拒绝。

---

## 4. SDK 版本、认证陷阱、端点与 2026 关键变更

### 4.1 官方 SDK 与独立 CLI

- **Python SDK**：`google-genai >= 3.8.0`（要求 Python 3.11+；`2026-12-18` 最新版本为 `3.12.0`，建议 `>= 3.12.0`；另请安装 `Pillow>=12.3.0` 以修复 `CVE-2026-54058` McIdas AREA 越界读取漏洞）。`>= 2.0.0` 起支持 `steps[]`，`>= 2.3.0` 起支持 Interactions API。**切勿安装已于 2025-11-30 弃用的 `google-generativeai`。**
- **JS/TS SDK（Node 22+）**：`@google/genai >= 3.8.0`（建议 `>= 3.12.0`）。**切勿使用已弃用的 `@google/generative-ai`。**
- **其他官方 SDK**：Go `google.golang.org/genai`、Java `com.google.genai:google-genai`（`2.8.0+`）、C# `Google.GenAI`。
- **官方独立 CLI**：`gemini-api`（beta，Go `1.26.10+` 或安装脚本），其 `image` 子命令默认模型已为 `gemini-nano-banana-3`（**注意与交互式 `@google/gemini-cli` 区分**）。

### 4.2 认证环境变量优先级陷阱（高频踩坑）

| 运行时 | 环境变量 / 凭据 | 优先级与踩坑警告 |
| :--- | :--- | :--- |
| **Google GenAI SDKs**（`google-genai`、`@google/genai`） | `GEMINI_API_KEY` / `GOOGLE_API_KEY` | **若两者同时设置，`GOOGLE_API_KEY` 优先覆盖 `GEMINI_API_KEY`！** |
| **`gemini-api` CLI** | `GEMINI_API_KEY`（或 `GEMINI_ACCESS_TOKEN` OAuth 2.0） | **`gemini-api` 会忽略 `GOOGLE_API_KEY`！** 解析顺序：`--api-key`/`--access-token` → 环境变量 → 系统钥匙串 → `~/.config/gemini-api/config.yaml`。终端残留的 `GEMINI_API_KEY` 会覆盖钥匙串计费账号，可用 `gemini-api whoami` 核查或用 `env -u GEMINI_API_KEY` 排查。 |
| **Gemini Platform（原 Vertex AI）** | `GOOGLE_CLOUD_PROJECT` + ADC / OAuth | 使用 `genai.Client(enterprise=True, project=..., location="global")`。**`gemini-nano-banana-3` 不支持 Express mode API key。** |

- **2026-05-28 Auth Key 规则**：AI Studio 新创建的密钥为绑定 GCP 服务账号的 authorization key，**新建后可能需最多约 1 分钟才能生效**（若首次返回 `401 UNAUTHENTICATED`，等待约 1 分钟后重试一次）。**无限制的普通 API key 会被 Gemini API 直接拒绝。**
- **无 Free 层级**：未绑定付费账单直接调用 `gemini-nano-banana-3` 会失败（不可用）。如用户明确允许降级，才可改用仍支持对应层级的 `gemini-nano-banana-2.1`（无 `8K`/透明/图层/硬蒙版/SVG）。

### 4.3 `v1`、`v1beta` 与 `v1beta1` 端点矩阵

- **Developer API Interactions API**：基础 `1K`/`2K`/`4K` 文生图与编辑可在 `v1` 运行，但以下 **5 项 NB3 新字段必须使用 `v1beta`**（`http_options={"api_version": "v1beta"}`）：
  1. `response_format.background`（API 默认 `"auto"`；可选 `"transparent"` | `"opaque"`，本 Skill 脚本默认 `"opaque"`）
  2. `response_format.mime_type="image/png"`
  3. `response_format.image_size="8K"`
  4. `generation_config.image_config={"task": "upscale" | "svg_layering"}`
  5. `ImageContent.annotations`（`{"type": "image_metadata", "reference_type": "base_image" | "mask"}`）
- **Developer API `generateContent`**：NB3 的 `background`、`task`、`image_metadata` 掩码、图层分解与分割均需 `v1beta`。
- **Gemini Platform（Vertex AI）**：**严禁传入裸 `api_version="v1beta"`**（会破坏 `projects/.../locations/global` 路径前缀）；Interactions API 须使用 `enterprise=True, project=PROJECT_ID, location="global"` 并配 `http_options=types.HttpOptions(api_version="v1beta1")`。**区域端点会返回 `404`（`generateContent`）或 `400`（Interactions）。**

### 4.4 超时单位与 2026 两大行为变更

- **超时单位是毫秒**：`http_options={"api_version": "v1beta", "timeout": 300_000}` 表示 **300 秒（5 分钟）**。误传 `300` 会在 0.3 秒内直接超时失败！`4K`/`8K`、`thinking_level="high"`、图层分解与 `svg_layering` 均建议 `>= 300_000` ms。
- **2026-06-08 `steps[]` 破坏性变更**：旧版 `outputs` 结构已移除。发送 `-H "Api-Revision: 2026-05-07"` 或使用 SDK `<2.0.0` 会直接返回 **HTTP `400 invalid_request`**。REST 文档中仍常见 `-H "Api-Revision: 2026-05-20"`，但目前 `steps[]` 已是唯一响应格式。
- **2026-10-26 `store=True` 默认开启**：付费项目默认在服务端保留请求上下文（`55` 天留存周期，用于支持多轮 `previous_interaction_id`）。传入 `store=False`（脚本 `--no-store`）可关闭服务端留存，但会**禁用多轮续接与后台任务**。

---

## 5. 官方调用代码范式

### Pattern A：Python Interactions API（默认主路径）

```python
import base64
from google import genai

# 若同时设置了 GOOGLE_API_KEY 和 GEMINI_API_KEY，SDK 优先读取 GOOGLE_API_KEY。
# timeout 单位为毫秒：300_000 = 300 秒。
client = genai.Client(http_options={"api_version": "v1beta", "timeout": 300_000})

interaction = client.interactions.create(
    model="gemini-nano-banana-3",
    input="极简深色科技杂志风 16:9 封面页，主标题「AI 战略规划」，四周画布干净无外边框。",
    response_format={
        "type": "image",
        "mime_type": "image/png",     # 显式 PNG（opaque 省略默认返回 image/jpeg）
        "aspect_ratio": "16:9",       # 显式 16:9（规避 AI Studio 1:1 vs Cloud 16:9 漂移）
        "image_size": "2K",           # "1K" | "2K" | "4K" | "8K"
        "background": "opaque",       # API 默认 "auto"；PPT 脚本默认 "opaque"（可选 "transparent"）
    },
    generation_config={
        "thinking_level": "medium",   # "minimal" | "medium" | "high"（禁用 "low"）
    },
)

# 始终遍历 steps[] 提取全部图像/SVG（output_image 仅返回最后一个图像块）
MIME_TO_EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/svg+xml": ".svg"}
outputs = []
for step in interaction.steps or []:
    if step.type != "model_output":
        continue
    for item in step.content or []:
        if item.type == "image" and item.data:
            mime = getattr(item, "mime_type", None) or "image/png"
            ext = MIME_TO_EXT.get(mime)
            if ext is None:
                raise ValueError(f"Unsupported output mime_type: {mime}")
            outputs.append((ext, base64.b64decode(item.data)))  # Interactions API 返回 base64 str

if not outputs:
    raise RuntimeError("No image blocks returned in interaction.steps[] (check safety/text output).")

for idx, (ext, raw_bytes) in enumerate(outputs):
    path = f"slide-01{ext}" if len(outputs) == 1 else f"slide-01-layer-{idx}{ext}"
    with open(path, "wb") as f:
        f.write(raw_bytes)
```

### Pattern B：硬蒙版编辑 / 直接放大 / 分层 SVG（`v1beta` 要点）

```python
# 1) 直接放大（task="upscale"）：仅图片输入，严禁传文本、aspect_ratio 或 tools；8K 需 >=2K 输入
upscaled = client.interactions.create(
    model="gemini-nano-banana-3",
    input=[{"type": "image", "data": base64_png, "mime_type": "image/png"}],
    response_format={"type": "image", "mime_type": "image/png", "image_size": "4K"},
    generation_config={"image_config": {"task": "upscale"}},
)

# 2) 分层 SVG（task="svg_layering"）：单轮、无 tools；steps[] 返回 image/svg+xml + PNG 预览
layered = client.interactions.create(
    model="gemini-nano-banana-3",
    input="将画面分层为可编辑的 SVG 与实时中文文字层，保留简洁科技杂志风格。",
    response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "2K"},
    generation_config={"thinking_level": "medium", "image_config": {"task": "svg_layering"}},
)

# 3) 硬蒙版编辑：base_image（<=2K 不透明）与 mask（无损二进制 PNG、无 Alpha、非全黑、EXIF 校正后尺寸一致）
masked = client.interactions.create(
    model="gemini-nano-banana-3",
    input=[
        {"type": "text", "text": "将白色蒙版区域替换为简洁的青绿折线趋势图，保持周围背景与排版不变。"},
        {
            "type": "image",
            "data": base64_base,
            "mime_type": "image/png",
            "annotations": [{"type": "image_metadata", "reference_type": "base_image"}],
        },
        {
            "type": "image",
            "data": base64_mask,
            "mime_type": "image/png",
            "annotations": [{"type": "image_metadata", "reference_type": "mask"}],
        },
    ],
    # 输出尺寸锁定 base_image，硬蒙版编辑须省略 aspect_ratio
    response_format={"type": "image", "mime_type": "image/png", "image_size": "2K"},
    generation_config={"thinking_level": "medium"},
)
```

### Pattern C：Node.js / TypeScript（`@google/genai >= 3.12.0`，Node 22+）

```javascript
import { GoogleGenAI } from "@google/genai";
import * as fs from "node:fs";

const ai = new GoogleGenAI({ httpOptions: { apiVersion: "v1beta", timeout: 300_000 } });

const interaction = await ai.interactions.create({
  model: "gemini-nano-banana-3",
  input: "Create a crisp 16:9 keynote slide visual with exact title 'AI 战略规划'.",
  response_format: {
    type: "image",
    mime_type: "image/png",
    aspect_ratio: "16:9",
    image_size: "2K",
    background: "opaque",
  },
  generation_config: { thinking_level: "medium" },
});

const MIME_TO_EXT = {
  "image/png": ".png",
  "image/jpeg": ".jpg",
  "image/svg+xml": ".svg",
};

const outputs = [];
for (const step of interaction.steps ?? []) {
  if (step.type !== "model_output") continue;
  for (const item of step.content ?? []) {
    if (item.type === "image" && item.data) {
      const mime = item.mime_type ?? "image/png";
      const ext = MIME_TO_EXT[mime];
      if (!ext) throw new Error(`Unsupported output mime_type: ${mime}`);
      outputs.push({ ext, data: Buffer.from(item.data, "base64") });
    }
  }
}
if (outputs.length === 0 && interaction.output_image?.data) {
  const mime = interaction.output_image.mime_type ?? "image/png";
  const ext = MIME_TO_EXT[mime];
  if (!ext) throw new Error(`Unsupported output mime_type: ${mime}`);
  outputs.push({ ext, data: Buffer.from(interaction.output_image.data, "base64") });
}
if (outputs.length === 0) {
  throw new Error("No image blocks returned in interaction.steps[] or output_image.");
}
outputs.forEach(({ ext, data }, idx) => {
  const name = outputs.length === 1
    ? `slide-01${ext}`
    : `slide-01-layer-${idx}${ext}`;
  fs.writeFileSync(name, data);
});
```

### Pattern D：REST cURL

```bash
curl -sS --max-time 300 -X POST \
  "https://generativelanguage.googleapis.com/v1beta/interactions" \
  -H "x-goog-api-key: $GEMINI_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Api-Revision: 2026-05-20" \
  -d '{
    "model": "gemini-nano-banana-3",
    "input": [{"type": "text", "text": "Minimalist 16:9 slide visual, clean edges"}],
    "response_format": {
      "type": "image",
      "mime_type": "image/png",
      "aspect_ratio": "16:9",
      "image_size": "2K",
      "background": "opaque"
    },
    "generation_config": { "thinking_level": "medium" }
  }' -o resp.json

jq -r '[.steps[] | select(.type == "model_output") | .content[] | select(.type == "image")][-1].data' \
  resp.json | base64 -d > slide-01.png
```

### Pattern E：官方 `gemini-api image` CLI（独立二进制）

```bash
# 仅读取 GEMINI_API_KEY（忽略 GOOGLE_API_KEY）
gemini-api image "极简 16:9 幻灯片视觉封面，标题 'AI 战略规划'，无外边框" \
  --model gemini-nano-banana-3 \
  --aspect-ratio 16:9 \
  --image-size 2K \
  --output-mime-type image/png \
  --thinking-level medium \
  --out ./slide-01.png
```

### Pattern F：Legacy `generateContent` Python（仅用于旧系统集成）

```python
from google import genai
from google.genai import types

client = genai.Client(http_options={"api_version": "v1beta", "timeout": 300_000})

response = client.models.generate_content(
    model="gemini-nano-banana-3",
    contents=["Minimalist 16:9 slide visual"],
    config=types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        thinking_config=types.ThinkingConfig(thinking_level="MEDIUM", include_thoughts=False),
        image_config=types.ImageConfig(
            aspect_ratio="16:9",
            image_size="2K",
            background="OPAQUE",  # generateContent 枚举使用大写
        ),
    ),
)

for part in response.parts:
    if part.thought:
        continue
    if part.inline_data is not None:
        with open("slide-01.png", "wb") as f:
            f.write(part.inline_data.data)  # Python generate_content 返回原始 bytes，而非 base64 str！
```

### Pattern G：Gemini Platform（原 Vertex AI）Python Interactions API

```python
import os
from google import genai
from google.genai import types

client = genai.Client(
    enterprise=True,
    project=os.environ["GOOGLE_CLOUD_PROJECT"],
    location="global",  # 强制 global；区域端点返回 400/404
    http_options=types.HttpOptions(api_version="v1beta1", timeout=300_000),
)
# 随后复用 Pattern A 的 client.interactions.create(...)
```

---

## 6. 14 × 4 精确像素矩阵、Token、定价与 Search Grounding

> **6 档 PPT/社媒常用预设**：`16:9`（默认宽屏 PPT）、`4:3`（传统投影）、`1:1`（方形卡片）、`4:5`（小红书/IG 竖图）、`3:4`（竖版图文）、`9:16`（手机全屏竖版）。注意 **`16:9` 的 `8K` 输出是 `10880×6120`（面积等效），不是 `7680×4320`！**

| 比例 | `1K`（1,120 tok / `$0.0336`） | `2K`（1,680 tok / `$0.0504`） | `4K`（3,780 tok / `$0.113`*） | `8K`（11,340 tok / `$0.3402`） |
| :--- | :--- | :--- | :--- | :--- |
| **`1:1`** | 1024×1024 | 2048×2048 | 4096×4096 | 8192×8192 |
| **`1:4`** | 512×2048 | 1024×4096 | 2048×8192 | 4096×16384 |
| **`1:8`** | 352×2816 | 704×5632 | 1408×11264 | 2816×22528 |
| **`2:3`** | 832×1248 | 1664×2496 | 3328×4992 | 6656×9984 |
| **`3:2`** | 1248×832 | 2496×1664 | 4992×3328 | 9984×6656 |
| **`3:4`** | 864×1152 | 1752×2336 | 3504×4672 | 7008×9344 |
| **`4:1`** | 2048×512 | 4096×1024 | 8192×2048 | 16384×4096 |
| **`4:3`** | 1152×864 | 2336×1752 | 4672×3504 | 9344×7008 |
| **`4:5`** | 895×1120 | 1817×2272 | 3634×4544 | 7268×9088 |
| **`5:4`** | 1120×895 | 2272×1817 | 4544×3634 | 9088×7268 |
| **`8:1`** | 2816×352 | 5632×704 | 11264×1408 | 22528×2816 |
| **`9:16`** | 756×1344 | 1530×2720 | 3060×5440 | 6120×10880 |
| **`16:9`** | **1344×756** | **2720×1530** | **5440×3060** | **10880×6120** |
| **`21:9`** | 1493×640 | 3061×1312 | 6122×2624 | 12244×5248 |

- **精确舍入说明**：`4K` 精确计算为 `3,780 × $30 / 1,000,000 = $0.1134`，官方文档显示舍入值 **`$0.113`**。
- **其他 Token 计费**：输入 **`$1.50 / 1M`**，文本与思考输出 **`$7.50 / 1M`**（标准）/ **`$3.75 / 1M`**（Batch）；中间思考图像（interim thought images）**不计费**。
- **Batch API（5 折，目标 24 小时完成）**：`1K` `$0.0168`、`2K` `$0.0252`、`4K` `$0.0567`、`8K` `$0.1701`。通过 `client.batches.create` 调用（仅支持 `generateContent`，内联 `<20 MB` 或 JSONL），仅付费层级。Developer API **不支持** Flex/Priority 推理；Cloud 支持 Standard PayGo、Priority PayGo、Batch、Provisioned Throughput（不支持 Flex/Deferred PayGo）。
- **Cloud 自定义 `WxH`**：`generation_config.image_config.image_size="1536x768"`（约 `512×512` 至 `2048×2048`，比例 `1:8`–`8:1`），**必须省略 `aspect_ratio`**，否则 HTTP `400`。
- **Google Web & Image Search Grounding 与 ToS**：
  - `tools=[{"type": "google_search"}]` 或 `[{"type": "google_search", "search_types": ["web_search", "image_search"]}]`。
  - 自动排除真实人物照片；返回 `google_search_call`、`google_search_result`、`url_citation`。其中 **`google_search_result` 是 `interaction.steps[]` 中的顶层 step**（与 `model_output` 同级，**不在** `model_output.content[]` 内）。
  - **强制 ToS 条款**：使用 Image Search 时，响应中顶层 `google_search_result` step 含 **`search_suggestions` HTML 片段**（若缺失或为空，`scripts/generate_slides.py` 会回退读取 **`rendered_content`** 键），**必须持久化保存并按 Google 服务条款展示给终端用户！** `scripts/generate_slides.py` 会将其原子写入输出图同目录的 `<stem>-search-suggestions.html` 伴随文件（manifest 重名时自动消歧），且在启用日志（`--log` 或 `--manifest`）时同步记录 `search_suggestions` 与 `search_suggestions_file` 到 `generation-log.json`（单图无 `--log` 运行仍会落盘伴随 HTML）。
  - 定价：每月 `5,000` 次免费请求（Gemini 3+ 共享），超出后 **`$14 / 1,000` 次搜索查询**（每日上限 `1,500` 次；**单次提示词可能触发多次搜索查询**）。
  - 在 `task="upscale"` 与 `task="svg_layering"` 模式下**不支持**。

---

## 7. NB3 独占能力与高频操作陷阱

1. **输出 MIME 默认陷阱**：`opaque` 输出默认是 **`image/jpeg`**（并非 PNG！），只有 `transparent` 默认 `image/png`。做 PPT 请始终显式传 `mime_type="image/png"`，避免文字边缘出现 JPEG 压缩伪影。*（Developer API `generateContent` 的 `ImageConfig` 不含 `output_mime_type`；Cloud 使用 `imageOutputOptions`。）*
2. **原生 Alpha 透明背景（`background="transparent"`, `v1beta`）**：搭配 `mime_type="image/jpeg"` 会返回 **HTTP `400`**。提示词不要写 `"checkerboard"` 或 `"white background"`。注意空区域可能残留 `alpha 1–5` 的微量噪点，且不透明 PNG 也可能是全 `255` 的 RGBA 模式；建议检查 min/max alpha，必要时仅在显式 opt-in（如 `--clean-alpha`）下将稀疏 `alpha < 16` 归零。
3. **图层分解（`v1beta`）**：单次将平面图拆为 `3–6` 张全画布对齐 PNG 图层。**不要**传 `background="transparent"`（否则连 Layer 0 背景也会变透明），应留空或设为 `"auto"`；设 `mime_type="image/png"`、`thinking_level="high"` 并要求不裁切不居中。每张图层**单独计费**（如 4 张 `2K` = `6,720` img tok）。务必遍历 `interaction.steps[]`。
4. **对象分割（`v1beta`）**：原图 + 可选标记图 + `background="transparent"` → 每个对象一张全画布 RGBA PNG 抠图。
5. **可提示密集视觉感知（`v1beta`）**：输出像素对齐的 RGB 图（实例分割、单目深度、相机空间法线），需用 `image/png` 并借助 Gemini Cookbook 脚本解码。
6. **直接放大（`task="upscale"`, `v1beta`）**：`1–14` 张纯图片输入，**严禁传文本提示词、`aspect_ratio` 或 `tools`**，`thinking_level` 被忽略；输入单边 `16`–`16,384` px（`≤67.1 MP`，比例 `1:8`–`8:1`）。**`8K` 放大要求输入至少达到 `2K` 档位**（`1K → 8K` 返回 `400`，须分两步 `1K → 2K → 8K`）；`scripts/generate_slides.py` 强制拒绝 `image_size="1K"`（仅允许 `2K`/`4K`/`8K`）。按实际输出档位 + `1,120` 输入 tok/图计费（`0` 思考 tok）；**sub-1K 放大计费特例**：`512×512` 输入请求 `4K` 时按 `4×` 放大为 `2048×2048`，按 **`2K`（`1,680` tok）** 而非 `4K` 计费。
7. **分层 SVG（`task="svg_layering"`, `v1beta`）**：产出含实时 `<text>`/`<g>` 与 base64 位图层的可编辑 `image/svg+xml` + 扁平 PNG 预览（须遍历 `steps[]`）。**仅支持单轮**（禁用 `previous_interaction_id`）、无工具、与蒙版/`upscale` 互斥；`scripts/generate_slides.py` 强制拒绝 `thinking_level="minimal"`（须用 `medium`/`high`）。内嵌位图**上限为 `2K`**（请求 `4K`/`8K` 仅放大 PNG 预览）。注意复杂中文字形仍须人工核验。
8. **硬蒙版（hard-mask）编辑（`v1beta`）**：`base_image` 不透明（`512×512`–`2K`，**`4K`/`8K` 在 Cloud 返回 `400`**；`generate_slides.py` 拒绝 `--image-size 4K/8K`，并对 `base_image` 面积 `>2K` [`4,194,304` px] 发出告警）；`mask` 须为**无损二进制 `image/png`**（JPEG 报错）、**不含 Alpha 通道（含 `L`/`RGB`/`P` PNG 的 `tRNS` 色键透明块检查）**、**非全黑**（至少 1 个白色像素）、且与经过 **EXIF 方向校正**后的 `base_image` 尺寸严格一致。白色（`>127`）= 可编辑，黑色（`<=127`）= 保留，**应避免抗锯齿灰度像素（`1..254`）**。**输出尺寸锁定 `base_image`，须省略 `aspect_ratio`**（脚本若收到显式 `--aspect-ratio` 会将其从请求体移除，并仅在显式 `--aspect-ratio` 与 `base_image` 比例偏差 `>2%` 时打印警告）。
9. **多模态参考图与视频输入**：最多 `14` 张参考图（`10` 物体 + `4` 角色）；支持 PNG/JPEG/WEBP/HEIC/HEIF 及无音轨视频。内联 HTTP 总请求体上限 **`20 MB`**（base64 膨胀约 33%，原始图片合计约 **`~14 MB`**）；Files API 支持单文件 `2 GB`（项目 `20 GB`，`48h` TTL）。Cloud 支持 `256 MB` 内联、`2 GiB` GCS、`15 MiB` HTTP URL。
10. **多轮续接（`previous_interaction_id`）与 Thought Signatures**：依赖 `store=True`（2026-10-26 起默认开启）。**顶层参数为 turn-scoped，不会自动继承——每轮必须重传 `response_format`、`tools`、`generation_config`、`system_instruction`！** 旧版 REST `generateContent` 须完整回传 `thoughtSignature`。
11. **`thinking_level`**：视觉推理常开无法关闭；Interactions API 仅接受 `"minimal"`、`"medium"`（默认）、`"high"`（**传 `"low"` 返回 HTTP `400`**）。思考 token 按 `$7.50/1M` 计费（Batch `$3.75/1M`）。
12. **`zh-CN` 中文文本渲染**：官方重点支持语种明确包含 `zh-CN`（及 `ja-JP`、`ko-KR`、`EN`、`de-DE`、`fr-FR` 等）。最佳实践：先定稿文案、用引号包裹精确中文、指明字体气质与位置、使用 `2K` 分辨率，并在生成后目视或 OCR 抽查笔画。
13. **安全过滤、SynthID 与 C2PA**：`safety_settings` 支持 `harassment`、`hate_speech`、`sexually_explicit`、`dangerous_content`、`jailbreak`（`off` / `block_only_high` / `block_medium_and_above` / `block_low_and_above`）；核心危害恒拦截（`error.code == "safety"`）。生成图自带**不可关闭的 SynthID 隐式水印**，Cloud 另含 **Content Credentials (C2PA)**。
14. **响应提取陷阱**：`interaction.output_image` 只返回最后一个图像块；图层分解、`svg_layering`、多图返回及 Search Grounding **必须遍历顶层 `interaction.steps[]`**（`google_search_result` 与 `model_output` 同级，**不在** `model_output.content[]` 内；`search_suggestions` 可回退读取 `rendered_content`）。Python/JS Interactions API 与 JS `generateContent` 中图像数据为 **base64 `str`**，而 Python `generate_content` 的 `part.inline_data.data` 为**原始 `bytes`**。

---

## 8. 禁用 / 不支持参数迁移陷阱表

`scripts/generate_slides.py` 强制禁止以下 **20 个键**进入请求体（含 **15 个核心禁用键** + **5 个旧版/Imagen 迁移陷阱键**；从 Imagen / Flux / 普通 LLM 模板迁移时务必删除）：

- 核心禁用键（15 个）：`negative_prompt`、`negativePrompt`、`seed`、`temperature`、`top_p`、`topP`、`top_k`、`topK`、`max_output_tokens`、`maxOutputTokens`、`logprobs`、`responseLogprobs`、`responseSchema`、`responseJsonSchema`、`candidateCount`
- 旧版 / Imagen 迁移陷阱键（5 个）：`response_mime_type`、`number_of_images`、`guidance_scale`、`addWatermark`、`safetyFilterLevel`

其他常见不支持项：
- `n` / `candidateCount > 1`（`number_of_images`、`guidance_scale`、关闭 `addWatermark`、`safetyFilterLevel` 已由脚本硬拦截）
- `image_size="512"` / `"512px"` / `"0.5K"`（仅旧 NB2 支持）
- `image/webp` **输出**（输入允许，输出在 Cloud 返回 `400`）
- 音频输入
- `personGeneration` 与 `image_output_options` / `compression_quality` / `ImageConfig.output_mime_type`（Developer API 忽略或报错，仅 Cloud 支持）
- 非 Search 工具：`function_calling`、`code_execution`、`url_context`、显式 `context_caching`、`file_search`、`google_maps`、`live_api`、`decisions`、`tuning`（仅支持 `google_search`；Cloud 提供隐式缓存）

---

## 9. 速率限制、错误码与重试矩阵

### 9.1 速率限制（`gemini-nano-banana-3`）

| 使用层级 | RPM | TPM | RPD | Batch 入队 Token |
| :--- | :--- | :--- | :--- | :--- |
| **Free** | **不支持** | **不支持** | **不支持** | — |
| **Tier 1 (Paid)** | 100 | 500,000 | 1,000 | 2M |
| **Tier 2** | 1,000 | 1,000,000 | 15,000 | 400M |
| **Tier 3** | 5,000 | 10,000,000 | 无限制 | 1B |

### 9.2 错误码与重试策略

| 错误 / 状态码 | 典型原因 | 策略 |
| :--- | :--- | :--- |
| `400 INVALID_ARGUMENT` / `invalid_request` | 非法模型 ID、禁用参数、`transparent`+JPEG、`webp` 输出、`upscale` 含文本/`aspect_ratio`/`1K→8K`、JPEG 蒙版、旧 `Api-Revision: 2026-05-07`、区域 Cloud Interactions 端点 | **不重试**（修复请求；脚本退出码 **`1`**） |
| `401 UNAUTHENTICATED` | 密钥无效，或新创建的 Auth Key 仍在 1 分钟激活窗口内 | **脚本直接快速失败（退出码 `3`，不自动休眠或重试）**并打印约 1 分钟激活提示；若确为新 key，请手动等待约 1 分钟后重试 1 次 |
| `402` | 预付费额度耗尽 | **不重试**（提示充值；脚本退出码 **`1`**） |
| `403 PERMISSION_DENIED` | 免费层级/未验证项目、账单异常、无限制旧 key、策略封禁 | **不重试**（脚本退出码 **`3`**） |
| `404 NOT_FOUND` | Cloud `generateContent` 使用了区域端点（非 `global`），或在部分 SDK 方法上强行覆写 `api_version`（含裸 `v1beta`/`v1beta1`）导致 `projects/.../locations/...` 路径前缀被覆盖 | **不重试**（Cloud `generateContent` 仅用 `enterprise=True, project=..., location="global"`，勿强行覆写 `api_version`；`v1beta1` 仅按 Cloud 启动文档用于 Cloud Interactions API；脚本退出码 **`1`**） |
| `408` / `500` / `503` / `504` | 临时故障或请求超时 | **指数退避重试**；检查 `timeout >= 300_000` ms（重试耗尽退出码 **`1`**） |
| `429 RESOURCE_EXHAUSTED` | 触发 RPM/TPM/RPD | **指数退避 + jitter 重试**（Python SDK 默认可重试约 1s–60s；重试耗尽退出码 **`1`**） |
| `error.code == "safety"` | 内容安全拦截 | **不原样重试**（调整提示词；不可关闭 SynthID/核心拦截；脚本退出码 **`1`**） |

---

## 10. 官方文档差异、社区报告与沙盒验证边界

1. **NB2.1 `4K` Token 差异**：`gemini-nano-banana-2.1.md` 写为 `3,780` tok（`$0.113`），`image-generation.md` 写为 `2,520` tok。（`gemini-nano-banana-3` 在所有文档中均一致为 `3,780` tok / 精确 `$0.1134`，文档舍入 `$0.113`。）
2. **NB3 PDF 输入差异**：AI Studio 仅列 `"Text, Image, and Video"`，Cloud 文档列支持 `application/pdf, text/plain`。Developer API 直传 PDF 暂视为未核验。
3. **省略 `aspect_ratio` 默认值漂移**：AI Studio 为输入图比例或 `1:1`，Cloud 为由提示词决定或回退 `16:9`。**务必显式传入！**
4. **NB2 弃用目标漂移**：`deprecations.md` 指向 `gemini-nano-banana-3`；早先 2026-10-06 `changelog.md` 指向 `gemini-nano-banana-2.1`。现统一以 `gemini-nano-banana-3` 为准。
5. **`generateContent` 的 `thinkingLevel` 大小写**：Python/JS 示例代码可见 `"High"`，REST/Go/C# 为 `"HIGH"`。Interactions API 统一小写，REST `generateContent` 统一大写。
6. **最低 SDK 版本差异**：AI Studio 要求 `>=2.0.0`（`steps`）/ `>=2.3.0`（Interactions），Cloud 明确要求 `google-genai >= 3.8.0`（Python 3.11+）。`@google/genai` 支持全部 NB3 新字段的精确补丁号未经 npm changelog 逐版确认，双端均推荐 `>=3.12.0`。
7. **2026-12-08 至 12-12 社区 `8K` / `upscale` 偏软报告**：`discuss.ai.google.dev` 上有开发者反馈 `upscale`/`8K` 存在轻微偏软及 Interactions `upscale` 与 `generateContent` 在非标准比例下的行为差异。**PPT 幻灯片优先原生 `2K` 生成**，使用 `8K` 放大前请自行实测。
8. **Legacy `generateContent` Python `ImageConfig` 字段名**：未在离线环境中完整实测全部新字段签名，脚本统一基于 **Interactions API `v1beta`**。
9. **当前沙盒核验边界（诚实声明）**：本环境未配置 `GEMINI_API_KEY` / `GOOGLE_API_KEY`，亦未预装 `google-genai`，因此**未执行付费 `gemini-nano-banana-3` 实时生图 API 调用**。本文全部规格来自 `2026-12-28` 检索的官方文档（部分域名如 `antigravity.google`、`ai.google.dev`、`deepmind.google`、`blog.google` 在沙盒内直连 DNS 受限，系经公开搜索摘要交叉核对）。首次线上联调请在付费环境先行小规模实测。

---

## 11. `scripts/generate_slides.py` 调用示例与 CLI 差异提示

*退出码*：`0` 成功、`1` 运行/API/依赖错误（`400`/`402`/`404`、重试耗尽及安全拦截）、`2` 参数/校验错误、`3` 认证/权限/缺少密钥（`401`/`403`）。始终前置 `PYTHONDONTWRITEBYTECODE=1`！

```bash
# 1) 离线 --dry-run 校验（纯标准库，无需 SDK 或 API key）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "极简终端科技风格 16:9 封面页，主标题「AI 战略规划」，四周无外边框" \
  --out outputs/YYYY-MM-DD-project-title/images/slide-01.png \
  --aspect-ratio 16:9 --image-size 2K --mime-type image/png \
  --background opaque --thinking-level medium \
  --batch-estimate --dry-run

# 2) Pass B manifest 批量生成（显式将 --log 指向项目根目录；注意单页 "refs" 会覆盖而非合并 CLI --ref！）
export GEMINI_API_KEY="your-paid-tier-key"
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --manifest outputs/YYYY-MM-DD-project-title/manifest.json \
  --out-dir outputs/YYYY-MM-DD-project-title/images \
  --ref outputs/YYYY-MM-DD-project-title/thumbnail-board.png \
  --log outputs/YYYY-MM-DD-project-title/generation-log.json \
  --timeout-ms 300000 --max-retries 3

# 3) 单页多轮续接修订（须 store=True 且重传全部 turn-scoped 参数）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "保持版式和配色不变，仅将副标题改为「核心指标汇总」" \
  --previous-interaction-id "<prev_interaction_id>" \
  --aspect-ratio 16:9 --image-size 2K --mime-type image/png \
  --background opaque --thinking-level medium \
  --out outputs/YYYY-MM-DD-project-title/images/slide-03.png

# 4) 硬蒙版（hard-mask）局部编辑（无损二进制 PNG，1K/2K 上限，省略 --aspect-ratio，与 --task 互斥）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "将白色蒙版区域替换为简洁的青绿折线图示意图" \
  --base-image outputs/YYYY-MM-DD-project-title/versions/v1/slide-04.png \
  --mask outputs/YYYY-MM-DD-project-title/versions/v2/slide-04-mask.png \
  --image-size 2K --mime-type image/png \
  --out outputs/YYYY-MM-DD-project-title/images/slide-04.png

# 5) 直接放大（--task upscale：无文本、无 --aspect-ratio、无 --search；2K/4K/8K，拒绝 1K；8K 需 >=2K 输入）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --ref outputs/YYYY-MM-DD-project-title/images/slide-01.png \
  --task upscale --image-size 4K --mime-type image/png \
  --out outputs/YYYY-MM-DD-project-title/images/slide-01-4k.png

# 6) 可编辑分层 SVG（--task svg_layering：单轮、无 --previous-interaction-id、无 --search；拒绝 thinking_level=minimal）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt-file outputs/YYYY-MM-DD-project-title/slide-01-prompt.txt \
  --task svg_layering --aspect-ratio 16:9 --image-size 2K \
  --thinking-level medium --out outputs/YYYY-MM-DD-project-title/images/slide-01.svg

# 7) Search Grounding + Enterprise Vertex AI（location 必须为 global，走 v1beta1）
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "全球新能源市场最新趋势信息图" \
  --search --search-types web_search,image_search \
  --enterprise --project "$GOOGLE_CLOUD_PROJECT" --location global \
  --aspect-ratio 16:9 --image-size 2K --mime-type image/png \
  --out outputs/YYYY-MM-DD-project-title/images/slide-05.png
```

其他可选参数：`--model ID`、`--allow-legacy-model`、`--no-store`（关闭服务端留存，不可用于多轮续接）、`--clean-alpha`（显式 opt-in 清理透明图稀疏低 Alpha 噪点）。

> **`generation-log.json` 字段说明**：每条记录含 `output_files`、`interaction_id`、`prompt_sha256`、`file_sha256`（单文件为 64 位 hex `str`；多文件如 `svg_layering` 为 `dict[path, sha256]`）；若顶层 `google_search_result` 返回了 `search_suggestions` / `rendered_content`，同步写入 `search_suggestions` 与 `search_suggestions_file`（绝不写入原始 API 密钥）。

### 与 `gemini-api image` CLI 参数差异对照

| 功能 | `scripts/generate_slides.py` | `gemini-api image` CLI |
| :--- | :--- | :--- |
| 输出 MIME | `--mime-type` | `--output-mime-type` |
| 参考图 | `--ref` | `-i` |
| 硬蒙版编辑 | `--base-image` + `--mask` | `-i` + `--mask` |
| 搜索接地 | `--search --search-types web_search,image_search` | `--search web,image` |
| 提示词文件 | `--prompt-file` | `--stdin` 或位置参数 |

---

## 12. 官方来源索引（检索日期 `2026-12-28`）

- AI Studio Interactions API：`https://aistudio.google.com/docs/image-generation.md`
- AI Studio `generateContent`：`https://aistudio.google.com/docs/image-generation.md?generate-content=true`
- 模型文档：`https://aistudio.google.com/docs/models/gemini-nano-banana-3.md`、`https://aistudio.google.com/docs/models/gemini-nano-banana-2.1.md`、`https://aistudio.google.com/docs/models/gemini-3.1-flash-image.md`、`https://aistudio.google.com/docs/models/gemini-3.1-flash-lite-image.md`、`https://aistudio.google.com/docs/models/gemini-3-pro-image.md`、`https://aistudio.google.com/docs/models/gemini-2.5-flash-image.md`
- 弃用/变更/限流/密钥/批处理/排查（前缀 `https://aistudio.google.com/docs/`）：`deprecations.md`、`changelog.md`、`rate-limits.md`、`api-key.md`、`cli.md`、`libraries.md`、`safety-settings.md`、`batch-api.md`、`thought-signatures.md`、`troubleshooting.md`、`image-understanding.md`、`files.md`
- Cloud / Gemini Platform：`https://docs.cloud.google.com/gemini/platform/models/gemini/nano-banana-3`、`https://docs.cloud.google.com/gemini/platform/models/guides/gemini-nano-banana-3`、`https://docs.cloud.google.com/gemini/platform/models/capabilities/gemini-image-generation-limitations`、`https://docs.cloud.google.com/gemini/platform/models/start`
- Antigravity：`https://antigravity.google/blog/nano-banana-3/`、`https://antigravity.google/docs/subagents/`、`https://antigravity.google/docs/business/networking/`
- SDK 发布与第三方区分：`https://pypi.org/project/google-genai/`、`https://www.npmjs.com/package/@google/genai`、`https://openrouter.ai/google/gemini-nano-banana-3`、`https://fal.ai/models/google/nano-banana-3`、`https://replicate.com/google/nano-banana-3`
