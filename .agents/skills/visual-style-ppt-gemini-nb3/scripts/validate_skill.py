#!/usr/bin/env python3
"""Validate an agentskills.io-compliant visual-style-ppt-gemini-nb3 skill package.

Dependencies: Python 3.11+ stdlib (+ optional PyYAML for full YAML parsing).

Checks:
  1. SKILL.md exact case, encoding, BOM warning, non-empty body, <=500 line target.
  2. Strict 6-key agentskills.io YAML frontmatter (duplicate keys, lengths, types).
  3. Relative Markdown links, reference defs, and inline skill-relative code paths.
  4. Banned upstream strings & CJK-safe nano-banan-3 typo detection (AST-aware for .py).
  5. Canonical styles/*.md schema (H1, aliases, 11 required H2 sections).
  6. Symlink containment (always) and Gemini Apps Skills packaging rules (--check-gemini-apps).

Exit codes:
  0  Pass (warnings allowed)
  1  Validation error(s) found
  2  Bad CLI usage (--skill-dir missing/not a directory or bad flags)
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tokenize
from typing import Any
import urllib.parse

try:
    import yaml  # type: ignore[import-untyped]
except ImportError:
    yaml = None

# ---------------------------------------------------------------------------
# Constants (PROJECT.md Interface Contracts #1, #2, #6)
# ---------------------------------------------------------------------------

ALLOWED_FRONTMATTER_KEYS: frozenset[str] = frozenset({
    "name", "description", "license", "compatibility", "metadata", "allowed-tools",
})
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CLAUDE_ONLY_TOOLS: frozenset[str] = frozenset({
    "Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "Bash",
    "WebSearch", "WebFetch", "TodoWrite", "Task",
})

REQUIRED_STYLE_HEADINGS: tuple[str, ...] = (
    "Style Lock",
    "色彩系统",
    "页面类型适配",
    "排版与信息密度",
    "构图与边框规则",
    "默认输出参数（gemini-nano-banana-3）",
    "时间与日期规则",
    "Reuse Prompt Prefix",
    "提示词骨架",
    "负面约束（语义化描述）",
    "质量检查",
)

# Exact 36-extension whitelist for Gemini Apps Skills (specs.md:43).
GEMINI_ALLOWED_EXTENSIONS: frozenset[str] = frozenset({
    # Docs & text (15)
    ".md", ".markdown", ".txt", ".pdf", ".docx", ".pptx", ".xlsx", ".csv",
    ".rtf", ".tex", ".log", ".rst", ".odt", ".ods", ".odp",
    # Images (8)
    ".jpg", ".png", ".svg", ".gif", ".webp", ".heic", ".ico", ".tif",
    # Code & config (13)
    ".py", ".sh", ".ipynb", ".js", ".css", ".html", ".htm",
    ".json", ".toml", ".xml", ".yaml", ".yml", ".env",
})
GEMINI_MAX_BYTES_BINARY = 100 * 1024 * 1024
GEMINI_MAX_BYTES_DECIMAL = 100_000_000

GEMINI_FORBIDDEN_DIRS: frozenset[str] = frozenset({
    "__pycache__", ".git", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".venv", "venv", "node_modules", ".ipynb_checkpoints", ".hg", ".svn",
    ".vscode", ".idea",
})
GEMINI_FORBIDDEN_FILENAMES: frozenset[str] = frozenset({
    "makefile", "gnumakefile", ".ds_store", "thumbs.db", "desktop.ini",
})
GEMINI_FORBIDDEN_EXT_CATEGORIES: tuple[tuple[str, str, frozenset[str]], ...] = (
    ("GEMINI_FORBIDDEN_BYTECODE", "Python bytecode", frozenset({".pyc", ".pyo", ".pyd"})),
    ("GEMINI_FORBIDDEN_SOURCE_DB", "disallowed source/database file", frozenset({".ts", ".tsx", ".mts", ".cts", ".sql", ".sqlite", ".db"})),
    ("GEMINI_FORBIDDEN_ARCHIVE", "nested archive", frozenset({".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz"})),
    ("GEMINI_FORBIDDEN_LEGACY_OFFICE", "legacy binary Office format", frozenset({".doc", ".xls", ".ppt"})),
    ("GEMINI_FORBIDDEN_RAW", "RAW camera image", frozenset({".raw", ".dng", ".cr2", ".nef", ".arw", ".orf", ".rw2"})),
    ("GEMINI_FORBIDDEN_AUDIO", "audio file", frozenset({".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".wma", ".opus", ".aiff"})),
    ("GEMINI_FORBIDDEN_VIDEO", "video file", frozenset({".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".flv", ".m4v"})),
    ("GEMINI_FORBIDDEN_BINARY", "binary executable/package", frozenset({".exe", ".dll", ".so", ".dylib", ".bin", ".whl", ".egg", ".class", ".o", ".a"})),
)

TEXT_SCAN_EXTS: frozenset[str] = frozenset({
    ".md", ".markdown", ".txt", ".py", ".sh", ".json", ".yaml", ".yml",
    ".toml", ".csv", ".rst", ".html", ".htm", ".css", ".js", ".xml", ".ipynb",
})
MAX_TEXT_SCAN_BYTES = 16 * 1024 * 1024
_LONE_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")

# ASCII lookarounds prevent CJK adjacency from breaking Python Unicode \b!
STRICT_BANNED_PATTERNS: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("BANNED_IMAGE_25", re.compile(r"(?<![A-Za-z0-9])image[\s_-]*2\.5(?![A-Za-z0-9])", re.IGNORECASE), "Upstream placeholder model 'Image 2.5'"),
    ("BANNED_CODEX_PATH", re.compile(r"~/\.codex(?![A-Za-z0-9_-])", re.IGNORECASE), "Upstream Codex path '~/.codex'"),
    ("BANNED_OPENAI_YAML", re.compile(r"openai\.yaml(?![A-Za-z0-9_-])", re.IGNORECASE), "Upstream Codex metadata 'openai.yaml'"),
    ("BANNED_CODEX_INVOKE", re.compile(r"(?<![A-Za-z0-9])\$visual-style-ppt(?![A-Za-z0-9_-])"), "Upstream Codex invocation '$visual-style-ppt'"),
)
NANO_BANAN_3_RE = re.compile(r"(?<![A-Za-z0-9])nano[\s_-]*banan[\s_-]*3(?![A-Za-z0-9])", re.IGNORECASE)
_TYPO_CONFIG_RE = re.compile(
    r"^\s*(?:image[-_]?model|default[-_]?model|model)\s*[:=]\s*[\"']?nano[\s_-]*banan[\s_-]*3",
    re.IGNORECASE,
)
_TYPO_CLI_RE = re.compile(r"--model[\s=]+[\"']?nano[\s_-]*banan[\s_-]*3", re.IGNORECASE)
_TYPO_NEGATION_RE = re.compile(
    r"(?:never|do\s+not|don't|reject|rejected|forbid|forbidden|ban|banned|block|blocked|invalid|不要|禁止|拒绝|请勿|禁用)",
    re.IGNORECASE,
)
_TYPO_INDICATOR_RE = re.compile(
    r"(?:typo|misspell|misspelled|does\s+not\s+exist|not\s+exist|non-existent|not\s+official|unofficial|"
    r"invalid\s+model|reject|rejected|forbidden|blocked|拼写|误写|错写|笔误|不存在|非官方|无效|拒绝|禁用|请勿)",
    re.IGNORECASE,
)
_TYPO_CORRECTION_RE = re.compile(
    r"nano[\s_-]*banan[\s_-]*3[`'\"\s]*(?:→|->|corrected\s+to|renamed\s+to|instead\s+of|改为|修正为|应为|实为)[`'\"\s]*gemini-nano-banana-3",
    re.IGNORECASE,
)
_PY_BLOCKLIST_TOKENS = frozenset({
    "deprecated", "invalid", "banned", "blocked", "reject", "rejected",
    "forbidden", "typo", "typos", "disallowed",
})
_PY_ALLOWLIST_TOKENS = frozenset({"default", "active", "allow", "allowed", "valid"})

_INLINE_SKILL_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_./:~\\-])(?:\./)?((?:references|styles|scripts|assets)/[^\s`'\"\[\],;:|]+)"
)
_REF_DEF_RE = re.compile(r"^[ ]{0,3}\[[^\]]+\]:[ \t]+<?([^\s>]+)>?")
_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_FENCE_OPEN_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")
_FM_DELIM_RE = re.compile(r"^---[ \t]*$")
_TOP_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(.*)$")
_BLOCK_HEADER_RE = re.compile(r"^([>|])([1-9][+-]|[+-][1-9]|[+-]|[1-9])?(?:[ \t]+#.*)?$")
_INT_RE = re.compile(r"^[+-]?(?:0|[1-9][0-9_]*)$")
_HEX_RE = re.compile(r"^[+-]?0x[0-9a-fA-F_]+$")
_OCT_RE = re.compile(r"^[+-]?0o[0-7_]+$")
_OCT_LEGACY_RE = re.compile(r"^[+-]?0[0-7_]+$")
_BIN_RE = re.compile(r"^[+-]?0b[0-1_]+$")
_SEXA_INT_RE = re.compile(r"^[+-]?[0-9][0-9_]*(?::[0-5]?[0-9])+$")
_SEXA_FLOAT_RE = re.compile(r"^[+-]?[0-9][0-9_]*(?::[0-5]?[0-9])+\.[0-9_]*$")
_SPECIAL_FLOAT_RE = re.compile(r"^[+-]?(?:\.inf|\.nan)$", re.IGNORECASE)
_FLOAT_RE = re.compile(
    r"^[+-]?(?:(?:[0-9][0-9_]*\.[0-9_]*|\.[0-9][0-9_]*)(?:[eE][+-]?[0-9]+)?|[0-9][0-9_]*[eE][+-]?[0-9]+)$"
)
_TIMESTAMP_RE = re.compile(
    r"^(?P<year>[0-9]{4})"
    r"-(?P<month>[0-9]{1,2})"
    r"-(?P<day>[0-9]{1,2})"
    r"(?:(?:[Tt]|[ \t]+)"
    r"(?P<hour>[0-9]{1,2})"
    r":(?P<minute>[0-9]{2})"
    r":(?P<second>[0-9]{2})"
    r"(?:\.(?P<fraction>[0-9]*))?"
    r"(?:[ \t]*(?P<tz>Z|[+-][0-9]{1,2}(?::[0-9]{2})?))?)?$",
    re.IGNORECASE,
)
_BOOL_TRUE = frozenset({"true", "yes", "on"})
_BOOL_FALSE = frozenset({"false", "no", "off"})
_NULL_VALS = frozenset({"", "~", "null"})


# ---------------------------------------------------------------------------
# Findings collector
# ---------------------------------------------------------------------------


@dataclass
class Finding:
    severity: str  # "error" | "warning"
    check: str
    code: str
    message: str
    file: str | None = None
    line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "check": self.check,
            "code": self.code,
            "file": self.file,
            "line": self.line,
            "message": self.message,
        }


@dataclass
class Validator:
    skill_dir: Path
    check_gemini_apps: bool
    yaml_parser: str = "stdlib"
    self_excluded: str | None = None
    findings: list[Finding] = field(default_factory=list)
    check_statuses: dict[str, str] = field(default_factory=dict)
    files_scanned: int = 0
    total_bytes: int = 0
    skill_md_lines: int = 0
    frontmatter_summary: dict[str, Any] = field(default_factory=dict)

    def add(
        self,
        severity: str,
        check: str,
        code: str,
        message: str,
        *,
        file: str | None = None,
        line: int | None = None,
    ) -> None:
        self.findings.append(Finding(severity, check, code, message, file, line))

    def mark_check(self, name: str, status: str | None = None) -> None:
        if status is not None:
            self.check_statuses[name] = status
            return
        errs = sum(1 for f in self.findings if f.check == name and f.severity == "error")
        warns = sum(1 for f in self.findings if f.check == name and f.severity == "warning")
        if errs > 0:
            self.check_statuses[name] = "fail"
        elif warns > 0:
            self.check_statuses[name] = "warn"
        else:
            self.check_statuses[name] = "pass"

    def to_dict(self) -> dict[str, Any]:
        err_total = sum(1 for f in self.findings if f.severity == "error")
        warn_total = sum(1 for f in self.findings if f.severity == "warning")
        check_order = ("skill_md", "frontmatter", "links", "banned_strings", "styles", "symlinks", "gemini_apps")
        checks_list = []
        for cname in check_order:
            errs = sum(1 for f in self.findings if f.check == cname and f.severity == "error")
            warns = sum(1 for f in self.findings if f.check == cname and f.severity == "warning")
            status = self.check_statuses.get(cname, "skipped")
            checks_list.append({
                "name": cname,
                "status": status,
                "errors": errs,
                "warnings": warns,
            })
        return {
            "ok": err_total == 0,
            "skill_dir": str(self.skill_dir),
            "check_gemini_apps": self.check_gemini_apps,
            "yaml_parser": self.yaml_parser,
            "self_excluded": self.self_excluded,
            "summary": {
                "errors": err_total,
                "warnings": warn_total,
                "files_scanned": self.files_scanned,
                "total_bytes": self.total_bytes,
                "skill_md_lines": self.skill_md_lines,
            },
            "frontmatter": self.frontmatter_summary,
            "checks": checks_list,
            "findings": [f.to_dict() for f in self.findings],
        }


# ---------------------------------------------------------------------------
# YAML parsing (PyYAML primary with unique keys + accurate stdlib fallback)
# ---------------------------------------------------------------------------


class _YAMLParseError(Exception):
    def __init__(self, message: str, line: int | None = None, code: str = "FM_INVALID_YAML") -> None:
        super().__init__(message)
        self.line = line
        self.code = code


class _OversizedInt:
    """Placeholder for integer literals exceeding Python's int_max_str_digits limit."""

    def __init__(self, digit_count: int) -> None:
        self.digit_count = digit_count

    def __repr__(self) -> str:
        return f"<int ({self.digit_count} digits)>"


