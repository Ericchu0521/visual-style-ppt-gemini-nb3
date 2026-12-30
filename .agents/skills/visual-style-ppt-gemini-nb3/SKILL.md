---
name: visual-style-ppt-gemini-nb3
description: >-
  Create style-driven slide images strictly with Google's gemini-nano-banana-3
  (Nano Banana 3) model, assemble them into image-only PPTX decks, and manage
  reusable visual style libraries from documents or visual references for Google
  Antigravity, Gemini CLI, and Gemini Apps Skills. Use when the user asks for
  "PPT Skill", "风格驱动 PPT", "提炼风格做 PPT", "调用某个风格做 PPT", "图片版 PPT",
  "保存 PPT 风格", "列出 PPT 风格", "文档生成 PPT", "文章生成 PPT", "把文档做成演示文稿",
  "Nano Banana 3 做 PPT", "gemini-nano-banana-3", "终端风格", "科技杂志风格",
  "咨询报告风格", "法式电商风格", "小红书信息图", "文章配图", or wants to extract, save,
  reuse, and apply Style Locks for visual slide decks.
compatibility: "Google Antigravity (built-in image-generator or API), Gemini CLI (paid API/Enterprise), Gemini Apps Skills. Scripts require Python 3.11+ (stdlib: generate_slides.py --dry-run, package_delivery.py, validate_skill.py; assemble_pptx.py --dry-run needs Pillow); live API needs paid GEMINI_API_KEY + google-genai>=3.8.0 (rec. >=3.12.0); PPTX build needs python-pptx; image checks need Pillow>=12.3.0."
metadata:
  version: "2.0.0"
  image-model: "gemini-nano-banana-3"
  api-surface: "interactions-v1beta"
  upstream-repo: "https://github.com/irenerachel/visual-style-ppt-skill"
  upstream-commit: "71224618a2049dc47c3f32b01e1fff119dc03f45"
  license-note: "No upstream LICENSE file; personal attribution retained."
---

# Visual Style PPT

> Provenance: Adapted for Google Antigravity, Gemini CLI, Gemini Apps Skills, and `gemini-nano-banana-3` from `https://github.com/irenerachel/visual-style-ppt-skill` @ commit `71224618a2049dc47c3f32b01e1fff119dc03f45`. Upstream has **no `LICENSE` file**; personal attribution is retained and no MIT/Apache license is claimed.

## Highest Priority Rule: `gemini-nano-banana-3` Only

Every final slide image, thumbnail board, visual page, infographic, article illustration, and PPT page image MUST be generated with Google's official GA model **`gemini-nano-banana-3`** (marketing name: **Nano Banana 3**, released Dec 8, 2026; **paid tier only**, no Free tier).

- **Typo & ID Guard**: The spelling `"nano-banan-3"` is a typo (no official Google model exists under that ID). Always use **`gemini-nano-banana-3`**. Reject unofficial suffixed IDs such as `-layers` or `-transparent` (layers and transparency are parameters/prompts on `gemini-nano-banana-3`, not separate models).
- **Dual-Mode Execution**:
  - **Path A — Google Antigravity Built-in Subagent**: On personal Google Accounts in Antigravity App/IDE/CLI, invoke the built-in `image-generator` subagent (uses Nano Banana 3, no API key required, separate rolling allowance, up to 3 internal attempts). *SDK caveat*: Antigravity Python SDK `BuiltinTools.GENERATE_IMAGE` defaults to `gemini-3.1-flash-lite-image` unless explicitly overridden.
  - **Path B — Direct API / CLI / Enterprise**: Run [scripts/generate_slides.py](./scripts/generate_slides.py) (`google-genai >= 3.8.0`, recommended `>= 3.12.0`, Interactions API `v1beta`, `timeout=300_000` ms), `gemini-api image` CLI (reads `GEMINI_API_KEY` only, ignores `GOOGLE_API_KEY`), or Vertex AI / Gemini Platform (`--enterprise --project ID --location global`, `v1beta1`).
- **Hard Stop Rule**: If neither Antigravity `image-generator` nor paid `gemini-nano-banana-3` API access is available, **stop immediately and state that access/billing is required**. Never fall back to local rendering or HTML mockups.

