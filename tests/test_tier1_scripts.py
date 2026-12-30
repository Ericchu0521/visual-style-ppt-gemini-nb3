"""Tier 1 opaque-box happy-path tests for scripts and Gemini Apps distribution ZIP.

Covers F17, F19, F20, F26, F27, F29 via real subprocess execution (no mocking of
skill scripts; only ephemeral fake google.genai SDK for mocked live responses).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from fixtures import (  # noqa: E402
    build_minimal_pptx_bytes,
    make_mask_png,
    make_rgb_png,
    make_svg_bytes,
)
from helpers import (  # noqa: E402
    ASSEMBLE_PPTX,
    BUILTIN_STYLES,
    DEFAULT_MODEL,
    DIST_ZIP,
    EXPECTED_REFS,
    EXPECTED_SCRIPTS,
    GENERATE_SLIDES,
    MAX_GEMINI_APPS_BYTES,
    NB3_BATCH_COST_USD,
    NB3_STANDARD_COST_USD,
    PACKAGE_DELIVERY,
    SKILL_DIR,
    VALIDATE_SKILL,
    assert_file_exists,
    create_fake_genai_env,
    extract_assemble_plan,
    extract_cost_usd,
    extract_dry_run_payloads,
    extract_pixel_dims,
    find_forbidden_keys,
    find_key_recursive,
    inspect_zip_safety,
    make_image_step_response,
    normalize_generation_log,
    parse_json_stdout,
    parse_validate_json,
    read_trace,
    run_script,
    sha256_bytes,
    sha256_file,
)


class TestTier1Scripts(unittest.TestCase):
    # ------------------------------------------------------------------
    # F26: generate_slides.py happy-path --dry-run, batch, manifest, mocked steps[]
    # ------------------------------------------------------------------
    def test_f26_generate_slides_dry_run_default_and_batch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            res = run_script(
                GENERATE_SLIDES,
                [
                    "--prompt", "AI 工程化路线图封面，中文标题",
                    "--aspect-ratio", "16:9",
                    "--image-size", "2K",
                    "--mime-type", "image/png",
                    "--background", "opaque",
                    "--thinking-level", "medium",
                    "--out", str(tmp / "slide-01.png"),
                    "--batch-estimate",
                    "--dry-run",
                ],
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}\nstdout: {res.stdout}")
            data = parse_json_stdout(res)
            payloads = extract_dry_run_payloads(data)
            self.assertEqual(len(payloads), 1)
            payload = payloads[0]
            self.assertEqual(payload.get("model"), DEFAULT_MODEL)
            rf = payload.get("response_format", {})
            self.assertEqual(rf.get("aspect_ratio"), "16:9")
            self.assertEqual(rf.get("image_size"), "2K")
            self.assertEqual(rf.get("mime_type"), "image/png")
            self.assertEqual(rf.get("background"), "opaque")
            gc = payload.get("generation_config", {})
            self.assertEqual(gc.get("thinking_level"), "medium")
            self.assertEqual(find_forbidden_keys(payload), [], "Forbidden keys emitted in --dry-run payload")
            dims = extract_pixel_dims(data)
            self.assertEqual(dims, (2720, 1530))
            std_cost = extract_cost_usd(data, batch=False)
            self.assertIsNotNone(std_cost, f"Missing standard cost estimate in {data}")
            self.assertAlmostEqual(std_cost, NB3_STANDARD_COST_USD["2K"], delta=0.0005)
            batch_cost = extract_cost_usd(data, batch=True)
            self.assertIsNotNone(batch_cost, f"Missing batch cost estimate in {data}")
            self.assertAlmostEqual(batch_cost, NB3_BATCH_COST_USD["2K"], delta=0.0005)
            raw_json = json.dumps(data)
            self.assertIn("v1beta", raw_json)
            self.assertIn("300000", raw_json)

    def test_f26_generate_slides_prompt_file_and_both_manifest_forms(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pfile = tmp / "prompt.txt"
            pfile.write_text("极简深色科技杂志风目录页", encoding="utf-8")
            r_pf = run_script(GENERATE_SLIDES, ["--prompt-file", str(pfile), "--out", str(tmp / "p.png"), "--dry-run"])
            self.assertEqual(r_pf.returncode, 0, r_pf.stderr)
            d_pf = parse_json_stdout(r_pf)
            self.assertEqual(find_forbidden_keys(extract_dry_run_payloads(d_pf)[0]), [])

            # List manifest
            list_manifest = tmp / "m_list.json"
            list_manifest.write_text(
                json.dumps([
                    {"slide_id": "slide-01", "prompt": "封面", "aspect_ratio": "16:9", "image_size": "2K"},
                    {"slide_id": "slide-02", "prompt": "目录", "aspect_ratio": "16:9", "image_size": "1K"},
                ]),
                encoding="utf-8",
            )
            r_list = run_script(GENERATE_SLIDES, ["--manifest", str(list_manifest), "--out-dir", str(tmp / "out1"), "--dry-run"])
            self.assertEqual(r_list.returncode, 0, r_list.stderr)
            d_list = parse_json_stdout(r_list)
            self.assertEqual(len(extract_dry_run_payloads(d_list)), 2)
            c_list = extract_cost_usd(d_list)
            if c_list is not None:
                self.assertAlmostEqual(c_list, NB3_STANDARD_COST_USD["2K"] + NB3_STANDARD_COST_USD["1K"], delta=0.001)

            # {defaults, slides} manifest
            obj_manifest = tmp / "m_obj.json"
            obj_manifest.write_text(
                json.dumps({
                    "defaults": {"aspect_ratio": "16:9", "image_size": "2K", "mime_type": "image/png"},
                    "slides": [
                        {"slide_id": "slide-01", "prompt": "封面"},
                        {"slide_id": "slide-02", "prompt": "总结", "thinking_level": "high"},
                    ],
                }),
                encoding="utf-8",
            )
            r_obj = run_script(GENERATE_SLIDES, ["--manifest", str(obj_manifest), "--out-dir", str(tmp / "out2"), "--dry-run"])
            self.assertEqual(r_obj.returncode, 0, r_obj.stderr)
            payloads = extract_dry_run_payloads(parse_json_stdout(r_obj))
            self.assertEqual(len(payloads), 2)
            for pl in payloads:
                self.assertEqual(pl.get("response_format", {}).get("aspect_ratio"), "16:9")
                self.assertEqual(find_forbidden_keys(pl), [])

    def test_f26_generate_slides_mocked_steps_svg_and_log(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out_dir = tmp / "images"
            log_path = tmp / "generation-log.json"
            svg_bytes = make_svg_bytes("分层矢量测试页")
            png_bytes = make_rgb_png(320, 180, (20, 40, 60))
            prompt = "架构分层示意图，使用中文标签"
            fake_key = "TEST_SENTINEL_KEY_NO_LEAK_123"
            sdk_dir, trace_path, env_extra = create_fake_genai_env(
                tmp,
                [make_image_step_response("int_svg_001", [("image/svg+xml", svg_bytes), ("image/png", png_bytes)], output_image_last_only=True)],
            )
            env_extra["GEMINI_API_KEY"] = fake_key
            res = run_script(
                GENERATE_SLIDES,
                [
                    "--prompt", prompt,
                    "--task", "svg_layering",
                    "--aspect-ratio", "16:9",
                    "--image-size", "2K",
                    "--out", str(out_dir / "slide-01.png"),
                    "--log", str(log_path),
                ],
                env_extra=env_extra,
                pythonpath=sdk_dir,
            )
            self.assertEqual(res.returncode, 0, f"stderr: {res.stderr}\nstdout: {res.stdout}")
            self.assertNotIn(fake_key, res.combined)
            trace = read_trace(trace_path)
            init_ev = [e for e in trace if e["event"] == "client_init"]
            self.assertEqual(len(init_ev), 1)
            self.assertEqual(init_ev[0]["api_version"], "v1beta")
            self.assertEqual(init_ev[0]["timeout"], 300000)
            # Both SVG and PNG extracted from steps[] (not just output_image!)
            svgs = list(out_dir.glob("*.svg"))
            pngs = list(out_dir.glob("*.png"))
            self.assertGreaterEqual(len(svgs), 1, f"Expected .svg saved from steps[]; found {list(out_dir.iterdir())}")
            self.assertGreaterEqual(len(pngs), 1, f"Expected .png saved from steps[]; found {list(out_dir.iterdir())}")
            self.assertEqual(svgs[0].read_bytes(), svg_bytes)
            self.assertEqual(pngs[0].read_bytes(), png_bytes)
            # generation-log.json verification
            assert_file_exists(log_path, "generation-log.json")
            log_text = log_path.read_text(encoding="utf-8")
            self.assertNotIn(fake_key, log_text)
            entries = normalize_generation_log(json.loads(log_text))
            self.assertEqual(len(entries), 1)
            entry = entries[0]
            for req_key in ("slide_id", "output_files", "interaction_id", "model", "aspect_ratio", "image_size", "mime_type", "background", "thinking_level", "task", "estimated_cost_usd", "prompt_sha256", "file_sha256"):
                self.assertIn(req_key, entry, f"generation-log entry missing {req_key}")
            self.assertEqual(entry["interaction_id"], "int_svg_001")
            self.assertEqual(entry["prompt_sha256"], sha256_bytes(prompt.encode("utf-8")))
            svg_sha = sha256_bytes(svg_bytes)
            png_sha = sha256_bytes(png_bytes)
            actual_hashes = {svg_sha, png_sha}
            expected_artifacts = {
                svgs[0].resolve(): svg_sha,
                pngs[0].resolve(): png_sha,
            }
            file_sha = entry["file_sha256"]
            if isinstance(file_sha, str):
                self.assertRegex(file_sha, r"^[0-9a-fA-F]{64}$", f"Invalid SHA-256 hex digest: {file_sha!r}")
                self.assertIn(
                    file_sha.lower(),
                    actual_hashes,
                    f"generation-log file_sha256 {file_sha} does not match any written artifact hash {actual_hashes}",
                )
            elif isinstance(file_sha, dict):
                self.assertTrue(file_sha, "generation-log file_sha256 dict must be non-empty")
                resolved_map: dict[Path, str] = {}
                for raw_path, digest in file_sha.items():
                    self.assertIsInstance(raw_path, str, f"file_sha256 key must be str path, got {type(raw_path)}")
                    self.assertIsInstance(digest, str, f"file_sha256 value for {raw_path} must be str, got {type(digest)}")
                    self.assertRegex(digest, r"^[0-9a-fA-F]{64}$", f"Invalid SHA-256 hex digest for {raw_path}: {digest!r}")
                    kp = Path(raw_path)
                    if kp.is_absolute():
                        rp = kp.resolve()
                    elif (out_dir / kp).is_file():
                        rp = (out_dir / kp).resolve()
                    elif (log_path.parent / kp).is_file():
                        rp = (log_path.parent / kp).resolve()
                    else:
                        rp = kp.resolve()
                    self.assertTrue(
                        rp.is_relative_to(out_dir.resolve()),
                        f"file_sha256 path escapes out_dir: {raw_path}",
                    )
                    self.assertTrue(rp.is_file(), f"file_sha256 references missing file: {raw_path}")
                    self.assertNotIn(rp, resolved_map, f"Duplicate artifact path in file_sha256: {raw_path}")
                    resolved_map[rp] = digest.lower()
                for art_path, art_sha in expected_artifacts.items():
                    self.assertIn(
                        art_path,
                        resolved_map,
                        f"file_sha256 dict missing written artifact {art_path}; got keys {list(file_sha.keys())}",
                    )
                    self.assertEqual(
                        resolved_map[art_path],
                        art_sha,
                        f"file_sha256 mismatch for {art_path}: {resolved_map[art_path]} != {art_sha}",
                    )
                for rp, digest_hex in resolved_map.items():
                    self.assertEqual(
                        digest_hex,
                        sha256_file(rp),
                        f"file_sha256 mismatch for extra artifact {rp}",
                    )
            else:
                self.fail(f"generation-log file_sha256 must be str or non-empty dict, got {type(file_sha)}: {file_sha!r}")
            self.assertGreaterEqual(len(entry["output_files"]), 2)

    # ------------------------------------------------------------------
    # F19: generate_slides.py happy-path multi-turn & hard mask dry-run
    # ------------------------------------------------------------------
    def test_f19_generate_slides_multiturn_and_hard_mask_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            r_mt = run_script(
                GENERATE_SLIDES,
                ["--prompt", "仅调亮标题", "--previous-interaction-id", "int_prev_01", "--out", str(tmp / "s.png"), "--dry-run"],
            )
            self.assertEqual(r_mt.returncode, 0, r_mt.stderr)
            pl_mt = extract_dry_run_payloads(parse_json_stdout(r_mt))[0]
            self.assertEqual(pl_mt.get("previous_interaction_id"), "int_prev_01")

            base = tmp / "base.png"
            mask = tmp / "mask.png"
            base.write_bytes(make_rgb_png(1024, 576))
            mask.write_bytes(make_mask_png(1024, 576, white_rect=(100, 100, 400, 300), color_type=0))
            r_hm = run_script(
                GENERATE_SLIDES,
                ["--prompt", "修正图表标签", "--base-image", str(base), "--mask", str(mask), "--image-size", "2K", "--out", str(tmp / "edited.png"), "--dry-run"],
            )
            self.assertEqual(r_hm.returncode, 0, r_hm.stderr)
            d_hm = parse_json_stdout(r_hm)
            pl_hm = extract_dry_run_payloads(d_hm)[0]
            self.assertEqual(
                find_key_recursive(pl_hm, "aspect_ratio"),
                [],
                f"Hard-mask edit must omit aspect_ratio everywhere in payload: {pl_hm}",
            )
            raw = json.dumps(d_hm)
            self.assertIn("base_image", raw)
            self.assertIn("mask", raw)

    # ------------------------------------------------------------------
    # F17 & F20: assemble_pptx.py & package_delivery.py happy path
    # ------------------------------------------------------------------
    def test_f17_f20_assemble_and_package_happy_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "2026-12-28-demo"
            imgs = proj / "images"
            imgs.mkdir(parents=True)
            for i in range(1, 5):
                (imgs / f"slide-{i:02d}.png").write_bytes(make_rgb_png(640, 360, (i * 20, 40, 80)))
            (proj / "outline.md").write_text("# 大纲\n\n测试内容", encoding="utf-8")
            (proj / "prompts.md").write_text("# 提示词\n\nStyle Lock", encoding="utf-8")
            (proj / "style-used.md").write_text("# Style\n", encoding="utf-8")
            (proj / "thumbnail-board.png").write_bytes(make_rgb_png(640, 360))
            (proj / "deck.pptx").write_bytes(build_minimal_pptx_bytes())

            r_ap = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--aspect-ratio", "16:9", "--out", str(proj / "deck.pptx"), "--dry-run"])
            self.assertEqual(r_ap.returncode, 0, r_ap.stderr)
            names, dims, _ = extract_assemble_plan(parse_json_stdout(r_ap))
            self.assertEqual(names, [f"slide-{i:02d}.png" for i in range(1, 5)])
            self.assertIsNotNone(dims)
            self.assertAlmostEqual(dims[0], 13.333, delta=0.01)
            self.assertAlmostEqual(dims[1], 7.5, delta=0.01)

            r_pd_dry = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--dry-run"])
            self.assertEqual(r_pd_dry.returncode, 0, r_pd_dry.stderr)
            dry_json = parse_json_stdout(r_pd_dry)
            self.assertIsInstance(dry_json, dict)

            out_zip = proj / "demo.zip"
            r_pd = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip), "--require-pptx"])
            self.assertEqual(r_pd.returncode, 0, r_pd.stderr)
            info = inspect_zip_safety(out_zip)
            self.assertIsNone(info["bad_member"])
            self.assertEqual(info["traversal"], [])
            self.assertEqual(info["symlinks"], [])
            self.assertEqual(info["nested_zips"], [])
            for expected in ("outline.md", "prompts.md", "style-used.md", "thumbnail-board.png", "deck.pptx", "images/slide-01.png", "images/slide-04.png"):
                self.assertIn(expected, info["file_names"])

    # ------------------------------------------------------------------
    # F27: validate_skill.py happy path against real SKILL_DIR
    # ------------------------------------------------------------------
    def test_f27_validate_skill_passes_real_package(self) -> None:
        res = run_script(
            VALIDATE_SKILL,
            ["--skill-dir", str(SKILL_DIR), "--check-gemini-apps", "--json"],
        )
        self.assertEqual(res.returncode, 0, f"validate_skill failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
        data = parse_json_stdout(res)
        passed, errors, _ = parse_validate_json(data)
        self.assertTrue(passed, f"Expected pass JSON, got errors={errors}")
        self.assertEqual(errors, [])

    # ------------------------------------------------------------------
    # F29: dist/visual-style-ppt-gemini-nb3.zip integrity & parity
    # ------------------------------------------------------------------
    def test_f29_dist_zip_ready_for_gemini_apps(self) -> None:
        assert_file_exists(DIST_ZIP, "dist Gemini Apps ZIP")
        info = inspect_zip_safety(DIST_ZIP)
        self.assertIsNone(info["bad_member"], f"Corrupt ZIP member: {info['bad_member']}")
        self.assertGreater(info["size_bytes"], 1000)
        self.assertLessEqual(info["size_bytes"], MAX_GEMINI_APPS_BYTES)
        self.assertLessEqual(info["total_uncompressed"], MAX_GEMINI_APPS_BYTES)
        self.assertTrue(info["has_root_skill_md"], "SKILL.md must be at ZIP root")
        self.assertEqual(info["traversal"], [])
        self.assertEqual(info["symlinks"], [])
        self.assertEqual(info["junk"], [])
        self.assertEqual(info["nested_zips"], [])
        self.assertEqual(info["disallowed_ext_files"], [])
        for name in ("SKILL.md", "requirements.txt"):
            self.assertIn(name, info["file_names"])
        for ref in EXPECTED_REFS:
            self.assertIn(f"references/{ref}", info["file_names"])
        for style in BUILTIN_STYLES:
            self.assertIn(f"styles/{style}", info["file_names"])
        for script in EXPECTED_SCRIPTS:
            self.assertIn(f"scripts/{script}", info["file_names"])
        # Confirm SHA-256 parity with SKILL_DIR for SKILL.md
        import zipfile

        with zipfile.ZipFile(DIST_ZIP, "r") as zf:
            self.assertEqual(sha256_bytes(zf.read("SKILL.md")), sha256_file(SKILL_DIR / "SKILL.md"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
