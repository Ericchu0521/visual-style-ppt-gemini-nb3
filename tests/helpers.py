"""Pure-stdlib shared helpers for the opaque-box visual-style-ppt-gemini-nb3 E2E suite.

Zero external dependencies required. Optional library availability flags
(`HAS_PPTX`, `HAS_PYYAML`, `HAS_PIL`, `HAS_GENAI`) are exposed strictly for
gating optional third-party cross-checks — never for skipping missing
project deliverables.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# Paths & optional third-party library flags
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(os.environ.get("VISUAL_STYLE_PPT_ROOT", "/home/antigravity")).resolve()
SKILL_DIR = PROJECT_ROOT / ".agents" / "skills" / "visual-style-ppt-gemini-nb3"
SKILL_MD = SKILL_DIR / "SKILL.md"
REQUIREMENTS_TXT = SKILL_DIR / "requirements.txt"
REFS_DIR = SKILL_DIR / "references"
STYLES_DIR = SKILL_DIR / "styles"
SCRIPTS_DIR = SKILL_DIR / "scripts"
README_PATH = PROJECT_ROOT / "README.md"
DIST_ZIP = PROJECT_ROOT / "dist" / "visual-style-ppt-gemini-nb3.zip"

GENERATE_SLIDES = SCRIPTS_DIR / "generate_slides.py"
ASSEMBLE_PPTX = SCRIPTS_DIR / "assemble_pptx.py"
PACKAGE_DELIVERY = SCRIPTS_DIR / "package_delivery.py"
VALIDATE_SKILL = SCRIPTS_DIR / "validate_skill.py"

HAS_PPTX = importlib.util.find_spec("pptx") is not None
HAS_PYYAML = importlib.util.find_spec("yaml") is not None
HAS_PIL = importlib.util.find_spec("PIL") is not None
try:
    HAS_GENAI = importlib.util.find_spec("google.genai") is not None
except ModuleNotFoundError:
    HAS_GENAI = False

# ---------------------------------------------------------------------------
# Authoritative constants from PROJECT.md & image_model_specs.md
# ---------------------------------------------------------------------------

DEFAULT_MODEL = "gemini-nano-banana-3"
UPSTREAM_REPO = "https://github.com/irenerachel/visual-style-ppt-skill"
UPSTREAM_COMMIT = "71224618a2049dc47c3f32b01e1fff119dc03f45"

ALLOWED_ASPECT_RATIOS = (
    "1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1",
    "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9",
)
COMMON_ASPECT_RATIOS = ("16:9", "4:3", "1:1", "4:5", "3:4", "9:16")
ALLOWED_IMAGE_SIZES = ("1K", "2K", "4K", "8K")
ALLOWED_MIME_TYPES = ("image/png", "image/jpeg")
ALLOWED_BACKGROUNDS = ("auto", "opaque", "transparent")
ALLOWED_THINKING_LEVELS = ("minimal", "medium", "high")
ALLOWED_TASKS = ("upscale", "svg_layering")

ACTIVE_LEGACY_MODELS = (
    "gemini-nano-banana-2.1",
    "gemini-3-pro-image",
    "gemini-3.1-flash-lite-image",
    "gemini-3.1-flash-image",
    "gemini-2.5-flash-image",
)

HARD_REJECTED_MODELS = (
    "nano-banan-3",
    "nano-banana-3",
    "gemini-nano-banana-3-layers",
    "gemini-nano-banana-3-transparent",
    "imagen-4.0-generate-001",
    "imagen-3.0-generate-002",
    "gemini-3.1-flash-image-preview",
    "gemini-3-pro-image-preview",
    "gemini-2.5-flash-image-preview",
    "gemini-2.0-flash-preview-image-generation",
)

NB3_TOKENS = {"1K": 1120, "2K": 1680, "4K": 3780, "8K": 11340}
NB3_STANDARD_COST_USD = {"1K": 0.0336, "2K": 0.0504, "4K": 0.1134, "8K": 0.3402}
NB3_BATCH_COST_USD = {"1K": 0.0168, "2K": 0.0252, "4K": 0.0567, "8K": 0.1701}

HINT_401_RE = (
    r"(?i)(?:\b(?:1|one)\s*(?:min|minutes?)\b|(?:1|一)\s*分钟|\b60\s*(?:s|sec|secs|seconds?)\b|60\s*秒"
    r"|\bwait\s+(?:a\s+minute|about\s+(?:1|one)\s+minute|60\s*s)"
    r"|(?<!not\s)\bactivat(?:e|ed|ion|ing)\b|\bpropagat\w*|激活|生效)"
)
HINT_403_RE = (
    r"(?i)(?:\bpaid\b|付费|\bbilling\b|账单|计费|结算|\bfree[- ]tier\b|免费层|"
    r"\brestricted\b|受限|限制|\bon\s+hold\b|\baccount\s+hold\b|\bhold\b(?!\s+(?:back|on|up))|冻结|开通|启用|"
    r"\bupgrade\s+your\s+plan\b|"
    r"\benable\s+(?!(?:\w+\s+){0,2}(?:log|logging|logs|debug|trace)\b)"
    r"(?:the\s+|your\s+)?(?:[a-z]+\s+){0,2}(?:api\b(?!\s+(?:log|logging|logs|debug|trace)\b)|billing\b|paid\s+tier\b|tier\b|project\b|service\b|key\b))"
)

# Exact 14 x 4 = 56 cell matrix verified from explorer_1_env_specs.md & image_model_specs.md §6
EXACT_PIXELS: dict[tuple[str, str], tuple[int, int]] = {
    ("1:1", "1K"): (1024, 1024),  ("1:1", "2K"): (2048, 2048),  ("1:1", "4K"): (4096, 4096),   ("1:1", "8K"): (8192, 8192),
    ("1:4", "1K"): (512, 2048),   ("1:4", "2K"): (1024, 4096),  ("1:4", "4K"): (2048, 8192),   ("1:4", "8K"): (4096, 16384),
    ("1:8", "1K"): (352, 2816),   ("1:8", "2K"): (704, 5632),   ("1:8", "4K"): (1408, 11264),  ("1:8", "8K"): (2816, 22528),
    ("2:3", "1K"): (832, 1248),   ("2:3", "2K"): (1664, 2496),  ("2:3", "4K"): (3328, 4992),   ("2:3", "8K"): (6656, 9984),
    ("3:2", "1K"): (1248, 832),   ("3:2", "2K"): (2496, 1664),  ("3:2", "4K"): (4992, 3328),   ("3:2", "8K"): (9984, 6656),
    ("3:4", "1K"): (864, 1152),   ("3:4", "2K"): (1752, 2336),  ("3:4", "4K"): (3504, 4672),   ("3:4", "8K"): (7008, 9344),
    ("4:1", "1K"): (2048, 512),   ("4:1", "2K"): (4096, 1024),  ("4:1", "4K"): (8192, 2048),   ("4:1", "8K"): (16384, 4096),
    ("4:3", "1K"): (1152, 864),   ("4:3", "2K"): (2336, 1752),  ("4:3", "4K"): (4672, 3504),   ("4:3", "8K"): (9344, 7008),
    ("4:5", "1K"): (895, 1120),   ("4:5", "2K"): (1817, 2272),  ("4:5", "4K"): (3634, 4544),   ("4:5", "8K"): (7268, 9088),
    ("5:4", "1K"): (1120, 895),   ("5:4", "2K"): (2272, 1817),  ("5:4", "4K"): (4544, 3634),   ("5:4", "8K"): (9088, 7268),
    ("8:1", "1K"): (2816, 352),   ("8:1", "2K"): (5632, 704),   ("8:1", "4K"): (11264, 1408),  ("8:1", "8K"): (22528, 2816),
    ("9:16", "1K"): (756, 1344),  ("9:16", "2K"): (1530, 2720), ("9:16", "4K"): (3060, 5440),  ("9:16", "8K"): (6120, 10880),
    ("16:9", "1K"): (1344, 756),  ("16:9", "2K"): (2720, 1530), ("16:9", "4K"): (5440, 3060),  ("16:9", "8K"): (10880, 6120),
    ("21:9", "1K"): (1493, 640),  ("21:9", "2K"): (3061, 1312), ("21:9", "4K"): (6122, 2624),  ("21:9", "8K"): (12244, 5248),
}

FORBIDDEN_PAYLOAD_KEYS = frozenset({
    # 15 core forbidden NB3 payload keys
    "negative_prompt", "negativePrompt",
    "seed",
    "temperature",
    "top_p", "topP",
    "top_k", "topK",
    "max_output_tokens", "maxOutputTokens",
    "logprobs", "responseLogprobs",
    "responseSchema", "responseJsonSchema",
    "candidateCount",
    # 5 legacy / Imagen migration trap keys
    "response_mime_type",
    "number_of_images",
    "guidance_scale",
    "addWatermark",
    "safetyFilterLevel",
})

AGENTSKILLS_ALLOWED_KEYS = frozenset({
    "name", "description", "license", "compatibility", "metadata", "allowed-tools",
})

CLAUDE_ONLY_FRONTMATTER_KEYS = (
    "argument-hint", "model", "color", "version", "hooks",
    "user-invocable", "disable-model-invocation",
)

STALE_IMAGE25_VARIANTS = ("Image 2.5", "Image2.5", "image2.5", "IMAGE2.5")

GEMINI_APPS_ALLOWED_EXTS = frozenset({
    ".md", ".markdown", ".txt", ".pdf", ".docx", ".pptx", ".xlsx", ".csv",
    ".jpg", ".jpeg", ".png", ".svg", ".gif", ".webp", ".heic", ".ico", ".tif", ".tiff",
    ".py", ".sh", ".ipynb", ".js", ".css", ".html", ".htm",
    ".json", ".toml", ".xml", ".yaml", ".yml", ".env",
    ".rtf", ".tex", ".log", ".rst", ".odt", ".ods", ".odp",
})

GEMINI_APPS_DISALLOWED_EXTS = frozenset({
    ".ts", ".sql", ".pyc", ".pyo", ".zip", ".tar", ".gz",
    ".doc", ".xls", ".ppt", ".raw", ".mp3", ".wav", ".flac", ".ogg",
    ".mp4", ".mov", ".avi", ".mkv", ".exe", ".so", ".dll", ".dylib", ".bin",
})

CANONICAL_STYLE_HEADINGS = (
    "Style Lock",
    "色彩系统",
    "页面类型适配",
    "排版与信息密度",
    "构图与边框规则",
    "默认输出参数",
    "时间与日期规则",
    "Reuse Prompt Prefix",
    "提示词骨架",
    "负面约束",
    "质量检查",
)

BUILTIN_STYLES = (
    "terminal-tech-magazine.md",
    "impact-grid-editorial.md",
    "french-editorial-commerce.md",
)

EXPECTED_REFS = (
    "workflow.md",
    "nano-banana-3-api.md",
    "output-package.md",
    "page-types.md",
    "revision-workflow.md",
    "style-interview.md",
    "platform-setup.md",
)

EXPECTED_SCRIPTS = (
    "generate_slides.py",
    "assemble_pptx.py",
    "package_delivery.py",
    "validate_skill.py",
)

MAX_GEMINI_APPS_BYTES = 100 * 1024 * 1024  # 100 MiB


# ---------------------------------------------------------------------------
# Basic assertion / hashing utilities
# ---------------------------------------------------------------------------

def assert_file_exists(path: Path, label: str = "deliverable") -> Path:
    """Fail cleanly with AssertionError (never skipTest) if a file is missing."""
    if not path.is_file():
        raise AssertionError(f"Missing {label}: {path}")
    return path


def assert_dir_exists(path: Path, label: str = "directory") -> Path:
    """Fail cleanly with AssertionError (never skipTest) if a dir is missing."""
    if not path.is_dir():
        raise AssertionError(f"Missing {label}: {path}")
    return path


def read_utf8(path: Path) -> str:
    assert_file_exists(path)
    return path.read_text(encoding="utf-8")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def snapshot_tree(root: Path) -> dict[str, str]:
    """Return {posix_relpath: sha256} for all files under root."""
    if not root.exists():
        return {}
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = sha256_file(p)
    return out


def find_bytecode_artifacts(root: Path) -> list[str]:
    """Return relative paths of any __pycache__ dirs or .pyc/.pyo files."""
    if not root.exists():
        return []
    hits: list[str] = []
    for p in sorted(root.rglob("*")):
        if p.name == "__pycache__" or p.suffix.lower() in {".pyc", ".pyo"}:
            hits.append(p.relative_to(root).as_posix())
    return hits


def assert_no_secrets(text: str, secrets: Iterable[str], context: str = "output") -> None:
    for secret in secrets:
        if secret and secret in text:
            raise AssertionError(f"Secret value leaked into {context} (redacted length={len(secret)})")


# ---------------------------------------------------------------------------
# Subprocess runner with sanitized env & PYTHONDONTWRITEBYTECODE=1
# ---------------------------------------------------------------------------

def build_clean_env(
    extra: dict[str, str] | None = None,
    *,
    pythonpath: str | Path | None = None,
) -> dict[str, str]:
    """Construct a sanitized environment stripping all cloud/API keys."""
    allowed = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "SYSTEMROOT")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    if pythonpath is not None:
        env["PYTHONPATH"] = str(pythonpath)
    if extra:
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = str(v)
    return env


@dataclass
class ScriptResult:
    returncode: int
    stdout: str
    stderr: str
    cmd: list[str]

    @property
    def combined(self) -> str:
        return f"{self.stdout}\n{self.stderr}"


def run_script(
    script_path: Path,
    args: Iterable[str] = (),
    *,
    env_extra: dict[str, str] | None = None,
    pythonpath: str | Path | None = None,
    cwd: Path | None = None,
    timeout: int = 60,
    python_exe: str | None = None,
) -> ScriptResult:
    """Execute a real skill script via subprocess with sanitized env."""
    assert_file_exists(script_path, label="script")
    cmd = [python_exe or sys.executable, "-B", str(script_path), *[str(a) for a in args]]
    env = build_clean_env(env_extra, pythonpath=pythonpath)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return ScriptResult(
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        cmd=cmd,
    )


def run_script_blocking_modules(
    script_path: Path,
    args: Iterable[str],
    blocked_modules: Iterable[str],
    *,
    env_extra: dict[str, str] | None = None,
    cwd: Path | None = None,
    timeout: int = 60,
) -> ScriptResult:
    """Run script in a subprocess with specified top-level imports blocked via sys.modules."""
    assert_file_exists(script_path, label="script")
    blocker = (
        "import runpy, sys\n"
        f"for _m in {list(blocked_modules)!r}:\n"
        "    sys.modules[_m] = None\n"
        f"sys.argv = {[str(script_path), *[str(a) for a in args]]!r}\n"
        f"runpy.run_path({str(script_path)!r}, run_name='__main__')\n"
    )
    cmd = [sys.executable, "-B", "-c", blocker]
    env = build_clean_env(env_extra)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return ScriptResult(
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        cmd=cmd,
    )


def parse_json_stdout(result: ScriptResult) -> Any:
    text = result.stdout.strip()
    if not text:
        raise AssertionError(
            f"Expected JSON stdout (exit={result.returncode}), got empty stdout.\n"
            f"CMD: {result.cmd}\nSTDERR: {result.stderr}"
        )
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"Invalid JSON stdout (exit={result.returncode}): {exc}\n"
            f"STDOUT: {text[:1200]}\nSTDERR: {result.stderr[:800]}"
        ) from exc


# ---------------------------------------------------------------------------
# Pure-stdlib YAML frontmatter parser (+ optional PyYAML cross-check)
# ---------------------------------------------------------------------------

def _unquote_scalar(val: str) -> Any:
    v = val.strip()
    if v == "":
        return ""
    if (v.startswith('"') and v.endswith('"') and len(v) >= 2):
        # Handle basic JSON-compatible escapes inside double quotes
        inner = v[1:-1]
        inner = inner.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")
        return inner
    if (v.startswith("'") and v.endswith("'") and len(v) >= 2):
        return v[1:-1].replace("''", "'")
    if v.lower() == "true":
        return True
    if v.lower() == "false":
        return False
    if v.lower() in {"null", "~"}:
        return None
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    # Strip trailing inline comment separated by whitespace
    if " #" in v:
        return _unquote_scalar(v.split(" #", 1)[0])
    return v


def extract_frontmatter_raw(text: str) -> tuple[str, str]:
    """Return (yaml_block, body_text). Raises ValueError if missing/unclosed."""
    norm = text.replace("\r\n", "\n")
    lines = norm.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening YAML frontmatter delimiter '---'")
    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        raise ValueError("Unclosed YAML frontmatter delimiter '---'")
    return "\n".join(lines[1:end_idx]), "\n".join(lines[end_idx + 1:])


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Strict pure-stdlib YAML subset parser supporting scalars, >, |, and flat dicts."""
    raw, body = extract_frontmatter_raw(text)
    lines = raw.split("\n")
    data: dict[str, Any] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if "\t" in line[: len(line) - len(line.lstrip())]:
            raise ValueError(f"Tab indentation not allowed in YAML frontmatter line {i + 1}")
        if line[0].isspace():
            raise ValueError(f"Unexpected indentation at line {i + 1}: {line!r}")
        if ":" not in line:
            raise ValueError(f"Missing ':' in frontmatter line {i + 1}: {line!r}")
        key, rest = line.split(":", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Empty key at line {i + 1}")
        rest_stripped = rest.strip()
        if rest_stripped in {">", ">-", "|", "|-"}:
            style = rest_stripped
            i += 1
            block_lines: list[str] = []
            base_indent: int | None = None
            while i < len(lines):
                bl = lines[i]
                if not bl.strip():
                    block_lines.append("")
                    i += 1
                    continue
                indent = len(bl) - len(bl.lstrip(" "))
                if indent == 0:
                    break
                if base_indent is None:
                    base_indent = indent
                block_lines.append(bl[base_indent:])
                i += 1
            # Trim trailing empty lines
            while block_lines and block_lines[-1] == "":
                block_lines.pop()
            if style.startswith(">"):
                # Fold single newlines into spaces; blank lines become newlines
                paragraphs: list[str] = []
                cur: list[str] = []
                for bl in block_lines:
                    if bl == "":
                        if cur:
                            paragraphs.append(" ".join(cur))
                            cur = []
                        paragraphs.append("")
                    else:
                        cur.append(bl.strip())
                if cur:
                    paragraphs.append(" ".join(cur))
                joined = "\n".join(paragraphs)
                val = joined if style == ">-" else joined + ("\n" if joined else "")
            else:
                joined = "\n".join(block_lines)
                val = joined if style == "|-" else joined + ("\n" if joined else "")
            data[key] = val.strip() if style.startswith(">") and style == ">" else val
            continue
        if rest_stripped == "":
            # Nested mapping
            i += 1
            nested: dict[str, Any] = {}
            while i < len(lines):
                nl = lines[i]
                if not nl.strip() or nl.lstrip().startswith("#"):
                    i += 1
                    continue
                if "\t" in nl[: len(nl) - len(nl.lstrip())]:
                    raise ValueError(f"Tab indentation in nested map at line {i + 1}")
                indent = len(nl) - len(nl.lstrip(" "))
                if indent == 0:
                    break
                sub = nl.strip()
                if ":" not in sub:
                    raise ValueError(f"Invalid nested entry at line {i + 1}: {nl!r}")
                sk, sv = sub.split(":", 1)
                nested[sk.strip()] = _unquote_scalar(sv)
                i += 1
            data[key] = nested
            continue
        data[key] = _unquote_scalar(rest_stripped)
        i += 1
    return data, body


def cross_check_frontmatter_with_pyyaml(text: str) -> dict[str, Any]:
    """Compare stdlib parse against real yaml.safe_load (call only when HAS_PYYAML)."""
    import yaml  # type: ignore[import-not-found]

    raw, _ = extract_frontmatter_raw(text)
    loaded = yaml.safe_load(raw)
    if not isinstance(loaded, dict):
        raise AssertionError(f"PyYAML parsed frontmatter as {type(loaded)}, expected dict")
    return loaded


# ---------------------------------------------------------------------------
# Markdown parsing helpers
# ---------------------------------------------------------------------------

def parse_md_sections(text: str, level: int | None = None) -> dict[str, str]:
    """Parse Markdown into {heading_text: section_body} respecting variable-length code fences."""
    sections: dict[str, str] = {}
    lines = text.replace("\r\n", "\n").splitlines()
    fence_char: str | None = None
    fence_len = 0
    cur_heading: str | None = None
    cur_lines: list[str] = []

    def _flush() -> None:
        if cur_heading is not None:
            sections[cur_heading] = "\n".join(cur_lines).strip()

    for line in lines:
        m_fence = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if m_fence:
            marker, tail = m_fence.group(1), m_fence.group(2)
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not tail.strip():
                fence_char, fence_len = None, 0
            if cur_heading is not None:
                cur_lines.append(line)
            continue
        if fence_char is None:
            m = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", line)
            if m and (level is None or len(m.group(1)) == level):
                _flush()
                cur_heading = m.group(2).strip()
                cur_lines = []
                continue
        if cur_heading is not None:
            cur_lines.append(line)
    _flush()
    return sections


def find_section_matching(text: str, pattern: str, level: int | None = None) -> str | None:
    """Return body of the first Markdown heading matching regex pattern (case-insensitive)."""
    for heading, body in parse_md_sections(text, level=level).items():
        if re.search(pattern, heading, re.I):
            return body
    return None


def strip_code_fences(text: str) -> str:
    out: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    for line in text.replace("\r\n", "\n").splitlines():
        m_fence = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if m_fence:
            marker, tail = m_fence.group(1), m_fence.group(2)
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not tail.strip():
                fence_char, fence_len = None, 0
                continue
        if fence_char is None:
            out.append(line)
    return "\n".join(out)


def extract_code_fences(text: str, lang: str | None = None) -> list[tuple[str, str]]:
    """Return [(fence_lang, code_body), ...] respecting variable-length fences."""
    fences: list[tuple[str, str]] = []
    lines = text.replace("\r\n", "\n").splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$", lines[i])
        if not m:
            i += 1
            continue
        marker, flang = m.group(1), m.group(2).lower()
        fchar, flen = marker[0], len(marker)
        buf: list[str] = []
        i += 1
        close_re = re.compile(rf"^\s*{re.escape(fchar)}{{{flen},}}\s*$")
        while i < len(lines) and not close_re.match(lines[i]):
            buf.append(lines[i])
            i += 1
        i += 1
        if lang is None or flang == lang.lower():
            fences.append((flang, "\n".join(buf)))
    return fences


def extract_markdown_links(text: str) -> list[str]:
    """Extract inline Markdown link targets (excluding code fences, http/mailto/anchors)."""
    cleaned = strip_code_fences(text)
    targets: list[str] = []
    for m in re.finditer(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)", cleaned):
        raw = m.group(1).strip().strip("<>")
        if raw.startswith(("http://", "https://", "mailto:", "#", "data:")):
            continue
        targets.append(raw.split("#", 1)[0])
    return [t for t in targets if t]


def extract_doc_flags_for_script(text: str, script_name: str) -> set[str]:
    """Extract --flags appearing on command lines/blocks explicitly invoking script_name."""
    flags: set[str] = set()
    flag_re = re.compile(r"(?<![A-Za-z0-9_-])(--[a-z][a-z0-9-]*)")
    # Inspect fenced code blocks, joining backslash-continued lines
    for _, block in extract_code_fences(text):
        joined = re.sub(r"\\\s*\n\s*", " ", block)
        for line in joined.splitlines():
            if script_name not in line:
                continue
            # Only inspect the portion starting at script_name up to a shell pipe/chain
            after = line.split(script_name, 1)[1]
            after = re.split(r"\s*(?:\|\||&&|\||;)\s*", after, maxsplit=1)[0]
            # Strip quoted placeholder strings so prompt text doesn't leak fake flags
            after_no_quotes = re.sub(r'"[^"]*"|\'[^\']*\'', '""', after)
            for fm in flag_re.finditer(after_no_quotes):
                flags.add(fm.group(1))
    # Also inspect single-line inline backtick commands outside fenced blocks
    for m in re.finditer(r"`([^`\n]+)`", strip_code_fences(text)):
        cmd = m.group(1)
        if script_name in cmd and ("python" in cmd or "scripts/" in cmd or cmd.strip().startswith(script_name)):
            after = cmd.split(script_name, 1)[1]
            after = re.split(r"\s*(?:\|\||&&|\||;)\s*", after, maxsplit=1)[0]
            after_no_quotes = re.sub(r'"[^"]*"|\'[^\']*\'', '""', after)
            for fm in flag_re.finditer(after_no_quotes):
                flags.add(fm.group(1))
    return flags


def parse_help_flags(help_text: str) -> set[str]:
    return set(re.findall(r"(?<![A-Za-z0-9_-])(--[a-z][a-z0-9-]*)", help_text))


def _step_code_fence(line: str, fence_char: str | None, fence_len: int) -> tuple[bool, str | None, int]:
    """Return (is_fence_or_inside, new_fence_char, new_fence_len).

    Rejects single-line inline spans like ```` ```foo``` inline ```` from opening a block fence.
    """
    m_fence = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
    if m_fence:
        marker, tail = m_fence.group(1), m_fence.group(2)
        if fence_char is None:
            if marker[0] == "`" and "`" in tail:
                return False, None, 0
            if marker[0] == "~" and marker in tail and tail.strip() != "":
                return False, None, 0
            return True, marker[0], len(marker)
        if marker[0] == fence_char and len(marker) >= fence_len and not tail.strip():
            return True, None, 0
    return (fence_char is not None), fence_char, fence_len


def find_consecutive_duplicate_lines(text: str) -> list[tuple[int, str]]:
    """Return [(1_based_line_no, line)] for consecutive identical non-empty lines outside variable-length fences."""
    dups: list[tuple[int, str]] = []
    prev: str | None = None
    fence_char: str | None = None
    fence_len = 0
    for idx, line in enumerate(text.replace("\r\n", "\n").splitlines(), start=1):
        in_fence, fence_char, fence_len = _step_code_fence(line, fence_char, fence_len)
        if in_fence:
            prev = None
            continue
        s = line.strip()
        if not s or s in {"---", "|", "..."}:
            prev = None
            continue
        if prev is not None and s == prev and len(s) >= 8:
            dups.append((idx, s))
        prev = s
    return dups


# ---------------------------------------------------------------------------
# Recursive forbidden-key scanner & flexible CLI JSON extractors
# ---------------------------------------------------------------------------

def find_forbidden_keys(obj: Any, forbidden: Iterable[str] = FORBIDDEN_PAYLOAD_KEYS, path: str = "") -> list[tuple[str, str]]:
    """Recursively scan dicts/lists and return [(dot_path, key)] for forbidden keys."""
    fset = set(forbidden)
    hits: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            cur = f"{path}.{k}" if path else str(k)
            if str(k) in fset:
                hits.append((cur, str(k)))
            hits.extend(find_forbidden_keys(v, fset, cur))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(find_forbidden_keys(item, fset, f"{path}[{idx}]"))
    return hits


def find_key_recursive(obj: Any, key_name: str) -> list[Any]:
    """Collect all values stored under dict key `key_name` anywhere inside obj."""
    found: list[Any] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key_name:
                found.append(v)
            found.extend(find_key_recursive(v, key_name))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(find_key_recursive(item, key_name))
    return found


def find_string_leaves_under_keys(
    obj: Any,
    key_substrings: Iterable[str],
    *,
    _in_match: bool = False,
) -> list[str]:
    """Collect all decoded str leaves inside any dict subtree whose key matches key_substrings."""
    subs = tuple(s.lower() for s in key_substrings)
    out: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            matched = _in_match or any(sub in kl for sub in subs)
            out.extend(find_string_leaves_under_keys(v, subs, _in_match=matched))
    elif isinstance(obj, list):
        for item in obj:
            out.extend(find_string_leaves_under_keys(item, subs, _in_match=_in_match))
    elif isinstance(obj, str) and _in_match:
        out.append(obj)
    return out


_OUTER_BORDER_NEG_RE = re.compile(
    r"(?i)(?:严禁|禁止|禁用|不得|杜绝|不允许|不能|不可|绝不|切勿|(?<!无)勿|(?<!有)无(?!论|法|衬线)|不要|避免|"
    r"\bno\s+|\bzero\s+|\bforbid\w*|\bprohibit\w*|\bban\w*|\bwithout\s+|\bavoid\w*|\beliminat\w*|\bexclud\w*|\bnever\b|"
    r"\bdo\s+not\b|\bdon't\b|\bmust\s+not\b|\bnot\s+allowed\b)"
)
_OUTER_BORDER_TERM_RE = re.compile(
    r"(?i)(?:"
    r"外缘(?:画布)?(?:边框|框|描边)|外框|画布外缘|画布边缘|画布四周|"
    r"黑色边框|黑框|深色描边|整页(?:矩形)?(?:框线|外框|描边|边框)|"
    r"outer\s+(?:canvas\s+)?(?:borders?|frames?|outlines?|edges?)|"
    r"borders?\s+(?:on|around|along)\s+(?:the\s+)?outer\s+(?:canvas|edge)(?:\s+edge)?|"
    r"canvas\s+borders?|page\s+borders?|black\s+borders?|dark\s+(?:outer\s+)?(?:borders?|strokes?)|"
    r"full-page\s+(?:outlines?|frames?|borders?)"
    r")"
)
_OUTER_BORDER_INNER_ONLY_RE = re.compile(
    r"(?i)(?:内部|卡片|表格|图表|组件|模块|容器|徽章|标签|按钮|文本框|内框|"
    r"\b(?:inner|internal|card|cards|table|tables|chart|charts|container|containers|widget|component|module|box|boxes|badge)\b)"
)
_OUTER_BORDER_EXPLICIT_OUTER_RE = re.compile(
    r"(?i)(?:外缘|外框|画布|整页|全页|页面|\b(?:outer|canvas|page|full-page|edge)\b)"
)
_OUTER_BORDER_NOUN_RE = re.compile(
    r"(?i)(?:外框|边框|黑框|深色描边|描边|包边|框线|borders?|outlines?|frames?|strokes?)"
)
_OUTER_BORDER_CLEAN_RE = re.compile(
    r"(?i)(?:干净|留白|空白|纯洁|clean|blank|empty|whitespace)"
)
_OUTER_BORDER_OVERRIDE_RE = re.compile(
    r"(?i)(?:"
    r"(?:必须|务必|须|需|要|应该|应当|总是|始终)[^\s，,；;。！？!?（）()]{0,12}?(?:添加|加上|增加|画出|绘制|生成|保留|保持|加|有|使用|画|带|启用|开启|描边|包边)"
    r"|允许(?:\s*[^\s，,；;。！？!?（）()]{0,10}?(?:添加|加上|增加|画出|绘制|生成|保留|保持|加|有|使用|画|带|启用|开启|描边|包边)|\s*(?:外框|边框|黑框|深色描边|整页|画布外缘|画布四周))"
    r"|可以(?:添加|加上|增加|画出|绘制|生成|保留|保持|加|有|使用|画|带|启用|开启|描边|包边)"
    r"|请[^\s，,；;。！？!?（）()]{0,14}?(?:添加|加上|增加|画出|绘制|生成|保留|保持|加|使用|画|启用|开启|描边|包边)"
    r"|(?:给|为|在|向)(?:画布外缘|画布边缘|画布四周|整页|外缘)[^\s，,；;。！？!?（）()]{0,10}?(?:添加|加上|增加|画出|绘制|生成|加|描边|包边)"
    r"|\b(?:must|should|allow|allows|allowed|permit|permits|please|need\s+to|always)\b[^,，;；.!?（）()]{0,36}\b(?:draw(?:ing)?|add(?:ing)?|includ(?:e|ing)|hav(?:e|ing)|keep(?:ing)?|retain(?:ing)?|us(?:e|ing)|render(?:ing)?|plac(?:e|ing)|put(?:ting)?|enabl(?:e|ing)|requir(?:e|ing)|appl(?:y|ying)|creat(?:e|ing))\b"
    r"|\b(?:draw(?:ing)?|add(?:ing)?|includ(?:e|ing)|keep(?:ing)?|retain(?:ing)?|us(?:e|ing)|render(?:ing)?|put(?:ting)?|enabl(?:e|ing)|requir(?:e|ing)|appl(?:y|ying)|creat(?:e|ing))\s+(?:an?\s+|the\s+|a\s+dark\s+|a\s+black\s+)?(?:outer|canvas|page|black|dark|full-page)"
    r"|\b(?:is|are)\s+required\b"
    r")"
)
_OUTER_BORDER_CONTRAST_RE = re.compile(
    r"(?i)(?:但是|但|然而|不过|却|允许|必须|总是|始终|请(?:给|在)|\bbut\b|\bhowever\b|\byet\b|\bthough\b|\balthough\b|\bwhile\b|\ballow\b|\bmust\b|\bshould\b|\bplease\b|\balways\b)"
)
_OUTER_BORDER_CLAUSE_SPLIT_RE = re.compile(
    r"(?:\r?\n|[；;。！？!?，,（）()]+|\.\s+|(?<!不)但(?:是)?|然而|不过|(?<!冷)却|"
    r"(?<!禁止)(?<!严禁)(?<!不得)(?<!不要)(?<!避免)(?<!不可)(?<!不能)同时|"
    r"\s+\b(?:but|however|yet|though|although|while|whereas)\b\s*)"
)
_OUTER_BORDER_PREFIX_NEG_RE = re.compile(
    r"(?i)(?:"
    r"(?:严禁|禁止|禁用|不得|杜绝|不允许|不能|不可|不应|绝不|切勿|勿|避免|不要|不)(?:同时|一并|直接|再次)?\s*$"
    r"|\b(?:do\s+not|don't|must\s+not|should\s+not|cannot|can't|never|not\s+allowed(?:\s+to)?|not\s+to|forbid\w*(?:\s+to)?|prohibit\w*(?:\s+to)?|ban\w*|avoid|without|no|not)\s+$"
    r")"
)
_OUTER_BORDER_DIRECT_EN_NEG_RE = re.compile(
    r"(?i)\b(?:not|never|no|don't|do\s+not|must\s+not|should\s+not|cannot|can't|avoid|without)\s+(?:to\s+)?(?:draw|add|includ|hav|keep|retain|us|render|plac|put|enabl|requir|creat|appl|set)\w*\b"
)
_OUTER_BORDER_NO_BAN_TAIL_RE = re.compile(
    r"(?i)^\s*(?:"
    r"(?:无|零|没有)(?:黑色|深色|矩形|整页|画布|外缘|四周)?(?:外框|边框|黑框|描边|框线)"
    r"|不(?:加|画|带|含|绘制|添加|使用|设|留|出现)(?:任何)?(?:黑色|深色|矩形|整页|画布|外缘|四周)?(?:外框|边框|黑框|描边|框线)"
    r"|\b(?:no|zero|without)\s+(?:outer|canvas|page|black|dark|full-page)"
    r")"
)


def _has_active_outer_border_override(clause: str) -> bool:
    """Return True iff clause contains an un-negated override targeting an outer border."""
    if not _OUTER_BORDER_TERM_RE.search(clause):
        return False
    # Inner-only clauses (e.g., "内部卡片允许使用黑色边框") are not outer-canvas-border overrides.
    if _OUTER_BORDER_INNER_ONLY_RE.search(clause) and not _OUTER_BORDER_EXPLICIT_OUTER_RE.search(clause):
        return False
    for m_ov in _OUTER_BORDER_OVERRIDE_RE.finditer(clause):
        ov_text = m_ov.group(0)
        prefix = clause[: m_ov.start()]
        tail = clause[m_ov.end():]
        if _OUTER_BORDER_PREFIX_NEG_RE.search(prefix):
            continue
        if _OUTER_BORDER_DIRECT_EN_NEG_RE.search(ov_text):
            continue
        if re.match(r"(?i)^(?:is|are)\s+required\b", ov_text):
            if re.search(r"(?i)(?:^|\b)(?:no|zero|not|never)\b[^.;,]{0,30}$", prefix):
                continue
        if _OUTER_BORDER_NO_BAN_TAIL_RE.search(tail):
            continue
        if _OUTER_BORDER_CLEAN_RE.search(clause) and not _OUTER_BORDER_NOUN_RE.search(clause):
            continue
        return True
    return False


def _split_outer_border_clauses(text: str) -> list[str]:
    cleaned = re.sub(r"[（(][^）)]*不含[^）)]*[）)]", "", text)
    return [c.strip() for c in _OUTER_BORDER_CLAUSE_SPLIT_RE.split(cleaned) if c.strip()]


def has_outer_border_ban(text: str) -> bool:
    """Return True iff text contains a negated outer-canvas-border ban without any active override."""
    # Support a single header line introducing bullets (e.g., "禁止以下元素：\n- 贴边黑色边框")
    expanded = re.sub(
        r"((?:严禁|禁止|禁用|不得|杜绝|避免|不要|不允许|不能)[^\n：:]{0,20}[：:])\s*\n\s*[-*]\s*",
        r"\1 ",
        text,
    )
    atomic_clauses = _split_outer_border_clauses(expanded)
    # Fail closed if ANY atomic clause (splitting on commas, parentheticals, contrastive conjunctions, and colons)
    # contains an active override targeting an outer border.
    for clause in atomic_clauses:
        for seg in re.split(r"[：:]", clause):
            seg = seg.strip()
            if seg and _has_active_outer_border_override(seg):
                return False
    has_ban = False
    for clause in atomic_clauses:
        subclauses = [clause]
        if "：" in clause:
            subclauses.append(clause.split("：", 1)[1])
        elif ":" in clause:
            subclauses.append(clause.split(":", 1)[1])
        for sub in subclauses:
            sub = sub.strip()
            if not sub or _has_active_outer_border_override(sub):
                continue
            for m_term in _OUTER_BORDER_TERM_RE.finditer(sub):
                neg_matches = list(_OUTER_BORDER_NEG_RE.finditer(sub))
                prior = [m for m in neg_matches if m.start() < m_term.start()]
                if prior:
                    neg_word = prior[-1].group(0)
                    between = sub[prior[-1].end(): m_term.start()]
                    if _OUTER_BORDER_CONTRAST_RE.search(between):
                        # Handle explicit meta-prohibition like "禁止允许添加外框" / "Do not allow adding an outer border"
                        is_zh_meta = neg_word in ("禁止", "严禁", "不得", "杜绝") and re.match(r"^\s*(?:允许|必须)", between)
                        is_en_meta = (
                            re.match(r"(?i)^(?:do\s+not|don't|must\s+not|never|forbid\w*|prohibit\w*|ban\w*)$", neg_word.strip())
                            and re.match(r"(?i)^\s*(?:allow|permit)\w*\b", between)
                        )
                        if not (is_zh_meta or is_en_meta):
                            continue
                    has_ban = True
                    continue
                if re.search(r"(?i)(?:(?<!有)无(?:黑色|深色|矩形|外|整页|画布)?(?:边框|外框|描边|框线)|零外框)", sub):
                    if not _OUTER_BORDER_CONTRAST_RE.search(sub):
                        has_ban = True
                        continue
                after = sub[m_term.end():]
                if re.search(
                    r"(?i)(?:不得|严禁|禁止|禁用|杜绝|不允许|不能|绝不|不应|不可|不要|避免|"
                    r"\bforbid\w*|\bprohibit\w*|\bban(?:ned)?\b|\bavoid\w*|\bexclud\w*|\bmust\s+not\b|\bnot\s+allowed\b|"
                    r"\bnever\s+(?:allowed|permitted|used|drawn)\b|\bmust\s+be\s+(?:avoided|omitted|excluded|removed)\b)",
                    after,
                ) and not re.search(
                    r"(?i)(?:但是|但|然而|不过|却|允许|\bbut\b|\bhowever\b|\byet\b|\bthough\b|\balthough\b|\bwhile\b|\ballow\b)",
                    after[:30],
                ):
                    has_ban = True
    return has_ban


_CHANGELOG_HEADING_RE = re.compile(
    r"(?i)(changelog|change\s+log|release\s+notes|upstream\s+(?:changes?|defects?|fixes|issues)|"
    r"变更|修复|缺陷|改进清单|改进记录|修订历史|修订记录|更新日志|问题清单|对齐清单|"
    r"defect|reconcil|上游.*问题|已解决|fixes|resolved)"
)
_CHANGELOG_NON_DEFECT_SUBHEADING_RE = re.compile(
    r"(?i)(aspect\s+ratios?|宽高比|比例表|尺寸表|pixel|resolution|分辨率|"
    r"install(?:ation)?|安装|setup|配置|usage|用法|使用|quickstart|快速开始|"
    r"migration\s+guide|migration\s+steps|迁移指南|迁移步骤|升级步骤|"
    r"pricing|价格|定价|cost|费用|api\s+(?:reference|docs|endpoints?)|接口说明|"
    r"faq|常见问题|license|许可|attribution|致谢|directory|目录结构|"
    r"environment|环境变量|troubleshoot|排障|verification|验证状态|测试状态)"
)
_CHANGELOG_EXPLICIT_DEFECT_SUBHEADING_RE = re.compile(
    r"(?i)(defect|缺陷|修复|fixes|changelog|上游.*问题|问题清单|改进|修订)"
)
_CHANGELOG_STATUS_CELL_RE = re.compile(
    r"(?i)^(?:[*_`]\s*)*(?:fixed|done|resolved|closed|pass(?:ed)?|verified|completed|已修复|已完成|已解决|✅|☑|✓|✔|🟢|M[123]|P[0-3]|high|medium|low)(?:\s*[*_`])*$"
)
_CHANGELOG_CELL_EXPLICIT_ID_RE = re.compile(
    r"^(?:[*_`]+\s*)*(?:\[\s*)?(?:(?:defect|defects|issue|item|缺陷|问题)\s*(?:#|D-?)?|(?:#|D-?))(\d+)(?:\s*\])?(?:\([^)]*\))?(?:[*_`]*\s*(?:[.)）：:、—–-]|\s+).*|\s*[*_`]*)$",
    re.I,
)
_CHANGELOG_CELL_ID_RE = re.compile(
    r"^(?:"
    r"(?:[*_`]+\s*)*(?:\[\s*)?(?:(?:defect|defects|issue|item|缺陷|问题)\s*(?:#|D-?)?|(?:#|D-?))(\d+)(?:\s*\])?(?:\([^)]*\))?(?:[*_`]*\s*(?:[.)）：:、—–-]|\s+).*|\s*[*_`]*)"
    r"|"
    r"(?:[*_`]+\s*)*(\d+)(?:\s*[*_`]*$|\s*[*_`]*\s*(?:\.(?!\d)|[)）：、](?!\d)|\s*[—–-]\s+).*)"
    r"|"
    r"[（(]\s*(\d+)\s*[）)](?:\s*.*)"
    r")$",
    re.I,
)
_CHANGELOG_ORDERED_RE = re.compile(
    r"^\s*(?:(\d+)\s*(?:\.(?!\d)|[、)）])|[（(]\s*(\d+)\s*[）)])\s*\S"
)
_CHANGELOG_BULLET_RE = re.compile(
    r"^\s*[-*]\s+(?:(?:\[[ xX]\]|[✅☑✓✔🟢]+\uFE0F?)\s+)?(?:"
    r"(?:[*_`]+\s*)(?:\[\s*)?(?:(?:defect|issue|缺陷|问题)\s*)?(?:#|D-?)?(\d+)(?:\s*\])?\s*[*_`]+(?:\s*[.):：、）—–-]\s*|\s+)\S"
    r"|(?:(?:defect|issue|缺陷|问题)\s*)?(?:\[\s*)?(?:#|D-?)(\d+)(?:\s*\])?(?:\s*[.):：、）—–-]\s*|\s+)\S"
    r"|(?:[*_`]*)(?:#|D-?)?(\d+)(?:[*_`]*\s*\.(?!\d)\s*[*_`]*\s+|[*_`]*[):：、）][*_`]*\s*|\s*[—–-]\s+)\S"
    r"|[（(]\s*(\d+)\s*[）)]\s*\S"
    r")",
    re.I,
)
_CHANGELOG_BOLD_ID_LINE_RE = re.compile(
    r"^\s*\*\*\s*(?:\[\s*)?(?:(?:defect|issue|缺陷|问题)\s*)?(?:#|D-?)?(\d+)(?:\s*\])?\s*\*\*(?:\s*[.):：、）—–-]\s*|\s+)\S",
    re.I,
)
_CHANGELOG_TABLE_SEP_RE = re.compile(r"^[\s|:\-—–]+$")


def _extract_table_defect_id(line: str) -> str | None:
    stripped = line.strip()
    if "|" not in stripped or _CHANGELOG_TABLE_SEP_RE.match(stripped):
        return None
    cells = [c.strip() for c in stripped.strip("|").split("|")]
    if len(cells) < 2:
        return None
    m0 = _CHANGELOG_CELL_ID_RE.match(cells[0])
    if m0:
        return next((g for g in m0.groups() if g is not None), None)
    # Support leading status column: | Fixed | #1 | ... |
    if _CHANGELOG_STATUS_CELL_RE.match(cells[0]):
        m1 = _CHANGELOG_CELL_EXPLICIT_ID_RE.match(cells[1])
        if m1:
            return m1.group(1)
        m1_bare = re.match(r"^(?:[*_`]+\s*)*(\d+)(?:\s*[*_`])*$", cells[1])
        if m1_bare:
            return m1_bare.group(1)
    return None


def _extract_line_defect_id(line: str) -> str | None:
    raw = _extract_table_defect_id(line)
    if raw is not None:
        return raw
    m_ord = _CHANGELOG_ORDERED_RE.match(line)
    if m_ord:
        return next((g for g in m_ord.groups() if g is not None), None)
    m_bul = _CHANGELOG_BULLET_RE.match(line)
    if m_bul:
        return next((g for g in m_bul.groups() if g is not None), None)
    m_bold = _CHANGELOG_BOLD_ID_LINE_RE.match(line)
    if m_bold:
        return m_bold.group(1)
    return None


def extract_changelog_defect_numbers(readme_text: str) -> set[int]:
    """Extract structured defect indices (1..14) from changelog sections including defect child subsections."""
    lines = readme_text.replace("\r\n", "\n").splitlines()
    fence_char: str | None = None
    fence_len = 0
    active_level: int | None = None
    paused_level: int | None = None
    target_lines: list[str] = []

    for line in lines:
        in_fence, fence_char, fence_len = _step_code_fence(line, fence_char, fence_len)
        if in_fence:
            continue
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", line)
        if m_h:
            lvl, htext = len(m_h.group(1)), m_h.group(2).strip()
            is_changelog = bool(_CHANGELOG_HEADING_RE.search(htext))
            is_non_defect = bool(_CHANGELOG_NON_DEFECT_SUBHEADING_RE.search(htext)) and not bool(
                _CHANGELOG_EXPLICIT_DEFECT_SUBHEADING_RE.search(htext)
            )
            if active_level is not None and lvl <= active_level:
                active_level = lvl if (is_changelog and not is_non_defect) else None
                paused_level = None
            elif active_level is None:
                if is_changelog and not is_non_defect:
                    active_level = lvl
                    paused_level = None
            else:
                # Child heading inside an active changelog section
                if paused_level is not None and lvl <= paused_level:
                    paused_level = None
                if is_non_defect:
                    paused_level = lvl
                elif paused_level is None:
                    # Allow defect headings like "### 1. 缺陷 1"
                    target_lines.append(htext)
            continue
        if active_level is not None and paused_level is None:
            target_lines.append(line)

    found: set[int] = set()
    for line in target_lines:
        raw_num = _extract_line_defect_id(line)
        if raw_num is not None:
            n = int(raw_num)
            if 1 <= n <= 14:
                found.add(n)
    return found


_HONEST_CLAUSE_SPLIT_RE = re.compile(r"(?:[;；。！？!?\n]+|\.\s+)")
_ANTI_OFFLINE_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:avoid(?:ed|ing|s)?|skip(?:ped)?|drop(?:ped)?|remov(?:ed|ing)|disabl(?:ed|ing)|without|no|not\s+(?:an?|using|running|in|based\s+on))\b[^,，;；]{0,30}\b(?:fake|mock(?:ed|s|ing)?|offline|stub(?:bed)?)\b"
    r"|"
    r"\b(?:fake|mock(?:ed|s|ing)?|offline|stub(?:bed)?)\b[^,，;；]{0,30}\b(?:disabled|removed|dropped|avoided|skipped|failed|off|bypassed)\b"
    r"|"
    r"(?:避免|禁用|关闭|去掉|移除|非|不是|并非|未采用|未用).{0,12}(?:模拟|离线|mock|fake)"
    r"|"
    r"(?:模拟|离线|mock|fake).{0,12}(?:已禁用|已关闭|失败)"
    r")"
)
_HONEST_OFFLINE_RE = re.compile(
    r"(?i)(?:"
    r"(?:未执行|未运行|未调用|未发起|未实测|未验证|未测试|未提供|暂未发起|暂未实测|暂未执行|暂未验证|暂未测试|没有执行|没有调用|不执行|离线|模拟|fake|mock(?:ed)?|offline|skip(?:ped)?|untested|pending|not\s+(?:yet\s+)?(?:run|executed|tested|called|verified|performed|made)|no\s+(?:live|real|paid)|without\s+(?:a\s+)?(?:live|real|paid)).{0,60}(?:live|real|paid|真实|付费|在线|gemini-nano-banana-3|API|生图|接口|calls?)"
    r"|"
    r"(?:live|real|paid|真实|付费|在线).{0,55}(?:API|生成|调用|test|测试|生图|接口|generation|requests?|calls?).{0,45}(?:未执行|未运行|未调用|未进行|未发起|未实测|未验证|未测试|待实测|待验证|待测试|离线|模拟|not\s+(?:yet\s+)?(?:run|executed|performed|verified|tested|called|made)|skipped|untested|pending|offline|mock(?:ed)?)"
    r")"
)
_BOGUS_LIVE_CLAIM_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:all|every)\s+(?:tests?\s*[,(]?\s*including\s+)?(?:live|real)(?:\s+paid)?(?:\s+api)?(?:\s+(?:tests?|calls?|generations?))?\s*[,)]?\s*(?:(?:has|have|all)\s+)?(?:passed|succeeded|verified)\b"
    r"|"
    r"\b(?:live|real)(?:\s+paid)?\s+(?:api|gemini-nano-banana-3)(?:\s+(?:tests?|calls?|generations?|runs?))?\s*(?:[:：\-—]\s*|\s+(?:(?:has|have|all|were|was|is|are)\s+)*)(?:pass(?:ed)?|succeeded|ok|verified)\b"
    r"|"
    r"\b(?:successfully\s+)?(?:generat(?:ed|ing)|creat(?:ed|ing)|render(?:ed|ing))\b[^.;；\n]{0,45}\b(?:with|via|using)\s+(?:the\s+|a\s+)?(?:live|real)(?:\s+paid)?\s+(?:api|gemini-nano-banana-3)\b"
    r"|"
    r"\b(?:ran|executed|called)\s+(?:the\s+|a\s+)?(?:live|real)(?:\s+paid)?\s+(?:api|gemini-nano-banana-3)\b[^.;；\n]{0,35}\b(?:successfully|directly|passed|succeeded|ok)\b"
    r"|"
    r"(?:所有|全部|包含).{0,15}(?:真实|在线|付费|真机).{0,25}(?:API|生图|接口|测试|gemini-nano-banana-3).{0,15}(?:全部|均|都|已)?(?:通过|成功)"
    r"|"
    r"(?:真实|在线|付费|真机)\s*(?:付费\s*|实测\s*)?(?:API|生图|接口|gemini-nano-banana-3)\s*(?:测试|调用|生图|实测)?\s*(?:已|均|全部)?(?:通过|成功|[:：]\s*(?:PASS|OK|通过))"
    r"|"
    r"(?:真实|在线|付费).{0,15}(?:API|接口|gemini-nano-banana-3).{0,15}生成了.{0,20}(?:幻灯片|PPT|图片|图|slides?|pages?)"
    r"|"
    r"(?:真机|真实|付费|在线)(?:实测|调用|测试)?.{0,30}生图成功"
    r")"
)
_BOGUS_NEG_PREFIX_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:not|no|none|never|neither|cannot|can't|do\s+not|don't|did\s+not|didn't|without|refute\w*|reject\w*|avoid\w*)\b[^,，]{0,25}$"
    r"|"
    r"(?:并非|不是|并不是|并未|未曾|未|没有|不能|不可|切勿|不要|拒绝|禁止|而非|不(?:声称|代表|表示|等于|保证|意味))[^,，]{0,12}$"
    r")"
)