| Category | Status | Scope |
|---|---|---|
| HTML/CSS pages, browser screenshots, hand-coded SVG/HTML mockups, canvas renders, `PIL`/Pillow-drawn slides, local-script visual reproductions | **STRICTLY FORBIDDEN** | Final OR intermediate slide/image generation. Zero fallback. |
| `gemini-nano-banana-3` `task="svg_layering"` | **PERMITTED (model-native)** | Only on explicit user request for editable SVG layers (single-turn, no tools, rejects `thinking_level="minimal"`, embedded rasters cap `2K`, outputs `.svg` + PNG preview). |
| `Pillow` (`PIL`) **read-only inspection** | **PERMITTED (utility)** | Check dimensions, aspect ratio, EXIF orientation, color mode, and alpha min/max only. Never draws slide content. |
| Lossless grid crop of a model-generated combined image | **SECONDARY FALLBACK ONLY** | Only if the model unexpectedly returned a combined grid and regeneration is unavailable; single-slide Pass B regeneration is always preferred. |
| `python-pptx` full-bleed insert ([scripts/assemble_pptx.py](./scripts/assemble_pptx.py)) | **PERMITTED (container)** | Blank layout (`slide_layouts[6]`), zero textboxes, shapes, or overlays. |
| Packaging & validation ([scripts/package_delivery.py](./scripts/package_delivery.py), [scripts/validate_skill.py](./scripts/validate_skill.py)) | **PERMITTED (utility)** | Safe `.zip` archive creation, `testzip()`, path-traversal checks, skill linting. |
| Fixed user-supplied logo overlay | **PERMITTED (post-prod)** | Optional fixed raster asset placed after generation in PowerPoint/Google Slides/editor. |

This rule overrides every convenience or shortcut in this skill. PPTX is strictly a delivery container for approved slide images, never the visual generation engine.

## Core Idea

Turn visual style into a reusable asset (`styles/{kebab-case-name}.md`) and apply its `Style Lock` consistently across documents, outlines, image-only PPT decks, slide images, Xiaohongshu information graphics, and article illustrations. Default deliverable is full-slide images generated page by page; when the user asks for PPT, insert those images full-bleed into an image-only `deck.pptx`. Do **not** switch to editable PPTX objects unless the user explicitly overrides.

## Required References & Scripts

Read the relevant reference file on demand (progressive disclosure):

- **Full Chinese SOP (11 sections, Pass A/B, QC)**: [references/workflow.md](./references/workflow.md)
- **`gemini-nano-banana-3` API, 14×4 pixels, pricing, SDK/CLI, traps**: [references/nano-banana-3-api.md](./references/nano-banana-3-api.md)
- **3 delivery modes, unified tree, cross-platform `.zip` rules**: [references/output-package.md](./references/output-package.md)
- **12 core page types + 2 companion structural pages & density**: [references/page-types.md](./references/page-types.md)
- **Targeted slide revisions (multi-turn, ref regen, hard-mask, versioning)**: [references/revision-workflow.md](./references/revision-workflow.md)
- **Style extraction, 8-question interview & canonical style template**: [references/style-interview.md](./references/style-interview.md)
- **Platform install (Antigravity, Gemini CLI, Gemini Apps Skills, optional wrappers)**: [references/platform-setup.md](./references/platform-setup.md)
- **Built-in Styles** (`styles/`):
  - Default — [styles/terminal-tech-magazine.md](./styles/terminal-tech-magazine.md) (dark HUD / tech magazine)
  - Consulting — [styles/impact-grid-editorial.md](./styles/impact-grid-editorial.md) (warm-white black-line grid editorial)
  - Commerce — [styles/french-editorial-commerce.md](./styles/french-editorial-commerce.md) (warm vintage French editorial commerce)
- **Scripts & Optional Deps**: [requirements.txt](./requirements.txt), [scripts/generate_slides.py](./scripts/generate_slides.py), [scripts/assemble_pptx.py](./scripts/assemble_pptx.py), [scripts/package_delivery.py](./scripts/package_delivery.py), [scripts/validate_skill.py](./scripts/validate_skill.py)

## Default Behavior

