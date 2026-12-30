"""Tier 2 boundary, rejection, retry, and safety tests for scripts/generate_slides.py.

Covers all rejected NB3 parameters, model guards, hard-mask/EXIF checks,
Enterprise v1beta1 rules, 14x4 exact pixels & pricing, dual-key precedence,
exit codes 0/1/2/3, mocked steps[]/fallback/alpha, retry/backoff, and atomic writes.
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
    make_grayscale_jpeg,
    make_la_mask_png,
    make_mask_png,
    make_rgb_png,
    make_rgba_png_all_opaque,
    make_rgba_png_with_alpha,
    make_trns_mask_png,
    write_valid_padded_png,
)
from helpers import (  # noqa: E402
    ACTIVE_LEGACY_MODELS,
    ALLOWED_ASPECT_RATIOS,
    ALLOWED_IMAGE_SIZES,
    EXACT_PIXELS,
    FORBIDDEN_PAYLOAD_KEYS,
    GENERATE_SLIDES,
    HARD_REJECTED_MODELS,
    HAS_PIL,
    HINT_401_RE,
    HINT_403_RE,
    NB3_BATCH_COST_USD,
    NB3_STANDARD_COST_USD,
    assert_no_secrets,
    create_fake_genai_env,
    extract_cost_usd,
    extract_dry_run_payloads,
    extract_pixel_dims,
    find_forbidden_keys,
    find_key_recursive,
    find_string_leaves_under_keys,
    make_image_step_response,
    normalize_generation_log,
    parse_json_stdout,
    read_trace,
    run_script,
    sha256_file,
)


class TestTier2GenerateEdges(unittest.TestCase):
    def _dry(self, args: list[str], env_extra: dict[str, str] | None = None):
        return run_script(GENERATE_SLIDES, [*args, "--dry-run"], env_extra=env_extra)

    # ------------------------------------------------------------------
    # Basic rejected enums & transparent/JPEG combo (T2-GS-01 .. T2-GS-05)
    # ------------------------------------------------------------------
    def test_t2_gs_rejected_thinking_size_mime_and_transparent_jpeg(self) -> None:
        base = ["--prompt", "test", "--out", "/tmp/unused.png"]
        for bad_t in ("low", "xhigh", "off", "MEDIUM"):
            with self.subTest(thinking=bad_t):
                r = self._dry([*base, "--thinking-level", bad_t])
                self.assertEqual(r.returncode, 2, r.combined)
        for bad_s in ("512px", "0.5K", "512", "2k"):
            with self.subTest(image_size=bad_s):
                r = self._dry([*base, "--image-size", bad_s])
                self.assertEqual(r.returncode, 2, r.combined)
        for bad_m in ("image/webp", "image/gif", "image/svg+xml"):
            with self.subTest(mime=bad_m):
                r = self._dry([*base, "--mime-type", bad_m])
                self.assertEqual(r.returncode, 2, r.combined)
        # transparent + jpeg rejected; transparent + png accepted
        r_bad_tr = self._dry([*base, "--background", "transparent", "--mime-type", "image/jpeg"])
        self.assertEqual(r_bad_tr.returncode, 2, r_bad_tr.combined)
        r_ok_tr = self._dry([*base, "--background", "transparent", "--mime-type", "image/png"])
        self.assertEqual(r_ok_tr.returncode, 0, r_ok_tr.combined)
        rf = extract_dry_run_payloads(parse_json_stdout(r_ok_tr))[0].get("response_format", {})
        self.assertEqual(rf.get("background"), "transparent")
        self.assertEqual(rf.get("mime_type"), "image/png")

    # ------------------------------------------------------------------
    # upscale & svg_layering guards (T2-GS-06 .. T2-GS-13)
    # ------------------------------------------------------------------
    def test_t2_gs_upscale_and_svg_layering_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            img_2k = tmp / "in_2k.png"
            img_1k = tmp / "in_1k.png"
            img_1k_169 = tmp / "in_1k_169.png"
            img_512 = tmp / "in_512.png"
            img_2k.write_bytes(make_rgb_png(2048, 2048))
            img_1k.write_bytes(make_rgb_png(1024, 1024))
            img_1k_169.write_bytes(make_rgb_png(1344, 756))
            img_512.write_bytes(make_rgb_png(512, 512))
            pfile = tmp / "p.txt"
            pfile.write_text("upscale me", encoding="utf-8")

            # Reject text with upscale
            self.assertEqual(self._dry(["--task", "upscale", "--ref", str(img_2k), "--prompt", "sharper"]).returncode, 2)
            self.assertEqual(self._dry(["--task", "upscale", "--ref", str(img_2k), "--prompt-file", str(pfile)]).returncode, 2)
            # Valid 2K -> 8K without aspect_ratio (aspect_ratio omitted from payload)
            r_ok = self._dry(["--task", "upscale", "--ref", str(img_2k), "--image-size", "8K", "--out", str(tmp / "u8k.png")])
            self.assertEqual(r_ok.returncode, 0, r_ok.combined)
            pl = extract_dry_run_payloads(parse_json_stdout(r_ok))[0]
            self.assertEqual(find_key_recursive(pl, "aspect_ratio"), [], f"upscale payload must omit aspect_ratio everywhere: {pl}")
            # Explicit --aspect-ratio with upscale: either exit 2 OR auto-stripped with warning
            r_ar = self._dry(["--task", "upscale", "--ref", str(img_2k), "--aspect-ratio", "16:9", "--image-size", "4K"])
            if r_ar.returncode == 0:
                pl_ar = extract_dry_run_payloads(parse_json_stdout(r_ar))[0]
                self.assertEqual(find_key_recursive(pl_ar, "aspect_ratio"), [])
                self.assertRegex(r_ar.combined, r"(?i)(aspect_ratio|omit|strip|ignore|移除|忽略)")
            else:
                self.assertEqual(r_ar.returncode, 2, r_ar.combined)
            # Reject <2K -> 8K
            for p_small in (img_1k, img_1k_169, img_512):
                with self.subTest(small_input=p_small.name):
                    self.assertEqual(self._dry(["--task", "upscale", "--ref", str(p_small), "--image-size", "8K"]).returncode, 2)
            # Reject tools/search with upscale
            self.assertEqual(self._dry(["--task", "upscale", "--ref", str(img_2k), "--search"]).returncode, 2)
            self.assertEqual(self._dry(["--task", "upscale", "--ref", str(img_2k), "--search-types", "web_search"]).returncode, 2)
            # Reject svg_layering with multi-turn or search
            self.assertEqual(self._dry(["--task", "svg_layering", "--prompt", "diagram", "--previous-interaction-id", "int_1"]).returncode, 2)
            self.assertEqual(self._dry(["--task", "svg_layering", "--prompt", "diagram", "--search"]).returncode, 2)

    # ------------------------------------------------------------------
    # Hard mask & EXIF orientation guards (T2-GS-14 .. T2-GS-21)
    # ------------------------------------------------------------------
    def test_t2_gs_hard_mask_and_exif_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            base_png = tmp / "base.png"
            base_png.write_bytes(make_rgb_png(1024, 576))
            good_mask = tmp / "mask_ok.png"
            good_mask.write_bytes(make_mask_png(1024, 576, white_rect=(100, 100, 300, 300), color_type=0))
            jpg_mask = tmp / "mask.jpg"
            jpg_mask.write_bytes(make_grayscale_jpeg(1024, 576))
            fake_png_mask = tmp / "mask_fake.png"
            fake_png_mask.write_bytes(make_grayscale_jpeg(1024, 576))
            rgba_mask = tmp / "mask_rgba.png"
            rgba_mask.write_bytes(make_mask_png(1024, 576, white_rect=(10, 10, 50, 50), color_type=6, alpha_value=128))
            la_mask = tmp / "mask_la.png"
            la_mask.write_bytes(make_la_mask_png(1024, 576))
            black_mask = tmp / "mask_black.png"
            black_mask.write_bytes(make_mask_png(1024, 576, white_rect=None, fill_value=0))
            gray127_mask = tmp / "mask_127.png"
            gray127_mask.write_bytes(make_mask_png(1024, 576, white_rect=None, fill_value=127))

            trns_l_mask = tmp / "mask_trns_l.png"
            trns_l_mask.write_bytes(make_trns_mask_png(1024, 576, color_type=0))
            trns_rgb_mask = tmp / "mask_trns_rgb.png"
            trns_rgb_mask.write_bytes(make_trns_mask_png(1024, 576, color_type=2))
            trns_p_mask = tmp / "mask_trns_p.png"
            trns_p_mask.write_bytes(make_trns_mask_png(1024, 576, color_type=3))

            for label, mpath in (
                ("jpg_mask", jpg_mask),
                ("jpeg_renamed_png", fake_png_mask),
                ("rgba_alpha_mask", rgba_mask),
                ("la_alpha_mask", la_mask),
                ("trns_l_mask", trns_l_mask),
                ("trns_rgb_mask", trns_rgb_mask),
                ("trns_p_mask", trns_p_mask),
                ("all_black_0", black_mask),
                ("all_127_not_white", gray127_mask),
            ):
                with self.subTest(bad_mask=label):
                    r = self._dry(["--prompt", "edit", "--base-image", str(base_png), "--mask", str(mpath), "--image-size", "2K"])
                    self.assertEqual(r.returncode, 2, f"{label} should exit 2: {r.combined}")

            # Valid hard-mask edit MUST omit aspect_ratio everywhere in payload (PROJECT.md:174)
            r_good_hm = self._dry(["--prompt", "edit", "--base-image", str(base_png), "--mask", str(good_mask), "--image-size", "2K"])
            self.assertEqual(r_good_hm.returncode, 0, r_good_hm.combined)
            pl_good_hm = extract_dry_run_payloads(parse_json_stdout(r_good_hm))[0]
            self.assertEqual(find_key_recursive(pl_good_hm, "aspect_ratio"), [], f"Hard-mask edit must omit aspect_ratio everywhere: {pl_good_hm}")

            # Explicit --aspect-ratio with hard mask: either stripped with exit 0 or rejected with exit 2
            r_ar_hm = self._dry(["--prompt", "edit", "--base-image", str(base_png), "--mask", str(good_mask), "--image-size", "2K", "--aspect-ratio", "16:9"])
            if r_ar_hm.returncode == 0:
                pl_ar_hm = extract_dry_run_payloads(parse_json_stdout(r_ar_hm))[0]
                self.assertEqual(find_key_recursive(pl_ar_hm, "aspect_ratio"), [], f"Explicit --aspect-ratio must be stripped everywhere: {pl_ar_hm}")
            else:
                self.assertEqual(r_ar_hm.returncode, 2, r_ar_hm.combined)

            # EXIF Orientation=6: raw 1024x576 -> oriented 576x1024
            exif_base = tmp / "exif_base.jpg"
            exif_base.write_bytes(make_grayscale_jpeg(1024, 576, exif_orientation=6))
            rotated_mask = tmp / "mask_576x1024.png"
            rotated_mask.write_bytes(make_mask_png(576, 1024, white_rect=(100, 100, 300, 300), color_type=0))
            r_mismatch = self._dry(["--prompt", "edit", "--base-image", str(exif_base), "--mask", str(good_mask), "--image-size", "2K"])
            self.assertEqual(r_mismatch.returncode, 2, f"EXIF mismatch must fail: {r_mismatch.combined}")
            r_match = self._dry(["--prompt", "edit", "--base-image", str(exif_base), "--mask", str(rotated_mask), "--image-size", "2K"])
            self.assertEqual(r_match.returncode, 0, f"EXIF-matched mask must pass: {r_match.combined}")
            pl_match = extract_dry_run_payloads(parse_json_stdout(r_match))[0]
            self.assertEqual(find_key_recursive(pl_match, "aspect_ratio"), [], f"EXIF hard-mask edit must omit aspect_ratio everywhere: {pl_match}")

            # Reject 4K / 8K, missing pair, or --task combination
            self.assertEqual(self._dry(["--prompt", "edit", "--base-image", str(base_png), "--mask", str(good_mask), "--image-size", "4K"]).returncode, 2)
            self.assertEqual(self._dry(["--prompt", "edit", "--base-image", str(base_png), "--mask", str(good_mask), "--image-size", "8K"]).returncode, 2)
            self.assertEqual(self._dry(["--prompt", "edit", "--base-image", str(base_png)]).returncode, 2)
            self.assertEqual(self._dry(["--prompt", "edit", "--mask", str(good_mask)]).returncode, 2)
            self.assertEqual(self._dry(["--prompt", "edit", "--base-image", str(base_png), "--mask", str(good_mask), "--task", "upscale"]).returncode, 2)
            self.assertEqual(self._dry(["--prompt", "edit", "--base-image", str(base_png), "--mask", str(good_mask), "--task", "svg_layering"]).returncode, 2)

    # ------------------------------------------------------------------
    # Enterprise location & model guards (T2-GS-22 .. T2-GS-26)
    # ------------------------------------------------------------------
    def test_t2_gs_enterprise_and_model_guards(self) -> None:
        for loc in ("us-central1", "us-east1"):
            r = self._dry(["--prompt", "hi", "--enterprise", "--project", "my-proj", "--location", loc])
            self.assertEqual(r.returncode, 2, f"Non-global location {loc} must fail: {r.combined}")
        r_ent = self._dry(["--prompt", "hi", "--enterprise", "--project", "my-proj", "--location", "global"])
        self.assertEqual(r_ent.returncode, 0, r_ent.combined)
        raw_ent = r_ent.stdout
        self.assertIn("v1beta1", raw_ent)
        self.assertNotRegex(raw_ent, r'"v1beta"(?!1)')
        self.assertIn("global", raw_ent)

        # Hard-rejected models fail both without AND with --allow-legacy-model
        for bad_model in HARD_REJECTED_MODELS:
            for extra in ([], ["--allow-legacy-model"]):
                with self.subTest(model=bad_model, extra=extra):
                    r = self._dry(["--prompt", "hi", "--model", bad_model, *extra])
                    self.assertEqual(r.returncode, 2, f"Model {bad_model} {extra} must exit 2: {r.combined}")

        # 5 active legacy models rejected without flag, allowed with warning when flag passed
        one_k_only = {"gemini-3.1-flash-lite-image", "gemini-2.5-flash-image"}
        for leg_model in ACTIVE_LEGACY_MODELS:
            sz_args = ["--image-size", "1K"] if leg_model in one_k_only else []
            with self.subTest(legacy_model=leg_model):
                r_no = self._dry(["--prompt", "hi", "--model", leg_model, *sz_args])
                self.assertEqual(r_no.returncode, 2, f"{leg_model} without flag must fail: {r_no.combined}")
                r_yes = self._dry(["--prompt", "hi", "--model", leg_model, *sz_args, "--allow-legacy-model"])
                self.assertEqual(r_yes.returncode, 0, f"{leg_model} with flag must pass: {r_yes.combined}")
                self.assertTrue(r_yes.stderr.strip() or "warning" in r_yes.stdout.lower(), f"Expected warning for {leg_model}")
                if leg_model == "gemini-2.5-flash-image":
                    self.assertRegex(r_yes.combined, r"(?i)(2027|mar|3月|shutdown|deprecat|弃用|下线)")

    # ------------------------------------------------------------------
    # Refs count, >20 MB inline refs, timeout, dual key, forbidden keys (T2-GS-27 .. T2-GS-33)
    # ------------------------------------------------------------------
    def test_t2_gs_refs_timeout_dual_key_forbidden_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            refs = []
            for i in range(15):
                p = tmp / f"ref_{i:02d}.png"
                p.write_bytes(make_rgb_png(64, 64))
                refs.append(p)
            args14 = ["--prompt", "hi"]
            for p in refs[:14]:
                args14.extend(["--ref", str(p)])
            self.assertEqual(self._dry(args14).returncode, 0)
            args15 = [*args14, "--ref", str(refs[14])]
            self.assertEqual(self._dry(args15).returncode, 2)

            # >20 MB inline ref: exit 2 OR exit 0 with explicit 20 MB / Files API warning
            big_ref = write_valid_padded_png(tmp / "big_ref.png", 128, 128, 21_200_000)
            r_big = self._dry(["--prompt", "hi", "--ref", str(big_ref)])
            if r_big.returncode == 0:
                self.assertRegex(r_big.combined, r"(?i)(20\s*m|files\s*api|inline|过大|大小)")
            else:
                self.assertEqual(r_big.returncode, 2, r_big.combined)

            # timeout-ms edges
            for bad_t in ("300", "999", "0", "-1"):
                self.assertEqual(self._dry(["--prompt", "hi", "--timeout-ms", bad_t]).returncode, 2)
            self.assertEqual(self._dry(["--prompt", "hi", "--timeout-ms", "1000"]).returncode, 0)

            # Dual env var warning & zero-secret leak
            sg, sm = "SENTINEL_GOOGLE_SECRET_88", "SENTINEL_GEMINI_SECRET_99"
            r_dual = self._dry(["--prompt", "hi"], env_extra={"GOOGLE_API_KEY": sg, "GEMINI_API_KEY": sm})
            self.assertEqual(r_dual.returncode, 0, r_dual.combined)
            assert_no_secrets(r_dual.combined, (sg, sm), "dual-key dry-run")
            self.assertRegex(r_dual.combined, r"(?i)GOOGLE_API_KEY.{0,80}(precedence|优先|覆盖|GEMINI_API_KEY)")

            # Forbidden payload keys recursive scan on rich payload (all 20 keys from PROJECT.md:185)
            self.assertEqual(len(FORBIDDEN_PAYLOAD_KEYS), 20)
            for trap_key in ("response_mime_type", "number_of_images", "guidance_scale", "addWatermark", "safetyFilterLevel"):
                self.assertIn(trap_key, FORBIDDEN_PAYLOAD_KEYS)
            r_rich = self._dry([
                "--prompt", "hi",
                "--ref", str(refs[0]),
                "--search",
                "--previous-interaction-id", "int_prev",
                "--thinking-level", "high",
            ])
            self.assertEqual(r_rich.returncode, 0, r_rich.combined)
            # Scan the ENTIRE decoded --dry-run JSON object so sibling forbidden keys outside payload are caught too.
            d_rich = parse_json_stdout(r_rich)
            self.assertEqual(find_forbidden_keys(d_rich), [], f"Forbidden keys found in dry-run JSON: {find_forbidden_keys(d_rich)}")

            # --no-store standalone & combined with --previous-interaction-id
            r_ns = self._dry(["--prompt", "hi", "--no-store"])
            self.assertEqual(r_ns.returncode, 0, r_ns.combined)
            self.assertIs(extract_dry_run_payloads(parse_json_stdout(r_ns))[0].get("store"), False)
            r_ns_mt = self._dry(["--prompt", "hi", "--no-store", "--previous-interaction-id", "int_prev"])
            if r_ns_mt.returncode == 0:
                self.assertRegex(r_ns_mt.combined, r"(?i)(store|multi[- ]turn|多轮|incompatible|冲突|不兼容)")
            else:
                self.assertEqual(r_ns_mt.returncode, 2, r_ns_mt.combined)

            # Exit code 3 on missing keys (non-dry-run)
            r_no_key = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--out", str(tmp / "x.png")])
            self.assertEqual(r_no_key.returncode, 3, f"Missing API key must exit 3: {r_no_key.combined}")

            # Exit code 1 on runtime failure with dummy key (no fake SDK -> missing google-genai or API error)
            r_dep = run_script(
                GENERATE_SLIDES,
                ["--prompt", "hi", "--out", str(tmp / "x.png")],
                env_extra={"GEMINI_API_KEY": "DUMMY_KEY_FOR_DEP_CHECK"},
            )
            self.assertEqual(r_dep.returncode, 1, f"Missing SDK / runtime failure must exit 1: {r_dep.combined}")

    # ------------------------------------------------------------------
    # Full 14 x 4 = 56 cell pixel dimensions & pricing + invalid ratios (T2-GS-34)
    # ------------------------------------------------------------------
    def test_t2_gs_all_56_pixel_dims_and_pricing(self) -> None:
        for bad_ratio in ("16:10", "2:1"):
            self.assertEqual(self._dry(["--prompt", "hi", "--aspect-ratio", bad_ratio]).returncode, 2)
        for ratio in ALLOWED_ASPECT_RATIOS:
            for size in ALLOWED_IMAGE_SIZES:
                with self.subTest(ratio=ratio, size=size):
                    r = self._dry(["--prompt", "hi", "--aspect-ratio", ratio, "--image-size", size, "--batch-estimate"])
                    self.assertEqual(r.returncode, 0, f"{ratio} {size}: {r.combined}")
                    data = parse_json_stdout(r)
                    self.assertEqual(extract_pixel_dims(data), EXACT_PIXELS[(ratio, size)])
                    std = extract_cost_usd(data, batch=False)
                    self.assertIsNotNone(std)
                    self.assertAlmostEqual(std, NB3_STANDARD_COST_USD[size], delta=0.0005)
                    bat = extract_cost_usd(data, batch=True)
                    self.assertIsNotNone(bat)
                    self.assertAlmostEqual(bat, NB3_BATCH_COST_USD[size], delta=0.0005)

    # ------------------------------------------------------------------
    # Mocked SDK: fallback, corrupt b64, alpha checks, retry/fail-fast, atomic write (T2-GS-35)
    # ------------------------------------------------------------------
    def test_t2_gs_mocked_fallback_corrupt_b64_and_alpha_checks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1) output_image fallback when steps=[]
            png = make_rgb_png(160, 90, (5, 10, 15))
            import base64

            fallback_resp = {
                "id": "int_fb",
                "steps": [],
                "output_image": {"type": "image", "mime_type": "image/png", "data": base64.b64encode(png).decode("ascii")},
            }
            sdk1, _, env1 = create_fake_genai_env(tmp / "fb", [fallback_resp])
            env1["GEMINI_API_KEY"] = "FAKE_KEY"
            out_fb = tmp / "fb.png"
            r_fb = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--out", str(out_fb)], env_extra=env1, pythonpath=sdk1)
            self.assertEqual(r_fb.returncode, 0, r_fb.combined)
            self.assertEqual(out_fb.read_bytes(), png)

            # 2) Corrupt base64 exits 1 and leaves no partial file
            bad_resp = {
                "id": "int_bad_b64",
                "steps": [{"type": "model_output", "content": [{"type": "image", "mime_type": "image/png", "data": "!!!NOT_BASE64!!!"}]}],
            }
            sdk2, _, env2 = create_fake_genai_env(tmp / "b64", [bad_resp])
            env2["GEMINI_API_KEY"] = "FAKE_KEY"
            out_bad = tmp / "bad.png"
            r_bad = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--out", str(out_bad)], env_extra=env2, pythonpath=sdk2)
            self.assertEqual(r_bad.returncode, 1, r_bad.combined)
            self.assertFalse(out_bad.exists())

            # 3) Trace alpha bg_alpha=3 preserved without destructive mutation
            trace_png = make_rgba_png_with_alpha(64, 64, bg_alpha=3)
            sdk3, _, env3 = create_fake_genai_env(tmp / "tr3", [make_image_step_response("int_tr3", [("image/png", trace_png)])])
            env3["GEMINI_API_KEY"] = "FAKE_KEY"
            out_tr3 = tmp / "tr3.png"
            r_tr3 = run_script(GENERATE_SLIDES, ["--prompt", "sticker", "--background", "transparent", "--mime-type", "image/png", "--out", str(out_tr3)], env_extra=env3, pythonpath=sdk3)
            self.assertEqual(r_tr3.returncode, 0, r_tr3.combined)
            self.assertEqual(out_tr3.read_bytes(), trace_png, "Transparent PNG must NOT be destructively mutated by default")

            # 4) All-255 opaque RGBA under --background transparent emits warning
            op_png = make_rgba_png_all_opaque(64, 64)
            sdk4, _, env4 = create_fake_genai_env(tmp / "op", [make_image_step_response("int_op", [("image/png", op_png)])])
            env4["GEMINI_API_KEY"] = "FAKE_KEY"
            out_op = tmp / "op.png"
            r_op = run_script(GENERATE_SLIDES, ["--prompt", "sticker", "--background", "transparent", "--mime-type", "image/png", "--out", str(out_op)], env_extra=env4, pythonpath=sdk4)
            self.assertEqual(r_op.returncode, 0, r_op.combined)
            self.assertRegex(r_op.combined, r"(?i)(alpha|透明|opaque|不透明|255)")

    def test_t2_gs_mocked_retry_matrix_and_atomic_write(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ok_png = make_rgb_png(80, 45, (1, 2, 3))

            # Retryable codes recover after 1 transient error
            for code, status in ((429, "RESOURCE_EXHAUSTED"), (408, "DEADLINE_EXCEEDED"), (500, "INTERNAL"), (503, "UNAVAILABLE"), (504, "DEADLINE_EXCEEDED")):
                with self.subTest(retry_code=code):
                    sub = tmp / f"r_{code}"
                    sdk, trace_p, env = create_fake_genai_env(
                        sub,
                        [
                            {"error": {"code": code, "status": status, "message": "transient"}},
                            make_image_step_response(f"ok_{code}", [("image/png", ok_png)]),
                        ],
                        fast_sleep=True,
                    )
                    env["GEMINI_API_KEY"] = "FAKE_KEY"
                    out = sub / "ok.png"
                    res = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--max-retries", "2", "--out", str(out)], env_extra=env, pythonpath=sdk)
                    self.assertEqual(res.returncode, 0, f"HTTP {code} should retry & recover: {res.combined}")
                    trace = read_trace(trace_p)
                    calls = [e for e in trace if e["event"] == "interactions.create"]
                    sleeps = [e["seconds"] for e in trace if e["event"] == "sleep"]
                    self.assertEqual(len(calls), 2)
                    self.assertTrue(sum(sleeps) > 0, f"Expected positive recorded backoff sleep for HTTP {code}, got {sleeps}")

            # Fail-fast codes must make exact trace count == 1 (zero retries)
            # Per PROJECT.md:184: 400/402/404 exit 1; 401/403 exit 3 (auth/permission)
            # Use distinctive opaque upstream text so hint regexes genuinely prove CLI adds actionable guidance.
            for code, status, expected_rc in (
                (400, "UPSTREAM_OPAQUE_STATUS", 1),
                (402, "UPSTREAM_OPAQUE_STATUS", 1),
                (403, "UPSTREAM_OPAQUE_STATUS", 3),
                (404, "UPSTREAM_OPAQUE_STATUS", 1),
            ):
                with self.subTest(fail_fast_code=code):
                    sub = tmp / f"ff_{code}"
                    sdk, trace_p, env = create_fake_genai_env(
                        sub,
                        [{"error": {"code": code, "status": status, "message": "upstream_opaque_err_xyz"}}],
                        fast_sleep=True,
                    )
                    env["GEMINI_API_KEY"] = "FAKE_KEY"
                    res = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--max-retries", "3", "--out", str(sub / "x.png")], env_extra=env, pythonpath=sdk)
                    self.assertEqual(res.returncode, expected_rc, f"HTTP {code} expected exit {expected_rc}: {res.combined}")
                    calls = [e for e in read_trace(trace_p) if e["event"] == "interactions.create"]
                    self.assertEqual(len(calls), 1, f"HTTP {code} must fail fast without retrying!")
                    if code == 403:
                        self.assertRegex(res.combined, HINT_403_RE, f"403 missing actionable billing/tier/account hint: {res.combined}")

            # 401 exits 3, performs zero retries even with --max-retries 2, and emits new-key ~1-min activation hint
            sub401 = tmp / "c401"
            sdk401, tp401, env401 = create_fake_genai_env(
                sub401,
                [{"error": {"code": 401, "status": "UPSTREAM_OPAQUE_STATUS", "message": "upstream_opaque_err_xyz"}}],
                fast_sleep=True,
            )
            env401["GEMINI_API_KEY"] = "FAKE_KEY"
            r401 = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--max-retries", "2", "--out", str(sub401 / "x.png")], env_extra=env401, pythonpath=sdk401)
            self.assertEqual(r401.returncode, 3, f"HTTP 401 must exit 3: {r401.combined}")
            self.assertEqual(len([e for e in read_trace(tp401) if e["event"] == "interactions.create"]), 1, "HTTP 401 must fail fast without retrying")
            self.assertRegex(r401.combined, HINT_401_RE, f"401 missing ~1-min activation hint: {r401.combined}")

            # Atomic write: pre-existing file untouched on crash, zero *.tmp leftovers
            sub_at = tmp / "atomic"
            sub_at.mkdir()
            target = sub_at / "slide-01.png"
            target.write_bytes(ok_png)
            orig_sha = sha256_file(target)
            sdk_at, _, env_at = create_fake_genai_env(sub_at / "sdk", [{"raise": {"type": "RuntimeError", "message": "boom"}}])
            env_at["GEMINI_API_KEY"] = "FAKE_KEY"
            r_at = run_script(GENERATE_SLIDES, ["--prompt", "hi", "--out", str(target)], env_extra=env_at, pythonpath=sdk_at)
            self.assertEqual(r_at.returncode, 1)
            self.assertEqual(sha256_file(target), orig_sha, "Atomic write violated: existing target altered!")
            self.assertEqual([p.name for p in sub_at.iterdir() if ".tmp" in p.name], [])

    # ------------------------------------------------------------------
    # Nested integer error codes (401/403) & top-level google_search_result persistence
    # ------------------------------------------------------------------
    def test_t2_gs_nested_error_codes_and_search_suggestions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # (a) Nested integer {"error": {"code": 401/403, ...}} with top-level code=None.
            # APIError.response_json and APIError.details are independent in fake SDK, so each is tested in isolation.
            cases = (
                (
                    "nested_401_response_json",
                    {
                        "error": {
                            "code": 401,
                            "omit_top_code": True,
                            "message": "upstream_opaque_err_xyz",
                            "response_json": {"error": {"code": 401, "status": "UPSTREAM_OPAQUE_STATUS", "message": "upstream_opaque_err_xyz"}},
                        }
                    },
                    HINT_401_RE,
                ),
                (
                    "nested_401_details",
                    {
                        "error": {
                            "code": 401,
                            "omit_top_code": True,
                            "message": "upstream_opaque_err_xyz",
                            "details": {"error": {"code": 401, "status": "UPSTREAM_OPAQUE_STATUS", "message": "upstream_opaque_err_xyz"}},
                        }
                    },
                    HINT_401_RE,
                ),
                (
                    "nested_403_response_json",
                    {
                        "error": {
                            "code": 403,
                            "omit_top_code": True,
                            "message": "upstream_opaque_err_xyz",
                            "response_json": {"error": {"code": 403, "status": "UPSTREAM_OPAQUE_STATUS", "message": "upstream_opaque_err_xyz"}},
                        }
                    },
                    HINT_403_RE,
                ),
                (
                    "nested_403_details",
                    {
                        "error": {
                            "code": 403,
                            "omit_top_code": True,
                            "message": "upstream_opaque_err_xyz",
                            "details": {"error": {"code": 403, "status": "UPSTREAM_OPAQUE_STATUS", "message": "upstream_opaque_err_xyz"}},
                        }
                    },
                    HINT_403_RE,
                ),
            )
            for label, scenario, hint_re in cases:
                with self.subTest(case=label):
                    sub = tmp / label
                    sdk, tp, env = create_fake_genai_env(sub, [scenario], fast_sleep=True)
                    env["GEMINI_API_KEY"] = "FAKE_NESTED_KEY"
                    res = run_script(
                        GENERATE_SLIDES,
                        ["--prompt", "hi", "--max-retries", "2", "--out", str(sub / "x.png")],
                        env_extra=env,
                        pythonpath=sdk,
                    )
                    self.assertEqual(res.returncode, 3, f"{label} must exit 3: {res.combined}")
                    self.assertEqual(len([e for e in read_trace(tp) if e["event"] == "interactions.create"]), 1, f"{label} must fail fast")
                    self.assertRegex(res.combined, hint_re, f"{label} missing actionable hint: {res.combined}")

            # (b) Top-level google_search_result step persists search_suggestions HTML & prints ToS notice
            #     for both bare --search and explicit --search-types web_search,image_search.
            html_chip = '<div class="google-search-chip"><a href="https://example.org/nb3-src">NB3 Source</a></div>'
            png = make_rgb_png(160, 90, (8, 16, 24))
            for mode_label, search_flags in (
                ("bare_search", ["--search"]),
                ("web_and_image_search", ["--search", "--search-types", "web_search,image_search"]),
            ):
                with self.subTest(search_mode=mode_label):
                    sub_s = tmp / f"search_{mode_label}"
                    out_dir = sub_s / "out"
                    out_dir.mkdir(parents=True)
                    log_path = sub_s / "generation-log.json"
                    sdk_s, _, env_s = create_fake_genai_env(
                        sub_s / "sdk",
                        [make_image_step_response(f"int_{mode_label}", [("image/png", png)], search_suggestions=html_chip)],
                    )
                    env_s["GEMINI_API_KEY"] = "FAKE_SEARCH_KEY"
                    r_s = run_script(
                        GENERATE_SLIDES,
                        [
                            "--prompt", "趋势总结页",
                            *search_flags,
                            "--out", str(out_dir / "slide-01.png"),
                            "--log", str(log_path),
                        ],
                        env_extra=env_s,
                        pythonpath=sdk_s,
                    )
                    self.assertEqual(r_s.returncode, 0, r_s.combined)
                    self.assertRegex(r_s.combined, r"(?i)(search_suggestions|ToS|条款|display)")
                    # Targeted companion file check (NOT arbitrary unrelated filenames)
                    companion_hits = [
                        p for p in sorted(out_dir.rglob("*.html"))
                        if "search" in p.name.lower() and "suggestion" in p.name.lower()
                        and html_chip in p.read_text(encoding="utf-8", errors="replace")
                    ]
                    # Decoded JSON string-leaf check (avoids escaped \" bug in json.dumps)
                    json_leaf_found = False
                    recorded_file_ok = False
                    if log_path.is_file():
                        log_data = json.loads(log_path.read_text(encoding="utf-8"))
                        entries = normalize_generation_log(log_data)
                        self.assertEqual(len(entries), 1)
                        self.assertEqual(
                            entries[0].get("file_sha256"),
                            sha256_file(out_dir / "slide-01.png"),
                            f"{mode_label}: generation-log file_sha256 must match written PNG bytes",
                        )
                        leaves = find_string_leaves_under_keys(log_data, ("search_suggestion", "suggestion", "grounding"))
                        json_leaf_found = any(html_chip in leaf for leaf in leaves)
                        rec_entries = [
                            rec for rec in find_key_recursive(log_data, "search_suggestions_file")
                            if rec is not None
                        ]
                        for rec in rec_entries:
                            self.assertIsInstance(
                                rec, str,
                                f"{mode_label}: recorded search_suggestions_file must be a str path, got {rec!r}",
                            )
                            self.assertTrue(
                                bool(rec.strip()),
                                f"{mode_label}: recorded search_suggestions_file must be non-empty",
                            )
                            rp = Path(rec)
                            self.assertNotIn(
                                "..", rp.parts,
                                f"{mode_label}: search_suggestions_file must not contain '..' traversal: {rec!r}",
                            )
                            if rp.is_absolute():
                                candidates = [rp]
                            else:
                                candidates = [out_dir / rp, log_path.parent / rp, rp]
                            matched_rec = False
                            for cand in candidates:
                                if not cand.is_file():
                                    continue
                                r_cand = cand.resolve()
                                in_out = r_cand.is_relative_to(out_dir.resolve())
                                next_to_log = r_cand.parent == log_path.parent.resolve()
                                if (in_out or next_to_log) and html_chip in cand.read_text(encoding="utf-8", errors="replace"):
                                    matched_rec = True
                                    break
                            self.assertTrue(
                                matched_rec,
                                f"{mode_label}: recorded search_suggestions_file {rec!r} is missing, escapes allowed dir "
                                f"(out_dir or --log parent), or lacks expected HTML chip",
                            )
                            recorded_file_ok = True
                    self.assertTrue(
                        bool(companion_hits) or recorded_file_ok or json_leaf_found,
                        f"{mode_label}: expected search_suggestions HTML persisted in companion *search*suggestion*.html "
                        f"or decoded JSON log key; files={[p.name for p in out_dir.rglob('*')]}, "
                        f"companion_hits={companion_hits}, recorded_file_ok={recorded_file_ok}, json_leaf_found={json_leaf_found}",
                    )

    # ------------------------------------------------------------------
    # Additional frozen contract edges: upscale 1K, svg minimal, search-types, live --no-store & --clean-alpha
    # ------------------------------------------------------------------
    def test_t2_gs_live_no_store_clean_alpha_and_enum_edges(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            img_2k = tmp / "in2k.png"
            img_2k.write_bytes(make_rgb_png(2048, 2048))

            # upscale rejects 1K; svg_layering rejects thinking_level=minimal; invalid search-types rejected
            self.assertEqual(self._dry(["--task", "upscale", "--ref", str(img_2k), "--image-size", "1K"]).returncode, 2)
            self.assertEqual(self._dry(["--task", "svg_layering", "--prompt", "diag", "--thinking-level", "minimal"]).returncode, 2)
            self.assertEqual(self._dry(["--prompt", "hi", "--search-types", "invalid_search"]).returncode, 2)

            # --search-types image_search without bare --search still emits google_search tool
            r_st = self._dry(["--prompt", "hi", "--search-types", "image_search"])
            self.assertEqual(r_st.returncode, 0, r_st.combined)
            self.assertIn("google_search", r_st.stdout)

            # Live mocked --no-store sends store=False and --clean-alpha zeroes sparse alpha < 16
            tr_png = make_rgba_png_with_alpha(64, 64, bg_alpha=3)
            sdk, tp, env = create_fake_genai_env(
                tmp / "sdk",
                [make_image_step_response("int_ns_ca", [("image/png", tr_png)])],
            )
            env["GEMINI_API_KEY"] = "FAKE_NS_CA_KEY"
            out_png = tmp / "cleaned.png"
            r_live = run_script(
                GENERATE_SLIDES,
                [
                    "--prompt", "sticker",
                    "--background", "transparent",
                    "--mime-type", "image/png",
                    "--clean-alpha",
                    "--no-store",
                    "--out", str(out_png),
                ],
                env_extra=env,
                pythonpath=sdk,
            )
            self.assertEqual(r_live.returncode, 0, r_live.combined)
            calls = [e["kwargs"] for e in read_trace(tp) if e["event"] == "interactions.create"]
            self.assertEqual(len(calls), 1)
            self.assertIs(calls[0].get("store"), False, f"--no-store must pass store=False: {calls[0]}")
            self.assertRegex(r_live.combined, r"(?i)clean-alpha|zeroed|归零")
            self.assertTrue(HAS_PIL, "Pillow (PIL) is expected to be installed to verify --clean-alpha pixel output")
            from PIL import Image  # type: ignore[import-not-found]

            with Image.open(out_png) as im:
                rgba = im.convert("RGBA")
                self.assertEqual(rgba.getpixel((0, 0))[3], 0, "Background near-transparent alpha=3 should be zeroed")
                self.assertEqual(rgba.getpixel((32, 32))[3], 255, "Opaque interior center pixel must remain alpha=255")


if __name__ == "__main__":
    unittest.main(verbosity=2)
