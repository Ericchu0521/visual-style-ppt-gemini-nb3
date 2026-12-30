"""Tier 4 real-world revision, API capability, platform, and fault-recovery scenarios (10 scenarios).

Covers T4-04, T4-05, T4-06, T4-09, T4-10, T4-11, T4-13, T4-14, T4-15, T4-17.
"""

from __future__ import annotations

import json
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
    make_grayscale_jpeg,
    make_mask_png,
    make_rgb_png,
    make_rgba_png_all_opaque,
    make_rgba_png_with_alpha,
    make_svg_bytes,
)
from helpers import (  # noqa: E402
    ACTIVE_LEGACY_MODELS,
    DIST_ZIP,
    GENERATE_SLIDES,
    HARD_REJECTED_MODELS,
    HINT_401_RE,
    HINT_403_RE,
    MAX_GEMINI_APPS_BYTES,
    NB3_STANDARD_COST_USD,
    PACKAGE_DELIVERY,
    README_PATH,
    REFS_DIR,
    SKILL_DIR,
    SKILL_MD,
    VALIDATE_SKILL,
    assert_file_exists,
    assert_no_secrets,
    create_fake_genai_env,
    extract_cost_usd,
    extract_dry_run_payloads,
    extract_markdown_links,
    find_forbidden_keys,
    find_key_recursive,
    inspect_zip_safety,
    make_image_step_response,
    normalize_generation_log,
    parse_json_stdout,
    parse_validate_json,
    read_trace,
    read_utf8,
    run_script,
    sha256_file,
    snapshot_tree,
)


