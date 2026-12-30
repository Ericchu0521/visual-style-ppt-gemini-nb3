#!/usr/bin/env python3
"""Generate presentation slide images using gemini-nano-banana-3 (Interactions API v1beta).

Supports:
  - Google AI Developer API (Interactions API v1beta, paid GEMINI_API_KEY)
  - Gemini Platform / Vertex AI (--enterprise --project ID --location global, v1beta1)
  - Offline validation, payload preview, and pricing estimation via --dry-run (stdlib only)

Exit codes:
  0  Success (including --dry-run)
  1  Runtime / API / dependency error
  2  Usage / client-side validation error
  3  Authentication / missing API key / permission error
"""

from __future__ import annotations

import argparse
import base64
import binascii
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import email.utils
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import re
import struct
import sys
import tempfile
import time
from typing import Any
import zlib

# ---------------------------------------------------------------------------
# Frozen contract constants (PROJECT.md Interface Contract #3)
# ---------------------------------------------------------------------------

DEFAULT_MODEL = "gemini-nano-banana-3"

ALLOWED_ASPECT_RATIOS: tuple[str, ...] = (
    "1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1",
    "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9",
)
ALLOWED_IMAGE_SIZES: tuple[str, ...] = ("1K", "2K", "4K", "8K")
ALLOWED_MIME_TYPES: tuple[str, ...] = ("image/png", "image/jpeg")
ALLOWED_BACKGROUNDS: tuple[str, ...] = ("auto", "opaque", "transparent")
ALLOWED_THINKING_LEVELS: tuple[str, ...] = ("minimal", "medium", "high")
ALLOWED_TASKS: tuple[str, ...] = ("upscale", "svg_layering")
ALLOWED_SEARCH_TYPES: tuple[str, ...] = ("web_search", "image_search")
ALLOWED_INPUT_MIMES: frozenset[str] = frozenset({
    "image/png", "image/jpeg", "image/webp", "image/heic", "image/heif",
})

# Blocklist retained for explicit validation and contract introspection.
DEPRECATED_OR_INVALID_MODELS: frozenset[str] = frozenset({
    "nano-banan-3",
    "nano-banana-3",
    "gemini-nano-banana-3-layers",
    "gemini-nano-banana-3-transparent",
    "gemini-2.5-flash-image",
    "gemini-2.5-flash-image-preview",
    "gemini-3.1-flash-image-preview",
    "gemini-3-pro-image-preview",
    "gemini-2.0-flash-preview-image-generation",
    "imagen-4.0-generate-001",
    "imagen-4.0-ultra-generate-001",
    "imagen-4.0-fast-generate-001",
    "imagen-4.0-generate-preview-06-06",
    "imagen-4.0-ultra-generate-preview-06-06",
    "imagen-3.0-generate-002",
})

# Active legacy GA siblings allowed ONLY when --allow-legacy-model is explicitly set.
LEGACY_GA_MODELS: dict[str, str] = {
    "gemini-nano-banana-2.1": (
        "Legacy/sibling GA model selected (no alpha, layers, 8K, SVG layering, "
        "hard masks, or upscale). Recommended default is 'gemini-nano-banana-3'."
    ),
    "gemini-3-pro-image": (
        "Legacy GA model selected (4x token rate of NB3: ~4x at 1K, ~2.66x at 2K, ~2.12x at 4K: $120/1M img tokens; "
        "no video input or Image Search). Recommended default is 'gemini-nano-banana-3'."
    ),
    "gemini-3.1-flash-lite-image": (
        "Legacy GA model selected (1K only; not optimized for multi-ref/multi-turn; "
        "no Search grounding). Recommended default is 'gemini-nano-banana-3'."
    ),
    "gemini-3.1-flash-image": (
        "DEPRECATED Oct 6, 2026 (2x token rate of NB3: ~2x at 1K/2K, ~1.33x at 4K; $60/1M img tokens). "
        "Migrate to 'gemini-nano-banana-3'."
    ),
    "gemini-2.5-flash-image": (
        "LEGACY model scheduled for SHUTDOWN on March 15, 2027 (1K only, $0.039/img, "
        "no thinking config). Migrate to 'gemini-nano-banana-3'."
    ),
}

# Exact 14 x 4 output pixel matrix for gemini-nano-banana-3 (literal table; do not derive 2K from 2*1K).
EXACT_PIXELS: dict[str, dict[str, tuple[int, int]]] = {
    "1:1":  {"1K": (1024, 1024), "2K": (2048, 2048), "4K": (4096, 4096),  "8K": (8192, 8192)},
    "1:4":  {"1K": (512, 2048),  "2K": (1024, 4096), "4K": (2048, 8192),  "8K": (4096, 16384)},
    "1:8":  {"1K": (352, 2816),  "2K": (704, 5632),  "4K": (1408, 11264), "8K": (2816, 22528)},
    "2:3":  {"1K": (832, 1248),  "2K": (1664, 2496), "4K": (3328, 4992),  "8K": (6656, 9984)},
    "3:2":  {"1K": (1248, 832),  "2K": (2496, 1664), "4K": (4992, 3328),  "8K": (9984, 6656)},
    "3:4":  {"1K": (864, 1152),  "2K": (1752, 2336), "4K": (3504, 4672),  "8K": (7008, 9344)},
    "4:1":  {"1K": (2048, 512),  "2K": (4096, 1024), "4K": (8192, 2048),  "8K": (16384, 4096)},
    "4:3":  {"1K": (1152, 864),  "2K": (2336, 1752), "4K": (4672, 3504),  "8K": (9344, 7008)},
    "4:5":  {"1K": (895, 1120),  "2K": (1817, 2272), "4K": (3634, 4544),  "8K": (7268, 9088)},
    "5:4":  {"1K": (1120, 895),  "2K": (2272, 1817), "4K": (4544, 3634),  "8K": (9088, 7268)},
    "8:1":  {"1K": (2816, 352),  "2K": (5632, 704),  "4K": (11264, 1408), "8K": (22528, 2816)},
    "9:16": {"1K": (756, 1344),  "2K": (1530, 2720), "4K": (3060, 5440),  "8K": (6120, 10880)},
    "16:9": {"1K": (1344, 756),  "2K": (2720, 1530), "4K": (5440, 3060),  "8K": (10880, 6120)},
    "21:9": {"1K": (1493, 640),  "2K": (3061, 1312), "4K": (6122, 2624),  "8K": (12244, 5248)},
}

# Exact Decimal-consistent pricing ($30.00 / 1M image output tokens; Batch = 50% off).
IMAGE_OUTPUT_RATE_USD_PER_1M = Decimal("30.00")
INPUT_TEXT_RATE_USD_PER_1M = Decimal("1.50")
OUTPUT_TEXT_THINKING_RATE_USD_PER_1M = Decimal("7.50")
BATCH_DISCOUNT = Decimal("0.50")
ONE_MILLION = Decimal("1000000")

_TOKEN_COUNTS: dict[str, tuple[int, str]] = {
    "1K": (1120, "$0.0336"),
    "2K": (1680, "$0.0504"),
    "4K": (3780, "$0.113 (rounded from $0.1134)"),
    "8K": (11340, "$0.3402"),
}


def _compute_tier_pricing(tokens: int, doc_display: str) -> dict[str, int | float | str]:
    std = (Decimal(tokens) * IMAGE_OUTPUT_RATE_USD_PER_1M) / ONE_MILLION
    batch = std * BATCH_DISCOUNT
    return {
        "tokens": tokens,
        "standard_usd": float(std.quantize(Decimal("0.000001"))),
        "batch_usd": float(batch.quantize(Decimal("0.000001"))),
        "doc_display": doc_display,
    }


TOKEN_PRICING: dict[str, dict[str, int | float | str]] = {
    tier: _compute_tier_pricing(tokens, display)
    for tier, (tokens, display) in _TOKEN_COUNTS.items()
}

# Parameters forbidden anywhere in an Interactions API NB3 payload.
FORBIDDEN_PAYLOAD_KEYS: frozenset[str] = frozenset({
    "negative_prompt", "negativePrompt",
    "seed",
    "temperature",
    "top_p", "topP",
    "top_k", "topK",
    "max_output_tokens", "maxOutputTokens",
    "logprobs", "responseLogprobs",
    "responseSchema", "responseJsonSchema",
    "candidateCount",
    # Legacy / Imagen migration traps
    "response_mime_type",
    "number_of_images",
    "guidance_scale",
    "addWatermark",
    "safetyFilterLevel",
})

BUILT_IN_DEFAULTS: dict[str, Any] = {
    "model": DEFAULT_MODEL,
    "allow_legacy_model": False,
    "aspect_ratio": "16:9",
    "image_size": "2K",
    "mime_type": "image/png",
    "background": "opaque",
    "thinking_level": "medium",
    "search": False,
    "no_store": False,
}

MAX_REFS = 14
DEV_INLINE_WARN_BYTES = 14 * 1024 * 1024
DEV_INLINE_HARD_BYTES = 20 * 1024 * 1024
ENT_INLINE_WARN_BYTES = 190 * 1024 * 1024
ENT_INLINE_HARD_BYTES = 256 * 1024 * 1024
UPSCALE_8K_MIN_AREA = 3_800_000  # Distinguishes all NB3 1K (<=1.05M) / HD (2.07M) from 2K (>=3.96M).
UPSCALE_MAX_AREA = 67_108_864
MASK_BASE_MAX_AREA = 4_194_304
MIN_TIMEOUT_MS = 1000
DEFAULT_TIMEOUT_MS = 300_000
DEFAULT_MAX_RETRIES = 3
CLEAN_ALPHA_THRESHOLD = 16
RETRYABLE_HTTP_CODES: frozenset[int] = frozenset({408, 429, 500, 503, 504})
NON_RETRYABLE_ERROR_CODES: frozenset[str] = frozenset({
    "safety", "prohibited_content", "blocklist", "recitation",
})

MANIFEST_ALLOWED_TOP_KEYS: frozenset[str] = frozenset({"defaults", "slides"})
MANIFEST_ALLOWED_JOB_KEYS: frozenset[str] = frozenset({
    "slide_id", "id", "prompt", "prompt_file", "out",
    "model", "allow_legacy_model",
    "aspect_ratio", "image_size", "mime_type", "background", "thinking_level",
    "task", "refs", "base_image", "mask",
    "previous_interaction_id", "search", "search_types", "no_store",
})
MANIFEST_ALLOWED_DEFAULT_KEYS: frozenset[str] = MANIFEST_ALLOWED_JOB_KEYS - {
    "slide_id", "id", "prompt", "prompt_file", "out", "base_image", "mask",
}

_DATA_URI_RE = re.compile(r"^data:[^;]+;base64,", re.IGNORECASE)
_SECRET_HEADER_RE = re.compile(r"(?i)(x-goog-api-key|authorization)\s*[:=]\s*\S+")
_SECRET_QUERY_RE = re.compile(r"([?&]key=)[^&\s\"']+", re.IGNORECASE)
_SECRET_AIZA_RE = re.compile(r"AIza[A-Za-z0-9_-]{20,}")
_SECRET_AQ_RE = re.compile(r"AQ\.[A-Za-z0-9_-]{20,}")
_BAD_ID_RE = re.compile(r"[/\\\x00]|\.\.")
_SAFE_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ADAM7_PASSES: tuple[tuple[int, int, int, int], ...] = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)

# ---------------------------------------------------------------------------
# Exceptions & dataclasses
# ---------------------------------------------------------------------------


class ScriptError(Exception):
    exit_code: int = 1

    def __init__(self, message: str, exit_code: int | None = None) -> None:
        super().__init__(message)
        if exit_code is not None:
            self.exit_code = exit_code


class ValidationError(ScriptError):
    exit_code = 2


class AuthError(ScriptError):
    exit_code = 3


class RuntimeAPIError(ScriptError):
    exit_code = 1


@dataclass
class ImageAsset:
    path: Path
    data: bytes
    mime_type: str
    width: int | None = None
    height: int | None = None
    raw_format: str | None = None
    raw_mode: str | None = None
    raw_bands: tuple[str, ...] = ()
    raw_has_trns: bool = False
    has_alpha: bool = False
    alpha_min: int | None = None
    alpha_max: int | None = None
    mask_nonzero: int | None = None
    mask_editable: int | None = None
    mask_has_gray: bool = False
    pillow_used: bool = False

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()

    def to_b64(self) -> str:
        return base64.b64encode(self.data).decode("ascii")


@dataclass
class PreparedJob:
    slide_id: str
    out_path: Path
    model: str
    allow_legacy_model: bool
    aspect_ratio: str | None
    explicit_aspect_ratio: bool
    image_size: str
    mime_type: str | None
    explicit_mime_type: bool
    background: str | None
    explicit_background: bool
    thinking_level: str | None
    explicit_thinking_level: bool
    task: str | None
    prompt: str | None
    refs: list[ImageAsset] = field(default_factory=list)
    base_image: ImageAsset | None = None
    mask: ImageAsset | None = None
    previous_interaction_id: str | None = None
    search: bool = False
    search_types: list[str] = field(default_factory=list)
    no_store: bool = False
    enterprise: bool = False
    project: str | None = None
    location: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    expected_pixels: tuple[int, int] | None = None
    estimated_cost_usd: float | None = None
    batch_estimated_cost_usd: float | None = None
    warnings: list[str] = field(default_factory=list)
    pricing_notes: list[str] = field(default_factory=list)
    raw_inline_bytes: int = 0
    estimated_b64_bytes: int = 0
    sidecar_stem: str | None = None