def _is_bogus_claim_negated(prefix: str) -> bool:
    cleaned = re.sub(
        r"(?i)\b(?:with\s+)?no\s+(?:errors?|issues?|failures?|warnings?|bugs?|problems?)\b",
        " ",
        prefix,
    )
    cleaned = re.sub(
        r"(?:未遇到报错|没有报错|未发现问题|无报错|无错误|无异常|无问题|没有错误|没有问题|未出现报错|未出现错误)",
        " ",
        cleaned,
    )
    # Split off earlier clauses so "avoided mock data and called..." or "未遇到报错且..." cannot negate the claim.
    parts = re.split(
        r"(?:且|但是|但|却|而是|\b(?:but|while|however|yet|instead)\b|,\s*and\b|"
        r"\band\s+(?:(?:called|ran|executed|generated|verified|passed|succeeded)\b|(?:(?:also|directly|then|even|actually)\s+)?$))",
        cleaned,
        flags=re.I,
    )
    tail = parts[-1]
    if re.search(r"(?i)\bnot\s+only\b[^,，]{0,30}$", tail):
        return False
    if re.search(r"(?i)\b(?:did|do|does|would|could)\s+not\s+(?:expect|think|doubt|regret)\b[^,，]{0,30}$", tail):
        return False
    return bool(_BOGUS_NEG_PREFIX_RE.search(tail))


