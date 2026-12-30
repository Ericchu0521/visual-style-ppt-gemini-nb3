"""Pure-stdlib synthetic binary and skill-directory fixture builders.

Zero external imports (no Pillow, PyYAML, or python-pptx). Every fixture must
live inside a caller-provided tempfile.TemporaryDirectory() and NEVER touch
/home/antigravity.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

# ---------------------------------------------------------------------------
# Minimal corrupt byte payloads
# ---------------------------------------------------------------------------

CORRUPT_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00"
CORRUPT_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00"


# ---------------------------------------------------------------------------
# Pure-stdlib PNG encoder
# ---------------------------------------------------------------------------

def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _encode_png(
    width: int,
    height: int,
    color_type: int,
    raw_scanlines: bytes,
    extra_chunks: list[bytes] | None = None,
    *,
    pre_idat_chunks: list[bytes] | None = None,
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    idat = zlib.compress(raw_scanlines, level=6)
    parts = [b"\x89PNG\r\n\x1a\n", _png_chunk(b"IHDR", ihdr)]
    if pre_idat_chunks:
        parts.extend(pre_idat_chunks)
    parts.append(_png_chunk(b"IDAT", idat))
    if extra_chunks:
        parts.extend(extra_chunks)
    parts.append(_png_chunk(b"IEND", b""))
    return b"".join(parts)


def make_rgb_png(width: int, height: int, rgb: tuple[int, int, int] = (16, 32, 48)) -> bytes:
    """Return a valid 8-bit RGB PNG (color_type=2) with solid color."""
    row = b"\x00" + bytes(rgb) * width
    return _encode_png(width, height, 2, row * height)


def make_rgba_png_with_alpha(
    width: int,
    height: int,
    *,
    bg_alpha: int = 0,
    opaque_rect: tuple[int, int, int, int] | None = None,
    rgb: tuple[int, int, int] = (32, 245, 208),
) -> bytes:
    """Return a valid 8-bit RGBA PNG (color_type=6) with optional opaque interior rectangle.

    opaque_rect is (x0, y0, x1, y1) exclusive. When omitted, defaults to a centered box.
    """
    if opaque_rect is None:
        x0, y0 = width // 4, height // 4
        x1, y1 = max(x0 + 1, (3 * width) // 4), max(y0 + 1, (3 * height) // 4)
    else:
        x0, y0, x1, y1 = opaque_rect
    bg_px = bytes((0, 0, 0, bg_alpha))
    fg_px = bytes((rgb[0], rgb[1], rgb[2], 255))
    bg_row = b"\x00" + bg_px * width
    x0c = min(width, max(0, x0))
    fg_len = max(0, min(width, x1) - x0c)
    fg_row = b"\x00" + bg_px * x0c + fg_px * fg_len + bg_px * (width - x0c - fg_len)
    rows = [fg_row if y0 <= y < y1 else bg_row for y in range(height)]
    return _encode_png(width, height, 6, b"".join(rows))


def make_rgba_png_all_opaque(width: int, height: int, rgb: tuple[int, int, int] = (10, 20, 30)) -> bytes:
    """Return a valid RGBA PNG where every pixel has alpha == 255."""
    row = b"\x00" + bytes((rgb[0], rgb[1], rgb[2], 255)) * width
    return _encode_png(width, height, 6, row * height)


def make_mask_png(
    width: int,
    height: int,
    *,
    white_rect: tuple[int, int, int, int] | None = None,
    color_type: int = 0,
    fill_value: int = 0,
    alpha_value: int = 128,
) -> bytes:
    """Build a mask PNG: color_type 0 (L grayscale), 2 (RGB), or 6 (RGBA with alpha).

    white_rect=None yields a uniform mask filled with `fill_value` (default 0 = all black).
    """
    if color_type not in (0, 2, 6):
        raise ValueError(f"Unsupported mask color_type: {color_type}")
    if color_type == 0:
        bg_px = bytes((fill_value,))
        fg_px = b"\xff"
    elif color_type == 2:
        bg_px = bytes((fill_value, fill_value, fill_value))
        fg_px = b"\xff\xff\xff"
    else:
        bg_px = bytes((fill_value, fill_value, fill_value, alpha_value))
        fg_px = bytes((255, 255, 255, alpha_value))

    bg_row = b"\x00" + bg_px * width
    if white_rect is None:
        return _encode_png(width, height, color_type, bg_row * height)
    x0, y0, x1, y1 = white_rect
    x0c = min(width, max(0, x0))
    fg_len = max(0, min(width, x1) - x0c)
    fg_row = b"\x00" + bg_px * x0c + fg_px * fg_len + bg_px * (width - x0c - fg_len)
    rows = [fg_row if y0 <= y < y1 else bg_row for y in range(height)]
    return _encode_png(width, height, color_type, b"".join(rows))


def make_la_mask_png(width: int, height: int, *, fill_value: int = 255, alpha_value: int = 128) -> bytes:
    """Build a valid Grayscale+Alpha PNG (color_type=4, mode='LA')."""
    row = b"\x00" + bytes((fill_value, alpha_value)) * width
    return _encode_png(width, height, 4, row * height)


def make_trns_mask_png(
    width: int,
    height: int,
    *,
    color_type: int = 0,
    white_rect: tuple[int, int, int, int] | None = None,
) -> bytes:
    """Build a valid binary L (0), RGB (2), or P (3) PNG mask carrying a tRNS transparency chunk.

    Chunks PLTE/tRNS are placed strictly before IDAT per the PNG specification.
    Includes a white editable region by default so rejection isolates tRNS handling.
    """
    if color_type not in (0, 2, 3):
        raise ValueError(f"Unsupported tRNS mask color_type: {color_type}")
    if white_rect is None:
        x0, y0 = width // 4, height // 4
        x1, y1 = max(x0 + 1, (3 * width) // 4), max(y0 + 1, (3 * height) // 4)
    else:
        x0, y0, x1, y1 = white_rect
    x0c = min(width, max(0, x0))
    fg_len = max(0, min(width, x1) - x0c)
    pre_chunks: list[bytes]
    if color_type == 0:
        bg_px, fg_px = b"\x00", b"\xff"
        pre_chunks = [_png_chunk(b"tRNS", struct.pack(">H", 0))]
    elif color_type == 2:
        bg_px, fg_px = b"\x00\x00\x00", b"\xff\xff\xff"
        pre_chunks = [_png_chunk(b"tRNS", struct.pack(">HHH", 0, 0, 0))]
    else:
        # Palette index 0 = black (transparent via tRNS=0), index 1 = white (opaque)
        bg_px, fg_px = b"\x00", b"\x01"
        plte = b"\x00\x00\x00\xff\xff\xff"
        pre_chunks = [_png_chunk(b"PLTE", plte), _png_chunk(b"tRNS", b"\x00\xff")]

    bg_row = b"\x00" + bg_px * width
    fg_row = b"\x00" + bg_px * x0c + fg_px * fg_len + bg_px * (width - x0c - fg_len)
    rows = [fg_row if y0 <= y < y1 else bg_row for y in range(height)]
    return _encode_png(width, height, color_type, b"".join(rows), pre_idat_chunks=pre_chunks)


def write_valid_padded_png(path: Path, width: int = 128, height: int = 128, target_bytes: int = 21_200_000) -> Path:
    """Write a valid RGB PNG inflated cleanly past target_bytes via a valid-CRC tEXt chunk."""
    base = make_rgb_png(width, height, (24, 48, 72))
    # Insert tEXt chunk right before IEND (last 12 bytes)
    iend_len = 12
    overhead = len(base) + 12 + len(b"Comment\x00")
    pad_len = max(0, target_bytes - overhead)
    text_data = b"Comment\x00" + (b"X" * pad_len)
    payload = base[:-iend_len] + _png_chunk(b"tEXt", text_data) + base[-iend_len:]
    path.write_bytes(payload)
    return path


def write_sparse_file(path: Path, size_bytes: int = 105 * 1024 * 1024) -> Path:
    """Create a sparse file of exact logical size_bytes using truncate (~0 disk blocks)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(size_bytes)
    return path