# ---------------------------------------------------------------------------
# Helpers: object access, secret redaction, atomic writes, MIME sniffing
# ---------------------------------------------------------------------------


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _redact_secrets(text: str) -> str:
    result = text
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_ACCESS_TOKEN"):
        val = os.environ.get(env_name, "")
        if len(val) >= 8 and val in result:
            result = result.replace(val, "[REDACTED]")
    result = _SECRET_HEADER_RE.sub(r"\1: [REDACTED]", result)
    result = _SECRET_QUERY_RE.sub(r"\1[REDACTED]", result)
    result = _SECRET_AIZA_RE.sub("[REDACTED]", result)
    result = _SECRET_AQ_RE.sub("[REDACTED]", result)
    return result


def _warn(msg: str) -> None:
    print(f"WARNING: {_redact_secrets(msg)}", file=sys.stderr)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, obj: Any) -> None:
    encoded = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode(
        "utf-8", errors="backslashreplace"
    )
    atomic_write_bytes(path, encoded)


def _assert_no_forbidden_keys(obj: Any, path: str = "payload") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_PAYLOAD_KEYS:
                raise RuntimeAPIError(
                    f"Internal guard blocked forbidden payload key '{k}' at {path}.{k}"
                )
            _assert_no_forbidden_keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_no_forbidden_keys(item, f"{path}[{idx}]")


def _sniff_input_mime(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12].lower()
        if brand in {b"heic", b"heix", b"hevc", b"hevx"}:
            return "image/heic"
        if brand in {b"mif1", b"msf1", b"heif"}:
            return "image/heif"
    return None


def _sniff_output_mime(data: bytes) -> str | None:
    in_mime = _sniff_input_mime(data)
    if in_mime in {"image/png", "image/jpeg"}:
        return in_mime
    head = data[:512].lstrip()
    head_low = head.lower()
    if head_low.startswith(b"<svg") or (head_low.startswith(b"<?xml") and b"<svg" in head_low):
        return "image/svg+xml"
    return None