def _safe_repr(val: Any, max_len: int = 80) -> str:
    if isinstance(val, _OversizedInt):
        return repr(val)
    try:
        s = repr(val)
    except (ValueError, RecursionError):
        return f"<{type(val).__name__}>"
    if len(s) > max_len:
        return s[:max_len] + "...(truncated)"
    return s


def _parse_int_safe(raw_digits: str, base: int) -> int | _OversizedInt:
    cleaned = raw_digits.replace("_", "")
    try:
        return int(cleaned, base)
    except ValueError:
        return _OversizedInt(len(cleaned.lstrip("+-")))


def _parse_sexagesimal_int(s: str) -> int | _OversizedInt:
    sign = -1 if s.startswith("-") else 1
    body = s.lstrip("+-").replace("_", "")
    acc = 0
    try:
        for part in body.split(":"):
            acc = acc * 60 + int(part)
        return sign * acc
    except ValueError:
        return _OversizedInt(len(body))


def _parse_sexagesimal_float(s: str, line_no: int | None = None) -> float:
    sign = -1.0 if s.startswith("-") else 1.0
    body = s.lstrip("+-").replace("_", "")
    parts = body.split(":")
    try:
        acc = 0.0
        for part in parts[:-1]:
            acc = acc * 60.0 + float(part)
        return sign * (acc * 60.0 + float(parts[-1]))
    except (ValueError, OverflowError) as exc:
        raise _YAMLParseError(f"Invalid sexagesimal float {s!r}: {exc}", line_no, code="FM_INVALID_YAML") from exc


def _parse_yaml_timestamp(s: str, m: re.Match[str], line_no: int) -> date | datetime:
    year = int(m.group("year"))
    month = int(m.group("month"))
    day = int(m.group("day"))
    hour_s = m.group("hour")
    try:
        if hour_s is None:
            return date(year, month, day)
        hour = int(hour_s)
        minute = int(m.group("minute"))
        second = int(m.group("second"))
        frac_s = m.group("fraction") or ""
        microsecond = int((frac_s + "000000")[:6]) if frac_s else 0
        tz_s = m.group("tz")
        tzinfo = None
        if tz_s is not None:
            if tz_s.upper() == "Z":
                tzinfo = timezone.utc
            else:
                tz_sign = -1 if tz_s[0] == "-" else 1
                tz_body = tz_s[1:]
                if ":" in tz_body:
                    tz_h_s, tz_m_s = tz_body.split(":", 1)
                    tz_h, tz_m = int(tz_h_s), int(tz_m_s)
                else:
                    tz_h, tz_m = int(tz_body), 0
                if tz_h > 23 or tz_m > 59:
                    raise ValueError("timezone offset out of range")
                tzinfo = timezone(timedelta(hours=tz_sign * tz_h, minutes=tz_sign * tz_m))
        return datetime(year, month, day, hour, minute, second, microsecond, tzinfo=tzinfo)
    except ValueError as exc:
        raise _YAMLParseError(f"Invalid YAML timestamp {s!r}: {exc}", line_no, code="FM_INVALID_YAML") from exc


