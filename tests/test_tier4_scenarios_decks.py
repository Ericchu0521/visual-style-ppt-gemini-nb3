"""Tier 4 real-world deck creation, layout, naming, and delivery scenarios (8 scenarios).

Covers T4-01, T4-02, T4-03, T4-07, T4-08, T4-12, T4-16, T4-18.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from fixtures import (  # noqa: E402
    CORRUPT_PNG,
    build_minimal_pptx_bytes,
    make_rgb_png,
)
from helpers import (  # noqa: E402
    ASSEMBLE_PPTX,
    DEFAULT_MODEL,
    GENERATE_SLIDES,
    NB3_BATCH_COST_USD,
    NB3_STANDARD_COST_USD,
    NB3_TOKENS,
    PACKAGE_DELIVERY,
    REFS_DIR,
    SKILL_MD,
    STYLES_DIR,
    create_fake_genai_env,
    extract_assemble_plan,
    extract_cost_usd,
    extract_dry_run_payloads,
    extract_pixel_dims,
    find_forbidden_keys,
    find_section_matching,
    has_outer_border_ban,
    inspect_zip_safety,
    make_image_step_response,
    normalize_generation_log,
    parse_json_stdout,
    read_utf8,
    run_script,
    sha256_bytes,
    sha256_file,
)


class TestTier4ScenariosDecks(unittest.TestCase):
    # ------------------------------------------------------------------
    # T4-01: Chinese Tech Keynote (terminal-tech-magazine, 16:9, 2K, 8 slides, Mode C)
    # ------------------------------------------------------------------
    def test_t4_01_chinese_tech_keynote_mode_c(self) -> None:
        ttm = read_utf8(STYLES_DIR / "terminal-tech-magazine.md")
        self.assertNotIn("IMAGE2.5", ttm)
        self.assertNotIn("2026年4月24日", ttm)
        self.assertTrue(has_outer_border_ban(find_section_matching(ttm, r"^Style Lock$", level=2) or ""))
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "2026-12-28-ai-roadmap"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            (proj / "outline.md").write_text("# AI 工程化路线图\n\n8 页结构大纲", encoding="utf-8")
            (proj / "prompts.md").write_text("# 提示词\n\nStyle Lock + Pass A + Pass B", encoding="utf-8")
            (proj / "style-used.md").write_text("# terminal-tech-magazine\n", encoding="utf-8")
            board = proj / "thumbnail-board.png"
            board.write_bytes(make_rgb_png(640, 360, (12, 16, 22)))

            manifest = proj / "manifest.json"
            manifest.write_text(
                json.dumps({
                    "defaults": {"aspect_ratio": "16:9", "image_size": "2K", "mime_type": "image/png", "background": "opaque", "thinking_level": "medium"},
                    "slides": [{"slide_id": f"slide-{i:02d}", "prompt": f"AI 工程化路线图 第 {i} 页"} for i in range(1, 9)],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            r_dry = run_script(GENERATE_SLIDES, ["--manifest", str(manifest), "--out-dir", str(imgs), "--ref", str(board), "--dry-run"])
            self.assertEqual(r_dry.returncode, 0, r_dry.combined)
            d_dry = parse_json_stdout(r_dry)
            self.assertEqual(len(extract_dry_run_payloads(d_dry)), 8)
            for pl in extract_dry_run_payloads(d_dry):
                self.assertEqual(find_forbidden_keys(pl), [])
                self.assertEqual(pl.get("model"), DEFAULT_MODEL)
            self.assertEqual(extract_pixel_dims(d_dry), (2720, 1530))
            self.assertAlmostEqual(extract_cost_usd(d_dry), NB3_STANDARD_COST_USD["2K"] * 8, delta=0.001)

            # Mocked live generation of 8 slides
            pngs = [make_rgb_png(320, 180, (i * 20, 30, 50)) for i in range(1, 9)]
            sdk, _, env = create_fake_genai_env(
                Path(td) / "sdk",
                [make_image_step_response(f"int_k_{i}", [("image/png", pngs[i - 1])]) for i in range(1, 9)],
            )
            env["GEMINI_API_KEY"] = "FAKE_KEYNOTE_KEY"
            log_path = proj / "generation-log.json"
            r_gen = run_script(
                GENERATE_SLIDES,
                ["--manifest", str(manifest), "--out-dir", str(imgs), "--log", str(log_path)],
                env_extra=env,
                pythonpath=sdk,
            )
            self.assertEqual(r_gen.returncode, 0, r_gen.combined)
            self.assertEqual(len(normalize_generation_log(json.loads(log_path.read_text(encoding="utf-8")))), 8)
            # Assemble dry-run excludes thumbnail-board
            (imgs / "thumbnail-board.png").write_bytes(board.read_bytes())
            r_ap = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--aspect-ratio", "16:9", "--dry-run"])
            self.assertEqual(r_ap.returncode, 0, r_ap.combined)
            names, dims, _ = extract_assemble_plan(parse_json_stdout(r_ap))
            self.assertEqual(names, [f"slide-{i:02d}.png" for i in range(1, 9)])
            self.assertAlmostEqual(dims[0], 13.333, delta=0.01)
            # Mode C package
            (proj / "deck.pptx").write_bytes(build_minimal_pptx_bytes())
            out_zip = proj / "ai-roadmap.zip"
            r_pd = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip), "--require-pptx"])
            self.assertEqual(r_pd.returncode, 0, r_pd.combined)
            zinfo = inspect_zip_safety(out_zip)
            self.assertIsNone(zinfo["bad_member"])
            with zipfile.ZipFile(out_zip, "r") as zf:
                self.assertIn("AI 工程化路线图", zf.read("outline.md").decode("utf-8"))

    # ------------------------------------------------------------------
    # T4-02: French Editorial Commerce (4:5 portrait, 2K, 6 slides, Mode A)
    # ------------------------------------------------------------------
    def test_t4_02_french_editorial_commerce_portrait_4_5(self) -> None:
        fr = read_utf8(STYLES_DIR / "french-editorial-commerce.md")
        self.assertRegex(fr, r"(?i)(默认禁止|默认不|opt[- ]in|漂移)")
        self.assertTrue(has_outer_border_ban(find_section_matching(fr, r"^Style Lock$", level=2) or ""))
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "french-lookbook"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            (proj / "outline.md").write_text("# 秋冬 Lookbook Capsule\n\n法式复古画册", encoding="utf-8")
            (proj / "prompts.md").write_text("# Editorial Prompts\n", encoding="utf-8")
            manifest = proj / "manifest.json"
            manifest.write_text(
                json.dumps({
                    "defaults": {"aspect_ratio": "4:5", "image_size": "2K", "mime_type": "image/png"},
                    "slides": [{"slide_id": f"slide-{i:02d}", "prompt": f"Editorial Lookbook Capsule 第 {i} 页"} for i in range(1, 7)],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            r_dry = run_script(GENERATE_SLIDES, ["--manifest", str(manifest), "--out-dir", str(imgs), "--dry-run"])
            self.assertEqual(r_dry.returncode, 0, r_dry.combined)
            self.assertEqual(extract_pixel_dims(parse_json_stdout(r_dry)), (1817, 2272))
            for i in range(1, 7):
                (imgs / f"slide-{i:02d}.png").write_bytes(make_rgb_png(400, 500))
            r_ap = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--aspect-ratio", "4:5", "--dry-run"])
            self.assertEqual(r_ap.returncode, 0, r_ap.combined)
            _, dims, _ = extract_assemble_plan(parse_json_stdout(r_ap))
            self.assertGreater(dims[1], dims[0], "4:5 portrait PPTX must have height > width")
            # Mode A succeeds without deck.pptx; --require-pptx fails exit 2
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(proj / "a.zip")]).returncode, 0)
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(proj / "b.zip"), "--require-pptx"]).returncode, 2)

    # ------------------------------------------------------------------
    # T4-03: Consulting Impact Report (impact-grid-editorial, 16:9, 2K, 10 slides)
    # ------------------------------------------------------------------
    def test_t4_03_consulting_impact_report(self) -> None:
        imp = read_utf8(STYLES_DIR / "impact-grid-editorial.md")
        self.assertIn("## Reuse Prompt Prefix", imp)
        self.assertTrue(has_outer_border_ban(find_section_matching(imp, r"^Style Lock$", level=2) or ""))
        pt = read_utf8(REFS_DIR / "page-types.md")
        self.assertRegex(pt, r"(?i)(清单|checklist).{0,25}(6|六)")
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "impact-report"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            (proj / "outline.md").write_text("# 年度影响力报告\n", encoding="utf-8")
            (proj / "prompts.md").write_text("# Prompts\n", encoding="utf-8")
            slides = [
                {"slide_id": f"slide-{i:02d}", "prompt": f"报告页 {i}", "thinking_level": "high" if i in (5, 8) else "medium"}
                for i in range(1, 11)
            ]
            m = proj / "manifest.json"
            m.write_text(json.dumps({"defaults": {"aspect_ratio": "16:9", "image_size": "2K"}, "slides": slides}), encoding="utf-8")
            r_dry = run_script(GENERATE_SLIDES, ["--manifest", str(m), "--out-dir", str(imgs), "--dry-run"])
            self.assertEqual(r_dry.returncode, 0, r_dry.combined)
            d = parse_json_stdout(r_dry)
            self.assertEqual(len(extract_dry_run_payloads(d)), 10)
            self.assertAlmostEqual(extract_cost_usd(d), NB3_STANDARD_COST_USD["2K"] * 10, delta=0.001)
            for i in range(1, 11):
                (imgs / f"slide-{i:02d}.png").write_bytes(make_rgb_png(320, 180))
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--dry-run"]).returncode, 0)
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(proj / "impact.zip")]).returncode, 0)

    # ------------------------------------------------------------------
    # T4-07: Batch API 50%-Off 30-Slide Conference Deck Cost Estimation
    # ------------------------------------------------------------------
    def test_t4_07_batch_50_percent_30_slide_deck(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            m = Path(td) / "conf30.json"
            slides = [
                {"slide_id": f"slide-{i:02d}", "prompt": f"Slide {i}", "image_size": "4K" if i <= 4 else "2K", "aspect_ratio": "16:9"}
                for i in range(1, 31)
            ]
            m.write_text(json.dumps(slides), encoding="utf-8")
            r = run_script(GENERATE_SLIDES, ["--manifest", str(m), "--batch-estimate", "--dry-run"])
            self.assertEqual(r.returncode, 0, r.combined)
            d = parse_json_stdout(r)
            expected_tokens = 26 * NB3_TOKENS["2K"] + 4 * NB3_TOKENS["4K"]  # 58,800
            self.assertEqual(expected_tokens, 58800)
            expected_std = 26 * NB3_STANDARD_COST_USD["2K"] + 4 * NB3_STANDARD_COST_USD["4K"]  # 1.7640
            expected_bat = 26 * NB3_BATCH_COST_USD["2K"] + 4 * NB3_BATCH_COST_USD["4K"]  # 0.8820
            self.assertAlmostEqual(extract_cost_usd(d, batch=False), expected_std, delta=0.002)
            self.assertAlmostEqual(extract_cost_usd(d, batch=True), expected_bat, delta=0.002)

    # ------------------------------------------------------------------
    # T4-08: 105-Slide Mega-Deck 3-Digit Naming + Natural Sort
    # ------------------------------------------------------------------
    def test_t4_08_105_slide_mega_deck(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "mega"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            tiny = make_rgb_png(160, 90)
            for i in range(1, 106):
                (imgs / f"slide-{i:03d}.png").write_bytes(tiny)
            (imgs / "thumbnail-board.png").write_bytes(tiny)
            (proj / "outline.md").write_text("# 105 Slides\n", encoding="utf-8")
            (proj / "prompts.md").write_text("# Prompts\n", encoding="utf-8")
            r_ap = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--dry-run"])
            self.assertEqual(r_ap.returncode, 0, r_ap.combined)
            names, _, _ = extract_assemble_plan(parse_json_stdout(r_ap))
            self.assertEqual(names, [f"slide-{i:03d}.png" for i in range(1, 106)])
            out_zip = proj / "mega.zip"
            r_pd = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip)])
            self.assertEqual(r_pd.returncode, 0, r_pd.combined)
            zi = inspect_zip_safety(out_zip)
            self.assertIsNone(zi["bad_member"])
            packed_slides = [n for n in zi["file_names"] if n.startswith("images/slide-") and n.endswith(".png")]
            self.assertEqual(len(packed_slides), 105)

    # ------------------------------------------------------------------
    # T4-12: Bilingual EN/ZH Deck Preserving English API Proper Nouns
    # ------------------------------------------------------------------
    def test_t4_12_bilingual_en_zh_roundtrip(self) -> None:
        skill = read_utf8(SKILL_MD)
        self.assertRegex(skill, r"(?i)(中文|Chinese)")
        prompt = "使用 gemini-nano-banana-3 和 Interactions API v1beta 的 previous_interaction_id 生成 JSON 与 PPTX 中文架构页"
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "bilingual"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            log_path = proj / "generation-log.json"
            sdk, _, env = create_fake_genai_env(Path(td) / "sdk", [make_image_step_response("int_bi", [("image/png", make_rgb_png(160, 90))])])
            env["GEMINI_API_KEY"] = "FAKE_BI_KEY"
            r = run_script(GENERATE_SLIDES, ["--prompt", prompt, "--out", str(imgs / "slide-01.png"), "--log", str(log_path)], env_extra=env, pythonpath=sdk)
            self.assertEqual(r.returncode, 0, r.combined)
            entry = normalize_generation_log(json.loads(log_path.read_text(encoding="utf-8")))[0]
            self.assertEqual(entry["prompt_sha256"], sha256_bytes(prompt.encode("utf-8")))
            (proj / "outline.md").write_text(f"# 双语说明\n\n{prompt}\n", encoding="utf-8")
            (proj / "prompts.md").write_text(prompt, encoding="utf-8")
            out_zip = proj / "bi.zip"
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip)]).returncode, 0)
            with zipfile.ZipFile(out_zip, "r") as zf:
                self.assertEqual(zf.read("prompts.md").decode("utf-8"), prompt)

    # ------------------------------------------------------------------
    # T4-16: Delivery Modes A / B / C & --copy-to Secondary Copy (Never Move)
    # ------------------------------------------------------------------
    def test_t4_16_delivery_modes_a_b_c_and_copy_to(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "modes"
            (proj / "images").mkdir(parents=True)
            (proj / "images" / "slide-01.png").write_bytes(make_rgb_png(160, 90))
            (proj / "outline.md").write_text("# o", encoding="utf-8")
            (proj / "prompts.md").write_text("# p", encoding="utf-8")
            # Mode A (no deck.pptx)
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(tmp / "mode_a.zip")]).returncode, 0)
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(tmp / "mode_b_fail.zip"), "--require-pptx"]).returncode, 2)
            # Mode B (with deck.pptx)
            (proj / "deck.pptx").write_bytes(build_minimal_pptx_bytes())
            r_b = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(tmp / "mode_b.zip"), "--require-pptx"])
            self.assertEqual(r_b.returncode, 0, r_b.combined)
            self.assertIn("deck.pptx", inspect_zip_safety(tmp / "mode_b.zip")["file_names"])
            # Mode C (--copy-to never moves)
            dl = tmp / "downloads"
            dl.mkdir()
            src_zip = proj / "deck.zip"
            r_c = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(src_zip), "--copy-to", str(dl)])
            self.assertEqual(r_c.returncode, 0, r_c.combined)
            dst_zip = dl / "deck.zip"
            self.assertTrue(src_zip.is_file())
            self.assertTrue(dst_zip.is_file())
            self.assertEqual(sha256_file(src_zip), sha256_file(dst_zip))
            # Negative: --copy-to regular file fails cleanly
            reg = tmp / "not_a_dir"
            reg.write_text("keep", encoding="utf-8")
            self.assertNotEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(src_zip), "--copy-to", str(reg)]).returncode, 0)
            self.assertEqual(reg.read_text(encoding="utf-8"), "keep")

    # ------------------------------------------------------------------
    # T4-18: Mixed Aspect-Ratio Deck (--allow-mixed-ratios) + Corrupt Mid-Deck Slide
    # ------------------------------------------------------------------
    def test_t4_18_mixed_ratios_and_corrupt_mid_deck_slide(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            d_mix = tmp / "mix"
            d_mix.mkdir()
            (d_mix / "slide-01.png").write_bytes(make_rgb_png(1600, 900))
            (d_mix / "slide-02.png").write_bytes(make_rgb_png(800, 600))  # 4:3 chart slide
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_mix), "--dry-run"]).returncode, 2)
            r_ok = run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_mix), "--allow-mixed-ratios", "--dry-run"])
            self.assertEqual(r_ok.returncode, 0, r_ok.combined)

            # Tiny <=2% drift passes strict default
            d_small = tmp / "small"
            d_small.mkdir()
            (d_small / "slide-01.png").write_bytes(make_rgb_png(2720, 1530))
            (d_small / "slide-02.png").write_bytes(make_rgb_png(2700, 1530))  # ~0.7% drift
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_small), "--dry-run"]).returncode, 0)

            # Corrupt mid-deck slide names slide-04.png
            d_cor = tmp / "cor"
            d_cor.mkdir()
            for i in (1, 2, 3, 5):
                (d_cor / f"slide-{i:02d}.png").write_bytes(make_rgb_png(320, 180))
            (d_cor / "slide-04.png").write_bytes(CORRUPT_PNG)
            r_cor = run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_cor), "--dry-run"])
            self.assertEqual(r_cor.returncode, 2)
            self.assertIn("slide-04.png", r_cor.combined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
