"""Tier 2 boundary, sorting, safety, and packaging tests for assemble_pptx.py and package_delivery.py."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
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
    HAS_PPTX,
    PACKAGE_DELIVERY,
    extract_assemble_plan,
    inspect_pptx,
    inspect_zip_safety,
    parse_json_stdout,
    run_script,
    run_script_blocking_modules,
    sha256_file,
)


class TestTier2AssembleAndPackage(unittest.TestCase):
    # ------------------------------------------------------------------
    # assemble_pptx.py (T2-AP-01 .. T2-AP-12)
    # ------------------------------------------------------------------
    def test_t2_ap_natural_sort_and_thumbnail_exclusion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            imgs = Path(td) / "images"
            imgs.mkdir()
            for n in (1, 2, 9, 10, 100):
                (imgs / f"slide-{n}.png").write_bytes(make_rgb_png(320, 180))
            (imgs / "thumbnail-board.png").write_bytes(make_rgb_png(320, 180))
            (imgs / "thumbnail-board.jpg").write_bytes(make_rgb_png(320, 180))  # excluded by filename
            r = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--dry-run"])
            self.assertEqual(r.returncode, 0, r.combined)
            names, _, excl = extract_assemble_plan(parse_json_stdout(r))
            self.assertEqual(names, ["slide-1.png", "slide-2.png", "slide-9.png", "slide-10.png", "slide-100.png"])
            self.assertNotIn("thumbnail-board.png", names)
            self.assertNotIn("thumbnail-board.jpg", names)
            self.assertTrue(any("thumbnail-board" in x for x in excl) or "thumbnail-board" in r.combined)

    def test_t2_ap_aspect_ratio_drift_and_allow_mixed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # >2% drift: 1600x900 (1.778) vs 1600x850 (1.882) = +5.88%
            d_bad = tmp / "bad"
            d_bad.mkdir()
            (d_bad / "slide-01.png").write_bytes(make_rgb_png(1600, 900))
            (d_bad / "slide-02.png").write_bytes(make_rgb_png(1600, 850))
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_bad), "--dry-run"]).returncode, 2)
            r_mix = run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_bad), "--allow-mixed-ratios", "--dry-run"])
            self.assertEqual(r_mix.returncode, 0, r_mix.combined)

            # <=1.9% drift passes default: 2720x1530 (1.7778) vs 2720x1505 (1.8073) = +1.66%
            d_ok = tmp / "ok"
            d_ok.mkdir()
            (d_ok / "slide-01.png").write_bytes(make_rgb_png(2720, 1530))
            (d_ok / "slide-02.png").write_bytes(make_rgb_png(2720, 1505))
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_ok), "--dry-run"]).returncode, 0)

    def test_t2_ap_corrupt_empty_nonexistent_and_dims(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            d_corrupt = tmp / "corrupt"
            d_corrupt.mkdir()
            (d_corrupt / "slide-01.png").write_bytes(CORRUPT_PNG)
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_corrupt), "--dry-run"]).returncode, 2)

            d_empty = tmp / "empty"
            d_empty.mkdir()
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_empty), "--dry-run"]).returncode, 2)
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(tmp / "nope"), "--dry-run"]).returncode, 2)

            d_169 = tmp / "d169"
            d_169.mkdir()
            (d_169 / "slide-01.png").write_bytes(make_rgb_png(640, 360))
            r169 = run_script_blocking_modules(
                ASSEMBLE_PPTX,
                ["--images-dir", str(d_169), "--aspect-ratio", "16:9", "--dry-run"],
                blocked_modules=("pptx",),
            )
            self.assertEqual(r169.returncode, 0, f"--dry-run must work without python-pptx: {r169.combined}")
            _, dims169, _ = extract_assemble_plan(parse_json_stdout(r169))
            self.assertIsNotNone(dims169)
            self.assertAlmostEqual(dims169[0], 13.333, delta=0.01)
            self.assertAlmostEqual(dims169[1], 7.5, delta=0.01)

            d_43 = tmp / "d43"
            d_43.mkdir()
            (d_43 / "slide-01.png").write_bytes(make_rgb_png(800, 600))
            r43 = run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_43), "--aspect-ratio", "4:3", "--dry-run"])
            self.assertEqual(r43.returncode, 0, r43.combined)
            _, dims43, _ = extract_assemble_plan(parse_json_stdout(r43))
            self.assertIsNotNone(dims43)
            self.assertAlmostEqual(dims43[0], 10.0, delta=0.01)
            self.assertAlmostEqual(dims43[1], 7.5, delta=0.01)

            # Atomic write guard on validation failure
            existing = tmp / "deck.pptx"
            existing.write_bytes(build_minimal_pptx_bytes())
            orig_sha = sha256_file(existing)
            r_fail = run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_corrupt), "--out", str(existing)])
            self.assertEqual(r_fail.returncode, 2)
            self.assertEqual(sha256_file(existing), orig_sha)
            self.assertEqual([p.name for p in tmp.iterdir() if ".tmp" in p.name], [])

    def test_t2_ap_missing_python_pptx_clean_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            imgs = tmp / "imgs"
            imgs.mkdir()
            (imgs / "slide-01.png").write_bytes(make_rgb_png(320, 180))
            res = run_script_blocking_modules(
                ASSEMBLE_PPTX,
                ["--images-dir", str(imgs), "--out", str(tmp / "deck.pptx")],
                blocked_modules=("pptx",),
            )
            self.assertEqual(res.returncode, 1, f"Missing python-pptx must exit 1: {res.combined}")
            self.assertRegex(res.combined, r"(?i)python-pptx")

    @unittest.skipUnless(
        HAS_PPTX,
        "Optional python-pptx not installed; run in temp venv (see TEST_INFRA.md) for real OOXML check.",
    )
    def test_t2_ap_real_pptx_ooxml_zero_textboxes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            imgs = tmp / "imgs"
            imgs.mkdir()
            (imgs / "slide-01.png").write_bytes(make_rgb_png(640, 360, (10, 20, 30)))
            (imgs / "slide-02.png").write_bytes(make_rgb_png(640, 360, (40, 50, 60)))
            out_pptx = tmp / "deck.pptx"
            res = run_script(ASSEMBLE_PPTX, ["--images-dir", str(imgs), "--aspect-ratio", "16:9", "--out", str(out_pptx)])
            self.assertEqual(res.returncode, 0, res.combined)
            info = inspect_pptx(out_pptx)
            cx, cy = info["slide_size_emu"]
            self.assertAlmostEqual(cx, round(13.333 * 914400), delta=10000)
            self.assertAlmostEqual(cy, round(7.5 * 914400), delta=10000)
            self.assertEqual(len(info["slides"]), 2)
            for s in info["slides"]:
                self.assertEqual(s["pic_count"], 1)
                self.assertEqual(s["sp_count"], 0, f"Image-only PPTX must have 0 shapes/textboxes: {s}")
                self.assertEqual(s["text_runs"], [])
            # Verify embedded media matches source PNG SHA-256
            src_hashes = {sha256_file(imgs / "slide-01.png"), sha256_file(imgs / "slide-02.png")}
            self.assertEqual(set(info["media"].values()), src_hashes)

    def test_t2_ap_strict_naming_images_list_and_tight_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # --strict-naming rejects non-standard filename
            d_nonstd = tmp / "nonstd"
            d_nonstd.mkdir()
            (d_nonstd / "cover.png").write_bytes(make_rgb_png(320, 180))
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_nonstd), "--strict-naming", "--dry-run"]).returncode, 2)

            # --strict-naming rejects duplicate numeric index (slide-1.png + slide-01.png)
            d_dup = tmp / "dup"
            d_dup.mkdir()
            (d_dup / "slide-1.png").write_bytes(make_rgb_png(320, 180))
            (d_dup / "slide-01.png").write_bytes(make_rgb_png(320, 180))
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_dup), "--strict-naming", "--dry-run"]).returncode, 2)

            # --images PATH [PATH ...] accepts explicit image paths (PROJECT.md does not freeze CLI order vs natural sort)
            p_b = tmp / "custom_b.png"
            p_a = tmp / "custom_a.png"
            p_b.write_bytes(make_rgb_png(320, 180))
            p_a.write_bytes(make_rgb_png(320, 180))
            r_list = run_script(ASSEMBLE_PPTX, ["--images", str(p_b), str(p_a), "--dry-run"])
            self.assertEqual(r_list.returncode, 0, r_list.combined)
            names, _, _ = extract_assemble_plan(parse_json_stdout(r_list))
            self.assertEqual(len(names), 2)
            self.assertEqual(set(names), {"custom_a.png", "custom_b.png"})

            # Tight 2.1% ratio drift (>2%) rejected without --allow-mixed-ratios
            d_drift = tmp / "drift"
            d_drift.mkdir()
            (d_drift / "slide-01.png").write_bytes(make_rgb_png(1000, 1000))
            (d_drift / "slide-02.png").write_bytes(make_rgb_png(1021, 1000))
            self.assertEqual(run_script(ASSEMBLE_PPTX, ["--images-dir", str(d_drift), "--dry-run"]).returncode, 2)

    @unittest.skipUnless(
        HAS_PPTX,
        "Optional python-pptx not installed; run in temp venv (see TEST_INFRA.md) for real OOXML letterbox check.",
    )
    def test_t2_ap_real_pptx_allow_mixed_ratios_centering(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            imgs = tmp / "mix"
            imgs.mkdir()
            (imgs / "slide-01.png").write_bytes(make_rgb_png(640, 360))  # 16:9 baseline
            (imgs / "slide-02.png").write_bytes(make_rgb_png(500, 500))  # 1:1 pillarbox
            (imgs / "slide-03.png").write_bytes(make_rgb_png(800, 200))  # 4:1 letterbox
            out_pptx = tmp / "mixed.pptx"
            res = run_script(
                ASSEMBLE_PPTX,
                ["--images-dir", str(imgs), "--aspect-ratio", "16:9", "--allow-mixed-ratios", "--out", str(out_pptx)],
            )
            self.assertEqual(res.returncode, 0, res.combined)
            info = inspect_pptx(out_pptx)
            scx, scy = info["slide_size_emu"]
            self.assertEqual(len(info["slides"]), 3)
            for s in info["slides"]:
                self.assertEqual(s["sp_count"], 0)
                self.assertEqual(s["text_runs"], [])
            # Slide 2 (1:1 inside 16:9): full height, horizontally centered, ratio 1.0
            x2, y2, w2, h2 = info["slides"][1]["pic_boxes"][0]
            self.assertEqual(y2, 0)
            self.assertAlmostEqual(h2, scy, delta=10)
            self.assertAlmostEqual(w2 / h2, 1.0, delta=0.005)
            self.assertAlmostEqual(x2 + w2 / 2, scx / 2, delta=10)
            # Slide 3 (4:1 inside 16:9): full width, vertically centered, ratio 4.0
            x3, y3, w3, h3 = info["slides"][2]["pic_boxes"][0]
            self.assertEqual(x3, 0)
            self.assertAlmostEqual(w3, scx, delta=10)
            self.assertAlmostEqual(w3 / h3, 4.0, delta=0.01)
            self.assertAlmostEqual(y3 + h3 / 2, scy / 2, delta=10)

    # ------------------------------------------------------------------
    # package_delivery.py (T2-PD-01 .. T2-PD-10)
    # ------------------------------------------------------------------
    def _make_base_project(self, proj: Path) -> None:
        (proj / "images").mkdir(parents=True, exist_ok=True)
        (proj / "images" / "slide-01.png").write_bytes(make_rgb_png(160, 90))
        (proj / "outline.md").write_text("# Outline\n", encoding="utf-8")
        (proj / "prompts.md").write_text("# Prompts\n", encoding="utf-8")

    def test_t2_pd_symlink_escapes_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td)
            outside_file = parent / "outside.png"
            outside_file.write_bytes(make_rgb_png(64, 64))
            outside_dir = parent / "outside_dir"
            outside_dir.mkdir()
            (outside_dir / "secret.txt").write_text("secret", encoding="utf-8")

            # 1) Relative .. symlink escape
            p1 = parent / "proj1"
            self._make_base_project(p1)
            os.symlink("../../outside.png", p1 / "images" / "slide-02.png")
            r1 = run_script(PACKAGE_DELIVERY, ["--project-dir", str(p1), "--out", str(parent / "p1.zip")])
            self.assertEqual(r1.returncode, 2, f"Relative .. symlink escape must exit 2: {r1.combined}")

            # 2) External absolute symlink escape
            p2 = parent / "proj2"
            self._make_base_project(p2)
            os.symlink(str(outside_file), p2 / "notes.md")
            r2 = run_script(PACKAGE_DELIVERY, ["--project-dir", str(p2), "--out", str(parent / "p2.zip")])
            self.assertEqual(r2.returncode, 2, f"Absolute symlink escape must exit 2: {r2.combined}")

            # 3) Symlinked subdir escape
            p3 = parent / "proj3"
            self._make_base_project(p3)
            os.symlink(str(outside_dir), p3 / "images" / "ext")
            r3 = run_script(PACKAGE_DELIVERY, ["--project-dir", str(p3), "--out", str(parent / "p3.zip")])
            self.assertEqual(r3.returncode, 2, f"Dir symlink escape must exit 2: {r3.combined}")

            # 4) Non-whitelisted root escaping symlink (e.g., leak.txt -> outside.txt)
            outside_txt = parent / "outside.txt"
            outside_txt.write_text("leaked", encoding="utf-8")
            p4 = parent / "proj4"
            self._make_base_project(p4)
            os.symlink(str(outside_txt), p4 / "leak.txt")
            r4 = run_script(PACKAGE_DELIVERY, ["--project-dir", str(p4), "--out", str(parent / "p4.zip")])
            self.assertEqual(r4.returncode, 2, f"Non-whitelisted root symlink escape must exit 2: {r4.combined}")

    def test_t2_pd_broken_symlinks_and_multi_output_companions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            parent = Path(td)
            # (a) Broken symlinks anywhere inside --project-dir (root, images/, versions/ even without --include-versions)
            broken_cases = (
                ("root", Path("dangling.md"), []),
                ("images", Path("images/slide-02.png"), []),
                ("versions_excl", Path("versions/v1/old.png"), []),
                ("versions_incl", Path("versions/v1/old.png"), ["--include-versions"]),
            )
            for label, rel_link, extra_args in broken_cases:
                with self.subTest(broken_symlink=label):
                    proj = parent / f"br_{label}"
                    self._make_base_project(proj)
                    link_path = proj / rel_link
                    link_path.parent.mkdir(parents=True, exist_ok=True)
                    os.symlink(str(parent / "does_not_exist_target.png"), link_path)
                    res = run_script(
                        PACKAGE_DELIVERY,
                        ["--project-dir", str(proj), "--out", str(parent / f"br_{label}.zip"), *extra_args],
                    )
                    self.assertEqual(res.returncode, 2, f"Broken symlink ({label}) must exit 2: {res.combined}")

            # (b) Multi-output companions across .png/.jpg/.jpeg/.webp are whitelisted and included
            comp_proj = parent / "comp_proj"
            self._make_base_project(comp_proj)
            companions = (
                "images/slide-01-preview.png",
                "images/slide-01-layer-0.png",
                "images/slide-02-preview.jpg",
                "images/slide-02-layer-1.jpeg",
                "images/slide-03-preview.webp",
                "images/slide-03-layer-2.webp",
            )
            for rel in companions:
                (comp_proj / rel).write_bytes(make_rgb_png(64, 36))  # content irrelevant for filename-based packaging test
            search_sidecar = "images/slide-01-search-suggestions.html"
            arbitrary_html = "images/arbitrary.html"
            (comp_proj / search_sidecar).write_text("<div>search chip</div>", encoding="utf-8")
            (comp_proj / arbitrary_html).write_text("<html>not a sidecar</html>", encoding="utf-8")
            comp_zip = parent / "comp.zip"
            r_comp = run_script(PACKAGE_DELIVERY, ["--project-dir", str(comp_proj), "--out", str(comp_zip)])
            self.assertEqual(r_comp.returncode, 0, r_comp.combined)
            info = inspect_zip_safety(comp_zip)
            self.assertIsNone(info["bad_member"])
            for rel in companions:
                self.assertIn(rel, info["file_names"], f"Companion file {rel} missing from packed archive")
            self.assertIn(search_sidecar, info["file_names"], f"Image Search ToS sidecar {search_sidecar} missing from packed archive")
            self.assertNotIn(arbitrary_html, info["file_names"], f"Arbitrary HTML {arbitrary_html} must not be packed")

    def test_t2_pd_exclusions_versions_require_pptx_and_copy_to(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "my-deck"
            self._make_base_project(proj)
            (proj / "style-used.md").write_text("# Style\n", encoding="utf-8")
            (proj / "thumbnail-board.png").write_bytes(make_rgb_png(160, 90))
            (proj / "revision-log.md").write_text("# Rev\n", encoding="utf-8")
            (proj / "generation-log.json").write_text("[]", encoding="utf-8")
            (proj / "versions" / "v1").mkdir(parents=True)
            (proj / "versions" / "v1" / "slide-01.png").write_bytes(make_rgb_png(160, 90))
            # Junk & nested zips
            (proj / "old-deck.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
            (proj / "images" / "nested.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
            (proj / "__pycache__").mkdir()
            (proj / "__pycache__" / "x.pyc").write_bytes(b"bad")
            (proj / "images" / "foo.pyc").write_bytes(b"bad")
            (proj / ".DS_Store").write_bytes(b"bad")
            (proj / "images" / ".DS_Store").write_bytes(b"bad")

            # Default excludes versions, nested zips, junk; succeeds without deck.pptx
            out_zip = proj / "my-deck.zip"
            r_def = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip)])
            self.assertEqual(r_def.returncode, 0, r_def.combined)
            info = inspect_zip_safety(out_zip)
            self.assertIsNone(info["bad_member"])
            self.assertEqual(info["nested_zips"], [])
            self.assertEqual(info["junk"], [])
            self.assertFalse(any(n.startswith("versions/") for n in info["names"]))
            for comp in ("outline.md", "prompts.md", "style-used.md", "thumbnail-board.png", "revision-log.md", "generation-log.json"):
                self.assertIn(comp, info["file_names"])

            # Re-run overwriting existing out_zip must NOT self-pack old archive
            r_re = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip), "--include-versions"])
            self.assertEqual(r_re.returncode, 0, r_re.combined)
            info2 = inspect_zip_safety(out_zip)
            self.assertEqual(info2["nested_zips"], [])
            self.assertIn("versions/v1/slide-01.png", info2["file_names"])
            self.assertEqual([p.name for p in proj.iterdir() if ".tmp" in p.name], [])

            # --require-pptx fails without deck.pptx, passes with deck.pptx
            r_req_fail = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(tmp / "r1.zip"), "--require-pptx"])
            self.assertEqual(r_req_fail.returncode, 2, r_req_fail.combined)
            (proj / "deck.pptx").write_bytes(build_minimal_pptx_bytes())
            dl_dir = tmp / "downloads"
            dl_dir.mkdir()
            r_req_ok = run_script(
                PACKAGE_DELIVERY,
                ["--project-dir", str(proj), "--out", str(out_zip), "--require-pptx", "--copy-to", str(dl_dir)],
            )
            self.assertEqual(r_req_ok.returncode, 0, r_req_ok.combined)
            copied = dl_dir / out_zip.name
            self.assertTrue(out_zip.is_file(), "Source ZIP must NOT be moved")
            self.assertTrue(copied.is_file(), "Copied ZIP missing at --copy-to dir")
            self.assertEqual(sha256_file(out_zip), sha256_file(copied))

            # Invalid --copy-to pointing to an existing regular file must fail without overwriting it
            reg = tmp / "regular.txt"
            reg.write_text("preserve me", encoding="utf-8")
            r_bad_cp = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip), "--copy-to", str(reg)])
            self.assertIn(r_bad_cp.returncode, (1, 2), r_bad_cp.combined)
            self.assertEqual(reg.read_text(encoding="utf-8"), "preserve me")
            self.assertTrue(out_zip.is_file())

    def test_t2_pd_missing_dirs_and_manifest_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "proj"
            self._make_base_project(proj)
            (proj / "manifest.json").write_text("[]", encoding="utf-8")

            # Missing --project-dir -> exit 2
            r_mp = run_script(PACKAGE_DELIVERY, ["--project-dir", str(tmp / "no_such_proj"), "--out", str(tmp / "a.zip")])
            self.assertEqual(r_mp.returncode, 2, f"Missing --project-dir must exit 2: {r_mp.combined}")

            # Missing --copy-to dir -> exit 2
            r_mc = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(tmp / "b.zip"), "--copy-to", str(tmp / "no_such_dl")])
            self.assertEqual(r_mc.returncode, 2, f"Missing --copy-to dir must exit 2: {r_mc.combined}")

            # manifest.json is excluded from final delivery archive
            out_zip = tmp / "c.zip"
            r_ok = run_script(PACKAGE_DELIVERY, ["--project-dir", str(proj), "--out", str(out_zip)])
            self.assertEqual(r_ok.returncode, 0, r_ok.combined)
            info = inspect_zip_safety(out_zip)
            self.assertNotIn("manifest.json", info["file_names"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
