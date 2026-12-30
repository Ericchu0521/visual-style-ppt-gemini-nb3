#!/usr/bin/env python3
"""Assemble image-only full-bleed slides into a PowerPoint (.pptx) deck.

Dependencies:
  - Python 3.11+ stdlib
  - Pillow (lazy import; required for image verification and --dry-run)
  - python-pptx (lazy import; required for live .pptx assembly ONLY, NOT --dry-run)

Exit codes:
  0  Success (including --dry-run)
  1  Runtime / IO / missing dependency error
  2  Validation / usage error (missing/corrupt images, naming/ratio violations)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import io
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sys
import tempfile
import unicodedata
import warnings
import zipfile
import zlib

# ---------------------------------------------------------------------------
# Constants (PROJECT.md Interface Contract #4 & ECMA-376 p:sldSz bounds)
# ---------------------------------------------------------------------------

EMU_PER_INCH = 914_400
MIN_SLIDE_IN = 1.0
MAX_SLIDE_IN = 56.0
MIN_SLIDE_EMU = int(MIN_SLIDE_IN * EMU_PER_INCH)   # 914_400
MAX_SLIDE_EMU = int(MAX_SLIDE_IN * EMU_PER_INCH)   # 51_206_400
BASE_SHORT_IN = 7.5
RATIO_DRIFT_TOLERANCE = 0.02

NB3_ASPECT_RATIOS: tuple[str, ...] = (
    "1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1",
    "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9",
)
SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})
EXT_TO_EXPECTED_FORMAT: dict[str, str] = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".webp": "WEBP",
}
ALLOWED_PIL_FORMATS: frozenset[str] = frozenset({"PNG", "JPEG", "WEBP", "MPO"})
KNOWN_OTHER_IMAGE_EXTS: frozenset[str] = frozenset({
    ".gif", ".bmp", ".tif", ".tiff", ".avif", ".heic", ".heif", ".ico", ".svg", ".webp2",
})
STRICT_SLIDE_RE = re.compile(r"^slide-([0-9]+)\.(?:png|jpe?g|webp)\Z", re.IGNORECASE | re.ASCII)
LAYER_COMPANION_RE = re.compile(r"^slide-([0-9]+)-layer-[0-9]+\.(?:png|jpe?g|webp)\Z", re.IGNORECASE | re.ASCII)
PREVIEW_COMPANION_RE = re.compile(r"^slide-([0-9]+)-preview(?:-[0-9]+)?\.(?:png|jpe?g|webp)\Z", re.IGNORECASE | re.ASCII)
_SLIDE_SORT_RE = re.compile(
    r"^slide-([0-9]+)(-preview(?:-[0-9]+)?|-layer-[0-9]+)?\.(png|jpe?g|webp)\Z",
    re.IGNORECASE | re.ASCII,
)
_ADAM7_PASSES: tuple[tuple[int, int, int, int], ...] = (
    (0, 0, 8, 8),
    (4, 0, 8, 8),
    (0, 4, 4, 8),
    (2, 0, 4, 4),
    (0, 2, 2, 4),
    (1, 0, 2, 2),
    (0, 1, 1, 2),
)
OS_JUNK_NAMES: frozenset[str] = frozenset({".ds_store", "thumbs.db", "desktop.ini"})
STRICT_ALLOWED_METADATA_NAMES: frozenset[str] = frozenset({"generation-log.json"})
_ASCII_DIGITS_RE = re.compile(r"([0-9]+)")
_RATIO_RE = re.compile(r"^([0-9]+):([0-9]+)\Z", re.ASCII)


# ---------------------------------------------------------------------------
# Exceptions & dataclasses
# ---------------------------------------------------------------------------


class ScriptError(Exception):
    exit_code: int = 1


class ValidationError(ScriptError):
    exit_code = 2


class RuntimeAssembleError(ScriptError):
    exit_code = 1


@dataclass
class SlideInfo:
    index: int
    path: Path
    filename: str
    actual_format: str
    file_size_bytes: int
    raw_width_px: int
    raw_height_px: int
    exif_orientation: int | None
    width_px: int
    height_px: int
    n_frames: int
    pptx_native: bool
    will_convert_to_png: bool
    format_mismatch: bool
    warnings: list[str] = field(default_factory=list)
    drift_pct: float = 0.0
    ratio_mismatch: bool = False
    fit_mode: str = "full-bleed"
    left_emu: int = 0
    top_emu: int = 0
    pic_width_emu: int = 0
    pic_height_emu: int = 0


# ---------------------------------------------------------------------------
# Sorting, discovery & validation helpers
# ---------------------------------------------------------------------------


def _warn(msg: str) -> None:
    print(f"WARNING: {msg}", file=sys.stderr)


def _info(msg: str) -> None:
    print(f"INFO: {msg}", file=sys.stderr)


def natural_sort_key(path: Path) -> tuple[tuple[tuple[int, int | str], ...], str, str]:
    name = unicodedata.normalize("NFC", path.name)
    m = _SLIDE_SORT_RE.match(name)
    if m:
        comp = m.group(2) or ""
        ext_part = "." + m.group(3)
        if not comp:
            comp_rank = 0
        elif comp.casefold() == "-preview":
            comp_rank = 1
        elif comp.casefold().startswith("-preview-"):
            comp_rank = 2
        else:
            comp_rank = 3
        tokens: list[tuple[int, int | str]] = [
            (1, name[:6].casefold()),
            (0, int(m.group(1))),
            (0, comp_rank),
        ]
        for part in _ASCII_DIGITS_RE.split(comp + ext_part):
            if not part:
                continue
            if part.isascii() and part.isdigit():
                tokens.append((0, int(part)))
            else:
                tokens.append((1, part.casefold()))
        return (tuple(tokens), name, os.fspath(path))

    parts = _ASCII_DIGITS_RE.split(name)
    tokens = []
    for part in parts:
        if not part:
            continue
        if part.isascii() and part.isdigit():
            tokens.append((0, int(part)))
        else:
            tokens.append((1, part.casefold()))
    return (tuple(tokens), name, os.fspath(path))


def is_thumbnail_board(path: Path) -> bool:
    return path.stem.casefold() == "thumbnail-board" and path.suffix.casefold() in SUPPORTED_EXTENSIONS


def is_os_junk(name: str) -> bool:
    low = name.casefold()
    return low in OS_JUNK_NAMES or name.startswith("._")


def _discover_from_dir(
    images_dir: Path,
    *,
    strict_naming: bool,
) -> tuple[list[Path], list[dict[str, str]], list[str]]:
    if not images_dir.exists():
        raise ValidationError(f"--images-dir does not exist: {images_dir}")
    if not images_dir.is_dir():
        raise ValidationError(f"--images-dir is not a directory: {images_dir}")

    accepted: list[Path] = []
    excluded: list[dict[str, str]] = []
    strict_errors: list[str] = []
    warnings_list: list[str] = []

    try:
        entries = list(os.scandir(images_dir))
    except OSError as exc:
        raise ValidationError(f"Cannot list --images-dir {images_dir}: {exc}") from exc

    for entry in entries:
        p = Path(entry.path)
        name = entry.name
        try:
            is_dir = entry.is_dir(follow_symlinks=True)
        except OSError as exc:
            if entry.is_symlink():
                raise ValidationError(f"Broken symlink in --images-dir: {p} ({exc})") from exc
            raise ValidationError(f"Cannot stat entry in --images-dir: {p} ({exc})") from exc

        if is_dir:
            excluded.append({"path": str(p.resolve(strict=False)), "filename": name, "reason": "subdirectory"})
            continue
        if is_os_junk(name):
            excluded.append({"path": str(p.resolve(strict=False)), "filename": name, "reason": "os-junk"})
            continue
        if is_thumbnail_board(p):
            _info(f"excluding thumbnail board: {name}")
            excluded.append({"path": str(p.resolve(strict=False)), "filename": name, "reason": "thumbnail-board"})
            continue
        if name.casefold() in STRICT_ALLOWED_METADATA_NAMES:
            excluded.append({"path": str(p.resolve(strict=False)), "filename": name, "reason": "metadata-file"})
            continue

        suffix = p.suffix.casefold()
        if strict_naming:
            if STRICT_SLIDE_RE.match(name):
                accepted.append(p)
            elif suffix in SUPPORTED_EXTENSIONS or suffix in KNOWN_OTHER_IMAGE_EXTS:
                strict_errors.append(name)
            else:
                msg = f"Ignoring non-image file under --strict-naming: {name}"
                warnings_list.append(msg)
                _warn(msg)
                excluded.append({
                    "path": str(p.resolve(strict=False)),
                    "filename": name,
                    "reason": "non-image-extension",
                })
        else:
            if suffix in SUPPORTED_EXTENSIONS:
                accepted.append(p)
            else:
                if suffix in KNOWN_OTHER_IMAGE_EXTS:
                    msg = f"Skipping unsupported image extension: {name}"
                    warnings_list.append(msg)
                    _warn(msg)
                excluded.append({
                    "path": str(p.resolve(strict=False)),
                    "filename": name,
                    "reason": "non-image-extension",
                })

    if strict_errors:
        raise ValidationError(
            "--strict-naming rejected unexpected image filename(s) "
            f"(expected ^slide-[0-9]+.(png|jpg|jpeg|webp)$): {', '.join(sorted(strict_errors))}"
        )

    if not strict_naming and accepted:
        base_slide_nums: set[int] = set()
        for p in accepted:
            bm = STRICT_SLIDE_RE.match(p.name)
            if bm:
                base_slide_nums.add(int(bm.group(1)))

        filtered: list[Path] = []
        for p in accepted:
            if LAYER_COMPANION_RE.match(p.name):
                _info(f"skipping layer companion (pass explicitly via --images if needed): {p.name}")
                excluded.append({
                    "path": str(p.resolve(strict=False)),
                    "filename": p.name,
                    "reason": "layer-companion",
                })
                continue
            pm = PREVIEW_COMPANION_RE.match(p.name)
            if pm:
                snum = int(pm.group(1))
                if snum in base_slide_nums:
                    _info(
                        f"skipping preview companion (base raster slide #{snum} exists; "
                        f"pass explicitly via --images if needed): {p.name}"
                    )
                    excluded.append({
                        "path": str(p.resolve(strict=False)),
                        "filename": p.name,
                        "reason": "preview-companion",
                    })
                    continue
                _info(f"keeping preview companion as slide #{snum} (no base raster slide-{snum:02d}.* found): {p.name}")
            filtered.append(p)
        accepted = filtered

    return accepted, excluded, warnings_list


def _discover_from_list(
    paths: list[Path],
    *,
    strict_naming: bool,
) -> tuple[list[Path], list[dict[str, str]], list[str]]:
    accepted: list[Path] = []
    excluded: list[dict[str, str]] = []
    warnings_list: list[str] = []
    seen_real: set[Path] = set()

    for p in paths:
        if not p.exists():
            raise ValidationError(f"Image file not found: {p}")
        if not p.is_file():
            raise ValidationError(f"Image path is not a regular file: {p}")
        if is_thumbnail_board(p):
            _info(f"excluding thumbnail board: {p.name}")
            excluded.append({
                "path": str(p.resolve(strict=False)),
                "filename": p.name,
                "reason": "thumbnail-board",
            })
            continue
        if p.suffix.casefold() not in SUPPORTED_EXTENSIONS:
            raise ValidationError(
                f"Unsupported image extension for {p} (allowed: {sorted(SUPPORTED_EXTENSIONS)})."
            )
        if strict_naming and not STRICT_SLIDE_RE.match(p.name):
            raise ValidationError(
                rf"--strict-naming rejected {p.name!r} (expected ^slide-[0-9]+\.(png|jpg|jpeg|webp)$)."
            )
        rp = p.resolve()
        if rp in seen_real:
            msg = f"Duplicate image path passed: {p}"
            warnings_list.append(msg)
            _warn(msg)
        seen_real.add(rp)
        accepted.append(p)

    return accepted, excluded, warnings_list


def _check_slide_numbering(
    sorted_paths: list[Path],
    *,
    strict_naming: bool,
    warnings_list: list[str],
) -> None:
    index_to_names: dict[int, list[str]] = {}
    all_strict = True
    for p in sorted_paths:
        m = STRICT_SLIDE_RE.match(p.name)
        if m:
            idx = int(m.group(1))
            index_to_names.setdefault(idx, []).append(p.name)
        else:
            all_strict = False

    duplicates = {idx: names for idx, names in index_to_names.items() if len(names) > 1}
    if duplicates:
        desc = "; ".join(f"#{idx}: {names}" for idx, names in sorted(duplicates.items()))
        if strict_naming:
            raise ValidationError(f"--strict-naming rejected duplicate slide index/indices: {desc}")
        msg = f"Duplicate slide index/indices detected: {desc}"
        warnings_list.append(msg)
        _warn(msg)

    if all_strict and index_to_names:
        nums = sorted(index_to_names.keys())
        expected = set(range(nums[0], nums[-1] + 1))
        gaps = sorted(expected - set(nums))
        if gaps:
            msg = f"Non-contiguous slide numbering; missing index/indices: {gaps}"
            warnings_list.append(msg)
            _warn(msg)


def _import_pil() -> tuple[type, type, type]:
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
        return Image, ImageOps, UnidentifiedImageError
    except ImportError as exc:
        raise RuntimeAssembleError(
            "Pillow is required for image inspection. Install with: pip install 'Pillow>=10.0.0'"
        ) from exc


def _inspect_slides(paths: list[Path]) -> list[SlideInfo]:
    Image, ImageOps, UnidentifiedImageError = _import_pil()
    slides: list[SlideInfo] = []
    errors: list[str] = []

    for idx, path in enumerate(paths, start=1):
        slide_warnings: list[str] = []
        try:
            st = path.stat()
        except OSError as exc:
            errors.append(f"{path.name}: cannot stat file ({exc})")
            continue
        if not stat.S_ISREG(st.st_mode):
            errors.append(f"{path.name}: not a regular file")
            continue
        if st.st_size == 0:
            errors.append(f"{path.name}: empty file (0 bytes)")
            continue

        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                # Pass 1: verify() catches structural errors such as missing PNG IEND / bad CRC.
                with Image.open(path) as im:
                    im.verify()
                # Pass 2: fresh re-open + load() catches truncated streams such as missing JPEG EOI.
                with Image.open(path) as im:
                    actual_format = (im.format or "").upper()
                    n_frames = int(getattr(im, "n_frames", 1))
                    exif_orientation = im.getexif().get(274)
                    raw_w, raw_h = im.size
                    raw_mode = im.mode
                    has_trns_info = "transparency" in im.info
                    im.load()
                    if exif_orientation in (2, 3, 4, 5, 6, 7, 8):
                        oriented = ImageOps.exif_transpose(im)
                        width, height = oriented.size
                    else:
                        width, height = raw_w, raw_h
            for w_rec in caught:
                w_msg = f"{path.name}: {w_rec.message}"
                slide_warnings.append(w_msg)
                _warn(w_msg)
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            errors.append(f"{path.name}: corrupt or unreadable image ({exc})")
            continue

        if width <= 0 or height <= 0:
            errors.append(f"{path.name}: invalid dimensions {width}x{height}")
            continue
        if actual_format not in ALLOWED_PIL_FORMATS:
            errors.append(
                f"{path.name}: unsupported image format {actual_format!r} (allowed: {sorted(ALLOWED_PIL_FORMATS)})"
            )
            continue

        expected_fmt = EXT_TO_EXPECTED_FORMAT[path.suffix.casefold()]
        format_mismatch = actual_format != expected_fmt and not (
            expected_fmt == "JPEG" and actual_format == "MPO"
        )
        if format_mismatch:
            msg = (
                f"{path.name}: file extension expects {expected_fmt}, "
                f"but actual image format is {actual_format}."
            )
            slide_warnings.append(msg)
            _warn(msg)

        if actual_format == "WEBP":
            msg = (
                f"{path.name}: WebP is not natively supported by python-pptx; "
                f"it will be transcoded in memory to lossless PNG during assembly."
            )
            slide_warnings.append(msg)
            _warn(msg)
        elif actual_format == "MPO":
            msg = (
                f"{path.name}: MPO container detected; primary frame will be extracted "
                f"in memory to lossless PNG during assembly."
            )
            slide_warnings.append(msg)
            _warn(msg)

        if exif_orientation in (2, 3, 4, 5, 6, 7, 8):
            msg = (
                f"{path.name}: EXIF Orientation={exif_orientation} detected; "
                f"image will be transposed in memory to PNG ({width}x{height}) to prevent rotation bugs."
            )
            slide_warnings.append(msg)
            _warn(msg)

        if n_frames > 1:
            msg = f"{path.name}: multi-frame image ({n_frames} frames); only frame 0 will be embedded."
            slide_warnings.append(msg)
            _warn(msg)

        is_16bit_trns = False
        if actual_format == "PNG" and (raw_mode.startswith("I;16") or has_trns_info):
            try:
                with path.open("rb") as f:
                    head = f.read(33)
                if len(head) >= 26 and head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
                    is_16bit_trns = head[24] == 16 and head[25] in (0, 2) and has_trns_info
            except OSError:
                is_16bit_trns = False

        pptx_native = actual_format in {"PNG", "JPEG"}
        will_convert = (
            actual_format in {"WEBP", "MPO"}
            or exif_orientation in (2, 3, 4, 5, 6, 7, 8)
            or n_frames > 1
            or is_16bit_trns
        )
        slides.append(
            SlideInfo(
                index=idx,
                path=path.resolve(),
                filename=path.name,
                actual_format=actual_format,
                file_size_bytes=st.st_size,
                raw_width_px=raw_w,
                raw_height_px=raw_h,
                exif_orientation=int(exif_orientation) if exif_orientation is not None else None,
                width_px=width,
                height_px=height,
                n_frames=n_frames,
                pptx_native=pptx_native,
                will_convert_to_png=will_convert,
                format_mismatch=format_mismatch,
                warnings=slide_warnings,
            )
        )

    if errors:
        raise ValidationError("Image validation failed:\n  - " + "\n  - ".join(errors))
    return slides


# ---------------------------------------------------------------------------
# Aspect-ratio math & placement
# ---------------------------------------------------------------------------


def compute_slide_size_emu(ratio_w: int, ratio_h: int) -> tuple[int, int]:
    if ratio_w <= 0 or ratio_h <= 0:
        raise ValidationError("Aspect ratio values must be positive integers.")
    aspect = ratio_w / ratio_h
    if aspect > MAX_SLIDE_IN / MIN_SLIDE_IN or aspect < MIN_SLIDE_IN / MAX_SLIDE_IN:
        raise ValidationError(
            f"Aspect ratio {ratio_w}:{ratio_h} exceeds PowerPoint slide dimension limits (1-56 in)."
        )
    if aspect >= 1.0:
        h_in = BASE_SHORT_IN
        w_in = h_in * aspect
        if w_in > MAX_SLIDE_IN:
            w_in = MAX_SLIDE_IN
            h_in = w_in / aspect
    else:
        w_in = BASE_SHORT_IN
        h_in = w_in / aspect
        if h_in > MAX_SLIDE_IN:
            h_in = MAX_SLIDE_IN
            w_in = h_in * aspect
    w_emu = max(MIN_SLIDE_EMU, min(MAX_SLIDE_EMU, round(w_in * EMU_PER_INCH)))
    h_emu = max(MIN_SLIDE_EMU, min(MAX_SLIDE_EMU, round(h_in * EMU_PER_INCH)))
    return w_emu, h_emu


def resolve_deck_size(
    aspect_ratio_arg: str,
    first_slide: SlideInfo,
) -> tuple[str, str, int, int]:
    mode = aspect_ratio_arg.strip()
    if mode.lower() == "auto":
        w, h = first_slide.width_px, first_slide.height_px
        g = math.gcd(w, h)
        label = f"{w // g}:{h // g}"
        w_emu, h_emu = compute_slide_size_emu(w, h)
        return "auto", label, w_emu, h_emu

    m = _RATIO_RE.match(mode)
    if not m:
        raise ValidationError(
            f"Invalid --aspect-ratio {aspect_ratio_arg!r}. Use 'auto' or positive integer 'W:H' "
            f"(NB3 ratios: {', '.join(NB3_ASPECT_RATIOS)})."
        )
    rw, rh = int(m.group(1)), int(m.group(2))
    w_emu, h_emu = compute_slide_size_emu(rw, rh)
    return "explicit", f"{rw}:{rh}", w_emu, h_emu


def compute_placements(
    slides: list[SlideInfo],
    deck_w_emu: int,
    deck_h_emu: int,
    *,
    deck_ratio_label: str,
    allow_mixed_ratios: bool,
) -> None:
    deck_ratio = deck_w_emu / deck_h_emu
    mismatches: list[str] = []

    for slide in slides:
        img_ratio = slide.width_px / slide.height_px
        drift = abs(img_ratio - deck_ratio) / deck_ratio
        slide.drift_pct = round(drift * 100.0, 4)
        slide.ratio_mismatch = drift > RATIO_DRIFT_TOLERANCE

        if slide.ratio_mismatch and not allow_mixed_ratios:
            g = math.gcd(slide.width_px, slide.height_px)
            actual_label = f"{slide.width_px // g}:{slide.height_px // g}"
            mismatches.append(
                f"{slide.filename} ({slide.width_px}x{slide.height_px}, ~{actual_label} "
                f"[{img_ratio:.4f}] vs deck {deck_ratio_label} [{deck_ratio:.4f}], "
                f"drift {slide.drift_pct:.2f}% > 2.00%)"
            )
            continue

        if slide.ratio_mismatch:
            slide.fit_mode = "letterbox"
            if img_ratio >= deck_ratio:
                pic_w = deck_w_emu
                pic_h = max(1, round(deck_w_emu / img_ratio))
                left = 0
                top = (deck_h_emu - pic_h) // 2
            else:
                pic_h = deck_h_emu
                pic_w = max(1, round(deck_h_emu * img_ratio))
                left = (deck_w_emu - pic_w) // 2
                top = 0
            slide.left_emu = left
            slide.top_emu = top
            slide.pic_width_emu = pic_w
            slide.pic_height_emu = pic_h
        else:
            slide.fit_mode = "full-bleed"
            slide.left_emu = 0
            slide.top_emu = 0
            slide.pic_width_emu = deck_w_emu
            slide.pic_height_emu = deck_h_emu

    if mismatches:
        raise ValidationError(
            "Aspect-ratio drift > 2% detected (pass --allow-mixed-ratios to letterbox-fit):\n  - "
            + "\n  - ".join(mismatches)
        )


# ---------------------------------------------------------------------------
# Live PPTX assembly & atomic write (python-pptx lazy imported here ONLY)
# ---------------------------------------------------------------------------


def _unfilter_png_scanlines(raw: bytes, offset: int, width: int, height: int, bpp: int) -> tuple[list[bytearray], int]:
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


def _decode_png_16bit_trns_to_rgba(data: bytes) -> tuple[bytes, int, int, bool] | None:
    """Decode a 16-bit gray/RGB PNG with tRNS into exact 8-bit RGBA bytes preserving 16-bit color-key alpha."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33 or data[12:16] != b"IHDR":
        return None
    width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack(">IIBBBBB", data[16:29])
    if bit_depth != 16 or color_type not in (0, 2):
        return None
    if comp != 0 or flt != 0 or interlace not in (0, 1) or width <= 0 or height <= 0:
        return None

    pos = 8
    trns_bytes: bytes | None = None
    idat_parts: list[bytes] = []
    seen_idat = False
    saw_iend = False
    expected_trns_len = 2 if color_type == 0 else 6
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        if pos + 12 + length > len(data):
            return None
        cdata = data[pos + 8 : pos + 8 + length]
        if ctype == b"tRNS":
            if seen_idat or trns_bytes is not None or length != expected_trns_len:
                return None
            trns_bytes = cdata
        elif ctype == b"IDAT":
            seen_idat = True
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            saw_iend = True
            break
        pos += 12 + length
    if not saw_iend or trns_bytes is None:
        return None

    bpp = 2 if color_type == 0 else 6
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
        return None

    try:
        dobj = zlib.decompressobj()
        raw = dobj.decompress(b"".join(idat_parts), expected_len + 1) + dobj.flush()
    except zlib.error:
        return None
    if dobj.unconsumed_tail or not dobj.eof or len(raw) != expected_len:
        return None

    out = bytearray(width * height * 4)
    saw_transparent = False
    offset = 0

    def _emit_pixel(dst_idx: int, row: bytearray, col: int) -> None:
        nonlocal saw_transparent
        src = col * bpp
        raw_pix = bytes(row[src : src + bpp])
        if raw_pix == trns_bytes:
            saw_transparent = True
            a8 = 0
        else:
            a8 = 255
        if color_type == 0:
            g8 = row[src]
            out[dst_idx] = g8
            out[dst_idx + 1] = g8
            out[dst_idx + 2] = g8
            out[dst_idx + 3] = a8
        else:
            out[dst_idx] = row[src]
            out[dst_idx + 1] = row[src + 2]
            out[dst_idx + 2] = row[src + 4]
            out[dst_idx + 3] = a8

    try:
        if interlace == 0:
            rows, offset = _unfilter_png_scanlines(raw, offset, width, height, bpp)
            for y, row in enumerate(rows):
                base = y * width * 4
                for x in range(width):
                    _emit_pixel(base + x * 4, row, x)
        else:
            for x0, y0, dx, dy in _ADAM7_PASSES:
                pw = (width - x0 + dx - 1) // dx if width > x0 else 0
                ph = (height - y0 + dy - 1) // dy if height > y0 else 0
                if pw <= 0 or ph <= 0:
                    continue
                rows, offset = _unfilter_png_scanlines(raw, offset, pw, ph, bpp)
                for ry, row in enumerate(rows):
                    y = y0 + ry * dy
                    base = y * width * 4
                    for rx in range(pw):
                        x = x0 + rx * dx
                        _emit_pixel(base + x * 4, row, rx)
    except ValueError:
        return None

    return bytes(out), width, height, saw_transparent


