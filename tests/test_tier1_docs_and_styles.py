"""Tier 1 opaque-box happy-path tests for skill docs, styles, frontmatter, and platform specs.

Covers F01-F16, F18-F25, F28 and upstream defects #1-#14 without inspecting
implementation internals. Zero skipTest calls on missing project deliverables.
"""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from helpers import (  # noqa: E402
    ALLOWED_ASPECT_RATIOS,
    BUILTIN_STYLES,
    CANONICAL_STYLE_HEADINGS,
    CLAUDE_ONLY_FRONTMATTER_KEYS,
    COMMON_ASPECT_RATIOS,
    DEFAULT_MODEL,
    EXPECTED_REFS,
    HAS_PYYAML,
    README_PATH,
    REFS_DIR,
    REQUIREMENTS_TXT,
    SKILL_DIR,
    SKILL_MD,
    STALE_IMAGE25_VARIANTS,
    STYLES_DIR,
    UPSTREAM_COMMIT,
    UPSTREAM_REPO,
    assert_dir_exists,
    assert_file_exists,
    cross_check_frontmatter_with_pyyaml,
    extract_changelog_defect_numbers,
    extract_code_fences,
    find_consecutive_duplicate_lines,
    find_section_matching,
    has_outer_border_ban,
    is_readme_verification_honest,
    parse_frontmatter,
    parse_md_sections,
    read_utf8,
)


def _skill_doc_files() -> list[Path]:
    assert_dir_exists(SKILL_DIR, "skill dir")
    files = [assert_file_exists(SKILL_MD, "SKILL.md")]
    for name in EXPECTED_REFS:
        files.append(assert_file_exists(REFS_DIR / name, f"references/{name}"))
    for name in BUILTIN_STYLES:
        files.append(assert_file_exists(STYLES_DIR / name, f"styles/{name}"))
    return files