def _strip_inline_comment(s: str) -> str:
    in_single = False
    in_double = False
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if in_single:
            if ch == "'":
                if i + 1 < n and s[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        elif in_double:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch == "#" and (i == 0 or s[i - 1] in (" ", "\t")):
                return s[:i].rstrip()
        i += 1
    return s.rstrip()


def _parse_single_quoted(raw: str, line_no: int) -> str:
    out: list[str] = []
    i = 1
    n = len(raw)
    closed = False
    while i < n:
        ch = raw[i]
        if ch == "'":
            if i + 1 < n and raw[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            closed = True
            i += 1
            break
        out.append(ch)
        i += 1
    if not closed:
        raise _YAMLParseError("Unclosed single-quoted string.", line_no)
    tail = raw[i:].strip()
    if tail and not tail.startswith("#"):
        raise _YAMLParseError(f"Unexpected trailing content after quoted string: {tail!r}", line_no)
    return "".join(out)


def _parse_double_quoted(raw: str, line_no: int) -> str:
    escapes = {
        '"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f",
        "n": "\n", "r": "\r", "t": "\t", "0": "\0",
    }
    out: list[str] = []
    i = 1
    n = len(raw)
    closed = False
    while i < n:
        ch = raw[i]
        if ch == "\\":
            if i + 1 >= n:
                raise _YAMLParseError("Unterminated escape in double-quoted string.", line_no)
            esc = raw[i + 1]
            if esc in escapes:
                out.append(escapes[esc])
                i += 2
            elif esc == "x" and i + 3 < n:
                hex_part = raw[i + 2 : i + 4]
                try:
                    out.append(chr(int(hex_part, 16)))
                except ValueError as exc:
                    raise _YAMLParseError(f"Invalid \\x escape: \\x{hex_part}", line_no) from exc
                i += 4
            elif esc == "u" and i + 5 < n:
                hex_part = raw[i + 2 : i + 6]
                try:
                    out.append(chr(int(hex_part, 16)))
                except ValueError as exc:
                    raise _YAMLParseError(f"Invalid \\u escape: \\u{hex_part}", line_no) from exc
                i += 6
            elif esc == "U" and i + 9 < n:
                hex_part = raw[i + 2 : i + 10]
                try:
                    out.append(chr(int(hex_part, 16)))
                except ValueError as exc:
                    raise _YAMLParseError(f"Invalid \\U escape: \\U{hex_part}", line_no) from exc
                i += 10
            else:
                raise _YAMLParseError(f"Invalid escape sequence '\\{esc}' in double-quoted string.", line_no)
            continue
        if ch == '"':
            closed = True
            i += 1
            break
        out.append(ch)
        i += 1
    if not closed:
        raise _YAMLParseError("Unclosed double-quoted string.", line_no)
    tail = raw[i:].strip()
    if tail and not tail.startswith("#"):
        raise _YAMLParseError(f"Unexpected trailing content after quoted string: {tail!r}", line_no)
    return "".join(out)


def _split_flow_items(inner: str, line_no: int) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    depth = 0
    i = 0
    n = len(inner)
    while i < n:
        ch = inner[i]
        if in_single:
            buf.append(ch)
            if ch == "'":
                if i + 1 < n and inner[i + 1] == "'":
                    buf.append("'")
                    i += 2
                    continue
                in_single = False
        elif in_double:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                buf.append(inner[i + 1])
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "'":
                in_single = True
                buf.append(ch)
            elif ch == '"':
                in_double = True
                buf.append(ch)
            elif ch in "[{":
                depth += 1
                buf.append(ch)
            elif ch in "]}":
                depth -= 1
                if depth < 0:
                    raise _YAMLParseError("Unmatched closing bracket in flow collection.", line_no)
                buf.append(ch)
            elif ch == "," and depth == 0:
                items.append("".join(buf).strip())
                buf = []
                i += 1
                continue
            else:
                buf.append(ch)
        i += 1
    if in_single or in_double or depth != 0:
        raise _YAMLParseError("Unclosed quote or bracket in flow collection.", line_no)
    last = "".join(buf).strip()
    if last:
        items.append(last)
    return items


def _split_flow_map_entry(item: str, line_no: int) -> tuple[str, str]:
    """Split a flow mapping entry into (key_raw, val_raw) without splitting inside quotes/brackets."""
    n = len(item)
    if not item:
        raise _YAMLParseError(f"Invalid flow mapping entry: {item!r}", line_no)
    if item[0] == "'":
        i = 1
        end_q = -1
        while i < n:
            if item[i] == "'":
                if i + 1 < n and item[i + 1] == "'":
                    i += 2
                    continue
                end_q = i + 1
                break
            i += 1
        if end_q == -1:
            raise _YAMLParseError("Unclosed single-quoted key in flow mapping.", line_no)
        j = end_q
        while j < n and item[j] == " ":
            j += 1
        if j >= n or item[j] != ":":
            raise _YAMLParseError(f"Invalid flow mapping entry: {item!r}", line_no)
        return item[:end_q], item[j + 1 :]
    if item[0] == '"':
        i = 1
        end_q = -1
        while i < n:
            if item[i] == "\\":
                i += 2
                continue
            if item[i] == '"':
                end_q = i + 1
                break
            i += 1
        if end_q == -1:
            raise _YAMLParseError("Unclosed double-quoted key in flow mapping.", line_no)
        j = end_q
        while j < n and item[j] == " ":
            j += 1
        if j >= n or item[j] != ":":
            raise _YAMLParseError(f"Invalid flow mapping entry: {item!r}", line_no)
        return item[:end_q], item[j + 1 :]

    in_single = False
    in_double = False
    depth = 0
    i = 0
    while i < n:
        ch = item[i]
        if in_single:
            if ch == "'":
                if i + 1 < n and item[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        elif in_double:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == ":" and depth == 0 and (i + 1 == n or item[i + 1] in (" ", "\t")):
                key_part = item[:i]
                if key_part.rstrip(" ").endswith("\t"):
                    raise _YAMLParseError(
                        f"Tab before ':' is not permitted in flow mapping key: {item!r}",
                        line_no,
                    )
                return key_part, item[i + 1 :]
        i += 1
    raise _YAMLParseError(f"Invalid flow mapping entry: {item!r}", line_no)


def _parse_scalar(raw_val: str, line_no: int, *, in_flow: bool = False, is_key: bool = False) -> Any:
    s = raw_val.strip() if in_flow else _strip_inline_comment(raw_val.strip())
    if not s:
        return None
    if s[0] == "'":
        return _parse_single_quoted(s, line_no)
    if s[0] == '"':
        return _parse_double_quoted(s, line_no)
    if s[0] in ("&", "*", "!"):
        raise _YAMLParseError("Complex YAML feature (anchor/alias/tag) requires PyYAML.", line_no)
    if s[0] == "[":
        if not s.endswith("]"):
            raise _YAMLParseError("Unclosed flow sequence '['.", line_no)
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item, line_no, in_flow=True) for item in _split_flow_items(inner, line_no)]
    if s[0] == "{":
        if not s.endswith("}"):
            raise _YAMLParseError("Unclosed flow mapping '{'.", line_no)
        inner = s[1:-1].strip()
        if not inner:
            return {}
        result: dict[str, Any] = {}
        for item in _split_flow_items(inner, line_no):
            k_raw, v_raw = _split_flow_map_entry(item, line_no)
            key = _parse_scalar(k_raw, line_no, in_flow=True, is_key=True)
            if type(key) is not str:
                raise _YAMLParseError(f"Non-string key in flow mapping: {_safe_repr(key)}", line_no, code="FM_INVALID_KEY_TYPE")
            if key in result:
                raise _YAMLParseError(f"Duplicate key '{key}' in flow mapping.", line_no, code="FM_DUPLICATE_KEY")
            result[key] = _parse_scalar(v_raw, line_no, in_flow=True)
        return result

    if ": " in s or ":\t" in s or s.endswith(":"):
        raise _YAMLParseError(
            f"Unquoted scalar contains ':' mapping indicator ({s!r}); wrap value in quotes.",
            line_no,
        )
    if s == "<<" or (s == "=" and not is_key):
        raise _YAMLParseError(
            f"Unsupported YAML 1.1 special scalar {s!r} (value/merge tag); wrap in quotes for a literal string.",
            line_no,
            code="FM_INVALID_YAML",
        )
    low = s.lower()
    if low in _NULL_VALS:
        return None
    if low in _BOOL_TRUE:
        return True
    if low in _BOOL_FALSE:
        return False
    if _INT_RE.match(s):
        return _parse_int_safe(s, 10)
    if _HEX_RE.match(s):
        return _parse_int_safe(s, 16)
    if _OCT_RE.match(s):
        return _parse_int_safe(s, 8)
    if _OCT_LEGACY_RE.match(s):
        return _parse_int_safe(s, 8)
    if _BIN_RE.match(s):
        return _parse_int_safe(s, 2)
    if _SEXA_INT_RE.match(s):
        return _parse_sexagesimal_int(s)
    if _SEXA_FLOAT_RE.match(s):
        return _parse_sexagesimal_float(s, line_no)
    if _SPECIAL_FLOAT_RE.match(s):
        if low.endswith(".nan"):
            return float("nan")
        return float("-inf") if low.startswith("-") else float("inf")
    if _FLOAT_RE.match(s):
        try:
            return float(s.replace("_", ""))
        except ValueError:
            return s
    tm = _TIMESTAMP_RE.match(s)
    if tm:
        return _parse_yaml_timestamp(s, tm, line_no)
    return s


def _parse_block_scalar(
    lines: list[str],
    start_idx: int,
    parent_indent: int,
    header: str,
    header_line_no: int,
) -> tuple[str, int]:
    m = _BLOCK_HEADER_RE.match(header)
    if not m:
        raise _YAMLParseError(f"Invalid block scalar header: {header!r}", header_line_no)
    style = m.group(1)
    mod = m.group(2) or ""
    chomp = "clip"
    explicit_indent: int | None = None
    for ch in mod:
        if ch == "-":
            chomp = "strip"
        elif ch == "+":
            chomp = "keep"
        elif ch.isdigit():
            explicit_indent = int(ch)

    content_indent = (parent_indent + explicit_indent) if explicit_indent is not None else None
    raw_block: list[str] = []
    idx = start_idx
    while idx < len(lines):
        ln = lines[idx]
        if ln.startswith("\t"):
            raise _YAMLParseError("Tabs are not permitted for YAML indentation.", idx + 2)
        stripped = ln.strip()
        if not stripped:
            raw_block.append(ln)
            idx += 1
            continue
        indent = len(ln) - len(ln.lstrip(" "))
        if content_indent is None:
            if indent <= parent_indent:
                break
            content_indent = indent
        elif indent < content_indent:
            if indent <= parent_indent:
                break
            raise _YAMLParseError(
                f"Inconsistent block scalar indentation (got {indent}, expected >= {content_indent}).",
                idx + 2,
            )
        raw_block.append(ln)
        idx += 1

    # Strip trailing blank lines belonging to inter-key spacing before applying chomp.
    trimmed_end = len(raw_block)
    while trimmed_end > 0 and not raw_block[trimmed_end - 1].strip():
        trimmed_end -= 1
    trailing_blanks = len(raw_block) - trimmed_end

    if content_indent is None or trimmed_end == 0:
        if chomp == "keep":
            return "\n" * len(raw_block), idx
        return "", idx

    norm_lines: list[str] = []
    for ln in raw_block[:trimmed_end]:
        if not ln.strip():
            norm_lines.append("")
        else:
            norm_lines.append(ln[content_indent:])

    if style == "|":
        text = "\n".join(norm_lines)
    else:
        # Folded '>': fold consecutive non-empty normal-indent lines with single space.
        parts: list[str] = []
        i = 0
        while i < len(norm_lines):
            cur = norm_lines[i]
            if cur == "":
                parts.append("\n")
                i += 1
                continue
            is_more = cur[0] in (" ", "\t")
            parts.append(cur)
            if i + 1 < len(norm_lines):
                nxt = norm_lines[i + 1]
                nxt_more = bool(nxt) and nxt[0] in (" ", "\t")
                if nxt == "" or is_more or nxt_more:
                    parts.append("\n")
                else:
                    parts.append(" ")
            i += 1
        text = "".join(parts)

    if chomp == "strip":
        text = text.rstrip("\n")
    elif chomp == "clip":
        text = text.rstrip("\n") + "\n"
    else:  # keep
        text = text + ("\n" * (trailing_blanks + 1))

    return text, idx


def _parse_block_seq(
    lines: list[str],
    start_idx: int,
    seq_indent: int,
) -> tuple[list[Any], int]:
    items: list[Any] = []
    idx = start_idx
    while idx < len(lines):
        ln = lines[idx]
        if ln.startswith("\t"):
            raise _YAMLParseError("Tabs are not permitted for YAML indentation.", idx + 2)
        stripped = ln.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        indent = len(ln) - len(ln.lstrip(" "))
        if indent < seq_indent:
            break
        if indent > seq_indent:
            raise _YAMLParseError("Unexpected indentation inside sequence.", idx + 2)
        if stripped == "-":
            items.append(None)
        elif stripped.startswith("- "):
            items.append(_parse_scalar(stripped[2:], idx + 2))
        else:
            break
        idx += 1
    return items, idx


def _split_mapping_line(stripped: str, line_no: int) -> tuple[Any, str]:
    """Split a YAML mapping line into (parsed_key, rest_after_colon)."""
    n = len(stripped)
    if n == 0:
        raise _YAMLParseError("Empty YAML mapping line.", line_no)
    if stripped[0] == "'":
        i = 1
        while i < n:
            if stripped[i] == "'":
                if i + 1 < n and stripped[i + 1] == "'":
                    i += 2
                    continue
                end_q = i + 1
                break
            i += 1
        else:
            raise _YAMLParseError("Unclosed single-quoted mapping key.", line_no)
        j = end_q
        while j < n and stripped[j] == " ":
            j += 1
        if j >= n or stripped[j] != ":":
            raise _YAMLParseError(f"Invalid YAML mapping line: {stripped!r}", line_no)
        key = _parse_single_quoted(stripped[:end_q], line_no)
        return key, stripped[j + 1 :].strip()
    if stripped[0] == '"':
        i = 1
        while i < n:
            if stripped[i] == "\\":
                i += 2
                continue
            if stripped[i] == '"':
                end_q = i + 1
                break
            i += 1
        else:
            raise _YAMLParseError("Unclosed double-quoted mapping key.", line_no)
        j = end_q
        while j < n and stripped[j] == " ":
            j += 1
        if j >= n or stripped[j] != ":":
            raise _YAMLParseError(f"Invalid YAML mapping line: {stripped!r}", line_no)
        key = _parse_double_quoted(stripped[:end_q], line_no)
        return key, stripped[j + 1 :].strip()

    colon_pos = -1
    for i, ch in enumerate(stripped):
        if ch == ":" and (i + 1 == n or stripped[i + 1] in (" ", "\t")):
            colon_pos = i
            break
    if colon_pos <= 0:
        raise _YAMLParseError(f"Invalid YAML mapping line: {stripped!r}", line_no)
    raw_before_colon = stripped[:colon_pos]
    if raw_before_colon.rstrip(" ").endswith("\t"):
        raise _YAMLParseError(
            f"Tab before ':' is not permitted in YAML mapping key: {stripped!r}",
            line_no,
        )
    k_raw = raw_before_colon.strip()
    if not k_raw:
        raise _YAMLParseError(f"Invalid YAML mapping line: {stripped!r}", line_no)
    if k_raw[0] in ("[", "{"):
        raise _YAMLParseError(f"Complex mapping key rejected: {k_raw!r}", line_no, code="FM_INVALID_KEY_TYPE")
    key = _parse_scalar(k_raw, line_no, in_flow=False, is_key=True)
    return key, stripped[colon_pos + 1 :].strip()


def _parse_mapping_stdlib(
    lines: list[str],
    start_idx: int,
    expected_indent: int,
) -> tuple[dict[str, Any], dict[str, int], int]:
    data: dict[str, Any] = {}
    key_lines: dict[str, int] = {}
    idx = start_idx
    n = len(lines)

    while idx < n:
        ln = lines[idx]
        line_no = idx + 2
        if re.match(r"^[ ]*\t", ln):
            raise _YAMLParseError("Tabs are not permitted for YAML indentation.", line_no)
        stripped = ln.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        indent = len(ln) - len(ln.lstrip(" "))
        if indent < expected_indent:
            break
        if indent > expected_indent:
            raise _YAMLParseError(
                f"Unexpected indentation (got {indent}, expected {expected_indent}).", line_no
            )
        if stripped == "-" or stripped.startswith("- "):
            if expected_indent == 0:
                raise _YAMLParseError("Frontmatter root must be a YAML mapping, not a list.", line_no, code="FM_ROOT_NOT_MAPPING")
            raise _YAMLParseError("Unexpected list item inside mapping.", line_no)
        if stripped.startswith("<<:"):
            raise _YAMLParseError("YAML merge keys ('<<:') require PyYAML.", line_no)

        key, rest = _split_mapping_line(stripped, line_no)
        if expected_indent == 0 and type(key) is not str:
            raise _YAMLParseError(
                f"Frontmatter key must be a string, got {type(key).__name__} ({_safe_repr(key)}).",
                line_no,
                code="FM_INVALID_KEY_TYPE",
            )
        try:
            hash(key)
        except TypeError as exc:
            raise _YAMLParseError(
                f"Unhashable YAML mapping key ({_safe_repr(key)}): {exc}",
                line_no,
                code="FM_INVALID_KEY_TYPE",
            ) from exc
        if key in data:
            raise _YAMLParseError(f"Duplicate YAML key {_safe_repr(key)}.", line_no, code="FM_DUPLICATE_KEY")
        if type(key) is str:
            key_lines[key] = line_no

        if rest and _BLOCK_HEADER_RE.match(rest):
            val, idx = _parse_block_scalar(lines, idx + 1, expected_indent, rest, line_no)
            data[key] = val
            continue

        val_stripped = _strip_inline_comment(rest)
        if val_stripped != "":
            data[key] = _parse_scalar(rest, line_no)
            idx += 1
            continue

        # Peek at next non-blank, non-comment line for nested mapping or sequence.
        peek = idx + 1
        while peek < n:
            pln = lines[peek]
            if re.match(r"^[ ]*\t", pln):
                raise _YAMLParseError("Tabs are not permitted for YAML indentation.", peek + 2)
            pstrip = pln.strip()
            if pstrip and not pstrip.startswith("#"):
                break
            peek += 1

        if peek >= n:
            data[key] = None
            idx = peek
            continue

        pindent = len(lines[peek]) - len(lines[peek].lstrip(" "))
        pstrip = lines[peek].strip()
        if pindent <= expected_indent:
            data[key] = None
            idx = peek
            continue

        if pstrip == "-" or pstrip.startswith("- "):
            seq_val, idx = _parse_block_seq(lines, peek, pindent)
            data[key] = seq_val
        else:
            nested_val, _, idx = _parse_mapping_stdlib(lines, peek, pindent)
            data[key] = nested_val

    return data, key_lines, idx


def _parse_frontmatter(fm_text: str) -> tuple[dict[str, Any], dict[str, int], str]:
    """Return (mapping, key_lines_1based, parser_name)."""
    if yaml is not None:
        class _UniqueKeySafeLoader(yaml.SafeLoader):  # type: ignore[misc]
            pass

        def _construct_mapping(loader: Any, node: Any, deep: bool = False) -> dict[Any, Any]:
            loader.flatten_mapping(node)
            mapping: dict[Any, Any] = {}
            for key_node, value_node in node.value:
                key = loader.construct_object(key_node, deep=deep)
                try:
                    hash(key)
                except TypeError as exc:
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping",
                        node.start_mark,
                        f"found unhashable key ({exc})",
                        key_node.start_mark,
                    ) from exc
                if key in mapping:
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping",
                        node.start_mark,
                        f"duplicate key '{key}'",
                        key_node.start_mark,
                    )
                mapping[key] = loader.construct_object(value_node, deep=deep)
            return mapping

        _UniqueKeySafeLoader.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
            _construct_mapping,
        )
        try:
            parsed = yaml.load(fm_text, Loader=_UniqueKeySafeLoader)
        except (yaml.YAMLError, ValueError, RecursionError, OverflowError) as exc:
            mark = getattr(exc, "problem_mark", None)
            err_line = (mark.line + 2) if mark is not None else 1
            msg = str(exc)
            code = "FM_DUPLICATE_KEY" if "duplicate key" in msg.lower() else "FM_INVALID_YAML"
            raise _YAMLParseError(msg, err_line, code=code) from exc

        if not isinstance(parsed, dict):
            raise _YAMLParseError(
                f"Frontmatter root must be a YAML mapping, got {type(parsed).__name__}.",
                2,
                code="FM_ROOT_NOT_MAPPING",
            )
        for k in parsed:
            if type(k) is not str:
                raise _YAMLParseError(
                    f"Frontmatter key must be a string, got {type(k).__name__} ({_safe_repr(k)}).",
                    2,
                    code="FM_INVALID_KEY_TYPE",
                )
        key_lines: dict[str, int] = {}
        for idx, ln in enumerate(fm_text.split("\n"), start=2):
            if ln and not ln[0].isspace():
                try:
                    k_cand, _ = _split_mapping_line(ln.strip(), idx)
                except _YAMLParseError:
                    m = _TOP_KEY_RE.match(ln)
                    k_cand = m.group(1) if m else None
                if type(k_cand) is str and k_cand not in key_lines:
                    key_lines[k_cand] = idx
        return parsed, key_lines, "pyyaml"

    lines = fm_text.split("\n")
    try:
        parsed, key_lines, _ = _parse_mapping_stdlib(lines, 0, 0)
    except (RecursionError, OverflowError) as exc:
        raise _YAMLParseError(str(exc), 1, code="FM_INVALID_YAML") from exc
    return parsed, key_lines, "stdlib"