- **Output type**: `gemini-nano-banana-3` slide images. Requests for "PPT" / "演示文稿" default to image-only `deck.pptx` assembled from approved images.
- **Aspect ratio**: `16:9` default (always pass explicitly — AI Studio defaults to `1:1`, Cloud to `16:9`). Highlight 6 common presets (`16:9`, `4:3`, `1:1`, `4:5`, `3:4`, `9:16`); all 14 official NB3 ratios supported (`1:1`, `1:4`, `1:8`, `2:3`, `3:2`, `3:4`, `4:1`, `4:3`, `4:5`, `5:4`, `8:1`, `9:16`, `16:9`, `21:9`).
- **Resolution & format**: `image_size="2K"` default (`1K`/`2K`/`4K`/`8K`; **`512px` unsupported**; `task="upscale"` requires `2K`/`4K`/`8K`, rejects `1K`), explicit `mime_type="image/png"` (`opaque` defaults to JPEG), `background="opaque"` (`transparent` requires `image/png`), `thinking_level="medium"` (`minimal`/`medium`/`high`; **`low` rejected**; `svg_layering` requires `medium`/`high`), `timeout=300_000` ms.
- **Language**: Chinese-first for all visible slide text and supporting docs (see `Language Rule` below).
- **Default style**: [styles/terminal-tech-magazine.md](./styles/terminal-tech-magazine.md) when the user asks for `"终端风格"`, `"科技杂志风格"`, `"CodeBuddy 风格"`, or leaves style unspecified. *(`"CodeBuddy 风格"` / `"CodeBuddy 那种风格"` is retained solely as a legacy visual-style nickname for `terminal-tech-magazine`, not a platform or tool requirement.)*
- **Harmonized text density**:
  - **Cover**: 1 main title + 1 short subtitle + 1 strong visual anchor.
  - **Default inner slide**: 1 title + 1 short subtitle/takeaway + **`≤ 2–3` concise core points** (1 short line preferred, max 2; never paragraphs).
  - **Structured-list exceptions** (ultra-short scannable phrases only, never prose): TOC `3–6`, process/flow `3–5` (max `6`), framework `2–4` (max `5`, or `2×2`), timeline `3–5` (max `6`), data `1` main chart/metric + `2–3` short findings (max `4` tiny labels), checklist `4–6`. Visual lookbook/catalog grids may hold `2–5` **image** tiles while keeping text `≤ 2–3` short points.
  - **Dense mode / infographic**: Only when the user explicitly requests `"信息图"` or `"留存阅读型报告"`.
- **Layout role**: Cover slides may be expressive; inner slides are information-first, calm, spacious, with quiet backgrounds and subordinate imagery.
- **Style isolation**: Exactly one selected style source and one `Style Lock` per deck. Never mix unrelated styles or prior tasks unless the user explicitly asks for a hybrid style.
- **Component consistency**: Borders, cards, containers, dividers, arrows, corner radii, line weights, and footer metadata share one repeated system across all slides.
- **Header numbering & exceptions**: Normal inner slides use a uniform small top content-section header (`01  标题` — two digits + **two spaces** + short title, or `PART 1`), distinct from any optional footer physical page index (e.g., `03 / 12`). Exclude **cover**, **contents**, **divider**, and **thank-you** pages without consuming numbers.
- **Logo / wordmark policy**: **OFF by default** — do not ask `gemini-nano-banana-3` to draw logos, wordmarks, watermarks, or repeated brand labels; reserve a clean corner for fixed post-production overlay. Explicit opt-in only, with a warning about cross-page drift risk.
- **Date / time policy**: **OFF by default** (see `Date Rule` below). Never hardcode fake dates or model names in slide footers.
- **Page count**: Ask the user unless already given or delegated (`"你来定"`).
- **Multiple outputs**: Preserve one visual DNA while varying composition, page type, visual anchor, or emphasis.
- **No outer canvas border**: Forbid black/dark borders, glowing/neon outlines, or full-page rectangular frames touching the outer edge of final slides or `thumbnail-board.png`. Inset internal grids/dividers are allowed.
- **Per-slide single image**: Save each slide independently (`images/slide-01.png`, `slide-02.png`, ...; `%03d` for ≥100 slides). Never deliver a contact sheet/collage as final slides.
- **Two-pass thumbnail-first workflow**: Multi-page decks default to **Pass A** (`thumbnail-board.png` saved at **project root**, outside `images/`) using `4` (`2×2`), `6` (`3×2`/`2×3` with aspect-padding note), `9` (`3×3`), or `16` (`4×4`) slots where every tile matches the final slide ratio and extra slots hold style/system tiles; then **Pass B** generates full-res slides one by one referencing the approved board + `Style Lock`.
- **Gate 1 (`outline.md` + `prompts.md`)**: Output `outline.md` and `prompts.md` (with full `Style Lock`, Pass A prompt, and all Pass B prompts using **semantic negative prose** — never a `negative_prompt` API field) and pause for confirmation, **unless the user explicitly asks to skip confirmation and generate directly**.
- **Gate 2 (Final packaging)**: Show or list all generated images and wait for approval before assembling final `.zip`, **unless the user explicitly asks to skip image confirmation and package directly** (in which case label delivery notes as unreviewed/auto-packaged and keep single-slide revisions available).