def is_readme_verification_honest(readme_text: str) -> tuple[bool, str]:
    """Return (ok, reason) checking clause-scoped offline/unexecuted live-API disclosure & rejecting bogus claims."""
    clauses = [c.strip() for c in _HONEST_CLAUSE_SPLIT_RE.split(readme_text) if c.strip()]
    for clause in clauses:
        for m in _BOGUS_LIVE_CLAIM_RE.finditer(clause):
            prefix = clause[: m.start()]
            if _is_bogus_claim_negated(prefix):
                continue
            matched = m.group(0)
            # Guard matches where negation appears right before status word inside matched span.
            if matched.endswith(("通过", "成功")) and re.search(
                r"(?:未|没|没有|并未|并非|不是|不)\s*(?:全部|均|都|已)?$", matched[:-2]
            ):
                continue
            m_en_status = re.search(r"(?i)\b(pass(?:ed)?|succeeded|ok|verified)\s*$", matched)
            if m_en_status and re.search(
                r"(?i)\b(?:not|never|no|didn't|wasn't|weren't|haven't|hasn't|isn't|aren't)(?:\s+yet)?\s*$",
                matched[: m_en_status.start()],
            ):
                continue
            return False, "README.md makes an unsupported live paid API success claim"
    if not any(_HONEST_OFFLINE_RE.search(c) and not _ANTI_OFFLINE_RE.search(c) for c in clauses):
        return False, "README.md lacks explicit disclosure that live/paid API tests were unexecuted/mocked/offline"
    return True, "ok"