# ---------------------------------------------------------------------------
# Check 1 & 2: SKILL.md & frontmatter
# ---------------------------------------------------------------------------


def check_skill_md_and_frontmatter(validator: Validator, expected_dir_name: str) -> None:
    skill_dir = validator.skill_dir
    try:
        top_names = {p.name for p in skill_dir.iterdir()}
    except OSError as exc:
        validator.add("error", "skill_md", "SKILL_MD_UNREADABLE", f"Cannot list skill directory: {exc}", file="SKILL.md")
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter", "skipped")
        return

    if "SKILL.md" not in top_names:
        wrong_case = sorted(n for n in top_names if n.lower() == "skill.md")
        if wrong_case:
            validator.add(
                "error", "skill_md", "SKILL_MD_CASE",
                f"Found wrong-case filename {wrong_case}; exact case 'SKILL.md' is required.",
                file=wrong_case[0],
            )
        else:
            validator.add("error", "skill_md", "SKILL_MD_MISSING", "Missing required SKILL.md at skill root.", file="SKILL.md")
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter", "skipped")
        return

    skill_md_path = skill_dir / "SKILL.md"
    if skill_md_path.is_symlink():
        target = skill_md_path.resolve(strict=False)
        if not target.exists() or not target.is_relative_to(skill_dir):
            validator.add("error", "skill_md", "SKILL_MD_INVALID", "SKILL.md is a broken or escaping symlink.", file="SKILL.md")
            validator.mark_check("skill_md")
            validator.mark_check("frontmatter", "skipped")
            return
    if not skill_md_path.is_file():
        validator.add("error", "skill_md", "SKILL_MD_NOT_FILE", "SKILL.md is not a regular file.", file="SKILL.md")
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter", "skipped")
        return

    try:
        raw_text = skill_md_path.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeDecodeError) as exc:
        validator.add("error", "skill_md", "SKILL_MD_ENCODING", f"Failed to read SKILL.md as strict UTF-8: {exc}", file="SKILL.md")
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter", "skipped")
        return

    if raw_text.startswith("\ufeff"):
        validator.add(
            "warning", "skill_md", "SKILL_MD_BOM",
            "UTF-8 BOM detected at start of SKILL.md; remove BOM for strict frontmatter parsers.",
            file="SKILL.md", line=1,
        )
        raw_text = raw_text.lstrip("\ufeff")

    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        validator.add("error", "skill_md", "SKILL_MD_EMPTY", "SKILL.md is empty.", file="SKILL.md")
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter", "skipped")
        return

    lines = text.split("\n")
    line_count = len(text.splitlines())
    validator.skill_md_lines = line_count
    if line_count > 500:
        validator.add(
            "warning", "skill_md", "SKILL_MD_TOO_LONG",
            f"SKILL.md has {line_count} lines (recommended <= 500; move detailed docs to references/).",
            file="SKILL.md",
        )

    if not _FM_DELIM_RE.match(lines[0]):
        validator.add("error", "frontmatter", "FM_MISSING", "SKILL.md must begin with '---' YAML frontmatter on line 1.", file="SKILL.md", line=1)
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter")
        return

    close_idx: int | None = None
    for i in range(1, len(lines)):
        if _FM_DELIM_RE.match(lines[i]):
            close_idx = i
            break
    if close_idx is None:
        hint = " (use '---' rather than '...' to close frontmatter)" if any(re.match(r"^\.\.\.[ \t]*$", l) for l in lines[1:]) else ""
        validator.add("error", "frontmatter", "FM_UNCLOSED", f"Frontmatter opening '---' has no closing '---'{hint}.", file="SKILL.md", line=1)
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter")
        return

    fm_lines = lines[1:close_idx]
    fm_text = "\n".join(fm_lines)
    if not fm_text.strip() or all((not ln.strip() or ln.strip().startswith("#")) for ln in fm_lines):
        validator.add("error", "frontmatter", "FM_EMPTY", "YAML frontmatter block is empty.", file="SKILL.md", line=1)
        validator.mark_check("skill_md")
        validator.mark_check("frontmatter")
        return

    body_text = "\n".join(lines[close_idx + 1 :])
    if not body_text.strip():
        validator.add("error", "skill_md", "SKILL_MD_EMPTY_BODY", "SKILL.md body after frontmatter is empty.", file="SKILL.md", line=close_idx + 2)

    validator.mark_check("skill_md")

    try:
        fm, key_lines, parser_used = _parse_frontmatter(fm_text)
        validator.yaml_parser = parser_used
    except _YAMLParseError as exc:
        validator.yaml_parser = "pyyaml" if yaml is not None else "stdlib"
        validator.add("error", "frontmatter", exc.code, str(exc), file="SKILL.md", line=exc.line)
        validator.mark_check("frontmatter")
        return

    validator.frontmatter_summary = {
        "name": fm.get("name") if isinstance(fm.get("name"), str) else None,
        "keys": list(fm.keys()),
        "description_length": len(fm["description"].strip()) if isinstance(fm.get("description"), str) else None,
        "compatibility_length": len(fm["compatibility"].strip()) if isinstance(fm.get("compatibility"), str) else None,
    }

    # Unknown top-level keys.
    for key in fm:
        if key not in ALLOWED_FRONTMATTER_KEYS:
            validator.add(
                "error", "frontmatter", "FM_UNKNOWN_KEY",
                f"Disallowed top-level frontmatter key '{key}'. Allowed 6-key whitelist: {sorted(ALLOWED_FRONTMATTER_KEYS)}.",
                file="SKILL.md", line=key_lines.get(key),
            )

    # name
    if "name" not in fm or not isinstance(fm["name"], str):
        validator.add("error", "frontmatter", "FM_NAME_INVALID", "Required frontmatter field 'name' must be a string.", file="SKILL.md", line=key_lines.get("name"))
    else:
        name = fm["name"]
        if not (1 <= len(name) <= 64) or not NAME_RE.fullmatch(name):
            validator.add(
                "error", "frontmatter", "FM_NAME_FORMAT",
                f"Invalid 'name' {name!r}: must be 1-64 chars matching ^[a-z0-9]+(?:-[a-z0-9]+)*$.",
                file="SKILL.md", line=key_lines.get("name"),
            )
        if name != expected_dir_name:
            validator.add(
                "error", "frontmatter", "FM_NAME_DIR_MISMATCH",
                f"Frontmatter 'name' ({name!r}) does not match skill directory name ({expected_dir_name!r}).",
                file="SKILL.md", line=key_lines.get("name"),
            )

    # description
    if "description" not in fm or not isinstance(fm["description"], str):
        validator.add("error", "frontmatter", "FM_DESCRIPTION_INVALID", "Required frontmatter field 'description' must be a string.", file="SKILL.md", line=key_lines.get("description"))
    else:
        desc = fm["description"]
        desc_stripped = desc.strip()
        if not desc_stripped:
            validator.add("error", "frontmatter", "FM_DESCRIPTION_EMPTY", "Frontmatter 'description' must not be empty.", file="SKILL.md", line=key_lines.get("description"))
        elif len(desc_stripped) > 1024:
            validator.add(
                "error", "frontmatter", "FM_DESCRIPTION_TOO_LONG",
                f"Frontmatter 'description' length ({len(desc_stripped)}) exceeds 1024 characters.",
                file="SKILL.md", line=key_lines.get("description"),
            )
        elif len(desc) > 1024:
            validator.add(
                "warning", "frontmatter", "FM_DESCRIPTION_TRAILING_WS",
                f"Frontmatter 'description' raw length ({len(desc)}) exceeds 1024 due to trailing whitespace/newline; consider '>-'.",
                file="SKILL.md", line=key_lines.get("description"),
            )

    # compatibility
    if "compatibility" in fm:
        comp = fm["compatibility"]
        if not isinstance(comp, str):
            validator.add("error", "frontmatter", "FM_COMPATIBILITY_TYPE", "Frontmatter 'compatibility' must be a string.", file="SKILL.md", line=key_lines.get("compatibility"))
        else:
            comp_stripped = comp.strip()
            if not comp_stripped:
                validator.add("error", "frontmatter", "FM_COMPATIBILITY_EMPTY", "Frontmatter 'compatibility' must not be empty when present.", file="SKILL.md", line=key_lines.get("compatibility"))
            elif len(comp_stripped) > 500:
                validator.add(
                    "error", "frontmatter", "FM_COMPATIBILITY_TOO_LONG",
                    f"Frontmatter 'compatibility' length ({len(comp_stripped)}) exceeds 500 characters.",
                    file="SKILL.md", line=key_lines.get("compatibility"),
                )
            elif len(comp) > 500:
                validator.add(
                    "warning", "frontmatter", "FM_COMPATIBILITY_TRAILING_WS",
                    f"Frontmatter 'compatibility' raw length ({len(comp)}) exceeds 500 due to trailing whitespace/newline; consider '>-'.",
                    file="SKILL.md", line=key_lines.get("compatibility"),
                )

    # license
    if "license" in fm:
        lic = fm["license"]
        if not isinstance(lic, str) or not lic.strip():
            validator.add("error", "frontmatter", "FM_LICENSE_INVALID", "Frontmatter 'license' must be a non-empty string when present.", file="SKILL.md", line=key_lines.get("license"))

    # metadata (flat str -> str)
    if "metadata" in fm:
        meta = fm["metadata"]
        if not isinstance(meta, dict):
            validator.add("error", "frontmatter", "FM_METADATA_TYPE", "Frontmatter 'metadata' must be a flat string-to-string mapping.", file="SKILL.md", line=key_lines.get("metadata"))
        else:
            for mk, mv in meta.items():
                if type(mk) is not str or not mk.strip():
                    validator.add("error", "frontmatter", "FM_METADATA_KEY_TYPE", f"Invalid metadata key {_safe_repr(mk)}: must be a non-empty string.", file="SKILL.md", line=key_lines.get("metadata"))
                if type(mv) is not str:
                    validator.add(
                        "error", "frontmatter", "FM_METADATA_VALUE_TYPE",
                        f"Metadata value for {_safe_repr(mk)} must be a string, got {type(mv).__name__} ({_safe_repr(mv)}).",
                        file="SKILL.md", line=key_lines.get("metadata"),
                    )
                elif mk == "image-model" and NANO_BANAN_3_RE.search(mv):
                    validator.add(
                        "error", "banned_strings", "BANNED_NANO_BANAN_3",
                        f"metadata.image-model uses misspelled '{mv}'; must be 'gemini-nano-banana-3'.",
                        file="SKILL.md", line=key_lines.get("metadata"),
                    )

    # allowed-tools (experimental: accept with portability warning)
    if "allowed-tools" in fm:
        at = fm["allowed-tools"]
        if not isinstance(at, str) or not at.strip():
            validator.add("error", "frontmatter", "FM_ALLOWED_TOOLS_TYPE", "Frontmatter 'allowed-tools' must be a non-empty string.", file="SKILL.md", line=key_lines.get("allowed-tools"))
        else:
            claude_hits = sorted(tok for tok in at.split() if tok in CLAUDE_ONLY_TOOLS)
            extra = f" Detected Claude-specific tool name(s): {', '.join(claude_hits)}." if claude_hits else ""
            validator.add(
                "warning", "frontmatter", "FM_ALLOWED_TOOLS_PORTABILITY",
                f"'allowed-tools' is experimental and hurts cross-platform portability.{extra}",
                file="SKILL.md", line=key_lines.get("allowed-tools"),
            )

    validator.mark_check("frontmatter")