class TestTier1DocsAndStyles(unittest.TestCase):
    # ------------------------------------------------------------------
    # F01: Single-Model Hard Enforcement & No-HTML Rule (defect #5)
    # ------------------------------------------------------------------
    def test_f01_single_model_and_no_html_pil_rule(self) -> None:
        targets = [
            ("SKILL.md", read_utf8(SKILL_MD)),
            ("references/workflow.md", read_utf8(REFS_DIR / "workflow.md")),
            ("references/output-package.md", read_utf8(REFS_DIR / "output-package.md")),
        ]
        for label, text in targets:
            with self.subTest(doc=label):
                self.assertIn(DEFAULT_MODEL, text, f"{label} must name {DEFAULT_MODEL}")
                # Must ban HTML/CSS, SVG mockup/render, canvas, browser screenshot, and PIL/Pillow generation
                # with explicit prohibition framing on the same line/table row (reject inverted "use HTML/PIL" text).
                self.assertRegex(text, r"(?i)html", f"{label} must mention banning HTML")
                self.assertRegex(text, r"(?i)svg", f"{label} must mention banning SVG rendering")
                self.assertRegex(text, r"(?i)canvas", f"{label} must mention banning canvas")
                self.assertRegex(text, r"(?i)(browser|浏览器|screenshot|截图)", f"{label} must ban browser screenshots")
                self.assertRegex(text, r"(?i)\b(PIL|Pillow)\b", f"{label} must explicitly address PIL/Pillow (defect #5)")
                ban_lines = [
                    ln for ln in text.splitlines()
                    if re.search(r"(?i)html", ln)
                    and re.search(r"(?i)svg", ln)
                    and re.search(r"(?i)canvas", ln)
                    and re.search(r"(?i)\b(PIL|Pillow)\b", ln)
                ]
                self.assertTrue(ban_lines, f"{label} must state the HTML/SVG/canvas/PIL ban in a unified rule/row")
                def _has_inverted_html_directive(line: str) -> bool:
                    for m in re.finditer(
                        r"(?i)(?:\buse\s+html\b|\brender\s+(?:slides?\s+)?(?:with|via|using)\s+html\b|(?:改用|使用|用)\s*html(?:(?![，,]\s*(?:请|改用|应当|应该|必须|务必|可以|允许))[^；;。！？!?\n]){0,45}(?:生成|渲染|绘制|制作))",
                        line,
                    ):
                        prefix = line[: m.start()]
                        suffix = line[m.end():]
                        if re.search(r"(?:严禁|禁止|不得|杜绝|切勿|不要|不允许|不能|不可|绝不|避免)\s*$", prefix):
                            continue
                        if re.search(
                            r"(?i)(?:\bdo\s+not|\bdon't|\bnever|\bmust\s+not|\bforbid\w*(?:\s+to)?|\bban\w*\s+from|\bnot\s+to|\bavoid)\s+$",
                            prefix,
                        ):
                            continue
                        # Ignore cautionary parenthetical examples (e.g., "（如错误地使用 HTML 生成，必须中止）").
                        if re.search(r"(?:如|若|如果|一旦)(?:错误地?|误|不小心|发现)\s*$", prefix):
                            continue
                        paren_open = max(prefix.rfind("（"), prefix.rfind("("))
                        paren_close = max(prefix.rfind("）"), prefix.rfind(")"))
                        if paren_open > paren_close:
                            pre_in_paren = prefix[paren_open + 1 :]
                            close_rel = re.search(r"[）)]", suffix)
                            post_in_paren = suffix[: close_rel.start()] if close_rel else suffix
                            if re.search(r"(?:如|若|如果|一旦).{0,10}(?:错误|误)", pre_in_paren) and re.search(
                                r"(?:中止|停止|报错|禁止|严禁|失败|拒绝)", post_in_paren
                            ):
                                continue
                        return True
                    return False

                self.assertTrue(
                    any(
                        re.search(r"(?i)(strictly\s+forbidden|forbidden|严禁使用|严禁|禁止|不得|never|do\s+not\s+use|\bban\w*)", ln)
                        and not _has_inverted_html_directive(ln)
                        for ln in ban_lines
                    ),
                    f"{label} HTML/SVG/canvas/PIL rule lacks prohibition framing or is inverted: {ban_lines}",
                )
                # Halt/error rule instead of silent fallback
                self.assertRegex(
                    text,
                    r"(?i)(halt|stop|停止|中止|报错|错误|unavailable|不可用|fail|拒绝|禁止静默|不要静默)",
                    f"{label} must specify halting/erroring when model unavailable",
                )
                # Permitted post-processing boundary (metadata/slice/PPTX/zip)
                self.assertRegex(text, r"(?i)(pptx|zip|metadata|元数据|切片|slice|后处理|post-?process)", f"{label} must state post-processing boundary")

    # ------------------------------------------------------------------
    # F02: Request Classification Router
    # ------------------------------------------------------------------
    def test_f02_request_classification_router(self) -> None:
        skill_text = read_utf8(SKILL_MD)
        wf_text = read_utf8(REFS_DIR / "workflow.md")
        combined = skill_text + "\n" + wf_text
        categories = {
            "style_extraction": r"(风格提取|提取风格|style extraction|extract.*style)",
            "style_library": r"(风格库|保存.*风格|调用.*风格|style library|manage.*style|重命名|列出)",
            "doc_to_ppt": r"(文档.*PPT|生成.*PPT|doc.*to.*ppt|文档转|图片页)",
            "redesign_with_style": r"(重绘|重做|套用.*风格|redesign|已有风格|saved style)",
            "single_slide_revision": r"(单页|局部|修改某一页|revision|targeted)",
        }
        # Locate dedicated router section (or explicit compact classify step) and verify ALL 5 categories INSIDE it.
        router_body = (
            find_section_matching(skill_text, r"(请求分类|路由|request\s+classif|\brouter\b)", level=2)
            or find_section_matching(wf_text, r"(请求分类|路由|request\s+classif|\brouter\b)", level=2)
        )
        if router_body is not None:
            items = re.findall(r"(?m)^\s*(?:[-*]|\d+\.|\|)\s+.{10,}", router_body)
            self.assertGreaterEqual(len(items), 5, "Router section must list >=5 non-trivial request entries")
            router_scope = router_body
        else:
            m_step = re.search(
                r"(?im)^\s*(?:[-*]|\d+\.)\s+\*{0,2}(?:Classify request|Request router|请求分类|路由)\*{0,2}\s*[:：](.+)$",
                skill_text + "\n" + wf_text,
            )
            self.assertIsNotNone(m_step, "Expected a dedicated request router section or explicit Classify request step")
            router_scope = m_step.group(1) if m_step else ""
        for name, pattern in categories.items():
            with self.subTest(category=name):
                self.assertRegex(router_scope, f"(?i){pattern}", f"Router section missing category {name}: {router_scope!r}")

    # ------------------------------------------------------------------
    # F03: Style Extraction & 8-Question Interview (defect #7)
    # ------------------------------------------------------------------
    def test_f03_style_extraction_and_8_question_interview(self) -> None:
        si_text = read_utf8(REFS_DIR / "style-interview.md")
        skill_text = read_utf8(SKILL_MD)
        # Accepted inputs
        self.assertRegex(si_text, r"(?i)(截图|图片|image|screenshot)")
        self.assertRegex(si_text, r"(?i)(PPT|deck|幻灯片)")
        self.assertRegex(si_text, r"(?i)(网页|webpage|url|链接)")
        self.assertRegex(si_text, r"(?i)(文字|文本|text|描述)")
        # Exactly 8 interview questions in the interview section (prefer H2 so H1 doc title does not shadow '## 访谈问题')
        interview_sec = (
            find_section_matching(si_text, r"(8\s*题|8\s*个|八题|八个|访谈|interview|question)", level=2)
            or find_section_matching(si_text, r"(8\s*题|8\s*个|八题|八个|访谈|interview|question)")
        )
        self.assertIsNotNone(interview_sec, "style-interview.md must have an interview/questions section")
        # Match strictly unindented top-level numbered items >=1 (no \s* so nested sub-items are ignored; \d+ catches 9+!)
        numbered = re.findall(r"(?m)^([1-9]\d*)\.\s+\S+", interview_sec or "")
        if not numbered:
            # Fallback only when no top-level numbered list is used (e.g., bulleted Q1..Q9)
            numbered = re.findall(r"(?m)^(?:[-*]\s+)?(?:\*\*)?Q([1-9]\d*)\b", interview_sec or "")
        self.assertEqual(
            numbered,
            ["1", "2", "3", "4", "5", "6", "7", "8"],
            f"Expected exact top-level interview questions 1..8, found {numbered}",
        )
        # Save target & no SKILL.md overwrite
        self.assertRegex(si_text + "\n" + skill_text, r"styles/[{<]?kebab-case", "Must specify saving to styles/{kebab-case-name}.md")
        self.assertRegex(si_text + "\n" + skill_text, r"(?i)(不要|禁止|不得|never|do not).{0,25}(覆盖|修改|写入|overwrite).{0,20}SKILL\.md")
        # Template contains canonical style headings
        for h in CANONICAL_STYLE_HEADINGS:
            with self.subTest(template_heading=h):
                self.assertIn(h, si_text, f"style-interview.md template missing canonical heading {h!r}")

    # ------------------------------------------------------------------
    # F04: Reusable Style Library & 3 Built-in Styles (defects #7, #9)
    # ------------------------------------------------------------------
    def test_f04_three_builtin_styles_exist_and_have_aliases(self) -> None:
        skill_text = read_utf8(SKILL_MD)
        for style_name in BUILTIN_STYLES:
            p = STYLES_DIR / style_name
            text = read_utf8(p)
            with self.subTest(style=style_name):
                self.assertGreater(len(text.strip()), 1500, f"{style_name} must be substantive (>1500 chars)")
                self.assertRegex(text, r"(?m)^#\s+\S+", f"{style_name} missing H1 display name")
                self.assertRegex(text, r"(?i)(别名|alias)", f"{style_name} missing aliases line")
                stem = style_name[:-3]
                self.assertIn(stem, skill_text, f"SKILL.md should reference built-in style {stem}")
        ttm = read_utf8(STYLES_DIR / "terminal-tech-magazine.md")
        self.assertRegex(ttm, r"(?i)(默认|default)", "terminal-tech-magazine.md must be marked as default style")
        if re.search(r"(?i)codebuddy", ttm):
            self.assertRegex(
                ttm,
                r"(?i)(别名|alias|昵称|nickname|视觉风格|历史)",
                "If CodeBuddy is retained in terminal-tech-magazine.md, it must be framed strictly as a style nickname/alias",
            )

    # ------------------------------------------------------------------
    # F05: Style Lock & Single-Style Isolation (defect #7)
    # ------------------------------------------------------------------
    def test_f05_style_lock_and_isolation_all_styles(self) -> None:
        skill_text = read_utf8(SKILL_MD)
        wf_text = read_utf8(REFS_DIR / "workflow.md")
        self.assertRegex(
            skill_text + "\n" + wf_text,
            r"(?i)(隔离|单一风格|不要混用|禁止混用|single[- ]style|isolation|do not mix|blend)",
        )
        required_lock_topics = {
            "hex_palette": r"#[0-9A-Fa-f]{6}",
            "typography_relative": r"(?i)(字体|排版|typography|relative|相对|层级|字号)",
            "container_border": r"(?i)(容器|边框|圆角|线宽|container|border|corner|line[- ]weight|线条)",
            "header_numbering": r"(?i)(编号|页眉|01|PART\s*1|numbering)",
            "logo_policy": r"(?i)(logo|词标|wordmark|水印|watermark)",
            "thumbnail_rule": r"(?i)(缩略图|thumbnail)",
            "style_isolation": r"(?i)(隔离|单一|混用|混搭|isolation|mix|single)",
            "language_rule": r"(?i)(中文|语言|language|Chinese|zh-CN)",
            "date_rule": r"(?i)(日期|时间|date|timestamp)",
        }
        for style_name in BUILTIN_STYLES:
            text = read_utf8(STYLES_DIR / style_name)
            with self.subTest(style=style_name):
                lock_body = find_section_matching(text, r"^Style Lock$", level=2)
                self.assertIsNotNone(lock_body, f"{style_name} missing exact '## Style Lock' heading")
                bullets = re.findall(r"(?m)^\s*(?:[-*]|\d+\.)\s+\S+", lock_body or "")
                self.assertGreaterEqual(len(bullets), 6, f"{style_name} ## Style Lock must have >=6 checklist items")
                hexes = re.findall(r"#[0-9A-Fa-f]{6}", text)
                self.assertGreaterEqual(len(hexes), 3, f"{style_name} must define >=3 hex colors")
                for topic, pat in required_lock_topics.items():
                    self.assertRegex(lock_body or "", pat, f"{style_name} ## Style Lock missing topic: {topic}")
                self.assertTrue(
                    has_outer_border_ban(lock_body or ""),
                    f"{style_name} ## Style Lock must explicitly forbid outer canvas borders (single-clause negated ban)",
                )

                prefix_body = find_section_matching(text, r"^Reuse Prompt Prefix$", level=2)
                self.assertIsNotNone(prefix_body, f"{style_name} missing '## Reuse Prompt Prefix' heading")
                self.assertGreaterEqual(len((prefix_body or "").strip()), 80, f"{style_name} Reuse Prompt Prefix too short")

                # Verify all canonical headings exist outside code fences in every built-in style
                section_headings = list(parse_md_sections(text).keys())
                for h in CANONICAL_STYLE_HEADINGS:
                    self.assertTrue(
                        any(h in sh for sh in section_headings),
                        f"{style_name} missing canonical heading {h!r} outside code fences (found: {section_headings})",
                    )
                # No raw negative_prompt API key inside prompt skeleton/negative prose
                neg_sec = find_section_matching(text, r"负面约束", level=2) or ""
                self.assertRegex(neg_sec, r"(?i)(语义|自然语言|prose|避免|不要|禁止)")

    # ------------------------------------------------------------------
    # F06: Document Understanding & Story Extraction
    # ------------------------------------------------------------------
    def test_f06_doc_understanding_and_story_extraction(self) -> None:
        combined = read_utf8(SKILL_MD) + "\n" + read_utf8(REFS_DIR / "workflow.md")
        for label, pat in (
            ("markdown", r"(?i)\b(md|markdown)\b"),
            ("txt", r"(?i)\btxt\b"),
            ("pdf", r"(?i)\bpdf\b"),
            ("word", r"(?i)\b(word|docx)\b"),
            ("ppt", r"(?i)\b(ppt|pptx)\b"),
            ("outline", r"(?i)(大纲|outline)"),
            ("webpage", r"(?i)(网页|webpage|url|链接)"),
            ("theme", r"(?i)(主题|theme)"),
            ("thesis", r"(?i)(核心观点|主论点|核心结论|thesis)"),
            ("audience", r"(?i)(受众|读者|audience)"),
            ("arguments_3_6", r"3\s*[–\-—到至~]\s*6"),
            ("visual_moments", r"(?i)(视觉|图表|visual)"),
            ("page_count", r"(?i)(页数|page\s*count|建议.*页)"),
        ):
            with self.subTest(item=label):
                self.assertRegex(combined, pat, f"Missing F06 element: {label}")

    # ------------------------------------------------------------------
    # F07: Pre-Generation Parameter Confirmation & 14 NB3 Ratios (defect #11)
    # ------------------------------------------------------------------
    def test_f07_parameter_confirmation_and_14_ratios(self) -> None:
        skill = read_utf8(SKILL_MD)
        wf = read_utf8(REFS_DIR / "workflow.md")
        api_doc = read_utf8(REFS_DIR / "nano-banana-3-api.md")
        out_doc = read_utf8(REFS_DIR / "output-package.md")
        combined = "\n".join([skill, wf, out_doc])
        self.assertIn("16:9", combined)
        self.assertIn("2K", combined)
        self.assertIn("image/png", combined)
        self.assertRegex(combined, r"(?i)(可编辑|editable).{0,30}(不要问|无需|不用问|不问|never ask|do not ask|跳过)|(不要问|无需|不用问|不问|never ask|do not ask).{0,35}(可编辑|editable)")
        # All 14 NB3 ratios must appear in workflow.md or nano-banana-3-api.md
        ratio_corpus = wf + "\n" + api_doc
        for ratio in ALLOWED_ASPECT_RATIOS:
            with self.subTest(ratio=ratio):
                self.assertRegex(ratio_corpus, rf"(?<![\d:]){re.escape(ratio)}(?![\d:])", f"Missing NB3 aspect ratio {ratio}")
        for preset in COMMON_ASPECT_RATIOS:
            self.assertIn(preset, skill + "\n" + wf, f"Common preset {preset} should be highlighted")

    # ------------------------------------------------------------------
    # F08: Chinese-First Language Policy (defect #9)
    # ------------------------------------------------------------------
    def test_f08_chinese_first_language_policy(self) -> None:
        skill = read_utf8(SKILL_MD)
        wf = read_utf8(REFS_DIR / "workflow.md")
        api_doc = read_utf8(REFS_DIR / "nano-banana-3-api.md")
        self.assertRegex(skill + "\n" + wf, r"(?i)(中文默认|默认.*中文|Chinese[- ]first|default.*Chinese|默认使用中文)")
        self.assertRegex(skill + "\n" + wf, r"(?i)(专有名词|产品名|模型名|proper nouns?|API|代码)")
        self.assertRegex(skill + "\n" + wf, r"(?i)(中文在前|中文为主|Chinese leads|中英双语)")
        self.assertRegex(wf + "\n" + api_doc, r"(?i)(zh-CN|CJK|汉字|中文.*可读性|OCR|文字.*核验|错别字)")
        for p in _skill_doc_files():
            txt = read_utf8(p)
            self.assertNotIn("Opus 4.6", txt, f"Stale Claude model example 'Opus 4.6' found in {p.name}")

    # ------------------------------------------------------------------
    # F09: Strict Date/Time Opt-In & Zero Hardcoded Dates (defect #14)
    # ------------------------------------------------------------------
    def test_f09_date_opt_in_and_no_hardcoded_dates(self) -> None:
        skill = read_utf8(SKILL_MD)
        wf = read_utf8(REFS_DIR / "workflow.md")
        self.assertRegex(skill + "\n" + wf, r"(?i)(默认不|默认禁用|默认禁止|disabled by default|opt[- ]in).{0,25}(日期|时间|date|timestamp)|(日期|时间|date|timestamp).{0,25}(默认不|默认禁用|默认关闭|disabled by default|opt[- ]in)")
        self.assertRegex(skill + "\n" + wf, r"(?i)(核验|真实|来源|环境|时钟|verify|clock|source)")
        ttm = read_utf8(STYLES_DIR / "terminal-tech-magazine.md")
        for bad_date in ("2026年4月24日", "2026-04-24", "APR 24, 2026"):
            self.assertNotIn(bad_date, ttm, f"Hardcoded example date {bad_date!r} must be removed from terminal-tech-magazine.md")
        self.assertRegex(ttm, r"<YYYY|YYYY年M月D日|YYYY-MM-DD", "terminal-tech-magazine.md should show placeholder date format")

    # ------------------------------------------------------------------
    # F10: Logo / Wordmark Policy (defect #4)
    # ------------------------------------------------------------------
    def test_f10_logo_policy_and_french_reconciliation(self) -> None:
        for label in ("SKILL.md", "references/workflow.md", "references/output-package.md"):
            txt = read_utf8(SKILL_DIR / label)
            self.assertRegex(txt, r"(?i)(logo|词标|wordmark|水印|watermark)")
            self.assertRegex(txt, r"(?i)(默认禁止|默认不|不要生成|不生成|no .*logo|exclude|预留|reserve)")
        french = read_utf8(STYLES_DIR / "french-editorial-commerce.md")
        # Must either prohibit logos by default OR gate behind explicit opt-in with drift warning
        self.assertRegex(
            french,
            r"(?i)(默认禁止|默认不|默认关闭|default.{0,12}(off|no|ban|disable)|仅.*明确要求|opt[- ]in|显式开启)",
            "french-editorial-commerce.md must reconcile logo conflict #4 with default-OFF / explicit opt-in",
        )
        if re.search(r"(?i)(opt[- ]in|显式|明确要求|允许.*品牌|允许.*词标)", french):
            self.assertRegex(
                french,
                r"(?i)(漂移|不一致|drift|跨页|consistency|风险|risk)",
                "french-editorial-commerce.md opt-in override must warn about cross-page drift risk",
            )

    # ------------------------------------------------------------------
    # F11: Page-Type Library (12 Types)
    # ------------------------------------------------------------------
    def test_f11_page_types_12_entries(self) -> None:
        pt = read_utf8(REFS_DIR / "page-types.md")
        concepts = {
            "cover": r"(封面|cover)",
            "contents": r"(目录|contents|toc)",
            "thesis": r"(观点|论点|金句|核心结论|thesis|statement)",
            "three_col": r"(三栏|3\s*栏|3-?col|three[- ]col)",
            "two_col": r"(双栏|两栏|2\s*栏|2-?col|two[- ]col|对比)",
            "process": r"(流程|步骤|process|flow)",
            "framework": r"(框架|架构|分层|framework|architecture)",
            "timeline": r"(时间线|路线图|timeline|roadmap)",
            "data": r"(数据|指标|图表|data|metric)",
            "case_study": r"(案例|case\s*study)",
            "checklist": r"(清单|checklist)",
            "conclusion": r"(总结|结尾|致谢|conclusion|closing|thank)",
        }
        for cname, pat in concepts.items():
            with self.subTest(page_type=cname):
                self.assertRegex(pt, f"(?i){pat}", f"page-types.md missing page type: {cname}")
        # Check cover expressive vs inner calm separation (guard against negated/inverted text)
        role_clauses = re.split(r"(?:\r?\n|[；;。！？!?]+|\.\s+)", pt)
        cover_ok = any(
            re.search(r"(?i)(?:封面.{0,45}(?:表现力|张力|视觉冲击|强视觉锚点|强视觉|强表现|expressive)|cover(?:\s+slides?)?.{0,30}expressive|expressive.{0,30}cover)", c)
            and not re.search(r"(?i)(?:禁止|不得|不需要|不该|不要|avoid|never|\bno\b|\bnot\b).{0,18}(?:表现力|张力|视觉冲击|强视觉锚点|强视觉|expressive)", c)
            for c in role_clauses
        )
        inner_ok = any(
            re.search(r"(?i)(?:内页.{0,45}(?:克制|冷静|清晰|calm|信息优先)|inner(?:\s+slides?)?.{0,30}(?:calm|information-first|restrained)|calm.{0,30}inner)", c)
            and not re.search(r"(?i)(?:禁止|不得|不需要|不该|不要|avoid|never|\bno\b|\bnot\b).{0,18}(?:克制|冷静|calm|信息优先)", c)
            for c in role_clauses
        )
        self.assertTrue(cover_ok, "page-types.md must positively describe expressive cover slides (not negated)")
        self.assertTrue(inner_ok, "page-types.md must positively describe calm/information-first inner slides (not negated)")

    # ------------------------------------------------------------------
    # F12: Header Numbering & Exception Rules
    # ------------------------------------------------------------------
    def test_f12_header_numbering_and_exceptions(self) -> None:
        for path in [SKILL_MD, REFS_DIR / "workflow.md", *[STYLES_DIR / s for s in BUILTIN_STYLES]]:
            txt = read_utf8(path)
            with self.subTest(doc=path.name):
                self.assertRegex(txt, r"(?i)(编号|01\s|PART\s*1|numbering)", f"{path.name} missing header numbering rule")
                self.assertRegex(txt, r"(?i)(封面|cover)")
                self.assertRegex(txt, r"(?i)(目录|contents|toc)")
                self.assertRegex(txt, r"(?i)(过渡|分隔|章节|divider|section[- ]break)")
                self.assertRegex(txt, r"(?i)(致谢|结尾|结束|thank|closing)")
                self.assertRegex(txt, r"(?i)(不占|跳过|不消耗|不计入|without consuming|do not consume|skip)")

    # ------------------------------------------------------------------
    # F13: No Outer Canvas Border Rule (defect #7)
    # ------------------------------------------------------------------
    def test_f13_no_outer_canvas_border_all_docs_and_styles(self) -> None:
        for path in [SKILL_MD, REFS_DIR / "workflow.md"]:
            txt = read_utf8(path)
            with self.subTest(doc=path.name):
                self.assertTrue(
                    has_outer_border_ban(txt),
                    f"{path.name} must contain a single-clause negated outer-canvas-border ban (not parenthetical or margin)",
                )
                self.assertRegex(txt, r"(?i)(缩略图|thumbnail)")
        for s in BUILTIN_STYLES:
            txt = read_utf8(STYLES_DIR / s)
            lock_body = find_section_matching(txt, r"^Style Lock$", level=2) or ""
            with self.subTest(style=s):
                self.assertTrue(
                    has_outer_border_ban(lock_body),
                    f"{s} ## Style Lock must explicitly forbid outer canvas borders",
                )
                self.assertRegex(lock_body, r"(?i)(缩略图|thumbnail)")

    # ------------------------------------------------------------------
    # F14: Harmonized Text-Density Policy (defect #2)
    # ------------------------------------------------------------------
    def test_f14_harmonized_text_density(self) -> None:
        targets = [SKILL_MD, REFS_DIR / "workflow.md", REFS_DIR / "page-types.md", *[STYLES_DIR / s for s in BUILTIN_STYLES]]
        for p in targets:
            txt = read_utf8(p)
            with self.subTest(doc=p.name):
                self.assertRegex(txt, r"(≤\s*2\s*[–\-—~]\s*3|2\s*[–\-—~]\s*3\s*个|不超过\s*3|<=\s*3|≤\s*3)", f"{p.name} must state default <=2-3 core points")
        pt = read_utf8(REFS_DIR / "page-types.md")
        self.assertRegex(pt, r"(?i)(例外|exception)")
        self.assertRegex(pt, r"3\s*[–\-—~]\s*5")
        self.assertRegex(pt, r"(?i)(清单|checklist).{0,25}(6|六)")
        # Ensure terminal-tech-magazine.md has no stale unqualified 2-4 / 3-5 default clash
        ttm = read_utf8(STYLES_DIR / "terminal-tech-magazine.md")
        density_sec = find_section_matching(ttm, r"排版与信息密度", level=2) or ttm
        # If 3-5 appears in density section, it must be tagged as an exception
        for m in re.finditer(r"2\s*[–\-—~]\s*4\s*个?(要点|信息点|核心)", density_sec):
            ctx = density_sec[max(0, m.start() - 30):m.end() + 30]
            self.fail(f"Unreconciled legacy '2-4' point count in terminal-tech-magazine.md: {ctx!r}")
        for m in re.finditer(r"3\s*[–\-—~]\s*5\s*个?(要点|信息点|核心|短句)", density_sec):
            ctx = density_sec[max(0, m.start() - 60):m.end() + 60]
            self.assertRegex(ctx, r"(?i)(例外|结构化|清单|目录|时间线|流程|对比|exception)", f"Unqualified 3-5 default in terminal-tech-magazine.md: {ctx!r}")

    # ------------------------------------------------------------------
    # F15: outline.md & prompts.md Pre-Generation Gate
    # ------------------------------------------------------------------
    def test_f15_outline_and_prompts_gate(self) -> None:
        combined = read_utf8(SKILL_MD) + "\n" + read_utf8(REFS_DIR / "workflow.md")
        self.assertIn("outline.md", combined)
        self.assertIn("prompts.md", combined)
        self.assertIn("Style Lock", combined)
        self.assertRegex(combined, r"(?i)(thumbnail-board|缩略图板|Pass\s*A)")
        self.assertRegex(combined, r"(?i)(语义化|semantic negative|自然语言.*负面|禁止.*negative_prompt)")
        self.assertRegex(combined, r"(?i)(暂停|确认|pause|confirm)")
        self.assertRegex(combined, r"(?i)(跳过|直接生成|skip)")

    # ------------------------------------------------------------------
    # F16: Two-Pass Thumbnail-First Workflow (defects #3, #13)
    # ------------------------------------------------------------------
    def test_f16_two_pass_thumbnail_board_all_4_docs(self) -> None:
        for rel in ("SKILL.md", "references/workflow.md", "references/output-package.md", "references/revision-workflow.md"):
            txt = read_utf8(SKILL_DIR / rel)
            with self.subTest(doc=rel):
                self.assertIn("thumbnail-board.png", txt, f"{rel} must reference thumbnail-board.png (defect #3/#13)")
                self.assertRegex(txt, r"(?i)(Pass\s*A|第一轮|缩略图板)", f"{rel} must describe Pass A thumbnail workflow")
        wf = read_utf8(REFS_DIR / "workflow.md")
        for slots in ("4", "6", "9", "16"):
            self.assertRegex(wf, rf"(?<!\d){slots}(?!\d)", f"workflow.md must mention {slots}-slot thumbnail grid")
        self.assertRegex(wf, r"(?i)(Pass\s*B|第二轮|逐页.*高清|逐页生成)")

    # ------------------------------------------------------------------
    # F18: Post-Generation Review & Final Packaging Gate (defect #12)
    # ------------------------------------------------------------------
    def test_f18_final_packaging_gate_and_skip_parity(self) -> None:
        for rel in ("SKILL.md", "references/workflow.md", "references/output-package.md"):
            txt = read_utf8(SKILL_DIR / rel)
            with self.subTest(doc=rel):
                self.assertRegex(txt, r"(?i)(预览|列出|审查|review|preview)")
                self.assertRegex(txt, r"(?i)(\.zip|打包|package)")
                self.assertRegex(txt, r"(?i)(跳过|无需确认|直接打包|skip|explicit)", f"{rel} missing skip-confirmation parity (defect #12)")

    # ------------------------------------------------------------------
    # F19: Targeted Revision & Versioning Docs (defect #13)
    # ------------------------------------------------------------------
    def test_f19_revision_workflow_docs(self) -> None:
        rv = read_utf8(REFS_DIR / "revision-workflow.md")
        for label, pat in (
            ("previous_interaction_id", r"previous_interaction_id"),
            ("store_true", r"store\s*=\s*True|store.*true"),
            ("turn_scoped", r"(?i)(turn[- ]scoped|每轮|重传|resend|response_format)"),
            ("base_image", r"base_image"),
            ("mask", r"(?i)(binary|二值|mask|蒙版)"),
            ("exif", r"(?i)exif"),
            ("max_1k_2k", r"(?i)(1K|2K).{0,25}(上限|max|最大|不支持\s*4K|拒绝\s*4K)"),
            ("versions_dir", r"versions/v1"),
            ("revision_log", r"revision-log\.md"),
            ("tree_outline", r"outline\.md"),
            ("tree_style_used", r"style-used\.md"),
            ("tree_zip", r"\.zip"),
        ):
            with self.subTest(item=label):
                self.assertRegex(rv, pat, f"revision-workflow.md missing {label}")

    # ------------------------------------------------------------------
    # F20: Output Package Docs (defects #1, #10, #13)
    # ------------------------------------------------------------------
    def test_f20_output_package_docs_and_defects(self) -> None:
        op = read_utf8(REFS_DIR / "output-package.md")
        # Defect #1: zero consecutive identical non-empty lines
        for path in [SKILL_MD, *[REFS_DIR / r for r in EXPECTED_REFS]]:
            dups = find_consecutive_duplicate_lines(read_utf8(path))
            self.assertEqual(dups, [], f"Consecutive duplicate lines in {path.name} (defect #1): {dups}")
        # Defect #10: undefined phrase removed and replaced with svg_layering / separate workflow
        self.assertNotIn("普通 presentations workflow", op, "Defect #10 phrase must be removed")
        self.assertRegex(op, r"(?i)(svg_layering|独立.*可编辑|separate.*editable)")
        # 3 modes & cross-platform save path (not macOS-only ~/Downloads mandate)
        self.assertRegex(op, r"(?i)(Mode\s*A|模式\s*A)")
        self.assertRegex(op, r"(?i)(Mode\s*B|模式\s*B)")
        self.assertRegex(op, r"(?i)(Mode\s*C|模式\s*C)")
        self.assertRegex(op, r"(?i)(Windows|Linux|macOS|跨平台|cross[- ]platform)")
        self.assertRegex(op, r"(?i)(复制|copy).{0,25}(不移动|而非移动|not move|never move)|(不移动|never move).{0,25}(复制|copy)")
        self.assertIn("style-used.md", op)
        self.assertIn("revision-log.md", op)
        self.assertIn("generation-log.json", op)
        self.assertRegex(op, r"13\.333")

    # ------------------------------------------------------------------
    # F21: Final Quality Check Checklist
    # ------------------------------------------------------------------
    def test_f21_final_qc_checklist(self) -> None:
        combined = read_utf8(SKILL_MD) + "\n" + read_utf8(REFS_DIR / "workflow.md")
        qc_items = {
            "style_consistency": r"(?i)(风格一致|consistency)",
            "zh_readability": r"(?i)(中文可读|zh-CN|文字清晰|错别字)",
            "alignment": r"(?i)(对齐|alignment)",
            "density": r"(?i)(密度|density|要点)",
            "borders": r"(?i)(边框|border)",
            "no_outer_border": r"(?i)(外框|outer.{0,10}border|黑框)",
            "no_style_mix": r"(?i)(混用|混搭|style mixing|隔离)",
            "no_fake_dates": r"(?i)(虚构日期|假日期|fake date|真实日期|日期)",
            "logo_policy": r"(?i)(logo|词标|水印)",
            "one_image_per_slide": r"(?i)(一页一图|每页.*独立|one[- ]image[- ]per[- ]slide|slide-01)",
            "output_params": r"(?i)(参数|比例|分辨率|aspect_ratio|image_size)",
            "synthid_c2pa": r"(?i)(SynthID|C2PA)",
            "package_completeness": r"(?i)(完整|completeness|zip|打包)",
        }
        for name, pat in qc_items.items():
            with self.subTest(qc=name):
                self.assertRegex(combined, pat, f"QC checklist missing {name}")

    # ------------------------------------------------------------------
    # F22: Post-Delivery Style Save Prompt
    # ------------------------------------------------------------------
    def test_f22_post_delivery_style_save_prompt(self) -> None:
        for path in (SKILL_MD, REFS_DIR / "workflow.md", REFS_DIR / "style-interview.md"):
            txt = read_utf8(path)
            with self.subTest(doc=path.name):
                self.assertRegex(
                    txt,
                    r"(?i)(?:保存[^\n]{0,25}(?:风格|style)|save[^\n]{0,25}style)[^\n]{0,100}(?:复用|styles/|reuse|下次|模板)",
                    f"{path.name} should prompt saving newly extracted/refined style for reuse under styles/",
                )

    # ------------------------------------------------------------------
    # F23: Cross-Platform agentskills.io Format (defect #9)
    # ------------------------------------------------------------------
    def test_f23_frontmatter_and_portability(self) -> None:
        text = read_utf8(SKILL_MD)
        lines = text.splitlines()
        self.assertLess(len(lines), 500, f"SKILL.md must be <500 lines (got {len(lines)})")
        fm, body = parse_frontmatter(text)
        self.assertTrue(body.strip(), "SKILL.md body must be non-empty")
        # Real SKILL.md must omit license, allowed-tools, and all Claude-only keys
        allowed_real = {"name", "description", "compatibility", "metadata"}
        extra = set(fm.keys()) - allowed_real
        self.assertEqual(extra, set(), f"Real SKILL.md frontmatter has forbidden/unexpected keys: {sorted(extra)}")
        for bad in ("license", "allowed-tools", *CLAUDE_ONLY_FRONTMATTER_KEYS):
            self.assertNotIn(bad, fm, f"Real SKILL.md must omit top-level key {bad!r}")
        self.assertEqual(fm.get("name"), "visual-style-ppt-gemini-nb3")
        self.assertEqual(fm.get("name"), SKILL_DIR.name)
        desc = fm.get("description")
        self.assertIsInstance(desc, str)
        self.assertGreaterEqual(len(desc.strip()), 1)
        self.assertLessEqual(len(desc), 1024, f"description too long: {len(desc)} > 1024")
        compat = fm.get("compatibility")
        self.assertIsInstance(compat, str)
        self.assertLessEqual(len(compat), 500, f"compatibility too long: {len(compat)} > 500")
        meta = fm.get("metadata")
        self.assertIsInstance(meta, dict)
        for k, v in meta.items():
            self.assertIsInstance(k, str)
            self.assertIsInstance(v, str, f"metadata[{k!r}] must be a string, got {type(v)}")
        self.assertEqual(meta.get("version"), "2.0.0")
        self.assertEqual(meta.get("image-model"), DEFAULT_MODEL)
        self.assertEqual(meta.get("api-surface"), "interactions-v1beta")
        self.assertEqual(meta.get("upstream-repo"), UPSTREAM_REPO)
        self.assertEqual(meta.get("upstream-commit"), UPSTREAM_COMMIT)
        self.assertTrue(meta.get("license-note"), "metadata.license-note must be non-empty")

        # Zero legacy Codex/OpenAI artifacts anywhere in skill dir
        self.assertFalse((SKILL_DIR / "agents" / "openai.yaml").exists())
        forbidden_tokens = ("openai.yaml", "~/.codex", "$visual-style-ppt", "TodoWrite", "MultiEdit", "WebFetch")
        for p in sorted(SKILL_DIR.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in {".md", ".txt", ".yaml", ".yml", ".py"}:
                continue
            if p.name == "validate_skill.py" and p.parent.name == "scripts":
                continue  # Validator script intentionally holds literal banned strings for scanning
            txt = read_utf8(p)
            rel = p.relative_to(SKILL_DIR).as_posix()
            for tok in forbidden_tokens:
                self.assertNotIn(tok, txt, f"Forbidden legacy/platform token {tok!r} found in {rel}")

    @unittest.skipUnless(
        HAS_PYYAML,
        "Optional PyYAML not installed; run in temp venv (see TEST_INFRA.md) for yaml.safe_load cross-check.",
    )
    def test_f23_pyyaml_frontmatter_cross_check(self) -> None:
        text = read_utf8(SKILL_MD)
        stdlib_fm, _ = parse_frontmatter(text)
        yaml_fm = cross_check_frontmatter_with_pyyaml(text)
        self.assertEqual(set(yaml_fm.keys()), {"name", "description", "compatibility", "metadata"})
        self.assertEqual(yaml_fm["name"], stdlib_fm["name"])
        self.assertLessEqual(len(yaml_fm["description"].strip()), 1024)
        self.assertLessEqual(len(yaml_fm["compatibility"]), 500)
        self.assertTrue(all(isinstance(k, str) and isinstance(v, str) for k, v in yaml_fm["metadata"].items()))

    # ------------------------------------------------------------------
    # F24: nano-banan-3 -> gemini-nano-banana-3 Migration (defects #6, #8)
    # ------------------------------------------------------------------
    def test_f24_model_migration_and_api_doc_warnings(self) -> None:
        for p in _skill_doc_files():
            txt = read_utf8(p)
            rel = p.relative_to(SKILL_DIR).as_posix()
            for variant in STALE_IMAGE25_VARIANTS:
                self.assertNotIn(variant, txt, f"Stale upstream model string {variant!r} found in {rel}")
        # Defect #8: terminal-tech-magazine.md footer has no hardcoded model name
        ttm = read_utf8(STYLES_DIR / "terminal-tech-magazine.md")
        self.assertNotIn("IMAGE2.5", ttm)
        self.assertNotIn("AI TOOL NOTES / gemini-nano-banana-3", ttm)
        self.assertNotIn("AI TOOL NOTES / IMAGE", ttm)

        api_doc = read_utf8(REFS_DIR / "nano-banana-3-api.md")
        for label, pat in (
            ("typo_note", r"nano-banan-3"),
            ("official_model", r"gemini-nano-banana-3"),
            ("paid_tier", r"(?i)(paid|付费|no free|无免费)"),
            ("reject_layers", r"gemini-nano-banana-3-layers"),
            ("reject_transparent", r"gemini-nano-banana-3-transparent"),
            ("third_party", r"(?i)(OpenRouter|fal\.ai|Replicate)"),
            ("imagen_shutdown", r"(?i)imagen"),
            ("preview_shutdown", r"gemini-3\.1-flash-image-preview"),
            ("flash25_mar2027", r"(?i)(gemini-2\.5-flash-image).{0,120}(2027|Mar|3月)"),
            ("flash31_cost", r"gemini-3\.1-flash-image"),
            ("pro3_cost", r"gemini-3-pro-image"),
        ):
            with self.subTest(item=label):
                self.assertRegex(api_doc, pat, f"nano-banana-3-api.md missing {label}")

    # ------------------------------------------------------------------
    # F25: Dual-Mode Antigravity & API Generation Architecture
    # ------------------------------------------------------------------
    def test_f25_dual_mode_architecture_docs(self) -> None:
        combined = "\n".join([
            read_utf8(SKILL_MD),
            read_utf8(REFS_DIR / "nano-banana-3-api.md"),
            read_utf8(REFS_DIR / "platform-setup.md"),
        ])
        for label, pat in (
            ("antigravity_subagent", r"image-generator"),
            ("rolling_allowance", r"(?i)(rolling|配额|allowance|3\s*(次|attempts))"),
            ("sdk_version", r"3\.8\.0"),
            ("sdk_rec", r"3\.12\.0"),
            ("builtin_default_warning", r"BuiltinTools\.GENERATE_IMAGE"),
            ("lite_default_id", r"gemini-3\.1-flash-lite-image"),
            ("cli_name", r"gemini-api"),
            ("cli_key_warning", r"(?i)GEMINI_API_KEY.{0,80}(only|仅|忽略|ignore)"),
            ("enterprise", r"enterprise\s*=\s*True|enterprise"),
            ("global_location", r'location\s*=\s*"global"|"global"'),
            ("v1beta1", r"v1beta1"),
        ):
            with self.subTest(item=label):
                self.assertRegex(combined, pat, f"Docs missing F25 element: {label}")

    # ------------------------------------------------------------------
    # F28: Platform Setup & README.md (defects #9, #14)
    # ------------------------------------------------------------------
    def test_f28_platform_setup_and_readme(self) -> None:
        ps = read_utf8(REFS_DIR / "platform-setup.md")
        self.assertRegex(ps, r"(?i)Antigravity")
        self.assertRegex(ps, r"(?i)(Gemini CLI|@google/gemini-cli)")
        self.assertRegex(ps, r"(?i)(2026.*6.*18|June\s*18,?\s*2026)")
        self.assertRegex(ps, r"\bagy\b")
        self.assertRegex(ps, r"(?i)(Gemini Apps|ZIP)")
        self.assertIn("hooks.json", ps)
        self.assertRegex(ps, r"(?i)(根目录|plugin root|root)")
        # JSON templates must parse
        json_blocks = extract_code_fences(ps, lang="json")
        self.assertGreaterEqual(len(json_blocks), 2, "platform-setup.md must include plugin.json and gemini-extension.json templates")
        parsed_objs = [json.loads(body) for _, body in json_blocks]
        has_env_var = any(
            isinstance(obj.get("settings"), list)
            and any(isinstance(s, dict) and s.get("envVar") == "GEMINI_API_KEY" for s in obj["settings"])
            for obj in parsed_objs if isinstance(obj, dict)
        )
        self.assertTrue(has_env_var, "gemini-extension.json template must declare settings[].envVar == 'GEMINI_API_KEY'")

        # README.md checks
        readme = read_utf8(README_PATH)
        self.assertGreaterEqual(
            len(re.findall(r"[\u4e00-\u9fff]", readme)),
            20,
            "README.md must contain Chinese section",
        )
        self.assertRegex(readme, r"(?i)(overview|installation|usage|migration|changelog|gemini)", "README.md must contain English section")
        self.assertIn(UPSTREAM_REPO, readme)
        self.assertIn(UPSTREAM_COMMIT, readme)
        # Honest no-LICENSE provenance (must NOT falsely claim MIT/Apache license granted)
        self.assertRegex(readme, r"(?i)(无\s*LICENSE|没有\s*LICENSE|no\s+(upstream\s+)?LICENSE|licenseInfo.*null|未提供\s*LICENSE)")
        self.assertNotRegex(readme, r"(?i)\b(Licensed under (the )?MIT|License:\s*MIT|Apache[- ]2\.0 License)\b")
        # Structured 14-defect changelog entries inside changelog/defect section (not scattered digits)
        defect_nums = extract_changelog_defect_numbers(readme)
        self.assertEqual(
            defect_nums,
            set(range(1, 15)),
            f"README.md changelog section must list structured entries for defects #1..#14; found {sorted(defect_nums)}",
        )
        # Honest verification status (reject bogus live paid API claims; require offline/unexecuted disclosure)
        honest_ok, honest_reason = is_readme_verification_honest(readme)
        self.assertTrue(honest_ok, honest_reason)

        # requirements.txt check
        req = read_utf8(REQUIREMENTS_TXT)
        for pkg in ("google-genai", "python-pptx", "Pillow", "PyYAML"):
            self.assertIn(pkg, req, f"requirements.txt missing {pkg}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