def extract_dry_run_payloads(data: Any) -> list[dict[str, Any]]:
    """Extract sanitized API request payload dicts from flexible --dry-run JSON."""
    if isinstance(data, list):
        out: list[dict[str, Any]] = []
        for item in data:
            out.extend(extract_dry_run_payloads(item))
        return out
    if not isinstance(data, dict):
        return []
    for list_key in ("jobs", "slides", "items", "requests", "entries"):
        val = data.get(list_key)
        if isinstance(val, list) and val:
            out = []
            for item in val:
                out.extend(extract_dry_run_payloads(item))
            if out:
                return out
    for wrap_key in ("payload", "request", "request_payload", "body"):
        val = data.get(wrap_key)
        if isinstance(val, dict):
            return [val]
    if "model" in data or "response_format" in data or "input" in data:
        return [data]
    return [data]


def extract_pixel_dims(data: Any) -> tuple[int, int] | None:
    """Flexibly extract (width, height) pixels from dry-run JSON."""
    dim_keys = ("pixel_dimensions", "dimensions", "pixels", "resolution_px", "expected_pixels", "output_pixels", "size_px")
    candidates: list[Any] = []
    for k in dim_keys:
        candidates.extend(find_key_recursive(data, k))
    for c in candidates:
        if isinstance(c, dict):
            w = c.get("width") or c.get("w")
            h = c.get("height") or c.get("h")
            if isinstance(w, int) and isinstance(h, int):
                return (w, h)
        if isinstance(c, (list, tuple)) and len(c) == 2 and all(isinstance(x, int) for x in c):
            return (c[0], c[1])
        if isinstance(c, str):
            m = re.search(r"(\d{3,5})\s*[xX×]\s*(\d{3,5})", c)
            if m:
                return (int(m.group(1)), int(m.group(2)))
    # Fallback: check width/height sibling dict
    if isinstance(data, dict) and isinstance(data.get("width"), int) and isinstance(data.get("height"), int):
        return (data["width"], data["height"])
    # Last resort: parse any string containing WxH
    raw = json.dumps(data, ensure_ascii=False)
    m = re.search(r"\b(\d{3,5})\s*[xX×]\s*(\d{3,5})\b", raw)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    return None


