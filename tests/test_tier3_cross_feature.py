"""Tier 3 opaque-box cross-feature combination and contract-parity tests (T3-01 .. T3-12)."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from fixtures import (  # noqa: E402
    build_minimal_pptx_bytes,
    make_rgb_png,
    make_svg_bytes,
)
from helpers import (  # noqa: E402
    ALLOWED_ASPECT_RATIOS,
    ALLOWED_IMAGE_SIZES,
    ASSEMBLE_PPTX,
    BUILTIN_STYLES,
    CANONICAL_STYLE_HEADINGS,
    DEFAULT_MODEL,
    DIST_ZIP,
    EXACT_PIXELS,
    EXPECTED_REFS,
    EXPECTED_SCRIPTS,
    GENERATE_SLIDES,
    HAS_PPTX,
    MAX_GEMINI_APPS_BYTES,
    NB3_BATCH_COST_USD,
    NB3_STANDARD_COST_USD,
    PACKAGE_DELIVERY,
    README_PATH,
    REFS_DIR,
    REQUIREMENTS_TXT,
    SKILL_DIR,
    SKILL_MD,
    STALE_IMAGE25_VARIANTS,
    STYLES_DIR,
    UPSTREAM_COMMIT,
    VALIDATE_SKILL,
    assert_file_exists,
    assert_no_secrets,
    create_fake_genai_env,
    extract_assemble_plan,
    extract_changelog_defect_numbers,
    extract_code_fences,
    extract_cost_usd,
    extract_doc_flags_for_script,
    extract_dry_run_payloads,
    extract_pixel_dims,
    find_bytecode_artifacts,
    find_consecutive_duplicate_lines,
    find_forbidden_keys,
    find_section_matching,
    has_outer_border_ban,
    inspect_pptx,
    inspect_zip_safety,
    is_readme_verification_honest,
    make_image_step_response,
    normalize_generation_log,
    parse_frontmatter,
    parse_help_flags,
    parse_json_stdout,
    parse_md_sections,
    parse_validate_json,
    read_trace,
    read_utf8,
    run_script,
    sha256_bytes,
    sha256_file,
    snapshot_tree,
)


class TestTier3CrossFeature(unittest.TestCase):
    # ------------------------------------------------------------------
    # T3-01: Manifest + --ref thumbnail-board + dry-run -> assemble -> package
    # ------------------------------------------------------------------
    def test_t3_01_manifest_ref_board_to_assemble_and_package(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "deck-t301"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            board = proj / "thumbnail-board.png"
            board.write_bytes(make_rgb_png(640, 360, (10, 15, 25)))
            (proj / "outline.md").write_text("# 大纲\n\n四页演示", encoding="utf-8")
            (proj / "prompts.md").write_text("# 提示词\n\nStyle Lock", encoding="utf-8")
            (proj / "style-used.md").write_text("# terminal-tech-magazine\n", encoding="utf-8")

            manifest = proj / "manifest.json"
            manifest.write_text(
                json.dumps({
                    "defaults": {
                        "aspect_ratio": "16:9",
                        "image_size": "2K",
                        "mime_type": "image/png",
                        "background": "opaque",
                        "thinking_level": "medium",
                        "refs": [str(board)],
                    },
                    "slides": [
                        {"slide_id": f"slide-{i:02d}", "prompt": f"第 {i} 页中文标题"}
                        for i in range(1, 5)
                    ],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            r_gen = run_script(
                GENERATE_SLIDES,
                ["--manifest", str(manifest), "--out-dir", str(imgs), "--ref", str(board), "--dry-run"],
            )
            self.assertEqual(r_gen.returncode, 0, r_gen.combined)
            d_gen = parse_json_stdout(r_gen)
            payloads = extract_dry_run_payloads(d_gen)
            self.assertEqual(len(payloads), 4)
            for pl in payloads:
                self.assertEqual(find_forbidden_keys(pl), [])
                self.assertEqual(pl.get("model"), DEFAULT_MODEL)
            cost = extract_cost_usd(d_gen)
            self.assertIsNotNone(cost)
            self.assertAlmostEqual(cost, NB3_STANDARD_COST_USD["2K"] * 4, delta=0.001)

            # Populate simulated slide images & generation log
            for i in range(1, 5):
                (imgs / f"slide-{i:02d}.png").write_bytes(make_rgb_png(640, 360, (i * 15, 30, 50)))
            (imgs / "thumbnail-board.png").write_bytes(board.read_bytes())
            (proj / "generation-log.json").write_text("[]", encoding="utf-8")

            r_ap = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--aspect-ratio", "16:9", "--dry-run"])
            self.assertEqual(r_ap.returncode, 0, r_ap.combined)
            names, dims, _ = extract_assemble_plan(parse_json_stdout(r_ap))
            self.assertEqual(names, [f"slide-{i:02d}.png" for i in range(1, 5)])
            self.assertNotIn("thumbnail-board.png", names)
            self.assertAlmostEqual(dims[0], 13.333, delta=0.01)
            self.assertAlmostEqual(dims[1], 7.5, delta=0.01)

            out_zip = proj / "deck-t301.zip"
            r_pd = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip)])
            self.assertEqual(r_pd.returncode, 0, r_pd.combined)
            info = inspect_zip_safety(out_zip)
            self.assertIsNone(info["bad_member"])
            for member in ("outline.md", "prompts.md", "style-used.md", "thumbnail-board.png", "generation-log.json", "images/slide-01.png", "images/slide-04.png"):
                self.assertIn(member, info["file_names"])

    # ------------------------------------------------------------------
    # T3-02: Mocked steps[] SVG + PNG + log -> package_delivery + assemble safety
    # ------------------------------------------------------------------
    def test_t3_02_svg_layering_steps_to_package_and_assemble_safety(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "svg-proj"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            (proj / "outline.md").write_text("# SVG Companion\n", encoding="utf-8")
            (proj / "prompts.md").write_text("# Prompts\n", encoding="utf-8")
            log_path = proj / "generation-log.json"
            svg_b = make_svg_bytes("核心架构图")
            png_b = make_rgb_png(320, 180, (12, 24, 36))
            secret = "SENTINEL_SVG_KEY_777"
            sdk, _, env = create_fake_genai_env(
                Path(td) / "sdk",
                [make_image_step_response("int_svg_t302", [("image/svg+xml", svg_b), ("image/png", png_b)], output_image_last_only=True)],
            )
            env["GEMINI_API_KEY"] = secret
            r_gen = run_script(
                GENERATE_SLIDES,
                [
                    "--prompt", "分层可编辑矢量架构图",
                    "--task", "svg_layering",
                    "--aspect-ratio", "16:9",
                    "--image-size", "2K",
                    "--out", str(imgs / "slide-01.png"),
                    "--log", str(log_path),
                ],
                env_extra=env,
                pythonpath=sdk,
            )
            self.assertEqual(r_gen.returncode, 0, r_gen.combined)
            assert_no_secrets(r_gen.combined, [secret])
            svgs = list(imgs.glob("*.svg"))
            pngs = list(imgs.glob("*.png"))
            self.assertTrue(svgs and pngs, f"Both .svg and .png expected in {list(imgs.iterdir())}")
            ET.fromstring(svgs[0].read_text(encoding="utf-8"))
            log_txt = log_path.read_text(encoding="utf-8")
            assert_no_secrets(log_txt, [secret], "generation-log.json")
            entry = normalize_generation_log(json.loads(log_txt))[0]
            self.assertGreaterEqual(len(entry["output_files"]), 2)
            # assemble_pptx.py must ignore companion .svg cleanly when passed PNG dir
            r_ap = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--dry-run"])
            self.assertEqual(r_ap.returncode, 0, r_ap.combined)
            slide_names, _, _ = extract_assemble_plan(parse_json_stdout(r_ap))
            self.assertEqual([n for n in slide_names if n.endswith(".svg")], [])
            self.assertIn(pngs[0].name, slide_names)
            # package_delivery packs SVG, PNG, and log
            out_zip = proj / "svg-proj.zip"
            r_pd = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip)])
            self.assertEqual(r_pd.returncode, 0, r_pd.combined)
            zinfo = inspect_zip_safety(out_zip)
            self.assertIsNone(zinfo["bad_member"])
            self.assertTrue(any(n.endswith(".svg") for n in zinfo["file_names"]))
            self.assertTrue(any(n.endswith(".png") for n in zinfo["file_names"]))
            self.assertIn("generation-log.json", zinfo["file_names"])

    # ------------------------------------------------------------------
    # T3-03: dist ZIP -> extract -> validate_skill --check-gemini-apps + SHA-256 parity
    # ------------------------------------------------------------------
    def test_t3_03_dist_zip_extract_validate_and_source_parity(self) -> None:
        assert_file_exists(DIST_ZIP, "dist Gemini Apps ZIP")
        info = inspect_zip_safety(DIST_ZIP)
        self.assertIsNone(info["bad_member"])
        self.assertTrue(info["has_root_skill_md"])
        self.assertLessEqual(info["size_bytes"], MAX_GEMINI_APPS_BYTES)
        self.assertEqual(info["junk"], [])
        self.assertEqual(info["traversal"], [])
        self.assertEqual(info["symlinks"], [])
        with tempfile.TemporaryDirectory() as td:
            extracted = Path(td) / "visual-style-ppt-gemini-nb3"
            extracted.mkdir()
            with zipfile.ZipFile(DIST_ZIP, "r") as zf:
                zf.extractall(extracted)
            # Assert exact file set & SHA-256 parity BEFORE executing the extracted validator
            src_snap = snapshot_tree(SKILL_DIR)
            zip_snap = snapshot_tree(extracted)
            self.assertEqual(zip_snap, src_snap, "dist ZIP contents drifted from .agents/skills/visual-style-ppt-gemini-nb3/")
            extracted_validator = extracted / "scripts" / "validate_skill.py"
            self.assertEqual(sha256_file(extracted_validator), sha256_file(VALIDATE_SKILL))
            r_val = run_script(extracted_validator, ["--skill-dir", str(extracted), "--check-gemini-apps", "--json"])
            self.assertEqual(r_val.returncode, 0, f"Extracted ZIP failed validation: {r_val.combined}")
            passed, errs, _ = parse_validate_json(parse_json_stdout(r_val))
            self.assertTrue(passed)
            self.assertEqual(errs, [])

    # ------------------------------------------------------------------
    # T3-04: Canonical style schema parity across styles, template, SKILL.md, validator
    # ------------------------------------------------------------------
    def test_t3_04_canonical_style_schema_parity(self) -> None:
        si = read_utf8(REFS_DIR / "style-interview.md")
        skill_txt = read_utf8(SKILL_MD)
        self.assertIn("terminal-tech-magazine.md", skill_txt)
        for h in CANONICAL_STYLE_HEADINGS:
            self.assertIn(h, si, f"style-interview.md missing {h}")
        for sname in BUILTIN_STYLES:
            st = read_utf8(STYLES_DIR / sname)
            with self.subTest(style=sname):
                headings = list(parse_md_sections(st).keys())
                for h in CANONICAL_STYLE_HEADINGS:
                    self.assertTrue(
                        any(h in sh for sh in headings),
                        f"{sname} missing {h} outside code fences (found: {headings})",
                    )
                lock_body = find_section_matching(st, r"^Style Lock$", level=2) or ""
                self.assertTrue(
                    has_outer_border_ban(lock_body),
                    f"{sname} ## Style Lock must explicitly forbid outer canvas borders",
                )
                self.assertIn(DEFAULT_MODEL, st)
                self.assertRegex(st, r"(?i)(别名|alias)")
        r_val = run_script(VALIDATE_SKILL, ["--skill-dir", str(SKILL_DIR), "--json"])
        self.assertEqual(r_val.returncode, 0, r_val.combined)

    # ------------------------------------------------------------------
    # T3-05: Doc CLI flags match actual script --help outputs
    # ------------------------------------------------------------------
    def test_t3_05_doc_flags_match_real_script_help(self) -> None:
        docs = [read_utf8(SKILL_MD), read_utf8(README_PATH), *[read_utf8(REFS_DIR / r) for r in EXPECTED_REFS]]
        corpus = "\n\n".join(docs)
        for script_name in EXPECTED_SCRIPTS:
            script_path = SKILL_DIR / "scripts" / script_name
            r_help = run_script(script_path, ["--help"])
            self.assertEqual(r_help.returncode, 0, f"{script_name} --help failed: {r_help.combined}")
            real_flags = parse_help_flags(r_help.stdout + "\n" + r_help.stderr)
            doc_flags = extract_doc_flags_for_script(corpus, script_name)
            unknown = sorted(f for f in doc_flags if f not in real_flags)
            with self.subTest(script=script_name):
                self.assertEqual(
                    unknown,
                    [],
                    f"Phantom/drifted flags documented for {script_name}: {unknown} (real flags: {sorted(real_flags)})",
                )

    # ------------------------------------------------------------------
    # T3-06: README 14-defect changelog <-> direct evidence in skill docs
    # ------------------------------------------------------------------
    def test_t3_06_readme_14_defects_and_direct_evidence(self) -> None:
        readme = read_utf8(README_PATH)
        defect_nums = extract_changelog_defect_numbers(readme)
        self.assertEqual(
            defect_nums,
            set(range(1, 15)),
            f"README.md changelog section must list structured entries for defects #1..#14; found {sorted(defect_nums)}",
        )
        honest_ok, honest_reason = is_readme_verification_honest(readme)
        self.assertTrue(honest_ok, honest_reason)
        # Direct checks for all 14 defects
        op = read_utf8(REFS_DIR / "output-package.md")
        self.assertEqual(find_consecutive_duplicate_lines(op), [])  # #1
        self.assertIn("≤", read_utf8(SKILL_MD))  # #2
        for rel in ("SKILL.md", "references/workflow.md", "references/output-package.md", "references/revision-workflow.md"):
            self.assertIn("thumbnail-board.png", read_utf8(SKILL_DIR / rel))  # #3
        self.assertRegex(read_utf8(STYLES_DIR / "french-editorial-commerce.md"), r"(?i)(默认禁止|默认不|opt[- ]in|漂移)")  # #4
        self.assertRegex(read_utf8(SKILL_MD), r"(?i)\b(PIL|Pillow)\b")  # #5
        for p in [SKILL_MD, *[REFS_DIR / r for r in EXPECTED_REFS], *[STYLES_DIR / s for s in BUILTIN_STYLES]]:
            txt = read_utf8(p)
            for v in STALE_IMAGE25_VARIANTS:
                self.assertNotIn(v, txt, f"{v} in {p.name}")  # #6
        ttm = read_utf8(STYLES_DIR / "terminal-tech-magazine.md")
        self.assertTrue(has_outer_border_ban(find_section_matching(ttm, r"^Style Lock$", level=2) or ""))  # #7
        self.assertNotIn("IMAGE2.5", ttm)  # #8
        self.assertFalse((SKILL_DIR / "agents" / "openai.yaml").exists())  # #9
        self.assertNotIn("普通 presentations workflow", op)  # #10
        api_doc = read_utf8(REFS_DIR / "nano-banana-3-api.md")
        for r in ALLOWED_ASPECT_RATIOS:
            self.assertIn(r, api_doc)  # #11
        self.assertRegex(op, r"(?i)(跳过|skip|直接打包)")  # #12
        self.assertRegex(op, r"(?i)(Windows|Linux|macOS|跨平台)")  # #13
        for bd in ("2026年4月24日", "2026-04-24", "APR 24, 2026"):
            self.assertNotIn(bd, ttm)  # #14

    # ------------------------------------------------------------------
    # T3-07: Frontmatter <-> generate_slides default <-> requirements.txt <-> README
    # ------------------------------------------------------------------
    def test_t3_07_frontmatter_script_requirements_parity(self) -> None:
        fm, _ = parse_frontmatter(read_utf8(SKILL_MD))
        meta = fm["metadata"]
        self.assertNotIn("license", fm)
        self.assertEqual(meta["image-model"], DEFAULT_MODEL)
        self.assertEqual(meta["api-surface"], "interactions-v1beta")
        self.assertEqual(meta["upstream-commit"], UPSTREAM_COMMIT)
        self.assertIn(meta["version"], read_utf8(README_PATH))
        r = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--dry-run"])
        self.assertEqual(r.returncode, 0, r.combined)
        pl = extract_dry_run_payloads(parse_json_stdout(r))[0]
        self.assertEqual(pl.get("model"), meta["image-model"])
        self.assertIn("v1beta", r.stdout)
        req = read_utf8(REQUIREMENTS_TXT)
        for pkg in ("google-genai", "python-pptx", "Pillow", "PyYAML"):
            self.assertIn(pkg, req)

    # ------------------------------------------------------------------
    # T3-08: output-package.md tree <-> package_delivery.py actual entries
    # ------------------------------------------------------------------
    def test_t3_08_output_package_tree_matches_archive(self) -> None:
        op = read_utf8(REFS_DIR / "output-package.md")
        expected_active = ("outline.md", "prompts.md", "style-used.md", "thumbnail-board.png", "deck.pptx", "revision-log.md", "generation-log.json")
        for f in expected_active:
            self.assertIn(f, op)
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "images").mkdir(parents=True)
            (proj / "images" / "slide-01.png").write_bytes(make_rgb_png(160, 90))
            (proj / "images" / "slide-02.png").write_bytes(make_rgb_png(160, 90))
            (proj / "outline.md").write_text("# o", encoding="utf-8")
            (proj / "prompts.md").write_text("# p", encoding="utf-8")
            (proj / "style-used.md").write_text("# s", encoding="utf-8")
            (proj / "thumbnail-board.png").write_bytes(make_rgb_png(160, 90))
            (proj / "deck.pptx").write_bytes(build_minimal_pptx_bytes())
            (proj / "revision-log.md").write_text("# r", encoding="utf-8")
            (proj / "generation-log.json").write_text("[]", encoding="utf-8")
            (proj / "versions" / "v1").mkdir(parents=True)
            (proj / "versions" / "v1" / "slide-01.png").write_bytes(make_rgb_png(160, 90))
            (proj / "__pycache__").mkdir()
            (proj / "__pycache__" / "x.pyc").write_bytes(b"x")
            (proj / ".DS_Store").write_bytes(b"x")
            (proj / "old.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)

            z_def = Path(td) / "def.zip"
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(z_def)]).returncode, 0)
            i_def = inspect_zip_safety(z_def)
            for f in expected_active:
                self.assertIn(f, i_def["file_names"])
            self.assertFalse(any(n.startswith("versions/") for n in i_def["names"]))
            self.assertEqual(i_def["junk"], [])
            self.assertEqual(i_def["nested_zips"], [])

            z_ver = Path(td) / "ver.zip"
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(z_ver), "--include-versions"]).returncode, 0)
            i_ver = inspect_zip_safety(z_ver)
            self.assertIn("versions/v1/slide-01.png", i_ver["file_names"])

    # ------------------------------------------------------------------
    # T3-09: nano-banana-3-api.md 14x4 table <-> generate_slides --dry-run (56 cells)
    # ------------------------------------------------------------------
    def test_t3_09_api_doc_matrix_matches_generate_slides_56_cells(self) -> None:
        api_doc = read_utf8(REFS_DIR / "nano-banana-3-api.md")
        # Verify exact pricing and critical pixels appear in nano-banana-3-api.md
        for s_cost in ("0.0336", "0.0504", "0.3402"):
            self.assertIn(s_cost, api_doc)
        self.assertRegex(api_doc, r"0\.1134?")
        for ratio in ALLOWED_ASPECT_RATIOS:
            for size in ALLOWED_IMAGE_SIZES:
                w, h = EXACT_PIXELS[(ratio, size)]
                with self.subTest(ratio=ratio, size=size):
                    self.assertRegex(api_doc, rf"{w}\s*[×xX]\s*{h}", f"nano-banana-3-api.md missing {ratio} {size} = {w}x{h}")
                    r = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--aspect-ratio", ratio, "--image-size", size, "--batch-estimate", "--dry-run"])
                    self.assertEqual(r.returncode, 0, r.combined)
                    d = parse_json_stdout(r)
                    self.assertEqual(extract_pixel_dims(d), (w, h))
                    self.assertAlmostEqual(extract_cost_usd(d, batch=False), NB3_STANDARD_COST_USD[size], delta=0.0005)
                    self.assertAlmostEqual(extract_cost_usd(d, batch=True), NB3_BATCH_COST_USD[size], delta=0.0005)

    # ------------------------------------------------------------------
    # T3-10: assemble_pptx dimensions <-> output-package.md (+ optional real OOXML)
    # ------------------------------------------------------------------
    def test_t3_10_assemble_pptx_dimensions_and_doc_parity(self) -> None:
        op = read_utf8(REFS_DIR / "output-package.md")
        self.assertRegex(op, r"13\.333")
        self.assertRegex(op, r"7\.5")
        cases = [
            ("16:9", (640, 360), "landscape"),
            ("4:3", (800, 600), "landscape"),
            ("1:1", (512, 512), "square"),
            ("4:5", (400, 500), "portrait"),
            ("9:16", (360, 640), "portrait"),
        ]
        with tempfile.TemporaryDirectory() as td:
            for ar, (w, h), orient in cases:
                with self.subTest(aspect_ratio=ar):
                    d = Path(td) / ar.replace(":", "x")
                    d.mkdir()
                    (d / "slide-01.png").write_bytes(make_rgb_png(w, h))
                    r = run_script(ASSEMBLE_PPTX, ["--images-dir", str(d), "--aspect-ratio", ar, "--dry-run"])
                    self.assertEqual(r.returncode, 0, r.combined)
                    _, dims, _ = extract_assemble_plan(parse_json_stdout(r))
                    self.assertIsNotNone(dims)
                    dw, dh = dims
                    if ar == "16:9":
                        self.assertAlmostEqual(dw, 13.333, delta=0.01)
                        self.assertAlmostEqual(dh, 7.5, delta=0.01)
                    elif ar == "4:3":
                        self.assertAlmostEqual(dw, 10.0, delta=0.01)
                        self.assertAlmostEqual(dh, 7.5, delta=0.01)
                    elif orient == "square":
                        self.assertAlmostEqual(dw, dh, delta=0.02)
                    elif orient == "portrait":
                        self.assertGreater(dh, dw)
                    if HAS_PPTX:
                        out_p = d / "deck.pptx"
                        rr = run_script(ASSEMBLE_PPTX, ["--images-dir", str(d), "--aspect-ratio", ar, "--out", str(out_p)])
                        self.assertEqual(rr.returncode, 0, rr.combined)
                        pi = inspect_pptx(out_p)
                        self.assertEqual(pi["slides"][0]["sp_count"], 0)
                        self.assertEqual(pi["slides"][0]["text_runs"], [])
                        self.assertAlmostEqual(pi["slide_size_in"][0], dw, delta=0.02)
                        self.assertAlmostEqual(pi["slide_size_in"][1], dh, delta=0.02)
                        scx, scy = pi["slide_size_emu"]
                        px, py, pw, ph = pi["slides"][0]["pic_boxes"][0]
                        self.assertEqual((px, py), (0, 0))
                        self.assertAlmostEqual(pw, scx, delta=10000)
                        self.assertAlmostEqual(ph, scy, delta=10000)

    # ------------------------------------------------------------------
    # T3-11: Multi-turn turn-scoped resend + zero-bytecode hygiene across all 4 scripts
    # ------------------------------------------------------------------
    def test_t3_11_multiturn_turn_scoped_resend_and_zero_bytecode(self) -> None:
        rv = read_utf8(REFS_DIR / "revision-workflow.md")
        self.assertRegex(rv, r"(?i)(turn[- ]scoped|重传|resend|每轮)")
        before = find_bytecode_artifacts(SKILL_DIR)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            png = make_rgb_png(160, 90)
            sdk, trace_p, env = create_fake_genai_env(
                tmp / "sdk",
                [
                    make_image_step_response("int_turn_1", [("image/png", png)]),
                    make_image_step_response("int_turn_2", [("image/png", png)]),
                ],
            )
            env["GEMINI_API_KEY"] = "FAKE_MT_KEY"
            r1 = run_script(GENERATE_SLIDES, ["--prompt", "第1轮生成", "--aspect-ratio", "16:9", "--image-size", "2K", "--out", str(tmp / "t1.png")], env_extra=env, pythonpath=sdk)
            self.assertEqual(r1.returncode, 0, r1.combined)
            r2 = run_script(
                GENERATE_SLIDES,
                ["--prompt", "第2轮调亮", "--previous-interaction-id", "int_turn_1", "--aspect-ratio", "16:9", "--image-size", "2K", "--thinking-level", "high", "--out", str(tmp / "t2.png")],
                env_extra=env,
                pythonpath=sdk,
            )
            self.assertEqual(r2.returncode, 0, r2.combined)
            calls = [e["kwargs"] for e in read_trace(trace_p) if e["event"] == "interactions.create"]
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[1].get("previous_interaction_id"), "int_turn_1")
            self.assertIn("response_format", calls[1], "Turn 2 must resend turn-scoped response_format")
            self.assertIn("generation_config", calls[1], "Turn 2 must resend turn-scoped generation_config")
            # Touch remaining 3 scripts with PYTHONDONTWRITEBYTECODE=1
            run_script(ASSEMBLE_PPTX, ["--help"])
            run_script(PACKAGE_DELIVERY, ["--help"])
            run_script(VALIDATE_SKILL, ["--skill-dir", str(SKILL_DIR)])
        after = find_bytecode_artifacts(SKILL_DIR)
        self.assertEqual(after, before, f"Bytecode artifacts leaked into SKILL_DIR: {after}")
        self.assertEqual(after, [], f"SKILL_DIR must contain zero bytecode artifacts: {after}")

    # ------------------------------------------------------------------
    # T3-12: platform-setup JSON templates <-> dual-key precedence contract
    # ------------------------------------------------------------------
    def test_t3_12_platform_templates_and_key_precedence_parity(self) -> None:
        ps = read_utf8(REFS_DIR / "platform-setup.md")
        api_doc = read_utf8(REFS_DIR / "nano-banana-3-api.md")
        json_blocks = extract_code_fences(ps, lang="json")
        self.assertGreaterEqual(len(json_blocks), 2)
        parsed = [json.loads(b) for _, b in json_blocks]
        self.assertTrue(
            any(
                isinstance(o, dict) and isinstance(o.get("settings"), list)
                and any(isinstance(s, dict) and s.get("envVar") == "GEMINI_API_KEY" for s in o["settings"])
                for o in parsed
            )
        )
        self.assertIn("hooks.json", ps)
        self.assertRegex(ps + "\n" + api_doc, r"(?i)GOOGLE_API_KEY.{0,80}(precedence|优先)")
        self.assertRegex(ps + "\n" + api_doc, r"(?i)GEMINI_API_KEY.{0,80}(only|仅|ignore|忽略)")

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            png = make_rgb_png(80, 45)
            gk, mk = "SENTINEL_GOOGLE_T312", "SENTINEL_GEMINI_T312"
            sdk, trace_p, env = create_fake_genai_env(tmp, [make_image_step_response("int_kp", [("image/png", png)])])
            env["GOOGLE_API_KEY"] = gk
            env["GEMINI_API_KEY"] = mk
            res = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--out", str(tmp / "k.png")], env_extra=env, pythonpath=sdk)
            self.assertEqual(res.returncode, 0, res.combined)
            assert_no_secrets(res.combined, (gk, mk))
            inits = [e for e in read_trace(trace_p) if e["event"] == "client_init"]
            self.assertEqual(inits[0]["api_key_source"], "GOOGLE_API_KEY")
            self.assertRegex(res.combined, r"(?i)GOOGLE_API_KEY")


if __name__ == "__main__":
    unittest.main(verbosity=2)