# ---------------------------------------------------------------------------
# Pure-stdlib baseline grayscale JPEG encoder with optional APP1 EXIF Orientation
# ---------------------------------------------------------------------------

def _build_exif_orientation_app1(orientation: int) -> bytes:
    """Build APP1 segment containing little-endian TIFF IFD0 tag 0x0112 (Orientation)."""
    # TIFF header: byte order 'II', magic 42, IFD0 offset 8
    tiff_header = b"II" + struct.pack("<HI", 42, 8)
    # IFD0: 1 entry, tag 0x0112, type SHORT (3), count 1, value left-justified, next IFD = 0
    ifd_entry = struct.pack("<HHIHH", 0x0112, 3, 1, orientation, 0)
    ifd0 = struct.pack("<H", 1) + ifd_entry + struct.pack("<I", 0)
    payload = b"Exif\x00\x00" + tiff_header + ifd0
    return b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload


def make_grayscale_jpeg(width: int, height: int, *, exif_orientation: int | None = None) -> bytes:
    """Return a valid baseline grayscale JPEG (SOF0) with optional EXIF Orientation tag.

    Uses 1-symbol DC/AC Huffman tables where symbol 0 encodes as a single 0 bit,
    so every 8x8 block encodes cleanly as two zero bits and padded trailing bytes
    stay 0x00 (guaranteed zero 0xFF byte stuffing).
    """
    parts: list[bytes] = [b"\xff\xd8"]  # SOI
    if exif_orientation is not None:
        parts.append(_build_exif_orientation_app1(exif_orientation))

    # DQT: 1 quantization table id=0, precision=8-bit, all values 16
    qtable = bytes([16] * 64)
    dqt_payload = b"\x00" + qtable
    parts.append(b"\xff\xdb" + struct.pack(">H", len(dqt_payload) + 2) + dqt_payload)

    # SOF0: baseline DCT, 8-bit, 1 component (Y, 1x1 sampling, qtable 0)
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    parts.append(b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload)

    # DHT: DC table 0 — one code of length 1 for symbol 0 (diff=0)
    dc_counts = bytes([1] + [0] * 15)
    dht_dc = b"\x00" + dc_counts + b"\x00"
    parts.append(b"\xff\xc4" + struct.pack(">H", len(dht_dc) + 2) + dht_dc)

    # DHT: AC table 0 — one code of length 1 for symbol 0 (EOB)
    ac_counts = bytes([1] + [0] * 15)
    dht_ac = b"\x10" + ac_counts + b"\x00"
    parts.append(b"\xff\xc4" + struct.pack(">H", len(dht_ac) + 2) + dht_ac)

    # SOS: 1 component, selector=1, DC=0/AC=0, Ss=0, Se=63, AhAl=0
    sos_payload = b"\x01\x01\x00\x00\x3f\x00"
    parts.append(b"\xff\xda" + struct.pack(">H", len(sos_payload) + 2) + sos_payload)

    # Entropy-coded data: 2 zero bits per 8x8 MCU; pad with 0 bits to whole byte (all 0x00)
    mcu_w = (width + 7) // 8
    mcu_h = (height + 7) // 8
    total_bits = mcu_w * mcu_h * 2
    total_bytes = (total_bits + 7) // 8
    parts.append(b"\x00" * total_bytes)

    parts.append(b"\xff\xd9")  # EOI
    return b"".join(parts)