def extract_cost_usd(data: Any, *, batch: bool = False) -> float | None:
    """Flexibly extract standard or batch USD estimate from dry-run JSON."""
    if batch:
        keys = (
            "batch_estimated_cost_usd", "estimated_batch_cost_usd", "batch_cost_usd",
            "total_batch_cost_usd", "total_batch_estimated_cost_usd",
        )
    else:
        keys = (
            "total_estimated_cost_usd", "total_cost_usd", "estimated_cost_usd",
            "standard_cost_usd", "estimated_standard_cost_usd", "cost_usd",
        )
    if isinstance(data, dict):
        for k in keys:
            v = data.get(k)
            if isinstance(v, (int, float)):
                return float(v)
        # Check nested summary/cost dicts
        for sub_k in ("cost", "estimate", "cost_estimate", "summary", "pricing"):
            sub = data.get(sub_k)
            if isinstance(sub, dict):
                if batch:
                    for bk in ("batch_usd", "batch_cost_usd", "batch", "batch_estimated_cost_usd"):
                        if isinstance(sub.get(bk), (int, float)):
                            return float(sub[bk])
                else:
                    for sk in ("total_usd", "standard_usd", "estimated_cost_usd", "standard", "total"):
                        if isinstance(sub.get(sk), (int, float)):
                            return float(sub[sk])
        # Sum per-job estimates if total is omitted
        for list_key in ("jobs", "slides", "items", "requests", "entries"):
            val = data.get(list_key)
            if isinstance(val, list) and val:
                vals = [extract_cost_usd(item, batch=batch) for item in val]
                if all(v is not None for v in vals):
                    return sum(v for v in vals if v is not None)
    return None