## Request Classification Router

Classify every incoming request into one primary track before executing the workflow:

1. **Style extraction** (`提炼风格`): Analyze reference images/screenshots/decks/webpages/text via [references/style-interview.md](./references/style-interview.md).
2. **Style library operation** (save / list / rename `重命名` / update / call): Manage `styles/{kebab-case-name}.md` without modifying `SKILL.md`.
3. **Document-to-PPT / images** (`文档生成 PPT` / `文章配图` / `小红书信息图`): Understand source, confirm missing params, run Gate 1 → Pass A → Pass B → Gate 2.
4. **Redesign with saved style** (`重新设计` / `改版`): Apply one saved `Style Lock` consistently across an existing deck/outline/content.
5. **Targeted single-slide revision**: Modify only named slide(s) via [references/revision-workflow.md](./references/revision-workflow.md), preserving untouched pages.

## 17-Step Workflow (Compact)

See [references/workflow.md](./references/workflow.md) for the complete Chinese SOP.

1. **Classify request**: Pick one track from the Request Classification Router above.
2. **Style extraction (if needed)**: Analyze reference visual DNA using [references/style-interview.md](./references/style-interview.md); ask whether to save under `styles/{kebab-case-name}.md` (never overwrite `SKILL.md`).
3. **Select saved style**: Match explicit filename/Chinese name/alias in `styles/`; default to `terminal-tech-magazine` for `"终端风格"`, `"科技杂志风格"`, `"CodeBuddy 那种风格"` (legacy visual nickname only), or unspecified; ask if ambiguous. Extract its `Style Lock` as shared prefix; enforce strict style isolation.
4. **Understand source document**: Read Markdown/TXT/PDF/Word/PPT/outline/webpage; extract thesis, audience, 3–6 arguments, visualizable moments, suggested page count.
5. **Confirm missing material params**: Ask only what is missing (page count, ratio from 6 presets/14 NB3 ratios, resolution `2K` def, `image/png` def, density, opt-in dates/logos, Mode A images vs Mode B image-only PPTX vs Mode C `.zip`). Never ask if PPTX must be editable.
6. **Verify date/time (only if required)**: Check source doc → session env → system clock → reliable source; otherwise omit. Never invent dates.
7. **Select page types**: Map every slide to 1 type from [references/page-types.md](./references/page-types.md) (12 core types + optional `divider`/`thank-you` companion pages).
8. **Gate 1 — Write `outline.md` & `prompts.md`**: Include full `Style Lock`, Pass A prompt, and semantic-prose Pass B prompts. Pause for confirmation unless user explicitly skips.
9. **Pass A — `thumbnail-board.png`**: Generate `4`/`6`/`9`/`16`-slot board at project root (tile ratio = final slide ratio; extra slots = style/system tiles; note `6`-slot rectangular geometry padding or prefer `9`). Review with user unless explicitly skipped.
10. **Pass B — Full-res slide prompts & generation**: Only after Gate 1; pass `thumbnail-board.png` as continuity reference (`--ref` in API mode, up to 14 refs / ≤20 MB HTTP body / ~14 MB raw, or attached image in Antigravity `image-generator`) + `Style Lock` + page prompt. Declare `cover` vs `inner slide`. Never pass forbidden API params (`negative_prompt`, `seed`, `temperature`, `top_p`, `top_k`, `max_output_tokens`).
11. **Save individually**: Write `images/slide-01.png`, `slide-02.png`, ... (`%02d`, scaling to `%03d` at ≥100 slides). If the model returns a combined grid, treat it as a draft/reference and regenerate individually (lossless crop is secondary fallback only).
12. **Gate 2 — Present images for review**: List/preview all generated slides; confirm approval or identify pages to revise before building the final `.zip` (unless user explicitly skips).
13. **Revision loop (if needed)**: Follow [references/revision-workflow.md](./references/revision-workflow.md) — modify only targeted slides via multi-turn (`--previous-interaction-id`, API field `previous_interaction_id`, resending turn-scoped params, `store=True`), reference-image regen (`--ref`), or `v1beta` hard-mask (`硬蒙版（hard-mask）`) edit (`--base-image` + lossless binary PNG `--mask`, `1K`/`2K` max, omit `aspect_ratio` as output pins to `base_image`); keep versions in `versions/v1/`, `v2/` and log in `revision-log.md`; repeat Gate 2.
14. **Assemble image-only `deck.pptx`**: For Mode B/C, insert approved slides full-bleed using [scripts/assemble_pptx.py](./scripts/assemble_pptx.py) (blank layout, zero editable overlays).
15. **Package `.zip` (cross-platform)**: Run [scripts/package_delivery.py](./scripts/package_delivery.py) to build canonical `outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip` (images, `deck.pptx` if B/C, `outline.md`, `prompts.md`, plus `style-used.md`, `thumbnail-board.png`, `revision-log.md`, `generation-log.json` when present; `versions/` excluded unless `--include-versions`). Optionally **COPY** (never move) with `--copy-to DIR` to an existing user folder.
16. **Offer to save style**: If a new/refined style was created, ask whether to save it to `styles/{kebab-case-name}.md`.
17. **Final QC**: Verify style consistency, `zh-CN` CJK readability/OCR spot-check, alignment, harmonized density, unified containers, zero outer canvas borders (final + thumbnail board), header numbering & exceptions, zero style mixing, zero unconfirmed dates, zero logo drift or hardcoded model-name footers, one-image-per-slide, explicit NB3 params (`aspect_ratio`/`image_size`/`mime_type`), SynthID/C2PA awareness, secret-free `generation-log.json`, and complete `.zip` (flag unreviewed if Gate 2 was skipped).