# ---------------------------------------------------------------------------
# Markdown preprocessing helpers (line-number preserving)
# ---------------------------------------------------------------------------


def _parse_fences(text: str) -> tuple[str, list[bool]]:
    """Return (outside_fence_text, is_fence_content) aligned per line."""
    out: list[str] = []
    is_content: list[bool] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    for ln in text.split("\n"):
        if not in_fence:
            m = _FENCE_OPEN_RE.match(ln)
            if m:
                marker = m.group(1)
                info = m.group(2)
                # CommonMark §4.5: backtick code fence info string MUST NOT contain backticks.
                if marker[0] == "`" and "`" in info:
                    out.append(ln)
                    is_content.append(False)
                    continue
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                out.append("")
                is_content.append(False)
                continue
            out.append(ln)
            is_content.append(False)
        else:
            close_re = re.compile(rf"^[ ]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$")
            if close_re.match(ln):
                in_fence = False
                is_content.append(False)
            else:
                is_content.append(True)
            out.append("")
    return "\n".join(out), is_content


def _strip_fences(text: str) -> str:
    return _parse_fences(text)[0]


def _strip_html_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.DOTALL)


def _parse_fences_and_comments(text: str) -> tuple[str, list[bool]]:
    """Single-pass, line-preserving scanner for CommonMark §4.5 fences and §4.6 HTML comments."""
    out: list[str] = []
    is_content: list[bool] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    in_comment = False
    last_close_offset = text.rfind("-->")
    line_start = 0

    for ln in text.split("\n"):
        cur_line_start = line_start
        line_start += len(ln) + 1
        if in_fence:
            close_re = re.compile(rf"^[ ]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$")
            if close_re.match(ln):
                in_fence = False
                is_content.append(False)
            else:
                is_content.append(True)
            out.append("")
            continue

        if not in_comment:
            m = _FENCE_OPEN_RE.match(ln)
            if m:
                marker = m.group(1)
                info = m.group(2)
                if not (marker[0] == "`" and "`" in info):
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    out.append("")
                    is_content.append(False)
                    continue

        if not in_comment and "<!--" not in ln:
            out.append(ln)
            is_content.append(False)
            continue

        # Compute inline code spans once per line so scanning stays O(N) even with many comments + backtick.
        spans = _iter_inline_code_spans(ln) if "`" in ln else []
        span_idx = 0
        parts: list[str] = []
        pos = 0
        n = len(ln)
        while pos < n:
            if in_comment:
                end_pos = ln.find("-->", pos)
                if end_pos == -1:
                    break
                in_comment = False
                pos = end_pos + 3
                continue

            open_idx = -1
            scan = pos
            while scan < n:
                while span_idx < len(spans) and spans[span_idx][1] <= scan:
                    span_idx += 1
                if span_idx < len(spans) and spans[span_idx][0] <= scan < spans[span_idx][1]:
                    scan = spans[span_idx][1]
                    continue
                cand = ln.find("<!--", scan)
                if cand == -1:
                    break
                while span_idx < len(spans) and spans[span_idx][1] <= cand:
                    span_idx += 1
                if span_idx < len(spans) and spans[span_idx][0] <= cand < spans[span_idx][1]:
                    scan = spans[span_idx][1]
                    continue
                open_idx = cand
                break

            if open_idx == -1:
                parts.append(ln[pos:])
                break

            # CommonMark §4.6: only a line-starting <!-- (<=3 leading spaces) opens an unclosed
            # HTML block running to EOF; a mid-line <!-- without a closing --> ahead stays literal.
            is_line_start_comment = open_idx <= 3 and ln[:open_idx] == " " * open_idx
            abs_after_open = cur_line_start + open_idx + 4
            if not is_line_start_comment and last_close_offset < abs_after_open:
                parts.append(ln[pos : open_idx + 4])
                pos = open_idx + 4
                continue

            parts.append(ln[pos:open_idx])
            in_comment = True
            pos = open_idx + 4

        out.append("".join(parts))
        is_content.append(False)

    return "\n".join(out), is_content