def make_svg_bytes(title: str = "AI 工程化路线图", width: int = 2720, height: int = 1530) -> bytes:
    """Return minimal UTF-8 valid layered SVG XML bytes."""
    safe_title = (
        title.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">\n'
        f'  <g id="layer-bg"><rect width="{width}" height="{height}" fill="#0D1117"/></g>\n'
        f'  <g id="layer-text"><text x="120" y="200" fill="#E6EDF3" font-size="64">{safe_title}</text></g>\n'
        '</svg>\n'
    )
    return svg.encode("utf-8")


# ---------------------------------------------------------------------------
# Minimal valid skill directory builder (strictly for negative tests of validate_skill.py)
# ---------------------------------------------------------------------------

MINIMAL_STYLE_MD = """# 示例科技风格

别名：示例风格、Demo Style（仅作为视觉风格昵称，非平台绑定）。

## Style Lock

- 视觉 DNA：深色简洁网格编辑风格，高对比度易读层次。
- 色彩系统：背景 `#0D1117`，正文 `#E6EDF3`，强调 `#22D3EE`，辅助线 `#30363D`。
- 字体与层级：标题加粗无衬线，相对字号比例清晰，安全边距与字号分离。
- 容器与边框：统一 `1px` 内部分隔线与小圆角容器。
- 禁止外框：最终页与缩略图板外边缘均禁止黑色边框或整页矩形描边。
- 页眉编号：常规内页统一使用 `01  标题` 编号；封面、目录、过渡页、致谢页不编号且不占号。
- Logo 策略：默认禁止模型生成 Logo 或品牌词标，预留角落空间供后期叠加。
- 缩略图板：先生成 Pass A `thumbnail-board.png`，确认后再逐页生成 Pass B 高清图。
- 风格隔离：单一任务严格锁定一种风格，禁止混用历史风格。
- 语言规则：默认中文，保留英文专有名词与 API 术语。
- 日期规则：默认不出现日期；仅用户明确要求时使用真实核验日期。

## 色彩系统

- 背景色：`#0D1117`
- 主文字：`#E6EDF3`
- 强调色：`#22D3EE`

## 页面类型适配

覆盖封面、目录、核心观点、双栏对比、三栏矩阵、流程图、框架图、时间线、数据页、案例页、清单页与总结页。

## 排版与信息密度

常规内页默认 1 个标题、1 句短副标题/结论与 `≤2–3` 个核心要点；目录、清单、时间线、流程与对比表属于结构化列表例外，允许 `3–5` 条（清单最多 `6` 条）超短条目，禁止段落长文。采用相对字号比例，安全边距独立于字号定义。

## 构图与边框规则

使用统一的内嵌细线网格与容器圆角系统，禁止画布最外层边缘出现黑色边框或整页矩形描边。

## 默认输出参数（gemini-nano-banana-3）

- `model`: `gemini-nano-banana-3`
- `aspect_ratio`: `16:9`
- `image_size`: `2K`
- `mime_type`: `image/png`
- `background`: `opaque`
- `thinking_level`: `medium`

## 时间与日期规则

默认不显示日期；若用户显式要求日期，使用 `<YYYY年M月D日>` 或 `<YYYY-MM-DD>` 占位并核验真实来源，页脚禁止硬编码模型名称。

## Reuse Prompt Prefix

Clean dark editorial presentation slide generated exclusively with gemini-nano-banana-3, deep slate background #0D1117, crisp light typography #E6EDF3, cyan accent #22D3EE, inset thin grid dividers only, zero outer canvas border, no rendered logos or fake dates.

## 提示词骨架

主体为 `{{title}}`，采用中文主标题与简洁英文技术术语，严格延续 `Style Lock`，以自然语义描述排除杂乱背景、外边框与多余文字。

## 负面约束（语义化描述）

避免画布外边缘黑框、避免整页矩形描边、避免水印和未授权 Logo、避免虚构日期、避免大段文字堆砌、避免混入其他视觉风格。

## 质量检查

- 风格一致性与无外框检查
- 中文可读性与对齐检查
- 信息密度与编号规则检查
- 日期、Logo 与输出参数检查
"""