## CLI Script Quick Reference

Always set `PYTHONDONTWRITEBYTECODE=1` so zero `__pycache__`/`.pyc` files enter the skill directory (required for Gemini Apps Skills packaging).

```bash
# 1) Offline dry-run validation + pixel dims + cost estimate (stdlib only, no API key)
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --prompt "封面页：深色科技杂志风，标题「AI 战略规划」，无外边框" \
  --aspect-ratio 16:9 --image-size 2K --mime-type image/png \
  --background opaque --thinking-level medium --timeout-ms 300000 \
  --out outputs/YYYY-MM-DD-project-title/images/slide-01.png --batch-estimate --dry-run

# 2) Pass B manifest batch (pass --log to project root; per-slide "refs" replaces CLI --ref!)
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/generate_slides.py \
  --manifest outputs/YYYY-MM-DD-project-title/manifest.json \
  --out-dir outputs/YYYY-MM-DD-project-title/images \
  --ref outputs/YYYY-MM-DD-project-title/thumbnail-board.png \
  --log outputs/YYYY-MM-DD-project-title/generation-log.json --max-retries 3 --timeout-ms 300000

# 3) Assemble full-bleed image-only PPTX (auto-skips thumbnail-board.*; --dry-run needs no python-pptx)
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/assemble_pptx.py \
  --images-dir outputs/YYYY-MM-DD-project-title/images --aspect-ratio 16:9 \
  --out outputs/YYYY-MM-DD-project-title/deck.pptx

# 4) Safe .zip delivery (stdlib only; --copy-to dir must exist; COPY not move; omit --require-pptx for Mode A)
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/package_delivery.py \
  --project-dir outputs/YYYY-MM-DD-project-title --require-pptx \
  --out outputs/YYYY-MM-DD-project-title/YYYY-MM-DD-project-title.zip

# 5) Validate skill package & Gemini Apps Skills upload constraints
PYTHONDONTWRITEBYTECODE=1 python3 .agents/skills/visual-style-ppt-gemini-nb3/scripts/validate_skill.py \
  --skill-dir .agents/skills/visual-style-ppt-gemini-nb3 --check-gemini-apps --json
```