def normalize_generation_log(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [e for e in data if isinstance(e, dict)]
    if isinstance(data, dict):
        for k in ("entries", "items", "slides", "logs", "jobs"):
            if isinstance(data.get(k), list):
                return [e for e in data[k] if isinstance(e, dict)]
    raise AssertionError(f"Unrecognized generation-log.json structure: {type(data)}")


def parse_validate_json(data: Any) -> tuple[bool, list[Any], list[Any]]:
    """Return (passed_bool, errors_list, warnings_list) from validate_skill.py --json."""
    if not isinstance(data, dict):
        raise AssertionError(f"Expected JSON object from validate_skill.py --json, got {type(data)}")
    passed: bool | None = None
    for k in ("ok", "valid", "passed", "success"):
        if isinstance(data.get(k), bool):
            passed = data[k]
            break
    if passed is None and isinstance(data.get("status"), str):
        passed = data["status"].lower() in {"ok", "pass", "passed", "valid", "success"}
    errors: list[Any] = []
    for k in ("errors", "failures", "issues"):
        if isinstance(data.get(k), list):
            errors = data[k]
            break
    if not errors and isinstance(data.get("findings"), list):
        errors = [
            f for f in data["findings"]
            if not (isinstance(f, dict) and str(f.get("severity", f.get("level", ""))).lower() in {"warn", "warning", "info"})
        ]
    warnings: list[Any] = []
    for k in ("warnings", "notices"):
        if isinstance(data.get(k), list):
            warnings = data[k]
            break
    if passed is None:
        passed = len(errors) == 0
    return passed, errors, warnings


def extract_assemble_plan(data: Any) -> tuple[list[str], tuple[float, float] | None, list[str]]:
    """Return (slide_names_in_order, (width_in, height_in) | None, excluded_names)."""
    if not isinstance(data, dict):
        raise AssertionError(f"Expected dict from assemble_pptx.py --dry-run, got {type(data)}")
    raw_slides = data.get("slides") or data.get("images") or data.get("plan") or []
    slide_names: list[str] = []
    for item in raw_slides:
        if isinstance(item, str):
            slide_names.append(Path(item).name)
        elif isinstance(item, dict):
            p = item.get("path") or item.get("file") or item.get("image") or item.get("name") or ""
            slide_names.append(Path(str(p)).name)
    raw_excl = data.get("excluded") or data.get("skipped") or data.get("ignored") or []
    excl_names = [Path(str(x.get("path", x) if isinstance(x, dict) else x)).name for x in raw_excl]
    dims: tuple[float, float] | None = None
    for wk, hk in (("width_in", "height_in"), ("slide_width_in", "slide_height_in"), ("deck_width_in", "deck_height_in")):
        if isinstance(data.get(wk), (int, float)) and isinstance(data.get(hk), (int, float)):
            dims = (float(data[wk]), float(data[hk]))
            break
    if dims is None:
        for dk in ("dimensions_in", "slide_size_in", "deck_size_in", "size_in", "slide_size", "dimensions"):
            sub = data.get(dk)
            if isinstance(sub, dict):
                w = sub.get("width_in") or sub.get("width") or sub.get("w")
                h = sub.get("height_in") or sub.get("height") or sub.get("h")
                if isinstance(w, (int, float)) and isinstance(h, (int, float)):
                    dims = (float(w), float(h))
                    break
            elif isinstance(sub, (list, tuple)) and len(sub) == 2 and all(isinstance(x, (int, float)) for x in sub):
                dims = (float(sub[0]), float(sub[1]))
                break
    return slide_names, dims, excl_names


# ---------------------------------------------------------------------------
# Pure-stdlib OOXML .pptx & ZIP safety inspectors
# ---------------------------------------------------------------------------

_OOXML_NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}