class TestTier4ScenariosOps(unittest.TestCase):
    # ------------------------------------------------------------------
    # T4-04: Single-slide targeted revision v1->v2 + EXIF hard-mask edit
    # ------------------------------------------------------------------
    def test_t4_04_revision_v1_v2_and_exif_hard_mask(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "rev-deck"
            (proj / "images").mkdir(parents=True)
            (proj / "versions" / "v1").mkdir(parents=True)
            (proj / "images" / "slide-03.png").write_bytes(make_rgb_png(320, 180))
            (proj / "versions" / "v1" / "slide-03.png").write_bytes(make_rgb_png(320, 180, (10, 10, 10)))
            (proj / "outline.md").write_text("# Rev\n", encoding="utf-8")
            (proj / "prompts.md").write_text("# Prompts\n", encoding="utf-8")
            (proj / "revision-log.md").write_text("# v1 -> v2\n", encoding="utf-8")

            exif_base = tmp / "base_rot.jpg"
            exif_base.write_bytes(make_grayscale_jpeg(1024, 576, exif_orientation=6))  # oriented 576x1024
            wrong_mask = tmp / "mask_1024x576.png"
            wrong_mask.write_bytes(make_mask_png(1024, 576, white_rect=(50, 50, 200, 200), color_type=0))
            right_mask = tmp / "mask_576x1024.png"
            right_mask.write_bytes(make_mask_png(576, 1024, white_rect=(50, 50, 200, 200), color_type=0))

            # (a) EXIF mismatch rejected
            r_bad = run_script(GENERATE_SLIDES, ["--prompt", "改标题", "--base-image", str(exif_base), "--mask", str(wrong_mask), "--image-size", "2K", "--dry-run"])
            self.assertEqual(r_bad.returncode, 2, r_bad.combined)
            # (b) EXIF match accepted with base_image/mask annotations and zero forbidden keys
            r_ok = run_script(GENERATE_SLIDES, ["--prompt", "改标题", "--base-image", str(exif_base), "--mask", str(right_mask), "--image-size", "2K", "--dry-run"])
            self.assertEqual(r_ok.returncode, 0, r_ok.combined)
            pl = extract_dry_run_payloads(parse_json_stdout(r_ok))[0]
            self.assertEqual(find_forbidden_keys(pl), [])
            self.assertEqual(find_key_recursive(pl, "aspect_ratio"), [], f"Hard-mask edit must omit aspect_ratio everywhere: {pl}")
            raw = json.dumps(pl)
            self.assertIn("base_image", raw)
            self.assertIn("mask", raw)
            # (c) Turn 2 resends turn-scoped params
            r_t2 = run_script(GENERATE_SLIDES, ["--prompt", "微调高亮", "--previous-interaction-id", "int_v1", "--aspect-ratio", "16:9", "--image-size", "2K", "--dry-run"])
            self.assertEqual(r_t2.returncode, 0, r_t2.combined)
            pl2 = extract_dry_run_payloads(parse_json_stdout(r_t2))[0]
            self.assertEqual(pl2.get("previous_interaction_id"), "int_v1")
            self.assertIn("response_format", pl2)
            # (d) Packaging versions/ only when --include-versions passed
            z_no = tmp / "no_ver.zip"
            z_yes = tmp / "with_ver.zip"
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(z_no)]).returncode, 0)
            self.assertEqual(run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(z_yes), "--include-versions"]).returncode, 0)
            self.assertFalse(any(n.startswith("versions/") for n in inspect_zip_safety(z_no)["names"]))
            self.assertIn("versions/v1/slide-03.png", inspect_zip_safety(z_yes)["file_names"])
            self.assertIn("revision-log.md", inspect_zip_safety(z_yes)["file_names"])

    # ------------------------------------------------------------------
    # T4-05: Gemini Apps Skills ZIP Upload Readiness
    # ------------------------------------------------------------------
    def test_t4_05_gemini_apps_zip_upload_readiness(self) -> None:
        assert_file_exists(DIST_ZIP, "dist Gemini Apps ZIP")
        info = inspect_zip_safety(DIST_ZIP)
        self.assertIsNone(info["bad_member"])
        self.assertTrue(info["has_root_skill_md"])
        self.assertLessEqual(info["size_bytes"], MAX_GEMINI_APPS_BYTES)
        self.assertEqual(info["junk"], [])
        self.assertEqual(info["nested_zips"], [])
        self.assertEqual(info["disallowed_ext_files"], [])
        self.assertEqual(info["traversal"], [])
        self.assertEqual(info["symlinks"], [])
        self.assertFalse(any("openai.yaml" in n for n in info["names"]))
        with tempfile.TemporaryDirectory() as td:
            ext = Path(td) / "visual-style-ppt-gemini-nb3"
            ext.mkdir()
            with zipfile.ZipFile(DIST_ZIP, "r") as zf:
                zf.extractall(ext)
            # Assert exact file set & SHA-256 parity BEFORE executing the extracted validator
            self.assertEqual(
                snapshot_tree(ext),
                snapshot_tree(SKILL_DIR),
                "dist ZIP contents drifted from .agents/skills/visual-style-ppt-gemini-nb3/",
            )
            ext_validator = ext / "scripts" / "validate_skill.py"
            self.assertEqual(sha256_file(ext_validator), sha256_file(VALIDATE_SKILL))
            r_val = run_script(ext_validator, ["--skill-dir", str(ext), "--check-gemini-apps", "--json"])
            self.assertEqual(r_val.returncode, 0, r_val.combined)
            passed, errs, _ = parse_validate_json(parse_json_stdout(r_val))
            self.assertTrue(passed)
            self.assertEqual(errs, [])
            # Every relative markdown link inside SKILL.md & references/*.md resolves inside extracted dir
            for md in [ext / "SKILL.md", *(ext / "references").glob("*.md")]:
                for target in extract_markdown_links(md.read_text(encoding="utf-8")):
                    resolved = (md.parent / target).resolve()
                    self.assertTrue(str(resolved).startswith(str(ext.resolve())), f"Escaping link {target} in {md.name}")
                    self.assertTrue(resolved.exists(), f"Broken link {target} in {md.name}")

    # ------------------------------------------------------------------
    # T4-06: Cross-Platform Consistency Audit
    # ------------------------------------------------------------------
    def test_t4_06_cross_platform_consistency_audit(self) -> None:
        corpus = "\n".join([
            read_utf8(SKILL_MD),
            read_utf8(REFS_DIR / "platform-setup.md"),
            read_utf8(REFS_DIR / "nano-banana-3-api.md"),
            read_utf8(README_PATH),
        ])
        for pat in (
            r"\.agents/skills/visual-style-ppt-gemini-nb3",
            r"image-generator",
            r"BuiltinTools\.GENERATE_IMAGE",
            r"gemini-3\.1-flash-lite-image",
            r"(?i)(2026.*6.*18|June\s*18,?\s*2026)",
            r"gemini-extension\.json",
            r"gemini-api",
            r"GEMINI_API_KEY",
            r"v1beta1",
            r"global",
        ):
            with self.subTest(pattern=pat):
                self.assertRegex(corpus, pat)
        for banned in ("~/.codex", "$visual-style-ppt", "openai.yaml"):
            self.assertNotIn(banned, read_utf8(SKILL_MD))
            self.assertNotIn(banned, read_utf8(REFS_DIR / "platform-setup.md"))

    # ------------------------------------------------------------------
    # T4-09: Upscale 2K->4K & 2K->8K vs 1K->8K Rejection
    # ------------------------------------------------------------------
    def test_t4_09_upscale_escalation_and_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            p2k = tmp / "s2k.png"
            p1k = tmp / "s1k.png"
            p2k.write_bytes(make_rgb_png(2720, 1530))
            p1k.write_bytes(make_rgb_png(1344, 756))
            # 2K -> 4K and 2K -> 8K OK with aspect_ratio omitted
            for tier in ("4K", "8K"):
                r = run_script(GENERATE_SLIDES, ["--task", "upscale", "--ref", str(p2k), "--image-size", tier, "--dry-run"])
                self.assertEqual(r.returncode, 0, r.combined)
                d = parse_json_stdout(r)
                pl = extract_dry_run_payloads(d)[0]
                self.assertEqual(find_key_recursive(pl, "aspect_ratio"), [], f"upscale payload must omit aspect_ratio everywhere: {pl}")
                self.assertAlmostEqual(extract_cost_usd(d), NB3_STANDARD_COST_USD[tier], delta=0.001)
            # 1K -> 8K rejected; 1K -> 2K allowed (2-step path)
            self.assertEqual(run_script(GENERATE_SLIDES, ["--task", "upscale", "--ref", str(p1k), "--image-size", "8K", "--dry-run"]).returncode, 2)
            self.assertEqual(run_script(GENERATE_SLIDES, ["--task", "upscale", "--ref", str(p1k), "--image-size", "2K", "--dry-run"]).returncode, 0)
            # Text or search with upscale rejected
            self.assertEqual(run_script(GENERATE_SLIDES, ["--task", "upscale", "--ref", str(p2k), "--prompt", "enhance", "--dry-run"]).returncode, 2)
            self.assertEqual(run_script(GENERATE_SLIDES, ["--task", "upscale", "--ref", str(p2k), "--search", "--dry-run"]).returncode, 2)

    # ------------------------------------------------------------------
    # T4-10: Editable Companion Export via task="svg_layering"
    # ------------------------------------------------------------------
    def test_t4_10_svg_layering_companion_export(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out_dir = tmp / "out"
            log_path = tmp / "log.json"
            svg_b = make_svg_bytes("可编辑图表")
            png_b = make_rgb_png(320, 180)
            sdk, _, env = create_fake_genai_env(
                tmp / "sdk",
                [make_image_step_response("int_svg4", [("image/svg+xml", svg_b), ("image/png", png_b)], output_image_last_only=True)],
            )
            env["GEMINI_API_KEY"] = "FAKE_SVG4_KEY"
            r = run_script(GENERATE_SLIDES, ["--task", "svg_layering", "--prompt", "流程分层图", "--aspect-ratio", "16:9", "--image-size", "2K", "--out", str(out_dir / "slide-01.png"), "--log", str(log_path)], env_extra=env, pythonpath=sdk)
            self.assertEqual(r.returncode, 0, r.combined)
            svgs = list(out_dir.glob("*.svg"))
            pngs = list(out_dir.glob("*.png"))
            self.assertTrue(svgs and pngs)
            ET.fromstring(svgs[0].read_text(encoding="utf-8"))
            entry = normalize_generation_log(json.loads(log_path.read_text(encoding="utf-8")))[0]
            self.assertGreaterEqual(len(entry["output_files"]), 2)
            # Negatives
            self.assertEqual(run_script(GENERATE_SLIDES, ["--task", "svg_layering", "--prompt", "x", "--previous-interaction-id", "int_1", "--dry-run"]).returncode, 2)
            self.assertEqual(run_script(GENERATE_SLIDES, ["--task", "svg_layering", "--prompt", "x", "--search", "--dry-run"]).returncode, 2)

    # ------------------------------------------------------------------
    # T4-11: Transparent Overlay PNG + Alpha Verification
    # ------------------------------------------------------------------
    def test_t4_11_transparent_overlay_alpha(self) -> None:
        self.assertEqual(run_script(GENERATE_SLIDES, ["--prompt", "icon", "--background", "transparent", "--mime-type", "image/jpeg", "--dry-run"]).returncode, 2)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            rgba_tr = make_rgba_png_with_alpha(64, 64, bg_alpha=3)
            rgba_op = make_rgba_png_all_opaque(64, 64)
            sdk, _, env = create_fake_genai_env(
                tmp / "sdk",
                [
                    make_image_step_response("int_a1", [("image/png", rgba_tr)]),
                    make_image_step_response("int_a2", [("image/png", rgba_op)]),
                ],
            )
            env["GEMINI_API_KEY"] = "FAKE_ALPHA_KEY"
            o1 = tmp / "tr.png"
            r1 = run_script(GENERATE_SLIDES, ["--prompt", "icon", "--background", "transparent", "--mime-type", "image/png", "--out", str(o1)], env_extra=env, pythonpath=sdk)
            self.assertEqual(r1.returncode, 0, r1.combined)
            self.assertEqual(o1.read_bytes(), rgba_tr)
            o2 = tmp / "op.png"
            r2 = run_script(GENERATE_SLIDES, ["--prompt", "icon", "--background", "transparent", "--mime-type", "image/png", "--out", str(o2)], env_extra=env, pythonpath=sdk)
            self.assertEqual(r2.returncode, 0, r2.combined)
            self.assertRegex(r2.combined, r"(?i)(alpha|透明|opaque|不透明|255)")

    # ------------------------------------------------------------------
    # T4-13: Vertex AI / Enterprise Deployment (global, v1beta1)
    # ------------------------------------------------------------------
    def test_t4_13_enterprise_vertex_global_v1beta1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            sdk, trace_p, env = create_fake_genai_env(tmp, [make_image_step_response("int_ent", [("image/png", make_rgb_png(80, 45))])])
            # Deliberately NO GEMINI_API_KEY
            r = run_script(GENERATE_SLIDES, ["--prompt", "corp slide", "--enterprise", "--project", "corp-ai-prod", "--location", "global", "--out", str(tmp / "ent.png")], env_extra=env, pythonpath=sdk)
            self.assertEqual(r.returncode, 0, r.combined)
            inits = [e for e in read_trace(trace_p) if e["event"] == "client_init"]
            self.assertEqual(len(inits), 1)
            self.assertTrue(inits[0]["enterprise"])
            self.assertEqual(inits[0]["project"], "corp-ai-prod")
            self.assertEqual(inits[0]["location"], "global")
            self.assertEqual(inits[0]["api_version"], "v1beta1")
        for loc in ("us-central1", "europe-west4"):
            self.assertEqual(run_script(GENERATE_SLIDES, ["--prompt", "x", "--enterprise", "--project", "p", "--location", loc, "--dry-run"]).returncode, 2)
        r_noproj = run_script(GENERATE_SLIDES, ["--prompt", "x", "--enterprise", "--location", "global", "--dry-run"])
        self.assertIn(r_noproj.returncode, (2, 3), r_noproj.combined)

    # ------------------------------------------------------------------
    # T4-14: Dual-Key Precedence & Missing-Key Exit 3
    # ------------------------------------------------------------------
    def test_t4_14_dual_key_precedence_and_missing_key_exit_3(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            gk, mk = "SENTINEL_GOOGLE_KEY_XYZ", "SENTINEL_GEMINI_KEY_ABC"
            log_p = tmp / "log.json"
            sdk, trace_p, env = create_fake_genai_env(tmp, [make_image_step_response("int_dk", [("image/png", make_rgb_png(80, 45))])])
            env["GOOGLE_API_KEY"] = gk
            env["GEMINI_API_KEY"] = mk
            r = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--out", str(tmp / "dk.png"), "--log", str(log_p)], env_extra=env, pythonpath=sdk)
            self.assertEqual(r.returncode, 0, r.combined)
            assert_no_secrets(r.combined, (gk, mk), "stdout/stderr")
            assert_no_secrets(log_p.read_text(encoding="utf-8"), (gk, mk), "generation-log.json")
            self.assertEqual([e for e in read_trace(trace_p) if e["event"] == "client_init"][0]["api_key_source"], "GOOGLE_API_KEY")
            # Missing both keys -> exit 3
            self.assertEqual(run_script(GENERATE_SLIDES, ["--prompt", "hi", "--out", str(tmp / "no.png")]).returncode, 3)
            # Docs confirm gemini-api CLI reads GEMINI_API_KEY only
            api_doc = read_utf8(REFS_DIR / "nano-banana-3-api.md")
            self.assertRegex(api_doc, r"(?i)gemini-api.{0,200}GEMINI_API_KEY")

    # ------------------------------------------------------------------
    # T4-15: --allow-legacy-model Opt-In vs Hard Typo/Shut-Down Rejection
    # ------------------------------------------------------------------
    def test_t4_15_legacy_opt_in_vs_hard_reject(self) -> None:
        for bad in HARD_REJECTED_MODELS:
            self.assertEqual(run_script(GENERATE_SLIDES, ["--prompt", "x", "--model", bad, "--dry-run"]).returncode, 2)
            self.assertEqual(run_script(GENERATE_SLIDES, ["--prompt", "x", "--model", bad, "--allow-legacy-model", "--dry-run"]).returncode, 2)
        one_k_only = {"gemini-3.1-flash-lite-image", "gemini-2.5-flash-image"}
        for leg in ACTIVE_LEGACY_MODELS:
            sz_args = ["--image-size", "1K"] if leg in one_k_only else []
            self.assertEqual(run_script(GENERATE_SLIDES, ["--prompt", "x", "--model", leg, *sz_args, "--dry-run"]).returncode, 2)
            r = run_script(GENERATE_SLIDES, ["--prompt", "x", "--model", leg, *sz_args, "--allow-legacy-model", "--dry-run"])
            self.assertEqual(r.returncode, 0, r.combined)

    # ------------------------------------------------------------------
    # T4-17: Transient 429/500 Retry Recovery + 401 Note + Fail-Fast + Atomic Partial Deck
    # ------------------------------------------------------------------
    def test_t4_17_retry_recovery_fail_fast_and_atomic_partial_deck(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            out_dir = tmp / "deck_out"
            out_dir.mkdir()
            pre_slide3 = out_dir / "slide-03.png"
            pre_slide3.write_bytes(make_rgb_png(80, 45, (99, 88, 77)))
            orig_s3_sha = sha256_file(pre_slide3)

            manifest = tmp / "m3.json"
            manifest.write_text(
                json.dumps([
                    {"slide_id": "slide-01", "prompt": "P1"},
                    {"slide_id": "slide-02", "prompt": "P2"},
                    {"slide_id": "slide-03", "prompt": "P3"},
                ]),
                encoding="utf-8",
            )
            ok1 = make_rgb_png(80, 45, (1, 2, 3))
            ok2 = make_rgb_png(80, 45, (4, 5, 6))
            sdk, trace_p, env = create_fake_genai_env(
                tmp / "sdk_m",
                [
                    {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "rpm"}},
                    {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "rpm"}},
                    make_image_step_response("int_s1", [("image/png", ok1)]),
                    make_image_step_response("int_s2", [("image/png", ok2)]),
                    {"error": {"code": 500, "status": "INTERNAL", "message": "srv"}},
                    {"error": {"code": 500, "status": "INTERNAL", "message": "srv"}},
                    {"error": {"code": 500, "status": "INTERNAL", "message": "srv"}},
                ],
                fast_sleep=True,
            )
            env["GEMINI_API_KEY"] = "FAKE_RETRY_KEY"
            r = run_script(GENERATE_SLIDES, ["--manifest", str(manifest), "--out-dir", str(out_dir), "--max-retries", "2"], env_extra=env, pythonpath=sdk)
            self.assertEqual(r.returncode, 1, r.combined)
            trace = read_trace(trace_p)
            sleeps = [e["seconds"] for e in trace if e["event"] == "sleep"]
            self.assertGreater(sum(sleeps), 0)
            self.assertTrue((out_dir / "slide-01.png").is_file())
            self.assertEqual((out_dir / "slide-01.png").read_bytes(), ok1)
            self.assertTrue((out_dir / "slide-02.png").is_file())
            self.assertEqual(sha256_file(pre_slide3), orig_s3_sha, "Pre-existing slide-03.png must remain unchanged!")
            self.assertEqual([p.name for p in out_dir.iterdir() if ".tmp" in p.name], [])

            # Separate 401 sub-case (exit 3, zero retries, verify new-key ~1-min activation hint against opaque upstream error)
            sdk401, tp401, env401 = create_fake_genai_env(
                tmp / "sdk401",
                [{"error": {"code": 401, "status": "UPSTREAM_OPAQUE_STATUS", "message": "upstream_opaque_err_xyz"}}],
                fast_sleep=True,
            )
            env401["GEMINI_API_KEY"] = "FAKE_NEW_KEY"
            r401 = run_script(GENERATE_SLIDES, ["--prompt", "p", "--max-retries", "2", "--out", str(tmp / "k401.png")], env_extra=env401, pythonpath=sdk401)
            self.assertEqual(r401.returncode, 3, f"HTTP 401 must exit 3: {r401.combined}")
            self.assertEqual(len([e for e in read_trace(tp401) if e["event"] == "interactions.create"]), 1, "HTTP 401 must fail fast without retrying")
            self.assertRegex(r401.combined, HINT_401_RE)

            # Fail-fast codes: exact trace call count == 1; 403 exits 3 per PROJECT.md:184, 400/402/404 exit 1
            for code in (400, 402, 403, 404):
                sub = tmp / f"ff{code}"
                sdki, tp, envi = create_fake_genai_env(
                    sub,
                    [{"error": {"code": code, "status": "UPSTREAM_OPAQUE_STATUS", "message": "upstream_opaque_err_xyz"}}],
                    fast_sleep=True,
                )
                envi["GEMINI_API_KEY"] = "FAKE_FF"
                rf = run_script(GENERATE_SLIDES, ["--prompt", "p", "--max-retries", "3", "--out", str(sub / "x.png")], env_extra=envi, pythonpath=sdki)
                expected_rc = 3 if code == 403 else 1
                self.assertEqual(rf.returncode, expected_rc, f"HTTP {code} expected exit {expected_rc}: {rf.combined}")
                self.assertEqual(len([e for e in read_trace(tp) if e["event"] == "interactions.create"]), 1)
                if code == 403:
                    self.assertRegex(rf.combined, HINT_403_RE, f"403 missing actionable billing/tier/account hint: {rf.combined}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
