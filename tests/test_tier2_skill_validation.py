"""Tier 2 boundary and mutation tests for validate_skill.py, frontmatter, and Gemini Apps rules.

Uses isolated minimal valid skill fixtures created inside tempfile.TemporaryDirectory()
strictly for negative/boundary testing of the real validate_skill.py script.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from fixtures import build_minimal_valid_skill, write_sparse_file  # noqa: E402
from helpers import (  # noqa: E402
    CLAUDE_ONLY_FRONTMATTER_KEYS,
    DIST_ZIP,
    SKILL_DIR,
    STALE_IMAGE25_VARIANTS,
    VALIDATE_SKILL,
    inspect_zip_safety,
    parse_json_stdout,
    parse_validate_json,
    run_script,
)


class TestTier2SkillValidation(unittest.TestCase):
    def _validate(self, skill_dir: Path, *extra_args: str):
        return run_script(VALIDATE_SKILL, ["--skill-dir", str(skill_dir), *extra_args])

    # ------------------------------------------------------------------
    # 2.1 Frontmatter edge cases (T2-FM-01 .. T2-FM-17)
    # ------------------------------------------------------------------
    def test_t2_fm_description_lengths_and_empty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # 1024 exact max -> PASS
            d1024 = self._validate(build_minimal_valid_skill(tmp / "c1", description="x" * 1024))
            self.assertEqual(d1024.returncode, 0, f"len=1024 should pass: {d1024.combined}")
            # 1025 over max -> FAIL
            d1025 = self._validate(build_minimal_valid_skill(tmp / "c2", description="x" * 1025))
            self.assertEqual(d1025.returncode, 1, f"len=1025 should fail: {d1025.combined}")
            # Empty, whitespace-only, missing -> FAIL
            for label, desc in (("empty", ""), ("whitespace", "   "), ("missing", None)):
                with self.subTest(case=label):
                    res = self._validate(build_minimal_valid_skill(tmp / f"c_{label}", description=desc))
                    self.assertEqual(res.returncode, 1, f"{label} description should fail: {res.combined}")

    def test_t2_fm_compatibility_lengths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            r500 = self._validate(build_minimal_valid_skill(tmp / "c1", compatibility="c" * 500))
            self.assertEqual(r500.returncode, 0, f"compat len=500 should pass: {r500.combined}")
            r501 = self._validate(build_minimal_valid_skill(tmp / "c2", compatibility="c" * 501))
            self.assertEqual(r501.returncode, 1, f"compat len=501 should fail: {r501.combined}")

    def test_t2_fm_name_regex_and_dir_match_edges(self) -> None:
        invalid_names = [
            "demo--skill",
            "-demo-skill",
            "demo-skill-",
            "Demo-Skill",
            "demo_skill",
            "a" * 65,
        ]
        valid_names = ["a", "0", "a" * 64, "visual-style-2"]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for idx, nm in enumerate(invalid_names):
                with self.subTest(invalid_name=nm):
                    sdir = build_minimal_valid_skill(tmp / f"inv_{idx}", name=nm)
                    res = self._validate(sdir)
                    self.assertEqual(res.returncode, 1, f"Invalid name {nm!r} should fail: {res.combined}")
            for idx, nm in enumerate(valid_names):
                with self.subTest(valid_name=nm):
                    sdir = build_minimal_valid_skill(tmp / f"val_{idx}", name=nm)
                    res = self._validate(sdir)
                    self.assertEqual(res.returncode, 0, f"Valid name {nm!r} should pass: {res.combined}")
            # Name != parent directory name
            mismatch = build_minimal_valid_skill(tmp / "mm", name="demo-skill")
            renamed = tmp / "mm" / "other-dir"
            mismatch.rename(renamed)
            res_mm = self._validate(renamed)
            self.assertEqual(res_mm.returncode, 1, f"name/dir mismatch should fail: {res_mm.combined}")

    def test_t2_fm_claude_only_extra_top_keys(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for key in CLAUDE_ONLY_FRONTMATTER_KEYS:
                with self.subTest(key=key):
                    sdir = build_minimal_valid_skill(tmp / f"k_{key}", extra_top_keys={key: '"val"'})
                    res = self._validate(sdir)
                    self.assertEqual(res.returncode, 1, f"Forbidden top-level key {key!r} should fail: {res.combined}")

    def test_t2_fm_license_and_allowed_tools_nuance(self) -> None:
        # Per PROJECT.md §220, validator implements the 6-key agentskills.io whitelist
        # (accepting license and allowed-tools in synthetic fixtures), while real SKILL.md omits both (Tier 1).
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for key, val in (("license", '"Proprietary"'), ("allowed-tools", '"Read Write"')):
                with self.subTest(key=key):
                    sdir = build_minimal_valid_skill(tmp / f"opt_{key}", extra_top_keys={key: val})
                    res = self._validate(sdir, "--json")
                    self.assertEqual(res.returncode, 0, f"6-key agentskills.io whitelist should accept {key}: {res.combined}")

    def test_t2_fm_non_string_metadata_values(self) -> None:
        # Real unquoted YAML literals covering all 6 non-string types plus extra YAML forms.
        bad_raw_values = [
            ("bool", "true"),
            ("int", "2"),
            ("float", "3.14"),
            ("list", "[a, b]"),
            ("dict", "{k: v}"),
            ("null", "null"),
            ("tilde_null", "~"),
            ("empty_null", ""),
            ("block_list", "\n    - a\n    - b"),
            ("block_dict", "\n    k: v"),
        ]
        # Positive control: the exact same tokens explicitly quoted as YAML strings MUST pass.
        good_quoted_values = [
            ("quoted_bool", '"true"'),
            ("quoted_int", '"2"'),
            ("quoted_float", '"3.14"'),
            ("quoted_list", '"[a, b]"'),
            ("quoted_dict", '"{k: v}"'),
            ("quoted_null", '"null"'),
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for label, raw_lit in bad_raw_values:
                with self.subTest(unquoted_non_string=label):
                    sdir = build_minimal_valid_skill(tmp / f"m_{label}", raw_metadata={"bad": raw_lit})
                    skill_md = (sdir / "SKILL.md").read_text(encoding="utf-8")
                    self.assertIn(f"  bad: {raw_lit}", skill_md, f"Fixture must emit unquoted YAML for {label}")
                    res = self._validate(sdir, "--json")
                    self.assertEqual(
                        res.returncode,
                        1,
                        f"Unquoted non-string metadata ({label}: {raw_lit!r}) must exit 1: {res.combined}",
                    )
                    data = parse_json_stdout(res)
                    passed, errors, _ = parse_validate_json(data)
                    self.assertFalse(passed)
                    self.assertTrue(errors, f"Expected metadata error findings for {label}: {data}")
                    err_blob = str(errors).lower()
                    self.assertTrue(
                        "metadata" in err_blob and "bad" in err_blob,
                        f"Expected metadata/'bad' error detail for {label}, got: {errors}",
                    )

            for label, quoted_lit in good_quoted_values:
                with self.subTest(quoted_string_ok=label):
                    sdir = build_minimal_valid_skill(tmp / f"ok_{label}", raw_metadata={"okval": quoted_lit})
                    skill_md = (sdir / "SKILL.md").read_text(encoding="utf-8")
                    self.assertIn(f"  okval: {quoted_lit}", skill_md)
                    res = self._validate(sdir, "--json")
                    self.assertEqual(
                        res.returncode,
                        0,
                        f"Quoted YAML string metadata ({label}: {quoted_lit}) must exit 0: {res.combined}",
                    )

    def test_t2_fm_malformed_or_missing_yaml(self) -> None:
        cases = {
            "missing_open": "name: sample-skill\ndescription: hi\n---\n# Body\n",
            "unclosed": "---\nname: sample-skill\ndescription: hi\n# Body\n",
            "tab_indent": "---\nname: sample-skill\ndescription: hi\nmetadata:\n\tversion: '2.0.0'\n---\n",
        }
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for label, raw_fm in cases.items():
                with self.subTest(case=label):
                    sdir = build_minimal_valid_skill(tmp / f"bad_{label}", raw_frontmatter=raw_fm)
                    res = self._validate(sdir)
                    self.assertEqual(res.returncode, 1, f"Malformed YAML ({label}) should fail: {res.combined}")

    # ------------------------------------------------------------------
    # 2.2 Gemini Apps disallowed extensions & size limits (T2-GA-01 .. T2-GA-17)
    # ------------------------------------------------------------------
    def test_t2_ga_disallowed_extensions_and_artifacts(self) -> None:
        offending_paths = [
            "helper.ts",
            "schema.sql",
            "mod.pyc",
            "__pycache__/mod.cpython-312.pyc",
            "Makefile",
            "nested.zip",
            "legacy.doc",
            "legacy.xls",
            "legacy.ppt",
            "photo.raw",
            "clip.mp3",
            "clip.wav",
            "clip.mp4",
            ".DS_Store",
            "BAD.TS",
            "ARCHIVE.ZIP",
            "VIDEO.MP4",
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for idx, rel in enumerate(offending_paths):
                with self.subTest(entry=rel):
                    sdir = build_minimal_valid_skill(tmp / f"ga_{idx}")
                    target = sdir / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(b"test")
                    res = self._validate(sdir, "--check-gemini-apps")
                    self.assertEqual(res.returncode, 1, f"Disallowed entry {rel!r} should fail: {res.combined}")

            # Empty __pycache__/ directory must also fail
            sdir_empty_pc = build_minimal_valid_skill(tmp / "ga_empty_pc")
            (sdir_empty_pc / "__pycache__").mkdir()
            res_pc = self._validate(sdir_empty_pc, "--check-gemini-apps")
            self.assertEqual(res_pc.returncode, 1, f"Empty __pycache__/ should fail: {res_pc.combined}")

    def test_t2_ga_dotenv_absent_from_real_deliverables(self) -> None:
        # Per Explorer 2 §3 nuance: real skill package and dist ZIP MUST never ship .env or .DS_Store
        self.assertFalse((SKILL_DIR / ".env").exists(), ".env must never exist in SKILL_DIR")
        self.assertFalse((SKILL_DIR / ".DS_Store").exists(), ".DS_Store must never exist in SKILL_DIR")
        if DIST_ZIP.is_file():
            info = inspect_zip_safety(DIST_ZIP)
            self.assertEqual([n for n in info["names"] if Path(n).name in {".env", ".DS_Store"}], [])

    def test_t2_ga_over_100mb_sparse_file_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sdir = build_minimal_valid_skill(Path(td))
            sparse = sdir / "big.txt"  # allowed extension so size limit is tested in isolation
            write_sparse_file(sparse, 105 * 1024 * 1024)
            self.assertEqual(sparse.stat().st_size, 105 * 1024 * 1024)
            res = self._validate(sdir, "--check-gemini-apps")
            self.assertEqual(res.returncode, 1, f">100 MB skill dir should fail: {res.combined}")

    def test_t2_ga_allowed_companion_extensions_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sdir = build_minimal_valid_skill(Path(td))
            for rel in ("notes.txt", "cfg.json", "cfg.yaml", "img.png", "img.jpg", "vec.svg"):
                (sdir / rel).write_bytes(b"ok")
            res = self._validate(sdir, "--check-gemini-apps")
            self.assertEqual(res.returncode, 0, f"Allowed extensions should pass: {res.combined}")

    # ------------------------------------------------------------------
    # 2.3 Negative content, links, styles, CLI & self-exclusion (T2-VS-01 .. T2-VS-13)
    # ------------------------------------------------------------------
    def test_t2_vs_stale_image25_variants_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for idx, variant in enumerate(STALE_IMAGE25_VARIANTS):
                with self.subTest(variant=variant):
                    sdir = build_minimal_valid_skill(tmp / f"img_{idx}")
                    (sdir / "references" / "workflow.md").write_text(
                        f"# Workflow\n\nGenerate slides with {variant}.\n", encoding="utf-8"
                    )
                    res = self._validate(sdir)
                    self.assertEqual(res.returncode, 1, f"Stale {variant!r} must fail: {res.combined}")

    def test_t2_vs_missing_canonical_style_sections(self) -> None:
        headings = ("## Style Lock", "## 色彩系统", "## Reuse Prompt Prefix", "## 负面约束（语义化描述）", "## 质量检查")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for idx, heading in enumerate(headings):
                with self.subTest(removed_heading=heading):
                    sdir = build_minimal_valid_skill(tmp / f"st_{idx}")
                    st_path = sdir / "styles" / "sample-style.md"
                    txt = st_path.read_text(encoding="utf-8").replace(heading, "## Removed Heading")
                    st_path.write_text(txt, encoding="utf-8")
                    res = self._validate(sdir)
                    self.assertEqual(res.returncode, 1, f"Removing {heading!r} must fail: {res.combined}")

    def test_t2_vs_broken_and_escaping_links(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Broken relative link
            s1 = build_minimal_valid_skill(tmp / "l1", body="\n# S\n\nSee [missing](references/missing.md).\n")
            r1 = self._validate(s1)
            self.assertEqual(r1.returncode, 1, f"Broken link must fail: {r1.combined}")
            # Relative path escape even when outside file genuinely exists
            outside = tmp / "outside.md"
            outside.write_text("# Secret outside\n", encoding="utf-8")
            s2 = build_minimal_valid_skill(tmp / "l2", body="\n# S\n\nSee [out](../../outside.md).\n")
            r2 = self._validate(s2)
            self.assertEqual(r2.returncode, 1, f"Escaping link must fail: {r2.combined}")

    def test_t2_vs_missing_empty_and_501_line_skill_md(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Missing SKILL.md
            empty_dir = tmp / "no_skill"
            empty_dir.mkdir()
            self.assertEqual(self._validate(empty_dir).returncode, 1)
            # Empty SKILL.md
            s_empty = build_minimal_valid_skill(tmp / "empty_skill")
            (s_empty / "SKILL.md").write_text("   \n", encoding="utf-8")
            self.assertEqual(self._validate(s_empty).returncode, 1)
            # 501 lines -> warning (exit 0) OR failure (exit 1), never silent!
            long_body = "\n# Title\n" + ("\nline content" * 505) + "\n"
            s_long = build_minimal_valid_skill(tmp / "long_skill", body=long_body)
            res_long = self._validate(s_long, "--json")
            self.assertIn(res_long.returncode, (0, 1), res_long.combined)
            data = parse_json_stdout(res_long)
            passed, errors, warnings = parse_validate_json(data)
            if res_long.returncode == 0:
                self.assertTrue(
                    len(warnings) > 0 or "500" in res_long.combined or "line" in res_long.combined.lower(),
                    f"501-line SKILL.md must at least emit a warning: {data} | {res_long.stderr}",
                )
            else:
                self.assertFalse(passed)
                self.assertTrue(errors)

    def test_t2_vs_legacy_strings_and_typo_context(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for idx, tok in enumerate(("~/.codex/skills", "agents/openai.yaml", "$visual-style-ppt")):
                with self.subTest(banned=tok):
                    sdir = build_minimal_valid_skill(tmp / f"leg_{idx}")
                    (sdir / "references" / "workflow.md").write_text(f"# W\n\nUse {tok}\n", encoding="utf-8")
                    res = self._validate(sdir)
                    self.assertEqual(res.returncode, 1, f"Legacy token {tok!r} must fail: {res.combined}")

            # Uncontextualized nano-banan-3 -> FAIL
            s_bad = build_minimal_valid_skill(tmp / "nb_bad")
            (s_bad / "references" / "workflow.md").write_text("# W\n\n使用 nano-banan-3 生图\n", encoding="utf-8")
            self.assertEqual(self._validate(s_bad).returncode, 1)

            # Contextual typo note -> PASS
            s_ctx = build_minimal_valid_skill(tmp / "nb_ctx")
            (s_ctx / "references" / "workflow.md").write_text(
                "# W\n\n用户写作 `nano-banan-3`（拼写错误），官方模型 ID 为 `gemini-nano-banana-3`。\n",
                encoding="utf-8",
            )
            r_ctx = self._validate(s_ctx)
            self.assertEqual(r_ctx.returncode, 0, f"Contextual typo note must not false-fail: {r_ctx.combined}")

    def test_t2_vs_json_schema_cli_usage_and_self_exclusion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Valid JSON report
            s_ok = build_minimal_valid_skill(tmp / "ok")
            r_ok = self._validate(s_ok, "--json")
            self.assertEqual(r_ok.returncode, 0, r_ok.combined)
            ok_pass, ok_errs, _ = parse_validate_json(parse_json_stdout(r_ok))
            self.assertTrue(ok_pass)
            self.assertEqual(ok_errs, [])

            # Invalid JSON report flips status
            (s_ok / "SKILL.md").write_text("broken frontmatter", encoding="utf-8")
            r_bad = self._validate(s_ok, "--json")
            self.assertEqual(r_bad.returncode, 1, r_bad.combined)
            bad_pass, bad_errs, _ = parse_validate_json(parse_json_stdout(r_bad))
            self.assertFalse(bad_pass)
            self.assertTrue(len(bad_errs) > 0)

            # Unknown CLI flag -> exit 2
            r_flag = run_script(VALIDATE_SKILL, ["--bogus-flag"])
            self.assertEqual(r_flag.returncode, 2, r_flag.combined)

            # Nonexistent dir -> exit 1 or 2
            r_miss = self._validate(tmp / "does-not-exist")
            self.assertIn(r_miss.returncode, (1, 2), r_miss.combined)

            # Self-exclusion contract (PROJECT.md:223):
            # (a) Real validator on real SKILL_DIR reports self_excluded containing ONLY scripts/validate_skill.py
            for extra_flags in (("--json",), ("--check-gemini-apps", "--json")):
                with self.subTest(real_self_excl=extra_flags):
                    r_real = self._validate(SKILL_DIR, *extra_flags)
                    self.assertEqual(r_real.returncode, 0, r_real.combined)
                    real_data = parse_json_stdout(r_real)
                    real_pass, real_errs, _ = parse_validate_json(real_data)
                    self.assertTrue(real_pass)
                    self.assertEqual(real_errs, [])
                    self.assertIn("self_excluded", real_data, f"Missing 'self_excluded' key in JSON report: {real_data}")
                    self_excl = real_data["self_excluded"]
                    self.assertIsInstance(self_excl, (str, list), f"Expected str or list for self_excluded, got {type(self_excl)}")
                    self_excl_items = [self_excl] if isinstance(self_excl, str) else self_excl
                    norm_excl = [str(x).replace("\\", "/") for x in self_excl_items]
                    self.assertEqual(
                        norm_excl,
                        ["scripts/validate_skill.py"],
                        f"self_excluded must equal exact ['scripts/validate_skill.py'], got {norm_excl}",
                    )

            # (b) Untrusted copied scripts/validate_skill.py in synthetic dir MUST NOT be self-excluded
            s_spoof = build_minimal_valid_skill(tmp / "spoof")
            spoof_val = s_spoof / "scripts" / "validate_skill.py"
            shutil.copy2(VALIDATE_SKILL, spoof_val)
            spoof_val.write_text(
                spoof_val.read_text(encoding="utf-8") + "\n# 使用 nano-banan-3 生图\n",
                encoding="utf-8",
            )
            r_spoof = self._validate(s_spoof, "--check-gemini-apps", "--json")
            self.assertEqual(r_spoof.returncode, 1, f"Tampered copied validate_skill.py must fail banned-string check: {r_spoof.combined}")
            d_spoof = parse_json_stdout(r_spoof)
            self.assertIn(d_spoof.get("self_excluded"), (None, []), f"Untrusted copy must not be self-excluded: {d_spoof}")
            _, errs_spoof, _ = parse_validate_json(d_spoof)
            self.assertRegex(str(errs_spoof), r"(?i)(nano-banan-3|BANNED).*validate_skill\.py|validate_skill\.py.*(nano-banan-3|BANNED)")

            # (c) Uncontextualized nano-banan-3 planted in another script MUST be caught
            s_other = build_minimal_valid_skill(tmp / "other_script")
            (s_other / "scripts" / "helper.py").write_text("# 使用 nano-banan-3 生图\n", encoding="utf-8")
            r_other = self._validate(s_other, "--check-gemini-apps", "--json")
            self.assertEqual(r_other.returncode, 1, f"Planted nano-banan-3 in scripts/helper.py must exit 1: {r_other.combined}")
            d_other = parse_json_stdout(r_other)
            self.assertIn(d_other.get("self_excluded"), (None, []), f"scripts/helper.py must not trigger self_excluded: {d_other}")
            _, errs_other, _ = parse_validate_json(d_other)
            self.assertRegex(str(errs_other), r"(?i)(nano-banan-3|BANNED).*helper\.py|helper\.py.*(nano-banan-3|BANNED)")

            # (d) Symlinked scripts/validate_skill.py pointing to the real validator must NOT bypass symlink checks
            s_sym = build_minimal_valid_skill(tmp / "sym_self")
            os.symlink(str(VALIDATE_SKILL.resolve()), s_sym / "scripts" / "validate_skill.py")
            r_sym = self._validate(s_sym, "--check-gemini-apps", "--json")
            self.assertEqual(r_sym.returncode, 1, f"Escaping symlink to validate_skill.py must NOT bypass symlink check: {r_sym.combined}")
            d_sym = parse_json_stdout(r_sym)
            self.assertIn(d_sym.get("self_excluded"), (None, []), f"Symlinked validator must not be self-excluded: {d_sym}")
            _, errs_sym, _ = parse_validate_json(d_sym)
            self.assertRegex(str(errs_sym), r"(?i)symlink")

    def test_t2_vs_fenced_skeleton_and_fenced_headings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            old_skel = (
                "## 提示词骨架\n\n"
                "主体为 `{{title}}`，采用中文主标题与简洁英文技术术语，严格延续 `Style Lock`，以自然语义描述排除杂乱背景、外边框与多余文字。"
            )
            # 1) Non-empty fenced code block only (no prose outside fence) -> PASS (exit 0)
            s_ok = build_minimal_valid_skill(tmp / "skel_ok")
            st_ok = s_ok / "styles" / "sample-style.md"
            src_ok = st_ok.read_text(encoding="utf-8")
            self.assertIn(old_skel, src_ok)
            st_ok.write_text(
                src_ok.replace(
                    old_skel,
                    "## 提示词骨架\n\n```text\n使用 gemini-nano-banana-3 生成 {{title}}，四周无外框。\n```",
                ),
                encoding="utf-8",
            )
            r_ok = self._validate(s_ok)
            self.assertEqual(r_ok.returncode, 0, f"Non-empty fenced skeleton must pass: {r_ok.combined}")

            # 2) Truly empty and whitespace-only fenced blocks inside ## 提示词骨架 -> FAIL (exit 1)
            for label, fence_body in (("empty", ""), ("whitespace", "   \n\t  ")):
                with self.subTest(empty_skeleton=label):
                    s_empty = build_minimal_valid_skill(tmp / f"skel_{label}")
                    st_e = s_empty / "styles" / "sample-style.md"
                    src_e = st_e.read_text(encoding="utf-8")
                    self.assertIn(old_skel, src_e)
                    st_e.write_text(
                        src_e.replace(
                            old_skel,
                            f"## 提示词骨架\n\n```text\n{fence_body}\n```",
                        ),
                        encoding="utf-8",
                    )
                    r_e = self._validate(s_empty)
                    self.assertEqual(r_e.returncode, 1, f"{label} fenced skeleton must fail: {r_e.combined}")

            # 3) Canonical heading placed ONLY inside a code fence must be ignored -> FAIL (exit 1)
            s_fence_h = build_minimal_valid_skill(tmp / "fence_heading")
            st_fh = s_fence_h / "styles" / "sample-style.md"
            src_fh = st_fh.read_text(encoding="utf-8")
            self.assertIn("## 质量检查", src_fh)
            st_fh.write_text(src_fh.replace("## 质量检查", "```markdown\n## 质量检查\n```"), encoding="utf-8")
            r_fh = self._validate(s_fence_h)
            self.assertEqual(r_fh.returncode, 1, f"Canonical heading inside code fence must be ignored and fail: {r_fh.combined}")

            # 4) Benign heading inside a code fence on an otherwise valid style -> PASS (exit 0)
            s_benign = build_minimal_valid_skill(tmp / "fence_benign")
            st_b = s_benign / "styles" / "sample-style.md"
            st_b.write_text(
                st_b.read_text(encoding="utf-8") + "\n```markdown\n## 示例子标题\n内容\n```\n",
                encoding="utf-8",
            )
            r_b = self._validate(s_benign)
            self.assertEqual(r_b.returncode, 0, f"Benign fenced heading must be ignored and pass: {r_b.combined}")

    def test_t2_vs_ref_links_empty_name_and_oversize_validator(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # Broken & escaping links inside references/*.md
            s_ref_broken = build_minimal_valid_skill(tmp / "rb")
            (s_ref_broken / "references" / "workflow.md").write_text(
                "# Workflow\n\nSee [missing](missing-ref.md).\n", encoding="utf-8"
            )
            r_rb = self._validate(s_ref_broken, "--json")
            self.assertEqual(r_rb.returncode, 1, f"Broken link inside references/*.md must fail: {r_rb.combined}")

            outside = tmp / "outside.md"
            outside.write_text("# Outside\n", encoding="utf-8")
            s_ref_esc = build_minimal_valid_skill(tmp / "re")
            (s_ref_esc / "references" / "workflow.md").write_text(
                "# Workflow\n\nSee [escape](../../../outside.md).\n", encoding="utf-8"
            )
            r_re = self._validate(s_ref_esc, "--json")
            self.assertEqual(r_re.returncode, 1, f"Escaping link inside references/*.md must fail: {r_re.combined}")

            # Empty name: ""
            s_en = build_minimal_valid_skill(tmp / "en", raw_frontmatter='---\nname: ""\ndescription: "hi"\n---\n')
            r_en = self._validate(s_en, "--json")
            self.assertEqual(r_en.returncode, 1, f"Empty name must fail: {r_en.combined}")

            # >100 MiB valid-syntax self-validator copy in temp dir (auto-deleted) must still fail size check
            s_big = build_minimal_valid_skill(tmp / "big_val")
            big_vs = s_big / "scripts" / "validate_skill.py"
            shutil.copy2(VALIDATE_SKILL, big_vs)
            pad_needed = (101 * 1024 * 1024) - big_vs.stat().st_size
            with open(big_vs, "ab") as f:
                f.write(b"\n# ")
                chunk = b"x" * (1024 * 1024)
                remaining = pad_needed
                while remaining > 0:
                    w = min(remaining, len(chunk))
                    f.write(chunk[:w])
                    remaining -= w
                f.write(b"\n")
            r_big = run_script(big_vs, ["--skill-dir", str(s_big), "--check-gemini-apps", "--json"])
            self.assertEqual(r_big.returncode, 1, f">100 MiB self-validator must NOT skip size check: {r_big.combined}")
            d_big = parse_json_stdout(r_big)
            big_excl = d_big.get("self_excluded")
            self.assertIsInstance(big_excl, (str, list), f"Expected str or list for self_excluded, got {type(big_excl)}")
            big_excl_items = [big_excl] if isinstance(big_excl, str) else big_excl
            self.assertEqual(
                [str(x).replace("\\", "/") for x in big_excl_items],
                ["scripts/validate_skill.py"],
                f"self_excluded must equal exact ['scripts/validate_skill.py'], got {big_excl_items}",
            )
            _, errs_big, _ = parse_validate_json(d_big)
            self.assertRegex(str(errs_big), r"(?i)(size|100|mib|mb|GEMINI_SIZE)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