def inspect_pptx(path: Path) -> dict[str, Any]:
    """Pure-stdlib OOXML PPTX inspector returning slide size, shapes, pics, texts, media SHA-256."""
    assert_file_exists(path, label="pptx")
    with zipfile.ZipFile(path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise AssertionError(f"Corrupt ZIP member in PPTX {path}: {bad}")
        names = set(zf.namelist())
        pres_xml = ET.fromstring(zf.read("ppt/presentation.xml"))
        sld_sz = pres_xml.find(".//p:sldSz", _OOXML_NS)
        if sld_sz is None:
            raise AssertionError(f"Missing <p:sldSz> in {path}")
        cx = int(sld_sz.attrib["cx"])
        cy = int(sld_sz.attrib["cy"])

        slide_members = sorted(
            (n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)", Path(n).stem).group(1)),  # type: ignore[union-attr]
        )
        slides_info: list[dict[str, Any]] = []
        for sm in slide_members:
            root = ET.fromstring(zf.read(sm))
            pics = root.findall(".//p:pic", _OOXML_NS)
            sps = root.findall(".//p:sp", _OOXML_NS)
            texts = [el.text for el in root.findall(".//a:t", _OOXML_NS) if el.text]
            frames = root.findall(".//p:graphicFrame", _OOXML_NS)
            pic_boxes: list[tuple[int, int, int, int]] = []
            for pic in pics:
                xfrm = pic.find(".//a:xfrm", _OOXML_NS)
                if xfrm is not None:
                    off = xfrm.find("a:off", _OOXML_NS)
                    ext = xfrm.find("a:ext", _OOXML_NS)
                    if off is not None and ext is not None:
                        pic_boxes.append((
                            int(off.attrib.get("x", 0)),
                            int(off.attrib.get("y", 0)),
                            int(ext.attrib.get("cx", 0)),
                            int(ext.attrib.get("cy", 0)),
                        ))
            slides_info.append({
                "name": sm,
                "pic_count": len(pics),
                "sp_count": len(sps),
                "text_runs": texts,
                "graphic_frame_count": len(frames),
                "pic_boxes": pic_boxes,
            })

        media: dict[str, str] = {}
        for m in sorted(names):
            if m.startswith("ppt/media/") and not m.endswith("/"):
                media[m] = sha256_bytes(zf.read(m))

    return {
        "slide_size_emu": (cx, cy),
        "slide_size_in": (cx / 914400.0, cy / 914400.0),
        "slides": slides_info,
        "media": media,
    }


def inspect_zip_safety(zip_path: Path) -> dict[str, Any]:
    """Inspect a ZIP archive for integrity, traversal, symlinks, dotfiles, and disallowed exts."""
    assert_file_exists(zip_path, label="zip")
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad_member = zf.testzip()
        infos = zf.infolist()
    names = [i.filename for i in infos]
    files = [i for i in infos if not i.is_dir()]
    total_uncompressed = sum(i.file_size for i in files)
    traversal = [n for n in names if n.startswith("/") or n.startswith("\\") or ".." in Path(n).parts or (len(n) >= 2 and n[1] == ":")]
    symlinks = [i.filename for i in infos if ((i.external_attr >> 16) & 0o170000) == 0o120000]
    junk = [
        n for n in names
        if "__pycache__" in Path(n).parts
        or Path(n).suffix.lower() in {".pyc", ".pyo"}
        or Path(n).name in {".DS_Store", ".env", "Makefile"}
        or ".git" in Path(n).parts
    ]
    nested_zips = [i.filename for i in files if Path(i.filename).suffix.lower() == ".zip"]
    disallowed_ext_files = [
        i.filename for i in files
        if Path(i.filename).suffix.lower() in GEMINI_APPS_DISALLOWED_EXTS
    ]
    return {
        "bad_member": bad_member,
        "size_bytes": zip_path.stat().st_size,
        "total_uncompressed": total_uncompressed,
        "names": names,
        "file_names": [i.filename for i in files],
        "has_root_skill_md": "SKILL.md" in names,
        "traversal": traversal,
        "symlinks": symlinks,
        "junk": junk,
        "nested_zips": nested_zips,
        "disallowed_ext_files": disallowed_ext_files,
    }


# ---------------------------------------------------------------------------
# Subprocess-isolated fake google.genai SDK builder (ZERO static files in tests/)
# ---------------------------------------------------------------------------

_FAKE_GOOGLE_INIT = "from pkgutil import extend_path\n__path__ = extend_path(__path__, __name__)\n"

_FAKE_GENAI_INIT = '''"""Ephemeral fake google.genai SDK strictly for isolated subprocess tests."""
__version__ = "3.12.0"

from . import errors, types
from .client import Client

__all__ = ["Client", "errors", "types", "__version__"]
'''

_FAKE_GENAI_ERRORS = '''"""Minimal APIError/ClientError/ServerError matching google.genai.errors shape."""


class APIError(Exception):
    def __init__(self, code=500, message="API error", status="INTERNAL", response_json=None, details=None):
        self.code = code
        self.status_code = code
        self.status = status
        self.message = message
        self.response_json = response_json if response_json is not None else {}
        self.details = details
        label = f"{code} {status}" if (code is not None or status) else "APIError"
        super().__init__(f"{label}: {message}")


class ClientError(APIError):
    pass


class ServerError(APIError):
    pass
'''

_FAKE_GENAI_TYPES = '''"""Minimal google.genai.types subset."""


class HttpOptions:
    def __init__(self, api_version=None, timeout=None, headers=None, base_url=None, **kwargs):
        self.api_version = api_version
        self.timeout = timeout
        self.headers = headers
        self.base_url = base_url
        for k, v in kwargs.items():
            setattr(self, k, v)

    def model_dump(self):
        return {k: v for k, v in self.__dict__.items() if v is not None}
'''

_FAKE_GENAI_CLIENT = '''"""Ephemeral fake google.genai.Client executing queued JSON scenarios."""

import hashlib
import json
import os

from .errors import ClientError, ServerError


def _append_trace(record):
    trace_path = os.environ.get("FAKE_GENAI_TRACE")
    if not trace_path:
        return
    with open(trace_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\\n")


def _hash12(value):
    if not value:
        return None
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]


def _sanitize(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "data" and isinstance(v, str) and len(v) > 200:
                out[k] = {"_redacted_b64_len": len(v), "sha256_12": _hash12(v)}
            else:
                out[k] = _sanitize(v)
        return out
    if isinstance(obj, list):
        return [_sanitize(x) for x in obj]
    if hasattr(obj, "model_dump"):
        return _sanitize(obj.model_dump())
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return repr(obj)


class _Obj:
    def __init__(self, data):
        for k, v in data.items():
            setattr(self, k, _wrap(v))

    def model_dump(self):
        return _unwrap(self)

    def __repr__(self):
        return f"_Obj({self.__dict__!r})"


def _wrap(v):
    if isinstance(v, dict):
        return _Obj(v)
    if isinstance(v, list):
        return [_wrap(x) for x in v]
    return v


def _unwrap(v):
    if isinstance(v, _Obj):
        return {k: _unwrap(val) for k, val in v.__dict__.items()}
    if isinstance(v, list):
        return [_unwrap(x) for x in v]
    return v


def _load_next_scenario():
    scenario_path = os.environ.get("FAKE_GENAI_SCENARIO")
    if not scenario_path or not os.path.exists(scenario_path):
        raise RuntimeError("FAKE_GENAI_SCENARIO not configured")
    state_path = scenario_path + ".idx"
    with open(scenario_path, "r", encoding="utf-8") as f:
        items = json.load(f)
    idx = 0
    if os.path.exists(state_path):
        with open(state_path, "r", encoding="utf-8") as sf:
            idx = int(sf.read().strip() or "0")
    if idx >= len(items):
        raise RuntimeError(f"Fake genai scenario queue exhausted at index {idx} (len={len(items)})")
    with open(state_path, "w", encoding="utf-8") as sf:
        sf.write(str(idx + 1))
    return items[idx]


class _Interactions:
    def __init__(self, client):
        self._client = client

    def create(self, **kwargs):
        _append_trace({"event": "interactions.create", "kwargs": _sanitize(kwargs)})
        item = _load_next_scenario()
        if "error" in item:
            err = item["error"]
            code = int(err.get("code", 500))
            status = str(err.get("status", "INTERNAL"))
            message = str(err.get("message", "Simulated API error"))
            response_json = err.get("response_json")
            details = err.get("details")
            omit_top_code = bool(err.get("omit_top_code", False))
            exc_cls = ClientError if 400 <= code < 500 else ServerError
            if omit_top_code:
                raise exc_cls(
                    code=None,
                    message=message,
                    status=None,
                    response_json=response_json,
                    details=details,
                )
            raise exc_cls(
                code=code,
                message=message,
                status=status,
                response_json=response_json,
                details=details,
            )
        if "raise" in item:
            r = item["raise"]
            exc_type = r.get("type", "RuntimeError")
            msg = r.get("message", "Simulated runtime crash")
            cls = {"RuntimeError": RuntimeError, "TimeoutError": TimeoutError, "ConnectionError": ConnectionError}.get(exc_type, RuntimeError)
            raise cls(msg)
        return _wrap(item)


class Client:
    def __init__(self, api_key=None, enterprise=False, vertexai=False, project=None, location=None, http_options=None, **kwargs):
        env_google = os.environ.get("GOOGLE_API_KEY")
        env_gemini = os.environ.get("GEMINI_API_KEY")
        is_enterprise = bool(enterprise or vertexai)
        if is_enterprise:
            key_source = "enterprise_adc"
            key_hash = None
        elif api_key:
            key_source = "arg"
            key_hash = _hash12(api_key)
        elif env_google:
            key_source = "GOOGLE_API_KEY"
            key_hash = _hash12(env_google)
        elif env_gemini:
            key_source = "GEMINI_API_KEY"
            key_hash = _hash12(env_gemini)
        else:
            key_source = "none"
            key_hash = None

        api_version = None
        timeout = None
        if isinstance(http_options, dict):
            api_version = http_options.get("api_version")
            timeout = http_options.get("timeout")
        elif http_options is not None:
            api_version = getattr(http_options, "api_version", None)
            timeout = getattr(http_options, "timeout", None)

        self.enterprise = enterprise
        self.vertexai = vertexai
        self.project = project
        self.location = location
        self.http_options = http_options
        self.interactions = _Interactions(self)

        _append_trace({
            "event": "client_init",
            "enterprise": enterprise,
            "vertexai": vertexai,
            "project": project,
            "location": location,
            "api_version": api_version,
            "timeout": timeout,
            "api_key_source": key_source,
            "api_key_sha256_12": key_hash,
            "env_has_google_key": bool(env_google),
            "env_has_gemini_key": bool(env_gemini),
            "extra_keys": sorted(kwargs.keys()),
        })
'''

_FAST_SLEEP_SITECUSTOMIZE = '''"""Opt-in fast-sleep recorder strictly inside ephemeral temp PYTHONPATH."""
import json
import os
import time

_orig_sleep = time.sleep


def _recorded_sleep(seconds):
    trace_path = os.environ.get("FAKE_GENAI_TRACE")
    if trace_path:
        with open(trace_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"event": "sleep", "seconds": float(seconds)}) + "\\n")
    return None


time.sleep = _recorded_sleep
'''


def create_fake_genai_env(
    tmp_dir: Path,
    scenarios: list[dict[str, Any]],
    *,
    fast_sleep: bool = False,
) -> tuple[Path, Path, dict[str, str]]:
    """Build ephemeral fake google.genai package + scenario/trace files inside tmp_dir.

    Returns (fake_sdk_dir, trace_path, env_extra).
    """
    sdk_dir = tmp_dir / "fake_sdk"
    genai_dir = sdk_dir / "google" / "genai"
    genai_dir.mkdir(parents=True, exist_ok=True)
    (sdk_dir / "google" / "__init__.py").write_text(_FAKE_GOOGLE_INIT, encoding="utf-8")
    (genai_dir / "__init__.py").write_text(_FAKE_GENAI_INIT, encoding="utf-8")
    (genai_dir / "errors.py").write_text(_FAKE_GENAI_ERRORS, encoding="utf-8")
    (genai_dir / "types.py").write_text(_FAKE_GENAI_TYPES, encoding="utf-8")
    (genai_dir / "client.py").write_text(_FAKE_GENAI_CLIENT, encoding="utf-8")
    if fast_sleep:
        (sdk_dir / "sitecustomize.py").write_text(_FAST_SLEEP_SITECUSTOMIZE, encoding="utf-8")

    scenario_path = tmp_dir / "scenario.json"
    scenario_path.write_text(json.dumps(scenarios, ensure_ascii=False), encoding="utf-8")
    trace_path = tmp_dir / "trace.jsonl"
    env_extra = {
        "FAKE_GENAI_SCENARIO": str(scenario_path),
        "FAKE_GENAI_TRACE": str(trace_path),
    }
    return sdk_dir, trace_path, env_extra


def read_trace(trace_path: Path) -> list[dict[str, Any]]:
    if not trace_path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def make_image_step_response(
    interaction_id: str,
    images: list[tuple[str, bytes]],
    *,
    output_image_last_only: bool = True,
    texts: list[str] | None = None,
    search_suggestions: str | None = None,
) -> dict[str, Any]:
    """Build a realistic Interactions API v1beta steps[] scenario dict."""
    import base64

    content: list[dict[str, Any]] = []
    for t in (texts or []):
        content.append({"type": "text", "text": t})
    image_blocks: list[dict[str, Any]] = []
    for mime_type, raw_bytes in images:
        block = {
            "type": "image",
            "mime_type": mime_type,
            "data": base64.b64encode(raw_bytes).decode("ascii"),
        }
        content.append(block)
        image_blocks.append(block)
    steps: list[dict[str, Any]] = []
    if search_suggestions is not None:
        # Per Interactions API v1beta steps[] contract, google_search_result is a top-level step.
        steps.append({
            "type": "google_search_result",
            "search_suggestions": search_suggestions,
        })
    steps.append({"type": "model_output", "content": content})
    return {
        "id": interaction_id,
        "steps": steps,
        "output_image": image_blocks[-1] if (output_image_last_only and image_blocks) else None,
        "output_text": (texts[-1] if texts else None),
    }