def _strip_frontmatter_lines(text: str) -> str:
    lines = text.split("\n")
    if lines and _FM_DELIM_RE.match(lines[0]):
        for i in range(1, len(lines)):
            if _FM_DELIM_RE.match(lines[i]):
                return "\n".join([""] * (i + 1) + lines[i + 1 :])
    return text


def _iter_inline_code_spans(text: str) -> list[tuple[int, int, str]]:
    """Return list of (start_idx, end_idx, inner_text) for CommonMark inline backtick spans."""
    spans: list[tuple[int, int, str]] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "`":
            j = i
            while j < n and text[j] == "`":
                j += 1
            tick_len = j - i
            k = j
            found_end = -1
            while k < n:
                if text[k] == "`":
                    m = k
                    while m < n and text[m] == "`":
                        m += 1
                    if m - k == tick_len:
                        found_end = k
                        spans.append((i, m, text[j:found_end]))
                        i = m
                        break
                    k = m
                else:
                    k += 1
            if found_end == -1:
                i = j
        else:
            i += 1
    return spans


def _blank_inline_code_spans(text: str) -> str:
    spans = _iter_inline_code_spans(text)
    if not spans:
        return text
    chars = list(text)
    for start, end, _ in spans:
        for idx in range(start, end):
            if chars[idx] != "\n":
                chars[idx] = " "
    return "".join(chars)


def _extract_md_links(text: str) -> list[tuple[int, str]]:
    """Extract (1-based line_no, raw_destination) using balanced-paren parsing."""
    results: list[tuple[int, str]] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if text[i] == "]" and i + 1 < n and text[i + 1] == "(":
            line_no = text.count("\n", 0, i) + 1
            j = i + 2
            while j < n and text[j] in (" ", "\t", "\n"):
                j += 1
            if j >= n:
                break
            dest = ""
            if text[j] == "<":
                j += 1
                buf: list[str] = []
                while j < n and text[j] != ">":
                    if text[j] == "\\" and j + 1 < n:
                        buf.append(text[j + 1])
                        j += 2
                        continue
                    buf.append(text[j])
                    j += 1
                dest = "".join(buf)
                while j < n and text[j] != ")":
                    j += 1
            else:
                depth = 0
                buf = []
                while j < n:
                    ch = text[j]
                    if ch == "\\" and j + 1 < n:
                        buf.append(text[j + 1])
                        j += 2
                        continue
                    if ch == "(":
                        depth += 1
                        buf.append(ch)
                    elif ch == ")":
                        if depth == 0:
                            break
                        depth -= 1
                        buf.append(ch)
                    elif ch in (" ", "\t", "\n") and depth == 0:
                        break
                    else:
                        buf.append(ch)
                    j += 1
                dest = "".join(buf)
            if dest:
                results.append((line_no, dest.strip()))
            i = j + 1
            continue
        i += 1

    # Reference-style definitions.
    for lidx, ln in enumerate(text.split("\n"), start=1):
        m = _REF_DEF_RE.match(ln)
        if m:
            results.append((lidx, m.group(1).strip()))
    return results


# ---------------------------------------------------------------------------
# Check 3: Relative Markdown links & inline skill-relative paths
# ---------------------------------------------------------------------------


def _validate_link_dest(validator: Validator, md_file: Path, rel_md: str, line_no: int, dest: str) -> None:
    if not dest or dest.startswith("#") or dest.startswith("//"):
        return
    sm = _SCHEME_RE.match(dest)
    if sm:
        scheme = sm.group(1).lower()
        if scheme == "file":
            validator.add(
                "warning", "links", "LINK_FILE_URI",
                f"Non-portable file:// URI link: {dest!r}",
                file=rel_md, line=line_no,
            )
        return

    path_part = dest.split("#", 1)[0].split("?", 1)[0]
    if not path_part:
        return
    if any(ch in path_part for ch in "{}<>*?"):
        return

    unquoted = urllib.parse.unquote(path_part)
    if unquoted.startswith("/") or unquoted.startswith("~/") or _WIN_DRIVE_RE.match(unquoted):
        validator.add(
            "error", "links", "LINK_ABSOLUTE_PATH",
            f"Non-portable absolute/home link in distributable skill: {dest!r}",
            file=rel_md, line=line_no,
        )
        return

    candidate = (md_file.parent / unquoted).resolve(strict=False)
    if not candidate.is_relative_to(validator.skill_dir):
        validator.add(
            "error", "links", "LINK_ESCAPES_SKILL_DIR",
            f"Link target escapes skill directory: {dest!r}",
            file=rel_md, line=line_no,
        )
        return
    if not candidate.exists():
        validator.add(
            "error", "links", "LINK_BROKEN",
            f"Broken relative link target: {dest!r}",
            file=rel_md, line=line_no,
        )


def check_links(validator: Validator) -> None:
    skill_dir = validator.skill_dir
    md_files: list[Path] = []
    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_file() and not (skill_md.is_symlink() and not skill_md.resolve(strict=False).is_relative_to(skill_dir)):
        md_files.append(skill_md)
    for sub in ("references", "styles"):
        sub_dir = skill_dir / sub
        if sub_dir.is_dir() and not sub_dir.is_symlink():
            for root, dirnames, filenames in os.walk(sub_dir, followlinks=False):
                dirnames[:] = sorted(d for d in dirnames if not (Path(root) / d).is_symlink())
                for fn in sorted(filenames):
                    if fn.lower().endswith(".md"):
                        p = Path(root) / fn
                        if p.is_symlink() and not p.resolve(strict=False).is_relative_to(skill_dir):
                            continue
                        md_files.append(p)

    for md_file in md_files:
        rel_md = md_file.relative_to(skill_dir).as_posix()
        try:
            st_check = os.stat(md_file) if md_file.is_symlink() else os.lstat(md_file)
            if not stat.S_ISREG(st_check.st_mode):
                continue
            text = md_file.read_text(encoding="utf-8", errors="strict").replace("\r\n", "\n").replace("\r", "\n")
        except (OSError, UnicodeDecodeError):
            continue

        if rel_md == "SKILL.md":
            text = _strip_frontmatter_lines(text)
        no_fences = _parse_fences_and_comments(text)[0]
        no_code = _blank_inline_code_spans(no_fences)

        for line_no, dest in _extract_md_links(no_code):
            _validate_link_dest(validator, md_file, rel_md, line_no, dest)

        # Inline code-span skill-relative paths (e.g., `references/workflow.md`).
        for start, _, span_text in _iter_inline_code_spans(no_fences):
            if "://" in span_text:
                continue
            line_no = no_fences.count("\n", 0, start) + 1
            for m in _INLINE_SKILL_PATH_RE.finditer(span_text):
                raw_tok = m.group(1).rstrip(".,;:")
                while raw_tok.endswith(")") and raw_tok.count(")") > raw_tok.count("("):
                    raw_tok = raw_tok[:-1].rstrip(".,;:")
                tok = raw_tok.split("#", 1)[0]
                if not tok or tok.endswith("/"):
                    continue
                if any(marker in tok for marker in ("{", "}", "<", ">", "*", "?", "...", "YYYY", "XX")):
                    continue
                # Resolve relative to skill root (matching SKILL.md inline convention).
                candidate = (skill_dir / tok).resolve(strict=False)
                if not candidate.is_relative_to(skill_dir):
                    validator.add(
                        "error", "links", "INLINE_PATH_ESCAPES_SKILL_DIR",
                        f"Inline code path escapes skill directory: {tok!r}",
                        file=rel_md, line=line_no,
                    )
                elif not candidate.exists():
                    if tok.startswith("styles/"):
                        validator.add(
                            "warning", "links", "INLINE_STYLE_PATH_MISSING",
                            f"Inline style path {tok!r} does not exist (confirm if future example or broken ref).",
                            file=rel_md, line=line_no,
                        )
                    else:
                        validator.add(
                            "error", "links", "INLINE_PATH_BROKEN",
                            f"Broken inline skill path reference: {tok!r}",
                            file=rel_md, line=line_no,
                        )

    validator.mark_check("links")


# ---------------------------------------------------------------------------
# Check 4: Banned upstream strings & CJK-safe nano-banan-3 scanner
# ---------------------------------------------------------------------------


def _nano_banan_3_prose_allowed(line: str) -> bool:
    if _TYPO_CONFIG_RE.search(line):
        return False
    if _TYPO_CLI_RE.search(line) and not _TYPO_NEGATION_RE.search(line):
        return False
    if _TYPO_INDICATOR_RE.search(line):
        return True
    if _TYPO_CORRECTION_RE.search(line):
        return True
    return False


def _assign_target_is_blocklist(targets: list[str]) -> bool:
    for tgt in targets:
        tokens = set(tgt.lower().split("_"))
        if (tokens & _PY_BLOCKLIST_TOKENS) and not (tokens & _PY_ALLOWLIST_TOKENS):
            return True
    return False