def _prepare_image_source(slide: SlideInfo) -> str | io.BytesIO:
    if not slide.will_convert_to_png:
        return str(slide.path)
    Image, ImageOps, _ = _import_pil()
    with Image.open(slide.path) as im:
        orig_mode = im.mode
        orig_trns = im.info.get("transparency")
        if slide.actual_format == "PNG" and (orig_mode.startswith("I;16") or orig_trns is not None):
            try:
                raw_bytes = slide.path.read_bytes()
            except OSError:
                raw_bytes = b""
            decoded16 = _decode_png_16bit_trns_to_rgba(raw_bytes) if raw_bytes else None
            if decoded16 is not None:
                rgba_bytes, w, h, saw_transparent = decoded16
                out_im = Image.frombytes("RGBA", (w, h), rgba_bytes)
                if slide.exif_orientation in (2, 3, 4, 5, 6, 7, 8):
                    exif = Image.Exif()
                    exif[274] = slide.exif_orientation
                    out_im.info["exif"] = exif.tobytes()
                    out_im = ImageOps.exif_transpose(out_im)
                if not saw_transparent:
                    _warn(f"{slide.filename}: 16-bit PNG has unused tRNS color key; converting to opaque RGB PNG.")
                    out_im = out_im.convert("RGB")
                buf = io.BytesIO()
                out_im.save(buf, format="PNG")
                buf.seek(0)
                return buf

        if slide.actual_format == "PNG" and orig_trns is None:
            im.load()
            orig_trns = im.info.get("transparency")

        if slide.exif_orientation in (2, 3, 4, 5, 6, 7, 8):
            im = ImageOps.exif_transpose(im)
        if slide.actual_format == "PNG" and im.mode in ("L", "RGB") and orig_trns is not None:
            if "transparency" not in im.info:
                im.info["transparency"] = orig_trns
            im = im.convert("RGBA")
        elif im.mode not in ("RGBA", "RGB", "L", "LA"):
            has_trns = im.mode == "P" and orig_trns is not None
            if has_trns and "transparency" not in im.info:
                im.info["transparency"] = orig_trns
            if im.mode.startswith("I;16"):
                im.info.pop("transparency", None)
                if orig_trns is not None:
                    _warn(
                        f"{slide.filename}: could not decode 16-bit tRNS key; "
                        f"stripping transparency metadata and converting to 8-bit RGB PNG."
                    )
                if im.mode in ("I;16", "I;16L", "I;16B", "I;16N"):
                    # Pillow 13 rejects bitwise shifts in im.point(lambda ...); extract exact high bytes.
                    raw16 = im.tobytes()
                    is_be = im.mode == "I;16B" or (im.mode == "I;16N" and sys.byteorder == "big")
                    l8_bytes = raw16[0::2] if is_be else raw16[1::2]
                    im = Image.frombytes("L", im.size, l8_bytes).convert("RGB")
                else:
                    vals = im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata()
                    l8_bytes = bytes(max(0, min(255, int(v) >> 8)) for v in vals)
                    im = Image.frombytes("L", im.size, l8_bytes).convert("RGB")
            else:
                if im.mode != "P":
                    im.info.pop("transparency", None)
                im = im.convert("RGBA" if (has_trns or "A" in im.getbands()) else "RGB")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        buf.seek(0)
        return buf