def _parse_png_header_stdlib(data: bytes) -> tuple[int, int, bool] | None:
    """Fallback PNG IHDR + tRNS inspection when Pillow is unavailable."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33:
        return None
    if data[12:16] != b"IHDR":
        return None
    width, height = struct.unpack(">II", data[16:24])
    color_type = data[25]
    has_alpha = color_type in (4, 6)
    if color_type in (0, 2, 3):
        pos = 8
        while pos + 12 <= len(data):
            length = struct.unpack(">I", data[pos : pos + 4])[0]
            ctype = data[pos + 4 : pos + 8]
            if ctype == b"tRNS":
                has_alpha = True
                break
            if ctype == b"IEND":
                break
            pos += 12 + length
        else:
            # Fail-safe: truncated/corrupt chunk header or length before IEND.
            has_alpha = True
    return width, height, has_alpha


def _unfilter_png_rows(raw: bytes, offset: int, width: int, height: int, bpp: int) -> tuple[list[bytearray], int]:
    row_bytes = width * bpp
    prev = bytearray(row_bytes)
    rows: list[bytearray] = []
    for _ in range(height):
        flt = raw[offset]
        offset += 1
        cur = bytearray(raw[offset : offset + row_bytes])
        offset += row_bytes
        if flt == 0:
            pass
        elif flt == 1:
            for i in range(bpp, row_bytes):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif flt == 2:
            for i in range(row_bytes):
                cur[i] = (cur[i] + prev[i]) & 0xFF
        elif flt == 3:
            for i in range(row_bytes):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif flt == 4:
            for i in range(row_bytes):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa = abs(p - a)
                pb = abs(p - b)
                pc = abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 0xFF
        else:
            raise ValueError(f"Unsupported PNG filter type: {flt}")
        rows.append(cur)
        prev = cur
    return rows, offset


def _inspect_png_16bit_trns_alpha(data: bytes) -> tuple[int, int, str | None] | None:
    """Exact stdlib tRNS alpha range for 16-bit grayscale (color_type=0) or RGB (color_type=2) PNGs.

    Returns (alpha_min, alpha_max, warning_or_none), or None if not a 16-bit gray/RGB PNG with tRNS.
    Avoids Pillow's 8-bit truncation bug when converting I;16/RGB16 tRNS to RGBA.
    """
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33 or data[12:16] != b"IHDR":
        return None
    width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack(">IIBBBBB", data[16:29])
    if bit_depth != 16 or color_type not in (0, 2):
        return None

    expected_trns_len = 2 if color_type == 0 else 6
    trns_bytes: bytes | None = None
    idat_parts: list[bytes] = []
    seen_idat = False
    saw_iend = False
    pos = 8

    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        if pos + 12 + length > len(data):
            return (0, 255, "Truncated 16-bit PNG chunk payload; conservatively treating tRNS as translucent.")
        cdata = data[pos + 8 : pos + 8 + length]
        if ctype == b"tRNS":
            if seen_idat:
                return (0, 255, "16-bit PNG tRNS chunk appears after IDAT; conservatively treating as translucent.")
            if trns_bytes is not None:
                return (0, 255, "16-bit PNG contains duplicate tRNS chunks; conservatively treating as translucent.")
            if length != expected_trns_len:
                return (0, 255, f"16-bit PNG has invalid tRNS length {length} (expected {expected_trns_len}); conservatively treating as translucent.")
            trns_bytes = cdata
        elif ctype == b"IDAT":
            seen_idat = True
            if trns_bytes is not None:
                idat_parts.append(cdata)
        elif ctype == b"IEND":
            saw_iend = True
            break
        pos += 12 + length

    if trns_bytes is None:
        return None
    if not saw_iend:
        return (0, 255, "Truncated 16-bit PNG missing IEND; conservatively treating tRNS as translucent.")
    if comp != 0 or flt != 0 or interlace not in (0, 1) or width == 0 or height == 0:
        return (0, 255, "Unsupported or invalid 16-bit PNG header; conservatively treating tRNS as translucent.")

    bpp = expected_trns_len
    if interlace == 0:
        expected_len = height * (1 + width * bpp)
    else:
        expected_len = 0
        for x0, y0, dx, dy in _ADAM7_PASSES:
            pw = (width - x0 + dx - 1) // dx if width > x0 else 0
            ph = (height - y0 + dy - 1) // dy if height > y0 else 0
            if pw > 0 and ph > 0:
                expected_len += ph * (1 + pw * bpp)
    if expected_len > 256 * 1024 * 1024:
        return (0, 255, "16-bit PNG exceeds stdlib scan limit; conservatively treating tRNS as translucent.")

    try:
        dobj = zlib.decompressobj()
        raw = dobj.decompress(b"".join(idat_parts), expected_len + 1) + dobj.flush()
    except zlib.error:
        return (0, 255, "Failed to decompress 16-bit PNG IDAT; conservatively treating tRNS as translucent.")
    if dobj.unconsumed_tail or not dobj.eof or len(raw) != expected_len:
        return (0, 255, "Corrupt or length-mismatched 16-bit PNG IDAT; conservatively treating tRNS as translucent.")

    saw_transparent = False
    saw_opaque = False
    offset = 0

    def _scan_rows(rows: list[bytearray], col_count: int) -> None:
        nonlocal saw_transparent, saw_opaque
        for row in rows:
            mv = memoryview(row)
            for col in range(col_count):
                src = col * bpp
                if mv[src : src + bpp].tobytes() == trns_bytes:
                    saw_transparent = True
                else:
                    saw_opaque = True
                if saw_transparent and saw_opaque:
                    return

    try:
        if interlace == 0:
            rows, offset = _unfilter_png_rows(raw, offset, width, height, bpp)
            _scan_rows(rows, width)
        else:
            for x0, y0, dx, dy in _ADAM7_PASSES:
                pw = (width - x0 + dx - 1) // dx if width > x0 else 0
                ph = (height - y0 + dy - 1) // dy if height > y0 else 0
                if pw <= 0 or ph <= 0:
                    continue
                rows, offset = _unfilter_png_rows(raw, offset, pw, ph, bpp)
                _scan_rows(rows, pw)
                if saw_transparent and saw_opaque:
                    break
    except ValueError:
        return (0, 255, "Invalid PNG filter in 16-bit image; conservatively treating tRNS as translucent.")

    a_min = 0 if saw_transparent else 255
    a_max = 255 if saw_opaque else 0
    return (a_min, a_max, None)


def _try_import_pil() -> tuple[Any, Any] | None:
    try:
        from PIL import Image, ImageOps
        return Image, ImageOps
    except ImportError:
        return None


def _load_image_asset(
    path: Path,
    *,
    role: str,
    warnings: list[str],
    inspect_mask: bool = False,
) -> ImageAsset:
    if not path.exists():
        raise ValidationError(f"{role} image not found: {path}")
    if not path.is_file():
        raise ValidationError(f"{role} path is not a regular file: {path}")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ValidationError(f"Failed to read {role} image {path}: {exc}") from exc
    if not data:
        raise ValidationError(f"{role} image is empty (0 bytes): {path}")

    mime = _sniff_input_mime(data)
    if mime is None or mime not in ALLOWED_INPUT_MIMES:
        raise ValidationError(
            f"{role} image {path} has unsupported or unrecognized image content "
            f"(magic-byte sniff failed; allowed: PNG, JPEG, WebP, HEIC, HEIF)."
        )

    if inspect_mask and mime != "image/png":
        raise ValidationError(
            f"Hard mask must be a lossless PNG image (detected {mime} in {path})."
        )

    asset = ImageAsset(path=path, data=data, mime_type=mime)

    pil = _try_import_pil()
    if pil is None:
        if mime == "image/png":
            parsed = _parse_png_header_stdlib(data)
            if parsed is not None:
                asset.width, asset.height, asset.has_alpha = parsed
                asset.raw_format = "PNG"
            png16 = _inspect_png_16bit_trns_alpha(data)
            if png16 is not None:
                asset.raw_has_trns = True
                asset.has_alpha = True
                asset.alpha_min, asset.alpha_max, png16_warn = png16
                if png16_warn:
                    warnings.append(f"{path.name}: {png16_warn}")
        warnings.append(
            f"Pillow is not installed; skipping full EXIF/pixel inspection for {role} ({path.name})."
        )
        return asset

    Image, ImageOps = pil
    try:
        with Image.open(io.BytesIO(data)) as img:
            # CRITICAL (Pillow 13.0.0): capture format/mode/bands/transparency BEFORE exif_transpose!
            asset.raw_format = (img.format or "").upper() or None
            asset.raw_mode = img.mode
            asset.raw_bands = tuple(img.getbands())
            asset.raw_has_trns = "transparency" in img.info
            png16 = _inspect_png_16bit_trns_alpha(data) if mime == "image/png" else None
            if png16 is not None:
                asset.raw_has_trns = True
            has_alpha = (
                "A" in asset.raw_bands
                or asset.raw_mode in ("RGBA", "LA", "PA", "RGBa", "La")
                or asset.raw_has_trns
            )
            asset.has_alpha = has_alpha
            trns_val = img.info.get("transparency")
            oriented = ImageOps.exif_transpose(img)
            if asset.raw_has_trns and "transparency" not in oriented.info and trns_val is not None:
                oriented.info["transparency"] = trns_val
            asset.width, asset.height = oriented.size
            asset.pillow_used = True

            if has_alpha:
                if png16 is not None:
                    asset.alpha_min, asset.alpha_max, png16_warn = png16
                    if png16_warn:
                        warnings.append(f"{path.name}: {png16_warn}")
                else:
                    alpha_ch = oriented.convert("RGBA").getchannel("A")
                    a_min, a_max = alpha_ch.getextrema()
                    asset.alpha_min, asset.alpha_max = int(a_min), int(a_max)

            if inspect_mask:
                gray = oriented.convert("L")
                hist = gray.histogram()
                asset.mask_nonzero = sum(hist[1:])
                asset.mask_editable = sum(hist[128:])
                asset.mask_has_gray = any(hist[v] > 0 for v in range(1, 255))
    except Exception as exc:
        if mime in {"image/heic", "image/heif"}:
            warnings.append(
                f"Pillow cannot decode {mime} ({path.name}) without a HEIF plugin; "
                f"skipping dimension/alpha checks ({exc})."
            )
            return asset
        raise ValidationError(f"Failed to decode {role} image {path}: {exc}") from exc

    return asset


# ---------------------------------------------------------------------------
# Model & parameter validation
# ---------------------------------------------------------------------------


def validate_model(model: Any, allow_legacy: bool) -> list[str]:
    if not isinstance(model, str) or not model or model != model.strip():
        raise ValidationError(
            f"Invalid --model value {model!r}. Expected exact lowercase ID '{DEFAULT_MODEL}'."
        )
    if model != model.lower():
        raise ValidationError(
            f"Model ID {model!r} must be lowercase. Use exact official ID '{DEFAULT_MODEL}'."
        )
    if "/" in model or ":" in model:
        if model.startswith("models/"):
            raise ValidationError(
                f"Do not pass 'models/' prefix on Interactions API ({model!r}). "
                f"Use bare '{DEFAULT_MODEL}'."
            )
        raise ValidationError(
            f"Third-party aggregator model ID {model!r} is rejected. "
            f"Use official Google model ID '{DEFAULT_MODEL}' directly."
        )
    if model == DEFAULT_MODEL:
        return []

    if model == "nano-banan-3":
        raise ValidationError(
            "Invalid model 'nano-banan-3' (typo). Official ID is 'gemini-nano-banana-3'."
        )
    if model == "nano-banana-3":
        raise ValidationError(
            "Invalid model 'nano-banana-3' (marketing name). Official ID is 'gemini-nano-banana-3'."
        )
    if model in {"gemini-nano-banana-3-layers", "gemini-nano-banana-3-transparent"}:
        raise ValidationError(
            f"Unofficial community model ID {model!r} does not exist. "
            f"Layers and transparency are parameters/prompts on '{DEFAULT_MODEL}'."
        )
    if model.startswith("imagen-"):
        raise ValidationError(
            f"Shut-down/deprecated Imagen model {model!r} is blocked even with --allow-legacy-model. "
            f"Use '{DEFAULT_MODEL}'."
        )
    if model.endswith("-image-preview") or "-preview" in model:
        raise ValidationError(
            f"Preview model {model!r} is blocked even with --allow-legacy-model. "
            f"Use GA model '{DEFAULT_MODEL}'."
        )
    if model.startswith("gemini-2.0-"):
        raise ValidationError(
            f"Deprecated Gemini 2.0 image model {model!r} is blocked even with --allow-legacy-model. "
            f"Use '{DEFAULT_MODEL}'."
        )
    if model.startswith("gemini-1.5-"):
        raise ValidationError(
            f"Deprecated Gemini 1.5 model {model!r} is blocked even with --allow-legacy-model. "
            f"Use '{DEFAULT_MODEL}'."
        )
    if model in LEGACY_GA_MODELS:
        if not allow_legacy:
            raise ValidationError(
                f"Legacy model {model!r} is blocked by default. "
                f"Use '{DEFAULT_MODEL}', or explicitly pass --allow-legacy-model "
                f"(note: {LEGACY_GA_MODELS[model]})"
            )
        return [f"Model '{model}': {LEGACY_GA_MODELS[model]}"]

    raise ValidationError(
        f"Unknown or unsupported model ID {model!r}. "
        f"Only '{DEFAULT_MODEL}' is allowed (or active legacy GA siblings with --allow-legacy-model)."
    )


def _parse_search_types(raw: str | list[str] | None) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        items = [str(x).strip() for x in raw]
    else:
        items = [part.strip() for part in str(raw).split(",")]
    if not items or any(not item for item in items):
        raise ValidationError(
            f"Invalid --search-types value {raw!r}. "
            f"Expected non-empty comma-separated subset of {ALLOWED_SEARCH_TYPES}."
        )
    deduped: list[str] = []
    for item in items:
        if item not in ALLOWED_SEARCH_TYPES:
            raise ValidationError(
                f"Unsupported search type {item!r}. Allowed: {ALLOWED_SEARCH_TYPES}."
            )
        if item not in deduped:
            deduped.append(item)
    return deduped


def _validate_ratio_str(ratio: str) -> float:
    w_s, h_s = ratio.split(":", 1)
    return int(w_s) / int(h_s)


def _resolve_path_from_base(raw_path: str | Path, base_dir: Path) -> Path:
    p = Path(raw_path)
    return p if p.is_absolute() else (base_dir / p)


def _validate_slide_id(slide_id: str) -> str:
    if not isinstance(slide_id, str) or not slide_id.strip():
        raise ValidationError(f"Invalid slide_id {slide_id!r}: must be a non-empty string.")
    if slide_id != slide_id.strip() or _BAD_ID_RE.search(slide_id):
        raise ValidationError(
            f"Unsafe slide_id {slide_id!r}: must not contain '/', '\\\\', '..', NUL, or edge whitespace."
        )
    return slide_id


def _default_output_ext(mime_type: str | None, task: str | None) -> str:
    if task == "svg_layering":
        return ".svg"
    if mime_type == "image/jpeg":
        return ".jpg"
    return ".png"


def _validate_inline_sizes(
    assets: list[ImageAsset],
    *,
    enterprise: bool,
    warnings: list[str],
) -> tuple[int, int]:
    raw_total = sum(len(a.data) for a in assets)
    b64_total = sum(((len(a.data) + 2) // 3) * 4 for a in assets)
    if enterprise:
        if raw_total > ENT_INLINE_HARD_BYTES:
            raise ValidationError(
                f"Total inline image bytes ({raw_total:,} B) exceed Enterprise 256 MiB limit; "
                f"upload via Cloud Storage / Files API instead."
            )
        if raw_total > ENT_INLINE_WARN_BYTES or b64_total > ENT_INLINE_HARD_BYTES:
            warnings.append(
                f"Inline payload is large (raw={raw_total:,} B, base64~={b64_total:,} B); "
                f"approaching Enterprise 256 MiB inline ceiling."
            )
    else:
        if raw_total > DEV_INLINE_HARD_BYTES:
            raise ValidationError(
                f"Total inline image bytes ({raw_total:,} B) exceed Developer API 20 MiB cap; "
                f"use the Files API (client.files.upload) instead."
            )
        if raw_total > DEV_INLINE_WARN_BYTES or b64_total > DEV_INLINE_HARD_BYTES:
            warnings.append(
                f"Inline image size (raw={raw_total:,} B, base64~={b64_total:,} B) approaches "
                f"or exceeds the 20 MiB HTTP body ceiling after 4/3 base64 expansion (~14 MiB CLI limit). "
                f"Consider compressing references or using the Files API."
            )
    return raw_total, b64_total


def _build_pricing_notes(job: PreparedJob) -> list[str]:
    notes: list[str] = []
    if job.model == DEFAULT_MODEL:
        notes.append(
            "Estimate covers 1 output image token allocation only (excluding input text $1.50/1M, "
            "input image 1,120 tok/img = $0.00168/img, and text/thinking output $7.50/1M; "
            "interim thought images are uncharged)."
        )
        if job.image_size == "4K":
            notes.append("4K exact math: 3,780 * $30 / 1M = $0.1134 (official docs round to $0.113).")
        if job.task == "upscale":
            notes.append(
                "task='upscale' bills 0 thinking tokens + 1,120 input tokens/image; "
                "sub-1K inputs (e.g. 512x512 -> 4x -> 2048x2048) bill at the actual output tier (2K)."
            )
        if job.task == "svg_layering":
            notes.append(
                "Multi-output responses (e.g. layer decomposition or SVG + preview) bill each output image separately."
            )
        if job.search:
            notes.append(
                "Google Search grounding adds $14 / 1,000 queries after 5,000 free requests/month (cap 1,500/day)."
            )
    else:
        if job.model == "gemini-3.1-flash-image":
            notes.append("Legacy pricing: gemini-3.1-flash-image is 2x NB3 token rate (~2x at 1K/2K, ~1.33x at 4K; $60/1M img tokens).")
        elif job.model == "gemini-3-pro-image":
            notes.append("Legacy pricing: gemini-3-pro-image is 4x NB3 token rate (~4x at 1K, ~2.66x at 2K, ~2.12x at 4K; $120 / 1M; ~$0.134 1K/2K, ~$0.24 4K).")
        elif job.model == "gemini-2.5-flash-image":
            notes.append("Legacy pricing: gemini-2.5-flash-image is ~$0.039/image (1K, 1,290 tokens).")
        elif job.model == "gemini-3.1-flash-lite-image":
            notes.append("Legacy pricing: gemini-3.1-flash-lite-image pricing differs from NB3; verify live tariff.")
        elif job.model == "gemini-nano-banana-2.1":
            notes.append("Legacy pricing: gemini-nano-banana-2.1 pricing differs from NB3; verify live tariff.")
    return notes


def _build_payload(job: PreparedJob) -> dict[str, Any]:
    input_blocks: list[dict[str, Any]] = []
    if job.base_image is not None and job.mask is not None:
        input_blocks.append({
            "type": "image",
            "mime_type": job.base_image.mime_type,
            "data": job.base_image.to_b64(),
            "annotations": [{"type": "image_metadata", "reference_type": "base_image"}],
        })
        input_blocks.append({
            "type": "image",
            "mime_type": job.mask.mime_type,
            "data": job.mask.to_b64(),
            "annotations": [{"type": "image_metadata", "reference_type": "mask"}],
        })
    for ref in job.refs:
        input_blocks.append({
            "type": "image",
            "mime_type": ref.mime_type,
            "data": ref.to_b64(),
        })
    if job.task != "upscale" and job.prompt is not None:
        input_blocks.append({"type": "text", "text": job.prompt})

    response_format: dict[str, Any] = {"type": "image", "image_size": job.image_size}
    if job.task == "upscale":
        if job.mime_type is not None:
            response_format["mime_type"] = job.mime_type
    elif job.task == "svg_layering":
        if job.aspect_ratio is not None:
            response_format["aspect_ratio"] = job.aspect_ratio
        if job.explicit_mime_type and job.mime_type is not None:
            response_format["mime_type"] = job.mime_type
        if job.explicit_background and job.background is not None:
            response_format["background"] = job.background
    elif job.base_image is not None and job.mask is not None:
        if job.mime_type is not None:
            response_format["mime_type"] = job.mime_type
        if job.background is not None:
            response_format["background"] = job.background
    else:
        if job.mime_type is not None:
            response_format["mime_type"] = job.mime_type
        if job.aspect_ratio is not None:
            response_format["aspect_ratio"] = job.aspect_ratio
        if job.background is not None:
            response_format["background"] = job.background

    generation_config: dict[str, Any] = {}
    if job.task == "upscale":
        generation_config["image_config"] = {"task": "upscale"}
    elif job.task == "svg_layering":
        if job.thinking_level is not None:
            generation_config["thinking_level"] = job.thinking_level
        generation_config["image_config"] = {"task": "svg_layering"}
    else:
        if job.thinking_level is not None:
            generation_config["thinking_level"] = job.thinking_level

    payload: dict[str, Any] = {
        "model": job.model,
        "response_format": response_format,
    }
    if input_blocks:
        payload["input"] = input_blocks
    if generation_config:
        payload["generation_config"] = generation_config
    if job.search:
        tool: dict[str, Any] = {"type": "google_search"}
        if job.search_types:
            tool["search_types"] = list(job.search_types)
        payload["tools"] = [tool]
    if job.no_store:
        payload["store"] = False
    if job.previous_interaction_id is not None:
        payload["previous_interaction_id"] = job.previous_interaction_id

    _assert_no_forbidden_keys(payload)
    return payload


def _sanitize_payload_for_dry_run(payload: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for k, v in payload.items():
        if k == "input" and isinstance(v, list):
            new_list: list[Any] = []
            for block in v:
                if isinstance(block, dict) and block.get("type") == "image" and "data" in block:
                    raw = base64.b64decode(block["data"], validate=True)
                    digest = hashlib.sha256(raw).hexdigest()[:12]
                    copied = dict(block)
                    copied["data"] = f"<base64:{len(raw)} raw bytes, sha256:{digest}>"
                    new_list.append(copied)
                else:
                    new_list.append(block)
            sanitized[k] = new_list
        else:
            sanitized[k] = v
    return sanitized


def _read_prompt_file(path: Path) -> str:
    if not path.exists():
        raise ValidationError(f"--prompt-file not found: {path}")
    if not path.is_file():
        raise ValidationError(f"--prompt-file is not a regular file: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ValidationError(f"Failed to read UTF-8 --prompt-file {path}: {exc}") from exc
    if not text.strip():
        raise ValidationError(f"--prompt-file is empty: {path}")
    return text


def _prepare_single_job(
    *,
    slide_id: str,
    merged: dict[str, Any],
    explicit_keys: set[str],
    out_path: Path | None,
    out_dir: Path,
    base_dir: Path,
    enterprise: bool,
    project: str | None,
    location: str | None,
    clean_alpha: bool,
    allow_out_from_job: bool = False,
) -> PreparedJob:
    warnings: list[str] = []

    model = merged.get("model", DEFAULT_MODEL)
    allow_legacy = bool(merged.get("allow_legacy_model", False))
    warnings.extend(validate_model(model, allow_legacy))

    task = merged.get("task")
    if task is not None:
        if not isinstance(task, str) or task not in ALLOWED_TASKS:
            raise ValidationError(f"Invalid task {task!r}. Allowed: {ALLOWED_TASKS}.")

    explicit_ar = "aspect_ratio" in explicit_keys and merged.get("aspect_ratio") is not None
    explicit_mime = "mime_type" in explicit_keys and merged.get("mime_type") is not None
    explicit_bg = "background" in explicit_keys and merged.get("background") is not None
    explicit_thinking = "thinking_level" in explicit_keys and merged.get("thinking_level") is not None

    aspect_ratio = merged.get("aspect_ratio")
    image_size = merged.get("image_size", BUILT_IN_DEFAULTS["image_size"])
    mime_type = merged.get("mime_type")
    background = merged.get("background")
    thinking_level = merged.get("thinking_level")

    # Apply mode-specific defaults for omitted values.
    if task == "upscale":
        if explicit_ar:
            raise ValidationError(
                "Do not pass --aspect-ratio with --task upscale (causes HTTP 400; output inherits input ratio)."
            )
        aspect_ratio = None
        if mime_type is None:
            mime_type = BUILT_IN_DEFAULTS["mime_type"]
        if background is None:
            background = None
        if explicit_thinking and thinking_level is not None:
            warnings.append(
                f"--thinking-level '{thinking_level}' is ignored by task='upscale' and omitted from payload."
            )
        thinking_level = None
    elif task == "svg_layering":
        if aspect_ratio is None:
            aspect_ratio = BUILT_IN_DEFAULTS["aspect_ratio"]
        if thinking_level is None:
            thinking_level = BUILT_IN_DEFAULTS["thinking_level"]
        if explicit_mime and mime_type == "image/jpeg":
            raise ValidationError(
                "task='svg_layering' outputs image/svg+xml + PNG preview; --mime-type image/jpeg is incompatible."
            )
        if explicit_bg and background == "transparent":
            warnings.append(
                "background='transparent' on task='svg_layering' is discouraged; SVG manages its own transparency."
            )
    else:
        if aspect_ratio is None:
            aspect_ratio = BUILT_IN_DEFAULTS["aspect_ratio"]
        if mime_type is None:
            mime_type = BUILT_IN_DEFAULTS["mime_type"]
        if background is None:
            background = BUILT_IN_DEFAULTS["background"]
        if thinking_level is None:
            thinking_level = BUILT_IN_DEFAULTS["thinking_level"]

    # Validate enums.
    if aspect_ratio is not None and aspect_ratio not in ALLOWED_ASPECT_RATIOS:
        raise ValidationError(
            f"Invalid --aspect-ratio {aspect_ratio!r}. Allowed: {ALLOWED_ASPECT_RATIOS}."
        )
    if image_size not in ALLOWED_IMAGE_SIZES:
        hint = ""
        if str(image_size).lower() in {"512", "512px", "0.5k"}:
            hint = " '512px' is not supported on gemini-nano-banana-3; minimum is '1K'."
        elif isinstance(image_size, str) and image_size.upper() in ALLOWED_IMAGE_SIZES:
            hint = f" Use uppercase '{image_size.upper()}'."
        raise ValidationError(
            f"Invalid --image-size {image_size!r}. Allowed: {ALLOWED_IMAGE_SIZES}.{hint}"
        )
    if mime_type is not None and mime_type not in ALLOWED_MIME_TYPES:
        hint = " (image/webp is valid for input only, not output.)" if mime_type == "image/webp" else ""
        raise ValidationError(
            f"Invalid --mime-type {mime_type!r}. Allowed: {ALLOWED_MIME_TYPES}.{hint}"
        )
    if background is not None and background not in ALLOWED_BACKGROUNDS:
        raise ValidationError(
            f"Invalid --background {background!r}. Allowed: {ALLOWED_BACKGROUNDS}."
        )
    if thinking_level is not None:
        if thinking_level == "low":
            raise ValidationError(
                "--thinking-level 'low' is disabled on gemini-nano-banana-3 (returns HTTP 400). "
                "Use 'minimal', 'medium', or 'high'."
            )
        if thinking_level not in ALLOWED_THINKING_LEVELS:
            raise ValidationError(
                f"Invalid --thinking-level {thinking_level!r}. Allowed: {ALLOWED_THINKING_LEVELS}."
            )

    # Search validation.
    raw_search_types = merged.get("search_types")
    search_types = _parse_search_types(raw_search_types)
    search = bool(merged.get("search", False))
    if search_types and not search:
        search = True
        warnings.append("--search-types specified without --search; enabling google_search grounding.")
    if search and task in ("upscale", "svg_layering"):
        raise ValidationError(
            f"Google Search grounding (--search/--search-types) is forbidden with --task {task}."
        )
    if "image_search" in search_types:
        warnings.append(
            "image_search ToS reminder: display any returned search_suggestions HTML snippet to end users."
        )

    # Previous interaction ID & no_store.
    prev_id = merged.get("previous_interaction_id")
    if prev_id is not None:
        if not isinstance(prev_id, str) or not prev_id.strip():
            raise ValidationError("--previous-interaction-id must be a non-empty string.")
        prev_id = prev_id.strip()
    no_store = bool(merged.get("no_store", False))
    if prev_id is not None and no_store:
        raise ValidationError(
            "--no-store (store=False) is incompatible with --previous-interaction-id "
            "because multi-turn chaining requires server-side storage."
        )
    if prev_id is not None and task == "svg_layering":
        raise ValidationError(
            "--task svg_layering is single-turn only and cannot be used with --previous-interaction-id."
        )
    if prev_id is not None:
        warnings.append(
            "Multi-turn reminder: response_format, generation_config, and tools are turn-scoped "
            "and are re-sent on this turn."
        )

    # Base image & mask validation.
    base_raw = merged.get("base_image")
    mask_raw = merged.get("mask")
    if (base_raw is None) != (mask_raw is None):
        raise ValidationError("--base-image and --mask must be provided together.")
    has_mask = base_raw is not None and mask_raw is not None
    if has_mask:
        if task is not None:
            raise ValidationError(f"Hard-mask editing (--base-image/--mask) is incompatible with --task {task}.")
        if image_size in ("4K", "8K"):
            raise ValidationError(
                f"Hard-mask editing supports 1K/2K only (got --image-size {image_size})."
            )

    # Legacy GA model capability guards.
    if model != DEFAULT_MODEL:
        if image_size == "8K":
            raise ValidationError(f"Legacy model '{model}' does not support image_size='8K'.")
        if task in ("upscale", "svg_layering"):
            raise ValidationError(f"Legacy model '{model}' does not support task='{task}'.")
        if has_mask:
            raise ValidationError(f"Legacy model '{model}' does not support hard-mask editing.")
        if background == "transparent":
            raise ValidationError(f"Legacy model '{model}' does not support background='transparent'.")
        if model in ("gemini-3.1-flash-lite-image", "gemini-2.5-flash-image"):
            if image_size != "1K":
                raise ValidationError(
                    f"Legacy model '{model}' supports image_size='1K' only (got '{image_size}')."
                )
            if search:
                raise ValidationError(f"Legacy model '{model}' does not support Search grounding.")
        if model in ("gemini-3.1-flash-lite-image", "gemini-3.1-flash-image"):
            if explicit_thinking and thinking_level == "medium":
                raise ValidationError(
                    f"Legacy model '{model}' supports thinking_level 'minimal' or 'high' only (not 'medium')."
                )
            if not explicit_thinking and thinking_level == "medium":
                thinking_level = None
                warnings.append(
                    f"Omitting default thinking_level='medium' for legacy model '{model}' "
                    f"(supports 'minimal' or 'high' only)."
                )
        if model == "gemini-2.5-flash-image":
            if explicit_thinking and thinking_level is not None:
                warnings.append(
                    "Legacy model 'gemini-2.5-flash-image' has no thinking config; omitting thinking_level."
                )
            thinking_level = None

    # Cross-flag NB3 checks.
    if background == "transparent" and mime_type == "image/jpeg":
        raise ValidationError(
            "background='transparent' requires mime_type='image/png' (image/jpeg cannot carry alpha)."
        )
    if task == "svg_layering" and thinking_level == "minimal":
        raise ValidationError(
            "task='svg_layering' does not support thinking_level='minimal' (use 'medium' or 'high')."
        )
    if task == "svg_layering" and image_size in ("4K", "8K"):
        warnings.append(
            f"task='svg_layering' at {image_size}: embedded SVG rasters cap at 2K; only the PNG preview upsamples."
        )
    if task == "upscale" and image_size == "1K":
        raise ValidationError(
            "task='upscale' targets '2K', '4K', or '8K' only ('1K' is rejected)."
        )
    if task == "upscale" and background == "transparent":
        warnings.append(
            "background='transparent' is ignored/discouraged on task='upscale' (output follows input)."
        )
    if clean_alpha and background != "transparent":
        warnings.append(
            "--clean-alpha was passed without background='transparent'; alpha cleanup only runs on transparent PNGs."
        )

    # Prompt handling.
    raw_prompt = merged.get("prompt")
    raw_prompt_file = merged.get("prompt_file")
    if raw_prompt is not None and raw_prompt_file is not None:
        raise ValidationError("Specify only one of 'prompt' or 'prompt_file'.")
    if task == "upscale":
        if raw_prompt is not None or raw_prompt_file is not None:
            raise ValidationError(
                "task='upscale' forbids text prompts (--prompt / --prompt-file must be omitted)."
            )
        prompt: str | None = None
    else:
        if raw_prompt_file is not None:
            prompt = _read_prompt_file(_resolve_path_from_base(raw_prompt_file, base_dir))
        elif raw_prompt is not None:
            if not isinstance(raw_prompt, str) or not raw_prompt.strip():
                raise ValidationError("--prompt must be a non-empty string.")
            prompt = raw_prompt
        else:
            raise ValidationError("Either --prompt or --prompt-file is required (unless --task upscale).")

    # Reference images.
    raw_refs = merged.get("refs") or []
    if not isinstance(raw_refs, list):
        raise ValidationError("Manifest 'refs' must be a list of file paths.")
    if len(raw_refs) > MAX_REFS:
        raise ValidationError(f"Too many reference images ({len(raw_refs)}); maximum is {MAX_REFS}.")
    refs: list[ImageAsset] = [
        _load_image_asset(_resolve_path_from_base(r, base_dir), role=f"reference #{idx + 1}", warnings=warnings)
        for idx, r in enumerate(raw_refs)
    ]

    if task == "upscale" and not refs and prev_id is None:
        raise ValidationError(
            "task='upscale' requires at least one --ref image (or --previous-interaction-id)."
        )
    if task == "upscale" and not refs and prev_id is not None:
        warnings.append(
            "task='upscale' with --previous-interaction-id and no --ref omits 'input'; "
            "passing the image explicitly via --ref is more reliable."
        )

    # Upscale input bounds & 8K area guard.
    if task == "upscale":
        for ref in refs:
            if ref.width is None or ref.height is None:
                continue
            w, h = ref.width, ref.height
            area = w * h
            ratio = w / h
            if min(w, h) < 16 or max(w, h) > 16384 or area > UPSCALE_MAX_AREA:
                raise ValidationError(
                    f"Upscale input {ref.path.name} ({w}x{h}, {area:,} px) is outside "
                    f"allowed bounds (16-16384 px per side, max {UPSCALE_MAX_AREA:,} px)."
                )
            if ratio < 1.0 / 8.0 or ratio > 8.0:
                raise ValidationError(
                    f"Upscale input {ref.path.name} ({w}x{h}) aspect ratio {ratio:.3f} "
                    f"is outside allowed range [1:8, 8:1]."
                )
            if image_size == "8K" and area < UPSCALE_8K_MIN_AREA:
                raise ValidationError(
                    f"Upscale to 8K requires >=2K input area (>= {UPSCALE_8K_MIN_AREA:,} px); "
                    f"{ref.path.name} is {w}x{h} ({area:,} px). "
                    f"Perform a 2-step upscale (1K -> 2K -> 8K) instead."
                )
            if image_size == "8K" and area < 3_964_928:
                warnings.append(
                    f"Upscale input {ref.path.name} ({w}x{h}, {area:,} px) is near the undocumented "
                    f"2K-to-8K threshold; confirm API acceptance."
                )

    # Hard mask image inspection.
    base_asset: ImageAsset | None = None
    mask_asset: ImageAsset | None = None
    if has_mask:
        if len(refs) + 2 > MAX_REFS:
            warnings.append(
                f"Combining {len(refs)} --ref images with base_image + mask yields {len(refs) + 2} "
                f"input image blocks (> {MAX_REFS} max references)."
            )
        base_asset = _load_image_asset(
            _resolve_path_from_base(base_raw, base_dir), role="base_image", warnings=warnings
        )
        mask_asset = _load_image_asset(
            _resolve_path_from_base(mask_raw, base_dir), role="mask", warnings=warnings, inspect_mask=True
        )
        if base_asset.has_alpha and base_asset.alpha_min is not None:
            if base_asset.alpha_min < 255:
                raise ValidationError(
                    f"base_image {base_asset.path.name} contains translucent pixels "
                    f"(alpha_min={base_asset.alpha_min}); hard-mask editing requires an opaque base image."
                )
            warnings.append(
                f"base_image {base_asset.path.name} has an opaque alpha channel (alpha_min=255); "
                f"converting to RGB/opaque PNG is recommended."
            )
        if mask_asset.pillow_used:
            if mask_asset.raw_format != "PNG":
                raise ValidationError(
                    f"Mask {mask_asset.path.name} must be lossless PNG (got raw_format={mask_asset.raw_format!r})."
                )
            if mask_asset.has_alpha:
                trns_note = ", tRNS=True" if mask_asset.raw_has_trns else ""
                raise ValidationError(
                    f"Mask {mask_asset.path.name} must NOT contain an alpha/transparency channel "
                    f"(mode={mask_asset.raw_mode}, bands={mask_asset.raw_bands}{trns_note})."
                )
            if mask_asset.mask_nonzero == 0:
                raise ValidationError(
                    f"Mask {mask_asset.path.name} is completely black (no editable pixels)."
                )
            if mask_asset.mask_editable == 0:
                raise ValidationError(
                    f"Mask {mask_asset.path.name} has no editable white pixels (>127); "
                    f"NB3 preserves all pixels <=127."
                )
            if mask_asset.mask_has_gray:
                warnings.append(
                    f"Mask {mask_asset.path.name} contains non-binary grayscale values (1..254); "
                    f"NB3 treats >127 as editable and <=127 as preserved."
                )
        elif mask_asset.has_alpha:
            raise ValidationError(
                f"Mask {mask_asset.path.name} contains an alpha/transparency channel (not allowed)."
            )

        if (
            base_asset.width is not None
            and base_asset.height is not None
            and mask_asset.width is not None
            and mask_asset.height is not None
        ):
            if (base_asset.width, base_asset.height) != (mask_asset.width, mask_asset.height):
                raise ValidationError(
                    f"EXIF-oriented dimension mismatch: base_image {base_asset.path.name} is "
                    f"{base_asset.width}x{base_asset.height}, mask {mask_asset.path.name} is "
                    f"{mask_asset.width}x{mask_asset.height}."
                )
            bw, bh = base_asset.width, base_asset.height
            if bw < 512 or bh < 512:
                warnings.append(
                    f"base_image {base_asset.path.name} ({bw}x{bh}) is smaller than the recommended "
                    f"512x512 minimum for hard-mask editing."
                )
            if bw * bh > MASK_BASE_MAX_AREA:
                warnings.append(
                    f"base_image {base_asset.path.name} ({bw}x{bh}, {bw * bh:,} px) exceeds the 2K "
                    f"hard-mask area guideline ({MASK_BASE_MAX_AREA:,} px)."
                )
            bratio = bw / bh
            if bratio < 1.0 / 8.0 or bratio > 8.0:
                warnings.append(
                    f"base_image {base_asset.path.name} aspect ratio {bratio:.3f} is outside [1:8, 8:1]."
                )
            if explicit_ar and aspect_ratio is not None:
                req_ratio = _validate_ratio_str(aspect_ratio)
                if abs(req_ratio - bratio) / bratio > 0.02:
                    warnings.append(
                        f"Explicit --aspect-ratio {aspect_ratio} differs >2% from base_image ratio "
                        f"({bw}x{bh}); hard-mask editing pins output aspect ratio to base_image."
                    )
        # Hard-mask edits omit aspect_ratio from response_format.
        aspect_ratio = None

    # Inline byte accounting.
    all_assets: list[ImageAsset] = []
    if base_asset is not None:
        all_assets.append(base_asset)
    if mask_asset is not None:
        all_assets.append(mask_asset)
    all_assets.extend(refs)
    raw_inline, b64_inline = _validate_inline_sizes(
        all_assets, enterprise=enterprise, warnings=warnings
    )

    # Resolve output path.
    if out_path is None:
        if allow_out_from_job and merged.get("out"):
            rel_out = str(merged["out"])
            if not rel_out.strip() or rel_out.startswith("/") or rel_out.startswith("\\"):
                raise ValidationError(f"Manifest 'out' must be a relative filename inside --out-dir: {rel_out!r}")
            if "\\" in rel_out or "\x00" in rel_out or any(part == ".." for part in Path(rel_out).parts):
                raise ValidationError(f"Unsafe manifest 'out' filename (traversal rejected): {rel_out!r}")
            resolved_out = out_dir / rel_out
            if not resolved_out.resolve(strict=False).is_relative_to(out_dir.resolve(strict=False)):
                raise ValidationError(f"Unsafe manifest 'out' escapes --out-dir: {rel_out!r}")
        else:
            resolved_out = out_dir / f"{slide_id}{_default_output_ext(mime_type, task)}"
    else:
        resolved_out = out_path
    if resolved_out.exists() and resolved_out.is_dir():
        raise ValidationError(f"Output path is an existing directory: {resolved_out}")
    _validate_sidecar_stem(resolved_out.stem)

    # Expected pixels & pricing.
    expected_pixels: tuple[int, int] | None = None
    if aspect_ratio is not None and model == DEFAULT_MODEL and task != "upscale":
        expected_pixels = EXACT_PIXELS[aspect_ratio][image_size]
    elif base_asset is not None and base_asset.width is not None and base_asset.height is not None:
        expected_pixels = (base_asset.width, base_asset.height)

    est_cost: float | None = None
    batch_cost: float | None = None
    if model == DEFAULT_MODEL:
        tier = TOKEN_PRICING[image_size]
        est_cost = float(tier["standard_usd"])
        batch_cost = float(tier["batch_usd"])

    job = PreparedJob(
        slide_id=slide_id,
        out_path=resolved_out,
        model=model,
        allow_legacy_model=allow_legacy,
        aspect_ratio=aspect_ratio,
        explicit_aspect_ratio=explicit_ar,
        image_size=image_size,
        mime_type=mime_type,
        explicit_mime_type=explicit_mime,
        background=background,
        explicit_background=explicit_bg,
        thinking_level=thinking_level,
        explicit_thinking_level=explicit_thinking,
        task=task,
        prompt=prompt,
        refs=refs,
        base_image=base_asset,
        mask=mask_asset,
        previous_interaction_id=prev_id,
        search=search,
        search_types=search_types,
        no_store=no_store,
        enterprise=enterprise,
        project=project,
        location=location,
        expected_pixels=expected_pixels,
        estimated_cost_usd=est_cost,
        batch_estimated_cost_usd=batch_cost,
        warnings=warnings,
        raw_inline_bytes=raw_inline,
        estimated_b64_bytes=b64_inline,
    )
    job.pricing_notes = _build_pricing_notes(job)
    job.payload = _build_payload(job)
    return job


# ---------------------------------------------------------------------------
# Manifest parsing & CLI merge (BUILT_IN < manifest.defaults < explicit_cli < slide_job)
# ---------------------------------------------------------------------------


def _cli_explicit_overrides(args: argparse.Namespace) -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    for key in (
        "model", "aspect_ratio", "image_size", "mime_type", "background",
        "thinking_level", "task", "previous_interaction_id", "search_types",
    ):
        val = getattr(args, key)
        if val is not None:
            overrides[key] = val
    for bkey in ("allow_legacy_model", "search", "no_store"):
        if getattr(args, bkey) is True:
            overrides[bkey] = True
    if args.ref:
        overrides["refs"] = [str(p) for p in args.ref]
    return overrides


def _load_manifest_jobs(
    manifest_path: Path,
    *,
    cli_overrides: dict[str, Any],
    out_dir: Path,
    enterprise: bool,
    project: str | None,
    location: str | None,
    clean_alpha: bool,
) -> list[PreparedJob]:
    if not manifest_path.exists():
        raise ValidationError(f"--manifest not found: {manifest_path}")
    if not manifest_path.is_file():
        raise ValidationError(f"--manifest is not a regular file: {manifest_path}")
    try:
        raw_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Invalid manifest JSON {manifest_path}: {exc}") from exc

    defaults: dict[str, Any] = {}
    if isinstance(raw_data, list):
        slides = raw_data
    elif isinstance(raw_data, dict):
        unknown_top = set(raw_data.keys()) - MANIFEST_ALLOWED_TOP_KEYS
        if unknown_top:
            raise ValidationError(
                f"Unknown top-level manifest keys: {sorted(unknown_top)}. Allowed: {sorted(MANIFEST_ALLOWED_TOP_KEYS)}."
            )
        if "defaults" in raw_data:
            if not isinstance(raw_data["defaults"], dict):
                raise ValidationError("Manifest 'defaults' must be a JSON object.")
            unknown_def = set(raw_data["defaults"].keys()) - MANIFEST_ALLOWED_DEFAULT_KEYS
            if unknown_def:
                raise ValidationError(
                    f"Unknown keys in manifest 'defaults': {sorted(unknown_def)}."
                )
            defaults = dict(raw_data["defaults"])
        slides = raw_data.get("slides")
    else:
        raise ValidationError("Manifest root must be a JSON array or {'defaults', 'slides'} object.")

    if not isinstance(slides, list) or not slides:
        raise ValidationError("Manifest 'slides' must be a non-empty list of job objects.")

    width = max(2, len(str(len(slides))))
    seen_ids: set[str] = set()
    jobs: list[PreparedJob] = []
    manifest_dir = manifest_path.resolve().parent

    for idx, slide_obj in enumerate(slides, start=1):
        if not isinstance(slide_obj, dict):
            raise ValidationError(f"Manifest slide #{idx} must be a JSON object.")
        unknown_job = set(slide_obj.keys()) - MANIFEST_ALLOWED_JOB_KEYS
        if unknown_job:
            raise ValidationError(
                f"Unknown keys in manifest slide #{idx}: {sorted(unknown_job)}."
            )
        if "slide_id" in slide_obj and "id" in slide_obj and slide_obj["slide_id"] != slide_obj["id"]:
            raise ValidationError(f"Manifest slide #{idx} specifies conflicting 'slide_id' and 'id'.")
        slide_id = slide_obj.get("slide_id", slide_obj.get("id", f"slide-{idx:0{width}d}"))
        slide_id = _validate_slide_id(slide_id)
        if slide_id in seen_ids:
            raise ValidationError(f"Duplicate slide_id in manifest: {slide_id!r}")
        seen_ids.add(slide_id)

        # Precedence: BUILT_IN < manifest.defaults < explicit_cli < slide_job
        merged: dict[str, Any] = {}
        explicit_keys: set[str] = set()
        for src_name, src in (("defaults", defaults), ("cli", cli_overrides), ("slide", slide_obj)):
            for k, v in src.items():
                if k in ("slide_id", "id", "out"):
                    merged[k] = v
                    continue
                if v is not None:
                    merged[k] = v
                    if src_name != "defaults":
                        explicit_keys.add(k)
        if "out" in slide_obj and slide_obj["out"] is not None:
            merged["out"] = slide_obj["out"]

        # Resolve relative paths in manifest relative to manifest_path.parent (absolute),
        # while CLI-supplied --ref resolves relative to cwd (absolute).
        job_refs = merged.get("refs")
        if job_refs is not None:
            if not isinstance(job_refs, list):
                raise ValidationError(f"Manifest slide '{slide_id}' field 'refs' must be a list.")
            ref_from_cli = "refs" in cli_overrides and "refs" not in slide_obj
            ref_base = Path.cwd().resolve() if ref_from_cli else manifest_dir
            merged["refs"] = [str(_resolve_path_from_base(r, ref_base)) for r in job_refs]

        job = _prepare_single_job(
            slide_id=slide_id,
            merged=merged,
            explicit_keys=explicit_keys,
            out_path=None,
            out_dir=out_dir,
            base_dir=manifest_dir,
            enterprise=enterprise,
            project=project,
            location=location,
            clean_alpha=clean_alpha,
            allow_out_from_job=True,
        )
        jobs.append(job)

    _assign_collision_free_sidecar_stems(jobs)
    for job in jobs:
        _validate_sidecar_path(job.out_path, job.sidecar_stem)
    return jobs


# ---------------------------------------------------------------------------
# Response extraction, alpha cleanup, error classification & retry
# ---------------------------------------------------------------------------


def _parse_http_status_code(candidate: Any) -> int | None:
    if isinstance(candidate, bool):
        return None
    if isinstance(candidate, int):
        return candidate if 100 <= candidate <= 599 else None
    if isinstance(candidate, str):
        s = candidate.strip()
        if s.isascii() and s.isdigit():
            val = int(s)
            return val if 100 <= val <= 599 else None
    return None


_NESTED_ERROR_CONTAINER_KEYS: tuple[str, ...] = (
    "error",
    "errors",
    "response",
    "details",
    "detail",
    "cause",
    "body",
)
_NESTED_STATUS_CODE_KEYS: tuple[str, ...] = (
    "code",
    "status_code",
    "http_status",
)
_NESTED_ERROR_STATUS_KEYS: tuple[str, ...] = ("code", "status")
_NESTED_AUTH_ERROR_STATUSES: frozenset[str] = frozenset({
    "unauthenticated",
    "permission_denied",
})
_NON_CONTAINER_TYPES: tuple[type, ...] = (
    str, bytes, bytearray, int, float, bool, set, frozenset, complex,
)
_MAX_NESTED_ERROR_DEPTH = 8
_MAX_NESTED_ERROR_NODES = 128


def _collect_nested_error_nodes(root: Any) -> list[Any]:
    """Collect nested error-envelope nodes via bounded, cycle-safe BFS."""
    if root is None or isinstance(root, _NON_CONTAINER_TYPES):
        return []
    visited: set[int] = set()
    queue: list[tuple[Any, int]] = [(root, 0)]
    nodes: list[Any] = []
    head = 0
    seen_containers = 0

    while head < len(queue) and seen_containers < _MAX_NESTED_ERROR_NODES:
        node, depth = queue[head]
        head += 1
        if node is None or isinstance(node, _NON_CONTAINER_TYPES):
            continue
        oid = id(node)
        if oid in visited:
            continue
        visited.add(oid)
        seen_containers += 1

        if isinstance(node, (list, tuple)):
            if depth < _MAX_NESTED_ERROR_DEPTH:
                for item in node:
                    if item is None or isinstance(item, _NON_CONTAINER_TYPES):
                        continue
                    if len(queue) >= _MAX_NESTED_ERROR_NODES * 4:
                        break
                    queue.append((item, depth + 1))
            continue

        nodes.append(node)
        if depth < _MAX_NESTED_ERROR_DEPTH:
            for key in _NESTED_ERROR_CONTAINER_KEYS:
                child = _get(node, key)
                if child is None or isinstance(child, _NON_CONTAINER_TYPES):
                    continue
                if len(queue) >= _MAX_NESTED_ERROR_NODES * 4:
                    break
                queue.append((child, depth + 1))
    return nodes


def _extract_error_info(obj: Any) -> tuple[int | None, str | None, str, float | None]:
    err_obj = _get(obj, "error")
    status_code: int | None = None
    for candidate in (
        _get(err_obj, "code"),
        _get(err_obj, "status_code"),
        _get(err_obj, "http_status"),
        _get(obj, "status_code"),
        _get(obj, "http_status"),
        _get(obj, "code"),
        _get(_get(obj, "response"), "status_code"),
    ):
        parsed_code = _parse_http_status_code(candidate)
        if parsed_code is not None:
            status_code = parsed_code
            break

    error_code: str | None = None
    for candidate in (
        _get(err_obj, "code"),
        _get(err_obj, "status"),
        _get(obj, "code"),
        _get(obj, "status"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            error_code = candidate.strip().lower()
            break

    # Fall back to nested response_json/details only when top-level status code is absent/invalid.
    if status_code is None:
        nested_node_lists: list[list[Any]] = []
        for source in (_get(obj, "response_json"), _get(obj, "details"), _get(err_obj, "details")):
            source_nodes = _collect_nested_error_nodes(source)
            if not source_nodes:
                continue
            nested_node_lists.append(source_nodes)
            for node in source_nodes:
                for key in _NESTED_STATUS_CODE_KEYS:
                    parsed_code = _parse_http_status_code(_get(node, key))
                    if parsed_code is not None:
                        status_code = parsed_code
                        break
                if status_code is not None:
                    break
            if status_code is not None:
                break

        # Inspect nested string auth statuses only when no integer code or specific top-level error_code was found
        # (ignore generic Interaction lifecycle status "failed").
        if status_code is None and error_code in (None, "failed"):
            for source_nodes in nested_node_lists:
                for node in source_nodes:
                    for key in _NESTED_ERROR_STATUS_KEYS:
                        candidate = _get(node, key)
                        if isinstance(candidate, str):
                            norm = candidate.strip().lower()
                            if norm in _NESTED_AUTH_ERROR_STATUSES:
                                error_code = norm
                                break
                    if error_code not in (None, "failed"):
                        break
                if error_code not in (None, "failed"):
                    break

    raw_msg = _get(err_obj, "message") if err_obj is not None else None
    msg = str(raw_msg) if raw_msg else str(obj)
    msg = _redact_secrets(msg)

    retry_after: float | None = None
    resp = _get(obj, "response")
    headers = _get(resp, "headers") if resp is not None else _get(obj, "headers")
    if headers is not None:
        ra_val = None
        if isinstance(headers, dict):
            for hk, hv in headers.items():
                if str(hk).lower() == "retry-after":
                    ra_val = hv
                    break
        elif hasattr(headers, "get"):
            ra_val = headers.get("Retry-After") or headers.get("retry-after")
        if ra_val is not None:
            ra_str = str(ra_val).strip()
            try:
                retry_after = max(0.0, min(60.0, float(ra_str)))
            except ValueError:
                try:
                    dt = email.utils.parsedate_to_datetime(ra_str)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    delta = (dt - datetime.now(timezone.utc)).total_seconds()
                    retry_after = max(0.0, min(60.0, delta))
                except (TypeError, ValueError):
                    retry_after = None

    return status_code, error_code, msg, retry_after


def _classify_error(
    exc_or_err: Any,
) -> tuple[bool, int, str, float | None]:
    """Return (should_retry, exit_code, sanitized_message_with_hint, retry_after)."""
    if isinstance(exc_or_err, (TimeoutError, ConnectionError)):
        return True, 1, f"Transient network error ({type(exc_or_err).__name__}): {_redact_secrets(str(exc_or_err))}", None

    status_code, error_code, msg, retry_after = _extract_error_info(exc_or_err)

    if error_code in NON_RETRYABLE_ERROR_CODES or "safety" in (error_code or ""):
        return False, 1, f"Safety block ({error_code}): {msg}. Modify the prompt; SynthID/core harms cannot be bypassed.", None
    if status_code == 401 or error_code == "unauthenticated":
        return False, 3, (
            f"HTTP 401 UNAUTHENTICATED: {msg}. Verify GEMINI_API_KEY/GOOGLE_API_KEY. "
            f"Note: newly created AI Studio auth keys may take ~1 minute to activate."
        ), None
    if status_code == 403 or error_code == "permission_denied":
        return False, 3, (
            f"HTTP 403 PERMISSION_DENIED: {msg}. NB3 requires a paid billing tier "
            f"(free-tier projects, restricted keys, or billing holds return 403)."
        ), None
    if status_code == 400 or error_code in ("invalid_argument", "invalid_request"):
        return False, 1, (
            f"HTTP 400 INVALID_ARGUMENT: {msg}. Check v1beta/v1beta1 api_version, "
            f"google-genai>=3.8.0, no 'low' thinking level, and no forbidden params."
        ), None
    if status_code == 402:
        return False, 1, f"HTTP 402 Payment Required: {msg}. Prepay credits may be depleted.", None
    if status_code == 404 or error_code == "not_found":
        return False, 1, (
            f"HTTP 404 NOT_FOUND: {msg}. Verify model ID and Enterprise location='global' + api_version='v1beta1'."
        ), None
    if status_code == 429 or error_code == "resource_exhausted":
        return True, 1, (
            f"HTTP 429 RESOURCE_EXHAUSTED: {msg}. Rate/quota limit hit "
            f"(note: SDK may also auto-retry 429 internally)."
        ), retry_after
    if status_code in (408, 500, 503, 504) or error_code in ("unavailable", "deadline_exceeded", "internal"):
        return True, 1, (
            f"HTTP {status_code or error_code}: {msg}. "
            f"For 4K/8K/layers/SVG consider raising --timeout-ms (>= 300000)."
        ), retry_after

    err_name = type(exc_or_err).__name__
    if err_name in ("APITimeoutError", "ReadTimeout", "ConnectTimeout", "ConnectError", "NetworkError"):
        return True, 1, f"Transient transport error ({err_name}): {msg}", retry_after

    return False, 1, f"API error ({err_name}): {msg}", None


def _decode_image_bytes(raw_data: Any) -> bytes:
    if isinstance(raw_data, (bytes, bytearray)):
        return bytes(raw_data)
    if not isinstance(raw_data, str):
        raise RuntimeAPIError(f"Unexpected image payload type: {type(raw_data).__name__}")
    cleaned = _DATA_URI_RE.sub("", raw_data.strip())
    cleaned = "".join(cleaned.split())
    try:
        return base64.b64decode(cleaned, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RuntimeAPIError(f"Failed to base64-decode returned image data: {exc}") from exc


def _normalize_mime_and_ext(raw_mime: str | None, data: bytes) -> tuple[str, str]:
    mime = (raw_mime or "").split(";", 1)[0].strip().lower()
    if mime in ("image/png",):
        return "image/png", ".png"
    if mime in ("image/jpeg", "image/jpg"):
        return "image/jpeg", ".jpg"
    if mime == "image/svg+xml":
        return "image/svg+xml", ".svg"
    sniffed = _sniff_output_mime(data)
    if sniffed == "image/png":
        return "image/png", ".png"
    if sniffed == "image/jpeg":
        return "image/jpeg", ".jpg"
    if sniffed == "image/svg+xml":
        return "image/svg+xml", ".svg"
    raise RuntimeAPIError(
        f"Unrecognized output image MIME type {raw_mime!r} (magic-byte sniff failed)."
    )


def _extract_outputs(interaction: Any) -> tuple[str | None, list[tuple[bytes, str, str]], list[Any]]:
    """Extract (interaction_id, [(bytes, mime, ext)], search_suggestions) from Interaction."""
    interaction_id = _get(interaction, "id")
    status = _get(interaction, "status")
    error = _get(interaction, "error")
    if (isinstance(status, str) and status.lower() == "failed") or error is not None:
        _, code, msg, _ = _classify_error(interaction)
        raise ScriptError(msg, exit_code=code)

    outputs: list[tuple[bytes, str, str]] = []
    refusal_texts: list[str] = []
    search_suggestions: list[Any] = []

    steps = _get(interaction, "steps") or []
    for step in steps:
        stype = _get(step, "type")
        if stype == "google_search_result":
            raw_sugg = _get(step, "search_suggestions")
            if raw_sugg is not None and _normalize_search_suggestions([raw_sugg]):
                search_suggestions.append(raw_sugg)
            else:
                rendered = _get(step, "rendered_content")
                if rendered is not None and _normalize_search_suggestions([rendered]):
                    search_suggestions.append(rendered)
            continue
        if stype != "model_output":
            continue
        for item in (_get(step, "content") or []):
            itype = _get(item, "type")
            if itype == "image" and _get(item, "data") is not None:
                raw_bytes = _decode_image_bytes(_get(item, "data"))
                mime, ext = _normalize_mime_and_ext(_get(item, "mime_type"), raw_bytes)
                outputs.append((raw_bytes, mime, ext))
            elif itype == "text" and _get(item, "text"):
                refusal_texts.append(str(_get(item, "text")).strip())

    if not outputs:
        out_img = _get(interaction, "output_image")
        if out_img is not None and _get(out_img, "data") is not None:
            _warn("interaction.steps[] yielded no images; falling back to deprecated output_image field.")
            raw_bytes = _decode_image_bytes(_get(out_img, "data"))
            mime, ext = _normalize_mime_and_ext(_get(out_img, "mime_type"), raw_bytes)
            outputs.append((raw_bytes, mime, ext))

    if not outputs:
        detail = ""
        if refusal_texts:
            snippet = _redact_secrets(" | ".join(refusal_texts))[:300]
            detail = f" Model text: {snippet}"
        raise RuntimeAPIError(f"Interaction returned no images.{detail}")

    return (str(interaction_id) if interaction_id is not None else None), outputs, search_suggestions


def _assign_output_paths(
    target_path: Path,
    outputs: list[tuple[bytes, str, str]],
    *,
    task: str | None,
) -> list[tuple[Path, bytes, str]]:
    parent = target_path.parent
    stem = target_path.stem
    assigned: list[tuple[Path, bytes, str]] = []

    if len(outputs) == 1:
        data, mime, ext = outputs[0]
        if target_path.suffix.lower() not in (ext, ".jpeg" if ext == ".jpg" else ext):
            actual_path = parent / f"{stem}{ext}"
            if target_path.suffix:
                _warn(
                    f"Server returned {mime}; saving as '{actual_path.name}' instead of '{target_path.name}'."
                )
        else:
            actual_path = target_path
        assigned.append((actual_path, data, mime))
        return assigned

    if task == "svg_layering":
        svgs = [(d, m, e) for d, m, e in outputs if m == "image/svg+xml"]
        rasters = [(d, m, e) for d, m, e in outputs if m != "image/svg+xml"]
        for i, (d, m, e) in enumerate(svgs):
            name = f"{stem}.svg" if len(svgs) == 1 else f"{stem}-layer-{i}.svg"
            assigned.append((parent / name, d, m))
        for i, (d, m, e) in enumerate(rasters):
            name = f"{stem}-preview{e}" if len(rasters) == 1 else f"{stem}-preview-{i}{e}"
            assigned.append((parent / name, d, m))
        return assigned

    for i, (d, m, e) in enumerate(outputs):
        assigned.append((parent / f"{stem}-layer-{i}{e}", d, m))
    return assigned


def _inspect_and_optionally_clean_alpha(
    data: bytes,
    mime: str,
    *,
    background: str | None,
    clean_alpha: bool,
    filename: str,
) -> bytes:
    if mime != "image/png" or background != "transparent":
        return data

    png16 = _inspect_png_16bit_trns_alpha(data)
    if png16 is not None:
        a_min, a_max, png16_warn = png16
        if png16_warn:
            _warn(f"{filename}: {png16_warn}")
        print(f"INFO: {filename} alpha range: [{a_min}, {a_max}]", file=sys.stderr)
        if a_min == 255:
            _warn(f"{filename} has an alpha channel but all pixels are fully opaque (alpha_min=255).")
        if clean_alpha:
            _warn(
                f"--clean-alpha skipped on 16-bit tRNS PNG {filename}: "
                f"tRNS transparency is binary (0 or 255) and 8-bit Pillow conversion would corrupt the 16-bit color key."
            )
        return data

    pil = _try_import_pil()
    if pil is None:
        if clean_alpha:
            raise RuntimeAPIError("--clean-alpha requires Pillow (PIL), which is not installed.")
        _warn(f"Pillow not installed; skipping alpha inspection for {filename}.")
        return data

    Image, _ = pil
    with Image.open(io.BytesIO(data)) as img:
        has_alpha = "A" in img.getbands() or "transparency" in img.info
        if not has_alpha:
            _warn(
                f"Expected RGBA PNG for background='transparent', but {filename} has mode={img.mode!r} "
                f"with no alpha channel."
            )
            return data
        rgba = img.convert("RGBA")
        alpha = rgba.getchannel("A")
        a_min, a_max = alpha.getextrema()
        print(f"INFO: {filename} alpha range: [{a_min}, {a_max}]", file=sys.stderr)
        if a_min == 255:
            _warn(f"{filename} has an alpha channel but all pixels are fully opaque (alpha_min=255).")
        if not clean_alpha:
            return data
        hist = alpha.histogram()
        zeroed = sum(hist[:CLEAN_ALPHA_THRESHOLD])
        cleaned_alpha = alpha.point(lambda v: 0 if v < CLEAN_ALPHA_THRESHOLD else v)
        rgba.putalpha(cleaned_alpha)
        buf = io.BytesIO()
        rgba.save(buf, format="PNG")
        print(
            f"INFO: --clean-alpha zeroed {zeroed:,} near-transparent pixels (<{CLEAN_ALPHA_THRESHOLD}) in {filename}.",
            file=sys.stderr,
        )
        return buf.getvalue()


def _create_client(
    *,
    enterprise: bool,
    project: str | None,
    location: str | None,
    timeout_ms: int,
) -> Any:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeAPIError(
            "google-genai SDK is not installed. Install with: "
            "pip install 'google-genai>=3.12.0' (minimum 3.8.0)."
        ) from exc

    version_str = getattr(genai, "__version__", "")
    if version_str:
        m = re.match(r"^(\d+)\.(\d+)", version_str)
        if m:
            maj, minor = int(m.group(1)), int(m.group(2))
            if maj < 2:
                raise RuntimeAPIError(
                    f"google-genai {version_str} is too old (<2.0.0 uses removed 'outputs' schema). "
                    f"Upgrade to google-genai>=3.8.0 (recommended >=3.12.0)."
                )
            if (maj, minor) < (3, 8):
                _warn(
                    f"google-genai {version_str} is older than recommended 3.8.0+; "
                    f"NB3 v1beta fields may fail."
                )

    if enterprise:
        client = genai.Client(
            enterprise=True,
            project=project,
            location=location or "global",
            http_options=types.HttpOptions(api_version="v1beta1", timeout=timeout_ms),
        )
    else:
        client = genai.Client(
            http_options={"api_version": "v1beta", "timeout": timeout_ms},
        )
    if not hasattr(client, "interactions"):
        raise RuntimeAPIError(
            "Installed google-genai client lacks client.interactions. "
            "Upgrade to google-genai>=3.8.0 (recommended >=3.12.0)."
        )
    return client


def _call_with_retries(
    client: Any,
    payload: dict[str, Any],
    *,
    max_retries: int,
) -> Any:
    _assert_no_forbidden_keys(payload)
    for attempt in range(max_retries + 1):
        try:
            return client.interactions.create(**payload)
        except Exception as exc:
            should_retry, exit_code, message, retry_after = _classify_error(exc)
            if should_retry and attempt < max_retries:
                delay = retry_after if retry_after is not None else (
                    min(60.0, float(2 ** attempt)) + random.uniform(0.0, 0.5)
                )
                _warn(f"{message} — retrying ({attempt + 1}/{max_retries}) in {delay:.2f}s.")
                time.sleep(delay)
                continue
            raise ScriptError(message, exit_code=exit_code) from exc
    raise RuntimeAPIError("Retry loop exhausted unexpectedly.")


def _check_auth(enterprise: bool, project: str | None) -> None:
    google_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if enterprise:
        if not project:
            raise AuthError(
                "--enterprise requires --project ID (or GOOGLE_CLOUD_PROJECT env var)."
            )
        if google_key or gemini_key:
            _warn(
                "Enterprise mode (--enterprise) uses ADC/OAuth, not API keys. "
                "GOOGLE_API_KEY/GEMINI_API_KEY will be ignored for Vertex AI."
            )
        return

    if google_key and gemini_key:
        _warn(
            "Both GOOGLE_API_KEY and GEMINI_API_KEY are set. google-genai SDK uses "
            "GOOGLE_API_KEY (takes precedence), whereas the gemini-api CLI ignores "
            "GOOGLE_API_KEY and uses GEMINI_API_KEY."
        )
    if not google_key and not gemini_key:
        raise AuthError(
            "Missing API key: set paid GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable, "
            "or use --enterprise --project ID --location global with ADC."
        )


def _format_rel_or_str(path: Path) -> str:
    try:
        return path.relative_to(Path.cwd()).as_posix()
    except ValueError:
        return path.as_posix()


def _load_or_init_log(log_path: Path, model: str, mode: str) -> dict[str, Any]:
    if log_path.exists():
        try:
            existing = json.loads(log_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and isinstance(existing.get("entries"), list):
                return existing
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            _warn(f"Existing log {log_path} is unreadable/invalid; starting a fresh log.")
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": model,
        "mode": mode,
        "entries": [],
    }


_MAX_SUGGESTIONS_DEPTH = 128
_MAX_SUGGESTIONS_NODES = 10_000
_MAX_SUGGESTIONS_JSON_DEPTH = 64
_MAX_SUGGESTIONS_JSON_NODES = 4096


def _safe_str(obj: Any) -> str:
    if isinstance(obj, (bytes, bytearray)):
        return obj.decode("utf-8", errors="replace")
    if isinstance(obj, int) and not isinstance(obj, bool):
        try:
            return str(obj)
        except ValueError:
            return f"<int:{obj.bit_length()}-bit>"
    try:
        return str(obj)
    except Exception:
        return f"<unprintable:{type(obj).__name__}>"


def _json_default_safe(obj: Any) -> str:
    return _safe_str(obj)


def _sanitize_json_value(root: Any) -> Any:
    """Iteratively build a cycle-free, depth-bounded, JSON-safe copy of root."""
    result_holder: list[Any] = [None]
    active_ids: set[int] = set()
    node_count = 0

    def _set_root(val: Any) -> None:
        result_holder[0] = val

    stack: list[tuple[Any, ...]] = [("enter", root, 0, _set_root)]

    while stack:
        frame = stack.pop()
        if frame[0] == "exit":
            active_ids.discard(frame[1])
            continue

        _, val, depth, setter = frame
        node_count += 1
        if node_count > _MAX_SUGGESTIONS_JSON_NODES:
            setter("<truncated>")
            continue
        if val is None or isinstance(val, (bool, str)):
            setter(val)
            continue
        if isinstance(val, float):
            setter(val if math.isfinite(val) else str(val))
            continue
        if isinstance(val, int):
            try:
                _ = str(val)
                setter(val)
            except ValueError:
                setter(f"<int:{val.bit_length()}-bit>")
            continue
        if isinstance(val, (bytes, bytearray)):
            setter(val.decode("utf-8", errors="replace"))
            continue
        if isinstance(val, (list, tuple)):
            oid = id(val)
            if oid in active_ids:
                setter("<cycle>")
                continue
            if depth >= _MAX_SUGGESTIONS_JSON_DEPTH:
                setter("<max-depth>")
                continue
            out_list: list[Any] = []
            setter(out_list)
            active_ids.add(oid)
            stack.append(("exit", oid))
            for child in reversed(val):
                stack.append(("enter", child, depth + 1, out_list.append))
            continue
        if isinstance(val, dict):
            oid = id(val)
            if oid in active_ids:
                setter("<cycle>")
                continue
            if depth >= _MAX_SUGGESTIONS_JSON_DEPTH:
                setter("<max-depth>")
                continue
            try:
                dict_items = list(val.items())
            except Exception:
                setter(_safe_str(val))
                continue
            out_dict: dict[str, Any] = {}
            setter(out_dict)
            active_ids.add(oid)
            stack.append(("exit", oid))
            for raw_k, child in reversed(dict_items):
                if isinstance(raw_k, str):
                    k_str = raw_k
                elif raw_k is None:
                    k_str = "null"
                elif isinstance(raw_k, bool):
                    k_str = "true" if raw_k else "false"
                else:
                    k_str = _safe_str(raw_k)

                def _set_key(v: Any, _d: dict[str, Any] = out_dict, _k: str = k_str) -> None:
                    _d[_k] = v

                stack.append(("enter", child, depth + 1, _set_key))
            continue
        setter(_safe_str(val))

    return result_holder[0]


def _normalize_search_suggestions(raw_items: list[Any]) -> list[str]:
    snippets: list[str] = []
    active_ids: set[int] = set()
    node_count = 0

    stack: list[tuple[Any, ...]] = []
    root_id = id(raw_items)
    active_ids.add(root_id)
    stack.append(("exit", root_id))
    if isinstance(raw_items, (list, tuple)):
        for sub in reversed(raw_items):
            stack.append(("enter", sub, 0))
    else:
        stack.append(("enter", raw_items, 0))

    while stack:
        frame = stack.pop()
        if frame[0] == "exit":
            active_ids.discard(frame[1])
            continue

        _, item, depth = frame
        node_count += 1
        if node_count > _MAX_SUGGESTIONS_NODES:
            break
        if item is None:
            continue
        if isinstance(item, (bytes, bytearray)):
            text = item.decode("utf-8", errors="replace")
            if text.strip():
                snippets.append(text)
            continue
        if isinstance(item, str):
            if item.strip():
                snippets.append(item)
            continue
        if isinstance(item, (list, tuple)):
            oid = id(item)
            if oid in active_ids or depth >= _MAX_SUGGESTIONS_DEPTH:
                continue
            active_ids.add(oid)
            stack.append(("exit", oid))
            for sub in reversed(item):
                stack.append(("enter", sub, depth + 1))
            continue
        if isinstance(item, dict):
            oid = id(item)
            if oid in active_ids or depth >= _MAX_SUGGESTIONS_DEPTH:
                continue
            if "rendered_content" in item:
                active_ids.add(oid)
                stack.append(("exit", oid))
                stack.append(("enter", item["rendered_content"], depth + 1))
                continue
            if not item:
                continue
            try:
                dumped = json.dumps(
                    item, ensure_ascii=False, indent=2, default=_json_default_safe, allow_nan=False
                )
            except Exception:
                try:
                    dumped = json.dumps(
                        _sanitize_json_value(item), ensure_ascii=False, indent=2, allow_nan=False
                    )
                except Exception:
                    dumped = _safe_str(item)
            if dumped.strip():
                snippets.append(dumped)
            continue
        try:
            has_rc = hasattr(item, "rendered_content")
            rc_val = getattr(item, "rendered_content") if has_rc else None
        except Exception:
            has_rc = False
            rc_val = None
        if has_rc:
            oid = id(item)
            if oid in active_ids or depth >= _MAX_SUGGESTIONS_DEPTH:
                continue
            active_ids.add(oid)
            stack.append(("exit", oid))
            stack.append(("enter", rc_val, depth + 1))
            continue
        text = _safe_str(item)
        if text.strip():
            snippets.append(text)

    return snippets


def _validate_sidecar_stem(stem: str) -> str:
    if not stem or stem in (".", "..") or "/" in stem or "\\" in stem or "\x00" in stem:
        raise ValidationError(f"Unsafe output stem for search_suggestions sidecar: {stem!r}")
    return stem


def _validate_sidecar_path(out_path: Path, sidecar_stem: str | None = None) -> Path:
    stem = _validate_sidecar_stem(out_path.stem if sidecar_stem is None else sidecar_stem)
    sidecar_name = f"{stem}-search-suggestions.html"
    if sidecar_name in (".", "..") or "/" in sidecar_name or "\\" in sidecar_name or "\x00" in sidecar_name:
        raise ValidationError(f"Unsafe search_suggestions sidecar filename: {sidecar_name!r}")
    parent_real = out_path.parent.resolve(strict=False)
    sidecar_path = out_path.parent / sidecar_name
    if sidecar_path.is_symlink() and sidecar_path.resolve(strict=False).parent != parent_real:
        raise ValidationError(
            f"Refusing escaping pre-existing symlink for search_suggestions sidecar: {sidecar_path}"
        )
    if sidecar_path.exists() and sidecar_path.is_dir():
        raise ValidationError(
            f"search_suggestions sidecar path is an existing directory: {sidecar_path}"
        )
    if sidecar_path.resolve(strict=False).parent != parent_real:
        raise ValidationError(f"Refusing traversal path for search_suggestions sidecar: {sidecar_path}")
    return sidecar_path


def _assign_collision_free_sidecar_stems(jobs: list[PreparedJob]) -> None:
    """Disambiguate colliding (parent_dir, stem) targets in --manifest mode."""
    groups: dict[tuple[Path, str], list[PreparedJob]] = {}
    for job in jobs:
        key = (job.out_path.parent.resolve(strict=False), job.out_path.stem.casefold())
        groups.setdefault(key, []).append(job)

    used_by_dir: dict[Path, set[str]] = {}
    # Reserve non-colliding stems first so disambiguated names never collide with them.
    for (parent_real, stem_cf), grp in groups.items():
        if len(grp) == 1:
            used_by_dir.setdefault(parent_real, set()).add(stem_cf)

    for (parent_real, _stem_cf), grp in groups.items():
        if len(grp) <= 1:
            continue
        used = used_by_dir.setdefault(parent_real, set())
        for job in grp:
            base_stem = job.out_path.stem
            ext_slug = _SAFE_SLUG_RE.sub("_", job.out_path.suffix.lstrip(".").lower()).strip("._")
            id_slug = _SAFE_SLUG_RE.sub("_", job.slide_id).strip("._") or "slide"
            candidates: list[str] = []
            if ext_slug:
                candidates.append(f"{base_stem}-{ext_slug}")
            candidates.append(f"{base_stem}-{id_slug}")
            if ext_slug:
                candidates.append(f"{base_stem}-{ext_slug}-{id_slug}")
            chosen: str | None = None
            for cand in candidates:
                if cand.casefold() not in used:
                    chosen = cand
                    break
            if chosen is None:
                n = 2
                while f"{base_stem}-{id_slug}-{n}".casefold() in used:
                    n += 1
                chosen = f"{base_stem}-{id_slug}-{n}"
            used.add(chosen.casefold())
            job.sidecar_stem = chosen
            job.warnings.append(
                f"Sidecar stem disambiguated due to shared output stem '{base_stem}': "
                f"'{chosen}-search-suggestions.html'."
            )


def _save_search_suggestions_sidecar(
    out_path: Path,
    snippets: list[str],
    *,
    sidecar_stem: str | None = None,
) -> Path:
    sidecar_path = _validate_sidecar_path(out_path, sidecar_stem)
    atomic_write_bytes(
        sidecar_path,
        "\n\n".join(snippets).encode("utf-8", errors="backslashreplace"),
    )
    return sidecar_path


def _make_log_entry(
    job: PreparedJob,
    interaction_id: str | None,
    saved_files: list[tuple[Path, bytes]],
    *,
    search_suggestions: list[str] | None = None,
    search_suggestions_file: str | None = None,
) -> dict[str, Any]:
    output_files = [_format_rel_or_str(p) for p, _ in saved_files]
    if len(saved_files) == 1:
        file_sha256: str | dict[str, str] = hashlib.sha256(saved_files[0][1]).hexdigest()
    else:
        file_sha256 = {
            _format_rel_or_str(p): hashlib.sha256(d).hexdigest()
            for p, d in saved_files
        }
    prompt_sha256 = (
        hashlib.sha256(job.prompt.encode("utf-8", errors="backslashreplace")).hexdigest()
        if job.prompt is not None
        else None
    )
    entry: dict[str, Any] = {
        "slide_id": job.slide_id,
        "output_files": output_files,
        "interaction_id": interaction_id,
        "model": job.model,
        "aspect_ratio": job.aspect_ratio,
        "image_size": job.image_size,
        "mime_type": job.mime_type,
        "background": job.background,
        "thinking_level": job.thinking_level,
        "task": job.task,
        "estimated_cost_usd": job.estimated_cost_usd,
        "prompt_sha256": prompt_sha256,
        "file_sha256": file_sha256,
    }
    if search_suggestions:
        entry["search_suggestions"] = list(search_suggestions)
        if search_suggestions_file is not None:
            entry["search_suggestions_file"] = search_suggestions_file
    return entry


# ---------------------------------------------------------------------------
# CLI parser & entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description=(
            "Generate presentation slides using gemini-nano-banana-3 via the "
            "Google GenAI Interactions API (v1beta / Enterprise v1beta1)."
        ),
    )
    src = p.add_mutually_exclusive_group()
    src.add_argument("--prompt", help="Text prompt for single-slide generation.")
    src.add_argument("--prompt-file", type=Path, help="Path to UTF-8 text file containing prompt.")
    src.add_argument("--manifest", type=Path, help="JSON manifest (list or {'defaults', 'slides'}).")

    p.add_argument("--out", type=Path, help="Output file path for single job.")
    p.add_argument("--out-dir", type=Path, default=Path("images"), help="Output directory (default: ./images).")

    # Default=None distinguishes omitted flags from explicit flags for merge & cross-flag guards.
    p.add_argument("--model", default=None, help=f"Model ID (default: {DEFAULT_MODEL}).")
    p.add_argument(
        "--allow-legacy-model",
        action="store_true",
        default=None,
        help="Permit active legacy GA siblings with warnings (never unlocks typos/previews/shut-down models).",
    )
    p.add_argument("--aspect-ratio", default=None, help="Aspect ratio (default: 16:9; omitted for upscale/mask).")
    p.add_argument("--image-size", default=None, help="Output tier: 1K, 2K, 4K, 8K (default: 2K).")
    p.add_argument("--mime-type", default=None, help="Output MIME: image/png or image/jpeg (default: image/png).")
    p.add_argument("--background", default=None, help="Background: auto, opaque, transparent (default: opaque).")
    p.add_argument("--thinking-level", default=None, help="Thinking level: minimal, medium, high (default: medium).")
    p.add_argument("--task", default=None, help="Specialized task: upscale or svg_layering.")
    p.add_argument("--ref", action="append", type=Path, default=[], help="Reference image path (repeatable, max 14).")
    p.add_argument("--base-image", type=Path, default=None, help="Base image for hard-mask editing.")
    p.add_argument("--mask", type=Path, default=None, help="Lossless binary PNG mask (no alpha) for hard-mask editing.")
    p.add_argument("--previous-interaction-id", default=None, help="Interaction ID for stateful multi-turn revision.")
    p.add_argument("--search", action="store_true", default=None, help="Enable google_search grounding tool.")
    p.add_argument("--search-types", default=None, help="Comma-separated search types: web_search,image_search.")
    p.add_argument("--no-store", action="store_true", default=None, help="Set store=False on request.")

    p.add_argument("--enterprise", action="store_true", help="Use Gemini Platform / Vertex AI (v1beta1, ADC).")
    p.add_argument("--project", default=None, help="GCP project ID (required for --enterprise unless GOOGLE_CLOUD_PROJECT set).")
    p.add_argument("--location", default=None, help="Enterprise location (must be 'global').")

    p.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS, help="HTTP timeout in ms (>=1000, default: 300000).")
    p.add_argument("--max-retries", type=int, default=DEFAULT_MAX_RETRIES, help="Max retries for transient errors (default: 3).")
    p.add_argument("--log", type=Path, default=None, help="Path to generation-log.json (default <out-dir>/generation-log.json for manifest).")
    p.add_argument("--batch-estimate", action="store_true", help="Include 50%%-off Batch API cost estimate in --dry-run.")
    p.add_argument("--clean-alpha", action="store_true", help="Opt-in: zero alpha < 16 on transparent PNG outputs.")
    p.add_argument("--dry-run", action="store_true", help="Validate and emit sanitized JSON payload + estimate without SDK/API key.")
    return p


def _build_dry_run_output(
    jobs: list[PreparedJob],
    *,
    is_manifest: bool,
    enterprise: bool,
    project: str | None,
    location: str | None,
    timeout_ms: int,
    max_retries: int,
    batch_estimate: bool,
) -> dict[str, Any]:
    mode = "enterprise_v1beta1" if enterprise else "developer_v1beta"
    api_version = "v1beta1" if enterprise else "v1beta"
    job_reports: list[dict[str, Any]] = []
    total_std: Decimal | None = Decimal("0")
    total_batch: Decimal | None = Decimal("0")

    for job in jobs:
        if job.estimated_cost_usd is None:
            total_std = None
            total_batch = None
        else:
            if total_std is not None:
                total_std += Decimal(str(job.estimated_cost_usd))
            if total_batch is not None and job.batch_estimated_cost_usd is not None:
                total_batch += Decimal(str(job.batch_estimated_cost_usd))

        entry: dict[str, Any] = {
            "slide_id": job.slide_id,
            "out": job.out_path.as_posix(),
            "model": job.model,
            "expected_pixels": (
                {"width": job.expected_pixels[0], "height": job.expected_pixels[1]}
                if job.expected_pixels is not None
                else None
            ),
            "estimated_cost_usd": job.estimated_cost_usd,
            "raw_inline_bytes": job.raw_inline_bytes,
            "estimated_base64_bytes": job.estimated_b64_bytes,
            "payload": _sanitize_payload_for_dry_run(job.payload),
            "warnings": job.warnings,
            "pricing_notes": job.pricing_notes,
        }
        if batch_estimate:
            entry["batch_estimated_cost_usd"] = job.batch_estimated_cost_usd
        job_reports.append(entry)

    out: dict[str, Any] = {
        "dry_run": True,
        "mode": mode,
        "api_version": api_version,
        "timeout_ms": timeout_ms,
        "max_retries": max_retries,
        "job_count": len(jobs),
    }
    if enterprise:
        out["enterprise"] = True
        out["project"] = project
        out["location"] = location
    if is_manifest:
        out["total_estimated_cost_usd"] = float(total_std.quantize(Decimal("0.000001"))) if total_std is not None else None
        if batch_estimate:
            out["total_batch_estimated_cost_usd"] = (
                float(total_batch.quantize(Decimal("0.000001"))) if total_batch is not None else None
            )
        out["jobs"] = job_reports
    else:
        single = job_reports[0]
        out.update(single)
        out["total_estimated_cost_usd"] = single["estimated_cost_usd"]
        if batch_estimate:
            out["total_batch_estimated_cost_usd"] = single["batch_estimated_cost_usd"]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        # Global scalar flag checks.
        if args.timeout_ms < MIN_TIMEOUT_MS:
            raise ValidationError(
                f"--timeout-ms must be >= {MIN_TIMEOUT_MS} ms (got {args.timeout_ms}; "
                f"note: value is milliseconds, not seconds!)."
            )
        if args.max_retries < 0:
            raise ValidationError(f"--max-retries must be >= 0 (got {args.max_retries}).")
        if args.max_retries > 10:
            _warn(f"--max-retries {args.max_retries} is high; consider <= 5.")

        if args.out_dir.exists() and not args.out_dir.is_dir():
            raise ValidationError(f"--out-dir exists and is not a directory: {args.out_dir}")

        # Enterprise / Vertex AI checks.
        if not args.enterprise and (args.project is not None or args.location is not None):
            raise ValidationError("--project and --location require --enterprise.")
        project: str | None = None
        location: str | None = None
        if args.enterprise:
            project = args.project if args.project is not None else os.environ.get("GOOGLE_CLOUD_PROJECT")
            if not project or not project.strip():
                raise ValidationError(
                    "--enterprise requires --project ID (or GOOGLE_CLOUD_PROJECT env var)."
                )
            project = project.strip()
            location = args.location if args.location is not None else "global"
            if location != "global":
                raise ValidationError(
                    f"Enterprise --location must be 'global' (got {location!r}; "
                    f"regional endpoints return HTTP 400/404 for gemini-nano-banana-3)."
                )

        cli_overrides = _cli_explicit_overrides(args)
        is_manifest = args.manifest is not None

        if is_manifest:
            if args.out is not None:
                raise ValidationError("--out cannot be combined with --manifest; use --out-dir.")
            if args.base_image is not None or args.mask is not None:
                raise ValidationError(
                    "--base-image/--mask cannot be set globally with --manifest; specify per slide job."
                )
            jobs = _load_manifest_jobs(
                args.manifest,
                cli_overrides=cli_overrides,
                out_dir=args.out_dir,
                enterprise=args.enterprise,
                project=project,
                location=location,
                clean_alpha=args.clean_alpha,
            )
        else:
            merged: dict[str, Any] = dict(cli_overrides)
            if args.prompt is not None:
                merged["prompt"] = args.prompt
            if args.prompt_file is not None:
                merged["prompt_file"] = str(args.prompt_file)
            if args.base_image is not None:
                merged["base_image"] = str(args.base_image)
            if args.mask is not None:
                merged["mask"] = str(args.mask)
            explicit_keys = set(cli_overrides.keys())
            job = _prepare_single_job(
                slide_id=args.out.stem if args.out is not None else "slide-01",
                merged=merged,
                explicit_keys=explicit_keys,
                out_path=args.out,
                out_dir=args.out_dir,
                base_dir=Path.cwd(),
                enterprise=args.enterprise,
                project=project,
                location=location,
                clean_alpha=args.clean_alpha,
            )
            _validate_sidecar_path(job.out_path, job.sidecar_stem)
            jobs = [job]

        # Print warnings on stderr for non-dry-run; in dry-run they are also in JSON.
        if args.dry_run:
            # Surface dual-key precedence notice safely without needing a key in dry-run.
            if (
                not args.enterprise
                and os.environ.get("GOOGLE_API_KEY", "").strip()
                and os.environ.get("GEMINI_API_KEY", "").strip()
            ):
                _warn(
                    "Both GOOGLE_API_KEY and GEMINI_API_KEY are set. google-genai SDK uses "
                    "GOOGLE_API_KEY (takes precedence), whereas the gemini-api CLI ignores "
                    "GOOGLE_API_KEY and uses GEMINI_API_KEY."
                )
            report = _build_dry_run_output(
                jobs,
                is_manifest=is_manifest,
                enterprise=args.enterprise,
                project=project,
                location=location,
                timeout_ms=args.timeout_ms,
                max_retries=args.max_retries,
                batch_estimate=args.batch_estimate,
            )
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        for job in jobs:
            for w in job.warnings:
                _warn(f"[{job.slide_id}] {w}")

        # Auth & lazy SDK initialization.
        _check_auth(args.enterprise, project)
        client = _create_client(
            enterprise=args.enterprise,
            project=project,
            location=location,
            timeout_ms=args.timeout_ms,
        )

        mode = "enterprise_v1beta1" if args.enterprise else "developer_v1beta"
        log_path: Path | None = args.log
        if log_path is None and is_manifest:
            log_path = args.out_dir / "generation-log.json"
        log_data = _load_or_init_log(log_path, jobs[0].model, mode) if log_path is not None else None

        succeeded = 0
        for job in jobs:
            try:
                interaction = _call_with_retries(client, job.payload, max_retries=args.max_retries)
                interaction_id, outputs, search_suggestions = _extract_outputs(interaction)
                norm_suggestions = _normalize_search_suggestions(search_suggestions)
                assigned = _assign_output_paths(job.out_path, outputs, task=job.task)
                saved: list[tuple[Path, bytes]] = []
                for dest, raw_bytes, mime in assigned:
                    final_bytes = _inspect_and_optionally_clean_alpha(
                        raw_bytes,
                        mime,
                        background=job.background,
                        clean_alpha=args.clean_alpha,
                        filename=dest.name,
                    )
                    atomic_write_bytes(dest, final_bytes)
                    saved.append((dest, final_bytes))
                    print(f"Saved: {dest} ({mime}, {len(final_bytes):,} bytes)")

                suggestions_file_str: str | None = None
                if norm_suggestions:
                    sidecar_path = _save_search_suggestions_sidecar(
                        job.out_path, norm_suggestions, sidecar_stem=job.sidecar_stem
                    )
                    suggestions_file_str = _format_rel_or_str(sidecar_path)
                    print(
                        f"INFO: [{job.slide_id}] Saved search_suggestions ({len(norm_suggestions)} block(s)) -> "
                        f"{sidecar_path}; display to end users per Google Search / image_search ToS.",
                        file=sys.stderr,
                    )

                if log_path is not None and log_data is not None:
                    log_data["entries"].append(
                        _make_log_entry(
                            job,
                            interaction_id,
                            saved,
                            search_suggestions=norm_suggestions,
                            search_suggestions_file=suggestions_file_str,
                        )
                    )
                    atomic_write_json(log_path, log_data)
                succeeded += 1
            except ScriptError as exc:
                if is_manifest:
                    print(
                        f"ERROR: [{job.slide_id}] {_redact_secrets(str(exc))} "
                        f"(completed {succeeded}/{len(jobs)} slides before failure)",
                        file=sys.stderr,
                    )
                else:
                    print(f"ERROR: {_redact_secrets(str(exc))}", file=sys.stderr)
                return exc.exit_code

        if is_manifest and log_path is not None:
            print(f"Completed {succeeded}/{len(jobs)} slides. Log: {log_path}")
        return 0

    except ScriptError as exc:
        print(f"ERROR: {_redact_secrets(str(exc))}", file=sys.stderr)
        return exc.exit_code
    except Exception as exc:  # pragma: no cover - defensive fallback
        print(f"ERROR: Unexpected failure ({type(exc).__name__}): {_redact_secrets(str(exc))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