*Exit codes*: `generate_slides.py` (`0` ok, `1` runtime/API `400`/`402`/`404`/safety/exhausted-retry/dep, `2` usage/validation, `3` auth `401`/`403`/missing key); `assemble_pptx.py` / `package_delivery.py` (`0`/`1`/`2`); `validate_skill.py` (`0` pass, `1` failed checks, `2` bad usage). Additional flags — `generate_slides.py` (`--task upscale|svg_layering`, `--base-image`/`--mask`, `--previous-interaction-id`, `--search`, `--enterprise --project ID --location global`, `--allow-legacy-model`, `--no-store`, `--clean-alpha`), `assemble_pptx.py` (`--allow-mixed-ratios`, `--strict-naming`, `--images`), `package_delivery.py` (`--include-versions`, `--copy-to`, `--require-pptx`) — are documented in [references/nano-banana-3-api.md](./references/nano-banana-3-api.md), [references/revision-workflow.md](./references/revision-workflow.md), and [references/output-package.md](./references/output-package.md).

## Invocation Examples

- `"调用终端风格，把这篇文章做成 PPT"`
- `"用 CodeBuddy 那种风格，把这个文档做成 PPT"` *(legacy visual-style alias for `terminal-tech-magazine`)*
- `"提炼这张图的风格，保存成一个可复用风格"`
- `"列出现在可用的 PPT 风格"`
- `"用保存的 terminal-tech-magazine 风格生成 10 页 PPT"`
- `"把这份 Markdown 做成 8 页图片版 PPT，16:9，2K，使用 gemini-nano-banana-3"`
- `"先给我 outline 和 prompts，我确认后再生成图片"`
- `"先跑 generate_slides.py --dry-run 校验 prompt 和费用预估，不要调用付费 API"`

## Language Rule

Default to **Chinese-first** for visible slide text (titles, section headers, module labels, takeaways, captions, explanatory copy) and all supporting documents (`outline.md`, `prompts.md`, `style-used.md`, `revision-log.md`, delivery notes). Preserve English proper nouns, product names, model IDs, code, API fields, and technical terms when clearer (e.g., `Gemini`, `Antigravity`, `Nano Banana 3`, `gemini-nano-banana-3`, `API`, `SDK`, `PPTX`, `XML/JSON`). In bilingual mode, Chinese leads and English supports.

## Date Rule

Visible dates, times, timestamps, `"today"`, export dates, and generated dates are **OFF by default**. Include them only when the source explicitly requires it, the user explicitly asks, or the topic is date-sensitive. Verify from: (1) user input → (2) session environment date → (3) local system clock/reliable source → (4) ask user. Never invent dates. Formats: Chinese `<YYYY年M月D日>`, technical/log `<YYYY-MM-DD>`, English design only `<MMM DD, YYYY>`. (Technical audit timestamps in `generation-log.json` or `revision-log.md` are non-visible metadata and must not be rendered onto slides.)

## Replaceable Styles & `Style Lock` Schema

Built-in styles live in `styles/`. To add a style, create `styles/{kebab-case-name}.md` following the canonical 11-section schema in [references/style-interview.md](./references/style-interview.md) — never overwrite `SKILL.md`. All built-in styles and saved templates share these exact headings:

`## Style Lock` · `## 色彩系统` · `## 页面类型适配` · `## 排版与信息密度` · `## 构图与边框规则` · `## 默认输出参数（gemini-nano-banana-3）` · `## 时间与日期规则` · `## Reuse Prompt Prefix` · `## 提示词骨架` · `## 负面约束（语义化描述）` · `## 质量检查`

Typography uses **relative hierarchy scales** (e.g., H1 width %, H2/module ratios), while safe margins (`4%–6%` default; `3.5%–5.5%` in `french-editorial-commerce`) and hairline borders/radii are **proportional visual references** that scale cleanly across `1K`–`8K`.