def _validate_out_path(out_path: Path, slides: list[SlideInfo]) -> None:
    if out_path.exists() and out_path.is_dir():
        raise ValidationError(f"--out points to an existing directory: {out_path}")
    out_real = out_path.resolve(strict=False)
    for slide in slides:
        if out_real == slide.path:
            raise ValidationError(f"--out would overwrite input slide image: {out_path}")
    for ancestor in out_real.parents:
        if ancestor.exists() and not ancestor.is_dir():
            raise ValidationError(f"--out parent component is not a directory: {ancestor}")
    if out_path.suffix.casefold() != ".pptx":
        _warn(f"Output path {out_path} does not end with '.pptx'.")


def _assemble_pptx(
    slides: list[SlideInfo],
    deck_w_emu: int,
    deck_h_emu: int,
    out_path: Path,
) -> None:
    try:
        from pptx import Presentation
        from pptx.util import Emu
    except ImportError as exc:
        raise RuntimeAssembleError(
            "python-pptx is required to build .pptx files. Install with: "
            "pip install 'python-pptx>=1.0.0' (note: --dry-run does not need python-pptx)."
        ) from exc

    prs = Presentation()
    prs.slide_width = Emu(deck_w_emu)
    prs.slide_height = Emu(deck_h_emu)
    if len(prs.slide_layouts) <= 6:
        raise RuntimeAssembleError("Default PPTX template missing blank layout at index 6.")
    blank_layout = prs.slide_layouts[6]

    for slide_info in slides:
        slide = prs.slides.add_slide(blank_layout)
        if len(slide.placeholders) != 0:
            raise RuntimeAssembleError(
                f"Slide {slide_info.index} expected 0 placeholders on blank layout, "
                f"found {len(slide.placeholders)}."
            )
        source = _prepare_image_source(slide_info)
        slide.shapes.add_picture(
            source,
            Emu(slide_info.left_emu),
            Emu(slide_info.top_emu),
            width=Emu(slide_info.pic_width_emu),
            height=Emu(slide_info.pic_height_emu),
        )
        if len(slide.shapes) != 1:
            raise RuntimeAssembleError(
                f"Slide {slide_info.index} expected exactly 1 picture shape, found {len(slide.shapes)}."
            )

    out_abs = Path(os.path.abspath(os.fspath(out_path)))
    out_parent = out_abs.parent
    out_parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=out_parent, prefix=f".{out_abs.stem}.", suffix=".tmp.pptx")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        prs.save(str(tmp_path))
        with zipfile.ZipFile(tmp_path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimeAssembleError(f"Generated PPTX ZIP integrity check failed on: {bad}")
        os.chmod(tmp_path, 0o644)
        with open(tmp_path, "rb") as f:
            os.fsync(f.fileno())
        os.replace(tmp_path, out_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# CLI & main
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Assemble full-bleed image-only slides into a PowerPoint (.pptx) deck.",
    )
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--images-dir", type=Path, help="Directory containing slide images.")
    src.add_argument("--images", nargs="+", type=Path, help="Explicit list of slide image paths.")
    p.add_argument("--out", type=Path, default=Path("deck.pptx"), help="Output PPTX path (default: ./deck.pptx).")
    p.add_argument(
        "--aspect-ratio",
        default="auto",
        help="Deck aspect ratio: 'auto' (from first slide) or 'W:H' (e.g. 16:9, 4:3, 1:1).",
    )
    p.add_argument(
        "--allow-mixed-ratios",
        action="store_true",
        help="Letterbox-fit mismatched slides centered instead of failing on >2%% drift.",
    )
    p.add_argument(
        "--strict-naming",
        action="store_true",
        help=r"Enforce ^slide-[0-9]+\.(png|jpg|jpeg|webp)$ and reject duplicate slide indices.",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate images and emit planned deck JSON to stdout without python-pptx.",
    )
    return p


def _build_dry_run_report(
    *,
    out_path: Path,
    aspect_mode: str,
    deck_ratio_label: str,
    deck_w_emu: int,
    deck_h_emu: int,
    allow_mixed_ratios: bool,
    strict_naming: bool,
    slides: list[SlideInfo],
    excluded: list[dict[str, str]],
    warnings_list: list[str],
) -> dict[str, object]:
    slide_dicts: list[dict[str, object]] = []
    for s in slides:
        slide_dicts.append({
            "index": s.index,
            "path": str(s.path),
            "filename": s.filename,
            "format": s.actual_format,
            "file_size_bytes": s.file_size_bytes,
            "raw_width_px": s.raw_width_px,
            "raw_height_px": s.raw_height_px,
            "exif_orientation": s.exif_orientation,
            "width_px": s.width_px,
            "height_px": s.height_px,
            "aspect_ratio": round(s.width_px / s.height_px, 6),
            "drift_pct": s.drift_pct,
            "ratio_mismatch": s.ratio_mismatch,
            "fit_mode": s.fit_mode,
            "left_in": round(s.left_emu / EMU_PER_INCH, 3),
            "top_in": round(s.top_emu / EMU_PER_INCH, 3),
            "pic_width_in": round(s.pic_width_emu / EMU_PER_INCH, 3),
            "pic_height_in": round(s.pic_height_emu / EMU_PER_INCH, 3),
            "left_emu": s.left_emu,
            "top_emu": s.top_emu,
            "pic_width_emu": s.pic_width_emu,
            "pic_height_emu": s.pic_height_emu,
            "pptx_native": s.pptx_native,
            "will_convert_to_png": s.will_convert_to_png,
            "format_mismatch": s.format_mismatch,
            "warnings": s.warnings,
        })
    return {
        "dry_run": True,
        "out": str(out_path.resolve(strict=False)),
        "aspect_ratio_mode": aspect_mode,
        "deck_aspect_ratio": deck_ratio_label,
        "deck_aspect_ratio_float": round(deck_w_emu / deck_h_emu, 6),
        "slide_width_in": round(deck_w_emu / EMU_PER_INCH, 3),
        "slide_height_in": round(deck_h_emu / EMU_PER_INCH, 3),
        "slide_width_emu": deck_w_emu,
        "slide_height_emu": deck_h_emu,
        "allow_mixed_ratios": allow_mixed_ratios,
        "strict_naming": strict_naming,
        "slide_count": len(slides),
        "slides": slide_dicts,
        "excluded": excluded,
        "warnings": warnings_list,
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.images_dir is not None:
            raw_paths, excluded, warnings_list = _discover_from_dir(
                args.images_dir, strict_naming=args.strict_naming
            )
        else:
            raw_paths, excluded, warnings_list = _discover_from_list(
                args.images, strict_naming=args.strict_naming
            )

        sorted_paths = sorted(raw_paths, key=natural_sort_key)
        if not sorted_paths:
            thumb_only = any(e["reason"] == "thumbnail-board" for e in excluded)
            hint = " (only thumbnail-board.* was found and auto-excluded)" if thumb_only else ""
            raise ValidationError(f"No valid slide images found{hint}.")

        _check_slide_numbering(sorted_paths, strict_naming=args.strict_naming, warnings_list=warnings_list)
        slides = _inspect_slides(sorted_paths)
        _validate_out_path(args.out, slides)

        aspect_mode, deck_ratio_label, deck_w_emu, deck_h_emu = resolve_deck_size(
            args.aspect_ratio, slides[0]
        )
        compute_placements(
            slides,
            deck_w_emu,
            deck_h_emu,
            deck_ratio_label=deck_ratio_label,
            allow_mixed_ratios=args.allow_mixed_ratios,
        )

        if args.dry_run:
            report = _build_dry_run_report(
                out_path=args.out,
                aspect_mode=aspect_mode,
                deck_ratio_label=deck_ratio_label,
                deck_w_emu=deck_w_emu,
                deck_h_emu=deck_h_emu,
                allow_mixed_ratios=args.allow_mixed_ratios,
                strict_naming=args.strict_naming,
                slides=slides,
                excluded=excluded,
                warnings_list=warnings_list,
            )
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        _assemble_pptx(slides, deck_w_emu, deck_h_emu, args.out)
        print(
            f"Assembled {len(slides)} slide(s) "
            f"({deck_w_emu / EMU_PER_INCH:.3f} x {deck_h_emu / EMU_PER_INCH:.3f} in, {deck_ratio_label}) "
            f"-> {args.out}"
        )
        return 0

    except ScriptError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"ERROR: IO failure ({exc})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