def build_minimal_valid_skill(
    parent_dir: Path,
    *,
    name: str = "sample-skill",
    description: str = "Sample valid skill for negative validator testing using gemini-nano-banana-3.",
    compatibility: str = "Google Antigravity, Gemini CLI, Gemini Apps Skills. Python 3.11+.",
    metadata: dict[str, object] | None = None,
    raw_metadata: dict[str, str] | None = None,
    extra_top_keys: dict[str, object] | None = None,
    raw_frontmatter: str | None = None,
    body: str | None = None,
    include_style: bool = True,
) -> Path:
    """Create a minimal valid skill directory inside parent_dir/<name>."""
    skill_dir = parent_dir / name
    (skill_dir / "references").mkdir(parents=True, exist_ok=True)
    (skill_dir / "styles").mkdir(parents=True, exist_ok=True)
    (skill_dir / "scripts").mkdir(parents=True, exist_ok=True)

    if raw_frontmatter is not None:
        fm = raw_frontmatter
    else:
        meta = metadata if metadata is not None else {
            "version": "2.0.0",
            "image-model": "gemini-nano-banana-3",
            "api-surface": "interactions-v1beta",
            "upstream-repo": "https://example.invalid/repo",
            "upstream-commit": "0000000000000000000000000000000000000000",
            "license-note": "Synthetic test fixture.",
        }
        fm_name = f'"{name}"' if name.isdigit() else name
        fm_lines = ["---", f"name: {fm_name}"]
        if description is not None:
            escaped_desc = description.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
            fm_lines.append(f'description: "{escaped_desc}"')
        if compatibility is not None:
            escaped_compat = compatibility.replace("\\", "\\\\").replace('"', '\\"')
            fm_lines.append(f'compatibility: "{escaped_compat}"')
        if meta or raw_metadata:
            fm_lines.append("metadata:")
            if meta:
                for k, v in meta.items():
                    if isinstance(v, str):
                        ev = v.replace("\\", "\\\\").replace('"', '\\"')
                        fm_lines.append(f'  {k}: "{ev}"')
                    else:
                        fm_lines.append(f"  {k}: {v}")
            if raw_metadata:
                for k, raw_v in raw_metadata.items():
                    fm_lines.append(f"  {k}: {raw_v}")
        if extra_top_keys:
            for k, v in extra_top_keys.items():
                fm_lines.append(f"{k}: {v}")
        fm_lines.append("---")
        fm = "\n".join(fm_lines)

    default_body = (
        "\n# Sample Skill\n\n"
        "See [workflow](references/workflow.md) and [style](styles/sample-style.md).\n"
        "Run `scripts/noop.py` for offline helper check.\n"
    )
    skill_text = fm + (body if body is not None else default_body)
    (skill_dir / "SKILL.md").write_text(skill_text, encoding="utf-8")
    (skill_dir / "requirements.txt").write_text("google-genai>=3.8.0\n", encoding="utf-8")
    (skill_dir / "references" / "workflow.md").write_text(
        "# Workflow\n\nUse `gemini-nano-banana-3` exclusively.\n",
        encoding="utf-8",
    )
    if include_style:
        (skill_dir / "styles" / "sample-style.md").write_text(MINIMAL_STYLE_MD, encoding="utf-8")
    (skill_dir / "scripts" / "noop.py").write_text(
        '"""No-op helper script."""\nprint("ok")\n',
        encoding="utf-8",
    )
    return skill_dir


def build_minimal_pptx_bytes(width_in: float = 13.333, height_in: float = 7.5) -> bytes:
    """Create a minimal valid OOXML .pptx ZIP strictly for package_delivery Mode B tests."""
    import io
    import zipfile

    cx = round(width_in * 914400)
    cy = round(height_in * 914400)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/ppt/presentation.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '</Types>',
        )
        zf.writestr(
            "ppt/presentation.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            f'<p:sldSz cx="{cx}" cy="{cy}"/>'
            '</p:presentation>',
        )
    return buf.getvalue()