def _check_python_nano_banan_3(validator: Validator, rel_path: str, text: str) -> None:
    try:
        tree = ast.parse(text, filename=rel_path)
    except SyntaxError as exc:
        validator.add(
            "error", "banned_strings", "PY_SYNTAX_ERROR",
            f"Python syntax error while scanning: {exc.msg}",
            file=rel_path, line=exc.lineno,
        )
        for lidx, ln in enumerate(text.split("\n"), start=1):
            if NANO_BANAN_3_RE.search(ln) and not _nano_banan_3_prose_allowed(ln):
                validator.add(
                    "error", "banned_strings", "BANNED_NANO_BANAN_3",
                    "Misspelled 'nano-banan-3' without explicit typo/rejection context.",
                    file=rel_path, line=lidx,
                )
        return

    allowed_const_ids: set[int] = set()

    def mark_subtree(node: ast.AST) -> None:
        for child in ast.walk(node):
            if isinstance(child, ast.Constant) and isinstance(child.value, str):
                allowed_const_ids.add(id(child))

    # Walk AST with context awareness.
    for node in ast.walk(tree):
        # Docstrings
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                doc_node = node.body[0].value
                if _nano_banan_3_prose_allowed(doc_node.value):
                    allowed_const_ids.add(id(doc_node))
        # Assignments to blocklist-named variables (e.g., DEPRECATED_OR_INVALID_MODELS)
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if _assign_target_is_blocklist(names):
                mark_subtree(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            if _assign_target_is_blocklist([node.target.id]):
                mark_subtree(node.value)
        # Explicit equality/membership check against the typo inside a guard (e.g. if model == "nano-banan-3": raise ...)
        elif isinstance(node, ast.If) and node.body:
            if (
                isinstance(node.body[0], ast.Raise)
                and isinstance(node.test, ast.Compare)
                and len(node.test.ops) == 1
                and isinstance(node.test.ops[0], (ast.Eq, ast.In))
            ):
                mark_subtree(node.test)
        # Raise / warnings.warn / print(..., stderr) / logging calls with explicit typo/rejection text
        elif isinstance(node, ast.Raise) and node.exc is not None:
            for child in ast.walk(node.exc):
                if isinstance(child, ast.Constant) and isinstance(child.value, str) and _nano_banan_3_prose_allowed(child.value):
                    allowed_const_ids.add(id(child))
        elif isinstance(node, ast.Call):
            fn_name = ""
            if isinstance(node.func, ast.Name):
                fn_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                fn_name = node.func.attr
            if fn_name in ("warn", "print", "warning", "error", "info", "debug", "ValidationError", "ValueError", "RuntimeError"):
                for arg in list(node.args) + [kw.value for kw in node.keywords]:
                    for child in ast.walk(arg):
                        if isinstance(child, ast.Constant) and isinstance(child.value, str) and _nano_banan_3_prose_allowed(child.value):
                            allowed_const_ids.add(id(child))

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if NANO_BANAN_3_RE.search(node.value) and id(node) not in allowed_const_ids:
                validator.add(
                    "error", "banned_strings", "BANNED_NANO_BANAN_3",
                    f"Misspelled model ID 'nano-banan-3' in active Python code (official ID is 'gemini-nano-banana-3').",
                    file=rel_path, line=getattr(node, "lineno", None),
                )

    # Check comments via tokenize.
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                if NANO_BANAN_3_RE.search(tok.string) and not _nano_banan_3_prose_allowed(tok.string):
                    validator.add(
                        "error", "banned_strings", "BANNED_NANO_BANAN_3",
                        "Misspelled 'nano-banan-3' in Python comment without explicit typo/rejection context.",
                        file=rel_path, line=tok.start[0],
                    )
    except tokenize.TokenError:
        pass


def check_banned_strings(validator: Validator, self_path: Path) -> None:
    skill_dir = validator.skill_dir
    for root, dirnames, filenames in os.walk(skill_dir, followlinks=False):
        rp = Path(root)
        # Skip cache dirs during text scan (Gemini Apps check catches them separately).
        dirnames[:] = sorted(d for d in dirnames if d.lower() not in GEMINI_FORBIDDEN_DIRS and not (rp / d).is_symlink())
        for d in dirnames:
            if d.lower() == ".codex":
                rel = (rp / d).relative_to(skill_dir).as_posix()
                validator.add("error", "banned_strings", "BANNED_PATH_NAME", f"Forbidden upstream path component '.codex'.", file=rel)

        for fn in sorted(filenames):
            fpath = rp / fn
            if fpath.is_symlink():
                continue
            rel = fpath.relative_to(skill_dir).as_posix()
            try:
                st_l = os.lstat(fpath)
            except OSError as exc:
                validator.add("warning", "banned_strings", "TEXT_ENCODING_ERROR", f"Could not stat file: {exc}", file=rel)
                continue
            if not stat.S_ISREG(st_l.st_mode):
                validator.add(
                    "error", "banned_strings", "SPECIAL_FILE_FORBIDDEN",
                    f"Refusing non-regular special file (FIFO/socket/device): {rel}",
                    file=rel,
                )
                continue
            if fn.lower() == "openai.yaml":
                validator.add("error", "banned_strings", "BANNED_PATH_NAME", "Forbidden upstream metadata file 'openai.yaml'.", file=rel)
            if fpath.resolve(strict=False) == self_path:
                validator.self_excluded = rel
                continue
            if fpath.suffix.lower() not in TEXT_SCAN_EXTS:
                continue
            if st_l.st_size > MAX_TEXT_SCAN_BYTES:
                validator.add(
                    "warning", "banned_strings", "TEXT_SCAN_SKIPPED_TOO_LARGE",
                    f"Skipped text banned-string scan for oversized file ({st_l.st_size:,} bytes > {MAX_TEXT_SCAN_BYTES:,} bytes).",
                    file=rel,
                )
                continue
            try:
                text = fpath.read_text(encoding="utf-8", errors="strict").replace("\r\n", "\n").replace("\r", "\n")
            except (OSError, UnicodeDecodeError) as exc:
                validator.add("warning", "banned_strings", "TEXT_ENCODING_ERROR", f"Could not decode text file as UTF-8: {exc}", file=rel)
                continue

            for lidx, ln in enumerate(text.split("\n"), start=1):
                for code, pattern, desc in STRICT_BANNED_PATTERNS:
                    if pattern.search(ln):
                        validator.add("error", "banned_strings", code, f"{desc} found.", file=rel, line=lidx)

            if fpath.suffix.lower() == ".py":
                _check_python_nano_banan_3(validator, rel, text)
            else:
                for lidx, ln in enumerate(text.split("\n"), start=1):
                    if NANO_BANAN_3_RE.search(ln) and not _nano_banan_3_prose_allowed(ln):
                        validator.add(
                            "error", "banned_strings", "BANNED_NANO_BANAN_3",
                            "Misspelled 'nano-banan-3' without explicit typo/rejection context (use 'gemini-nano-banana-3').",
                            file=rel, line=lidx,
                        )

    validator.mark_check("banned_strings")


# ---------------------------------------------------------------------------
# Check 5: Canonical styles/*.md schema
# ---------------------------------------------------------------------------


def _normalize_width(s: str) -> str:
    return s.replace("（", "(").replace("）", ")")


def check_styles(validator: Validator) -> None:
    styles_dir = validator.skill_dir / "styles"
    if not styles_dir.exists() or not styles_dir.is_dir() or styles_dir.is_symlink():
        validator.mark_check("styles", "skipped")
        return

    style_files = sorted(p for p in styles_dir.iterdir() if p.is_file() and p.suffix.lower() == ".md" and not p.is_symlink())
    if not style_files:
        validator.mark_check("styles", "skipped")
        return

    for sf in style_files:
        rel = sf.relative_to(validator.skill_dir).as_posix()
        if not NAME_RE.fullmatch(sf.stem):
            validator.add(
                "error", "styles", "STYLE_FILENAME_INVALID",
                f"Style filename stem {sf.stem!r} must match kebab-case ^[a-z0-9]+(?:-[a-z0-9]+)*$.",
                file=rel,
            )
        try:
            st_sf = os.lstat(sf)
            if not stat.S_ISREG(st_sf.st_mode):
                continue
            text = sf.read_text(encoding="utf-8", errors="strict").replace("\r\n", "\n").replace("\r", "\n")
        except (OSError, UnicodeDecodeError) as exc:
            validator.add("error", "styles", "STYLE_UNREADABLE", f"Cannot read style file as UTF-8: {exc}", file=rel)
            continue

        if text.startswith("\ufeff"):
            validator.add(
                "warning", "styles", "STYLE_BOM",
                f"UTF-8 BOM detected at start of {rel}; remove BOM for clean Markdown parsing.",
                file=rel, line=1,
            )
            text = text.lstrip("\ufeff")

        raw_lines = text.split("\n")
        stripped, is_fence_content = _parse_fences_and_comments(text)
        lines = stripped.split("\n")

        has_h1 = any(re.match(r"^#[ \t]+\S", ln) for ln in lines)
        if not has_h1:
            validator.add("error", "styles", "STYLE_MISSING_H1", "Missing required '# <Display Name>' H1 heading.", file=rel)

        has_aliases = any(("别名" in ln) or re.search(r"\baliases?\b", ln, re.IGNORECASE) for ln in lines)
        if not has_aliases:
            validator.add("error", "styles", "STYLE_MISSING_ALIASES", "Missing required '别名' / aliases declaration.", file=rel)

        def _section_has_content(start_idx: int, end_idx: int) -> bool:
            for k in range(start_idx, end_idx):
                if lines[k].strip():
                    return True
                if is_fence_content[k] and raw_lines[k].strip():
                    return True
            return False

        # Collect ALL occurrences by normalized width so mixed-width empty duplicates are never masked.
        h2_norm_map: dict[str, list[tuple[str, int, int, int]]] = {}
        i = 0
        while i < len(lines):
            m = re.match(r"^##[ \t]+(.+?)[ \t]*$", lines[i])
            if m:
                heading = m.group(1).strip()
                j = i + 1
                while j < len(lines) and not re.match(r"^#{1,2}[ \t]+", lines[j]):
                    j += 1
                h2_norm_map.setdefault(_normalize_width(heading), []).append((heading, i + 1, i + 1, j))
                i = j
            else:
                i += 1

        for req in REQUIRED_STYLE_HEADINGS:
            norm_occs = h2_norm_map.get(_normalize_width(req))
            if not norm_occs:
                validator.add(
                    "error", "styles", "STYLE_MISSING_HEADING",
                    f"Missing required canonical heading '## {req}'.",
                    file=rel,
                )
                continue
            if len(norm_occs) > 1:
                validator.add(
                    "warning", "styles", "STYLE_DUPLICATE_HEADING",
                    f"Duplicate heading matching '## {req}' appears {len(norm_occs)} times in {rel}.",
                    file=rel, line=norm_occs[1][1],
                )
            for actual, ln_no, b_start, b_end in norm_occs:
                if actual != req:
                    validator.add(
                        "warning", "styles", "STYLE_HEADING_WIDTH",
                        f"Heading '## {actual}' uses half-width parentheses; canonical form is '## {req}'.",
                        file=rel, line=ln_no,
                    )
                if not _section_has_content(b_start, b_end):
                    validator.add(
                        "error", "styles", "STYLE_EMPTY_SECTION",
                        f"Required section '## {actual}' has an empty body.",
                        file=rel, line=ln_no,
                    )

    validator.mark_check("styles")


# ---------------------------------------------------------------------------
# Check 6 & 7: Symlinks (always) & Gemini Apps Skills packaging rules
# ---------------------------------------------------------------------------


def _check_gemini_file(validator: Validator, rel: str, name: str, suffix: str) -> None:
    low_name = name.lower()
    if low_name in GEMINI_FORBIDDEN_FILENAMES or low_name.startswith("makefile.") or name.startswith("._"):
        validator.add(
            "error", "gemini_apps", "GEMINI_FORBIDDEN_NAME",
            f"Forbidden filename for Gemini Apps Skills upload: {name!r}.",
            file=rel,
        )
        return
    if name.startswith("."):
        secret_hint = " (may also contain secrets/API keys)" if low_name == ".env" else ""
        validator.add(
            "error", "gemini_apps", "GEMINI_FORBIDDEN_DOTFILE",
            f"Dotfile not allowed in Gemini Apps Skills package: {name!r}{secret_hint}.",
            file=rel,
        )
        return
    for code, label, exts in GEMINI_FORBIDDEN_EXT_CATEGORIES:
        if suffix in exts:
            validator.add(
                "error", "gemini_apps", code,
                f"Disallowed {label} ({suffix}) in Gemini Apps Skills package.",
                file=rel,
            )
            return
    if suffix not in GEMINI_ALLOWED_EXTENSIONS:
        validator.add(
            "error", "gemini_apps", "GEMINI_EXTENSION_NOT_ALLOWED",
            f"Extension {suffix or '<none>'!r} is not in the 36-extension Gemini Apps Skills whitelist.",
            file=rel,
        )


def check_tree_and_gemini_apps(validator: Validator) -> None:
    skill_dir = validator.skill_dir
    check_gem = validator.check_gemini_apps
    total_bytes = 0
    files_scanned = 0

    for root, dirnames, filenames in os.walk(skill_dir, followlinks=False):
        rp = Path(root)
        kept_dirs: list[str] = []

        for dname in sorted(dirnames):
            dpath = rp / dname
            rel = dpath.relative_to(skill_dir).as_posix()
            if os.path.islink(dpath):
                if not os.path.exists(dpath):
                    validator.add("error", "symlinks", "SYMLINK_BROKEN", f"Broken symlink directory: {rel}", file=rel)
                elif not dpath.resolve(strict=False).is_relative_to(skill_dir):
                    validator.add("error", "symlinks", "SYMLINK_ESCAPES_SKILL_DIR", f"Symlink directory escapes skill dir: {rel}", file=rel)
                elif check_gem:
                    validator.add("warning", "symlinks", "SYMLINK_INTERNAL", f"Internal symlink directory may fail on upload: {rel}", file=rel)
                continue

            if check_gem and (dname.lower() in GEMINI_FORBIDDEN_DIRS or dname.startswith(".")):
                extra = " (Python bytecode cache)" if dname == "__pycache__" else ""
                validator.add(
                    "error", "gemini_apps", "GEMINI_FORBIDDEN_DIR",
                    f"Forbidden directory in Gemini Apps Skills package: {dname}{extra}.",
                    file=rel,
                )
                continue
            kept_dirs.append(dname)

        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            fpath = rp / fname
            rel = fpath.relative_to(skill_dir).as_posix()
            if os.path.islink(fpath):
                if not os.path.exists(fpath):
                    validator.add("error", "symlinks", "SYMLINK_BROKEN", f"Broken symlink: {rel}", file=rel)
                elif not fpath.resolve(strict=False).is_relative_to(skill_dir):
                    validator.add("error", "symlinks", "SYMLINK_ESCAPES_SKILL_DIR", f"Symlink escapes skill dir: {rel}", file=rel)
                elif check_gem:
                    validator.add("warning", "symlinks", "SYMLINK_INTERNAL", f"Internal symlink may duplicate/fail on upload: {rel}", file=rel)
                continue

            files_scanned += 1
            try:
                st_l = os.lstat(fpath)
                if not stat.S_ISREG(st_l.st_mode):
                    if check_gem:
                        validator.add(
                            "error", "gemini_apps", "GEMINI_SPECIAL_FILE",
                            f"Non-regular special file (FIFO/socket/device) refused in Gemini Apps package: {rel}",
                            file=rel,
                        )
                    continue
                total_bytes += st_l.st_size
            except OSError as exc:
                validator.add(
                    "warning", "gemini_apps" if check_gem else "symlinks", "FILE_STAT_FAILED",
                    f"Could not stat file size ({exc}); excluded from total_bytes.",
                    file=rel,
                )

            if check_gem:
                if "/" in rel and fname == "SKILL.md":
                    validator.add(
                        "warning", "gemini_apps", "GEMINI_NESTED_SKILL_MD",
                        f"Nested SKILL.md found at {rel}; Gemini Apps Skills expects SKILL.md only at ZIP root.",
                        file=rel,
                    )
                _check_gemini_file(validator, rel, fname, fpath.suffix.lower())

    validator.files_scanned = files_scanned
    validator.total_bytes = total_bytes

    if check_gem:
        if total_bytes > GEMINI_MAX_BYTES_BINARY:
            validator.add(
                "error", "gemini_apps", "GEMINI_SIZE_LIMIT",
                f"Total skill size ({total_bytes:,} bytes) exceeds 100 MiB ({GEMINI_MAX_BYTES_BINARY:,} bytes).",
            )
        elif total_bytes > GEMINI_MAX_BYTES_DECIMAL:
            validator.add(
                "warning", "gemini_apps", "GEMINI_SIZE_NEAR_LIMIT",
                (
                    f"Total skill size ({total_bytes:,} bytes) exceeds decimal 100 MB "
                    f"({GEMINI_MAX_BYTES_DECIMAL:,} bytes) and approaches the binary 100 MiB "
                    f"limit ({GEMINI_MAX_BYTES_BINARY:,} bytes); reduce package size if Gemini Apps "
                    f"enforces decimal 100 MB."
                ),
            )

    validator.mark_check("symlinks")
    validator.mark_check("gemini_apps", None if check_gem else "skipped")


# ---------------------------------------------------------------------------
# Output formatting & CLI
# ---------------------------------------------------------------------------


def _escape_lone_surrogates(text: str) -> str:
    """Replace lone UTF-16 surrogates with \\uXXXX escapes while preserving valid UTF-8."""
    return _LONE_SURROGATE_RE.sub(lambda m: f"\\u{ord(m.group(0)):04x}", text)


def _json_dumps_utf8_safe(obj: Any) -> str:
    return _escape_lone_surrogates(json.dumps(obj, ensure_ascii=False, indent=2))


def format_human(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"Skill directory : {report['skill_dir']}")
    lines.append(f"YAML parser     : {report['yaml_parser']}")
    lines.append(f"Gemini Apps chk : {'enabled' if report['check_gemini_apps'] else 'disabled'}")
    if report.get("self_excluded"):
        lines.append(f"Self-excluded   : {report['self_excluded']} (banned-string scan)")
    lines.append("")
    lines.append("Checks:")
    for chk in report["checks"]:
        lines.append(f"  - {chk['name']:<16} {chk['status'].upper():<8} (errors={chk['errors']}, warnings={chk['warnings']})")
    if report["findings"]:
        lines.append("")
        lines.append("Findings:")
        for f in report["findings"]:
            loc = ""
            if f["file"]:
                loc = f"{f['file']}:{f['line']} " if f["line"] is not None else f"{f['file']} "
            lines.append(f"  [{f['severity'].upper()}] {loc}[{f['code']}] {f['message']}")
    s = report["summary"]
    verdict = "PASS" if report["ok"] else "FAIL"
    lines.append("")
    lines.append(
        f"{verdict}: {s['errors']} error(s), {s['warnings']} warning(s), "
        f"{s['files_scanned']} file(s), {s['total_bytes']:,} byte(s)"
    )
    return _escape_lone_surrogates("\n".join(lines))


def build_parser() -> argparse.ArgumentParser:
    default_dir = Path(__file__).resolve().parent.parent
    p = argparse.ArgumentParser(
        description="Validate an agentskills.io-compliant skill package offline.",
    )
    p.add_argument(
        "--skill-dir",
        type=Path,
        default=default_dir,
        help=f"Skill directory to validate (default: {default_dir}).",
    )
    p.add_argument(
        "--check-gemini-apps",
        action="store_true",
        help="Enforce Gemini Apps Skills upload constraints (<=100 MiB, 36-ext whitelist, forbidden dirs/files).",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON report to stdout.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Preserve lexical basename for symlinked skill dir name match; resolve for containment.
    skill_dir_lexical = Path(os.path.abspath(args.skill_dir))
    if not skill_dir_lexical.exists() or not skill_dir_lexical.is_dir():
        msg = f"--skill-dir does not exist or is not a directory: {args.skill_dir}"
        if args.json:
            print(_json_dumps_utf8_safe({
                "ok": False,
                "skill_dir": str(skill_dir_lexical),
                "error": msg,
                "summary": {"errors": 1, "warnings": 0},
                "findings": [{
                    "severity": "error",
                    "check": "cli",
                    "code": "INVALID_SKILL_DIR",
                    "file": None,
                    "line": None,
                    "message": msg,
                }],
            }))
        print(_escape_lone_surrogates(f"ERROR: {msg}"), file=sys.stderr)
        return 2

    expected_dir_name = skill_dir_lexical.name
    skill_dir = skill_dir_lexical.resolve()
    self_path = Path(__file__).resolve()

    validator = Validator(skill_dir=skill_dir, check_gemini_apps=args.check_gemini_apps)
    check_skill_md_and_frontmatter(validator, expected_dir_name)
    check_links(validator)
    check_banned_strings(validator, self_path)
    check_styles(validator)
    check_tree_and_gemini_apps(validator)

    report = validator.to_dict()
    if args.json:
        print(_json_dumps_utf8_safe(report))
    else:
        print(format_human(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
