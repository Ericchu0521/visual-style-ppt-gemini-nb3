#!/usr/bin/env python3
"""Safely package a presentation output directory into a verified .zip archive.

Dependencies: Python 3.11+ standard library ONLY (zero third-party imports).

Exit codes:
  0  Success (including --dry-run)
  1  Runtime / IO / ZIP integrity error
  2  Validation / security / usage error
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
import zipfile

# ---------------------------------------------------------------------------
# Constants (PROJECT.md Interface Contract #5)
# ---------------------------------------------------------------------------

SLIDE_IMAGE_RE = re.compile(
    r"^slide-[0-9]+(?:-preview(?:-[0-9]+)?|-layer-[0-9]+)?\.(?:png|jpe?g|webp)\Z",
    re.IGNORECASE | re.ASCII,
)
SLIDE_SVG_RE = re.compile(
    r"^slide-[0-9]+(?:-layer-[0-9]+)?\.svg\Z",
    re.IGNORECASE | re.ASCII,
)
SLIDE_SEARCH_SUGGESTIONS_RE = re.compile(
    r"^(?:slide-[0-9]+(?:-(?!\.\.-search-suggestions\.html\Z)[^\x00-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069/\\;]+)?|thumbnail-board(?:-(?!\.\.-search-suggestions\.html\Z)[A-Za-z0-9._-]+)?)-search-suggestions\.html\Z",
    re.IGNORECASE | re.ASCII,
)
ROOT_THUMBNAIL_SEARCH_SUGGESTIONS_RE = re.compile(
    r"^thumbnail-board(?:-(?!\.\.-search-suggestions\.html\Z)[A-Za-z0-9._-]+)?-search-suggestions\.html\Z",
    re.IGNORECASE | re.ASCII,
)
THUMBNAIL_BOARD_EXTS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})

REQUIRED_ROOT_FILES: tuple[str, ...] = ("outline.md", "prompts.md")
OPTIONAL_ROOT_FILES: tuple[str, ...] = ("deck.pptx", "style-used.md", "revision-log.md", "generation-log.json")

EXCLUDED_DIR_NAMES: frozenset[str] = frozenset({
    "__pycache__", ".git", ".hg", ".svn",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".venv", "node_modules",
})
EXCLUDED_FILE_NAMES: frozenset[str] = frozenset({
    ".ds_store", "thumbs.db", "desktop.ini",
})
EXCLUDED_EXTENSIONS: frozenset[str] = frozenset({
    ".zip", ".pyc", ".pyo", ".pyd", ".swp", ".swo",
})
_ASCII_DIGITS_RE = re.compile(r"([0-9]+)")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")


# ---------------------------------------------------------------------------
# Exceptions & dataclasses
# ---------------------------------------------------------------------------


class ScriptError(Exception):
    exit_code: int = 1


class ValidationError(ScriptError):
    exit_code = 2


class RuntimePackageError(ScriptError):
    exit_code = 1


@dataclass
class PackEntry:
    arcname: str
    real_path: Path
    size_bytes: int
    is_symlink: bool


# ---------------------------------------------------------------------------
# Security, sorting & exclusion helpers
# ---------------------------------------------------------------------------


def _warn(msg: str) -> None:
    print(f"WARNING: {msg}", file=sys.stderr)


def _info(msg: str) -> None:
    print(f"INFO: {msg}", file=sys.stderr)


def _natural_sort_key(arcname: str) -> tuple[tuple[tuple[int, int | str], ...], str]:
    norm = unicodedata.normalize("NFC", arcname)
    tokens: list[tuple[int, int | str]] = []
    for part in _ASCII_DIGITS_RE.split(norm):
        if not part:
            continue
        if part.isascii() and part.isdigit():
            tokens.append((0, int(part)))
        else:
            tokens.append((1, part.casefold()))
    return (tuple(tokens), norm)


def _is_thumbnail_board(path: Path) -> bool:
    return path.stem.casefold() == "thumbnail-board" and path.suffix.casefold() in THUMBNAIL_BOARD_EXTS


def _is_allowed_self_archive(real_path: Path, root_real: Path) -> bool:
    return real_path.parent == root_real and real_path.suffix.casefold() == ".zip"


def _exclusion_reason(
    name: str,
    real_path: Path | None,
    out_real: Path,
    root_real: Path,
) -> str | None:
    if (
        real_path is not None
        and real_path == out_real
        and _is_allowed_self_archive(real_path, root_real)
    ):
        return "self-archive"
    low = name.casefold()
    if low in EXCLUDED_FILE_NAMES or name.startswith("._"):
        return "os-junk"
    if name.endswith("~"):
        return "editor-backup"
    suffix = Path(name).suffix.casefold()
    real_suffix = real_path.suffix.casefold() if real_path is not None else suffix
    if suffix == ".zip" or real_suffix == ".zip":
        return "nested-zip"
    if suffix in EXCLUDED_EXTENSIONS or real_suffix in EXCLUDED_EXTENSIONS:
        return "excluded-extension"
    if real_path is not None and real_path.name.casefold() in EXCLUDED_FILE_NAMES:
        return "os-junk"
    return None


def resolve_and_check_contained(
    candidate: Path,
    root_real: Path,
    *,
    expect_dir: bool | None = None,
    label: str = "",
) -> Path:
    display = label or str(candidate)
    try:
        real_str = os.path.realpath(candidate, strict=True)
    except OSError as exc:
        if candidate.is_symlink():
            raise ValidationError(f"Broken or cyclic symlink: {display} ({exc})") from exc
        raise ValidationError(f"Unreadable path: {display} ({exc})") from exc

    real_path = Path(real_str)
    if not real_path.is_relative_to(root_real):
        raise ValidationError(f"Symlink escapes project directory: {display} -> {real_path}")

    st = os.stat(real_path)
    if expect_dir is True and not stat.S_ISDIR(st.st_mode):
        raise ValidationError(f"Expected directory: {display}")
    if expect_dir is False and not stat.S_ISREG(st.st_mode):
        raise ValidationError(f"Expected regular file (refusing special file/dir): {display}")
    return real_path


def validate_arcname(arcname: str) -> None:
    if "\x00" in arcname or "\\" in arcname:
        raise ValidationError(f"Unsafe archive member name: {arcname!r}")
    pp = PurePosixPath(arcname)
    if pp.is_absolute() or not pp.parts:
        raise ValidationError(f"Invalid archive member path: {arcname!r}")
    if _WIN_DRIVE_RE.match(pp.parts[0]):
        raise ValidationError(f"Windows drive prefix rejected in archive member: {arcname!r}")
    for part in pp.parts:
        if part in ("", ".", ".."):
            raise ValidationError(f"Path traversal rejected in archive member: {arcname!r}")


def _validate_out_and_copy_to(
    project_dir: Path,
    root_real: Path,
    out_arg: Path | None,
    copy_to_arg: Path | None,
) -> tuple[Path, Path, Path | None, bool]:
    if out_arg is None:
        if not root_real.name:
            raise ValidationError(
                f"Cannot derive default ZIP name from project directory {project_dir!r}; pass --out."
            )
        out_path = root_real / f"{root_real.name}.zip"
    else:
        out_path = out_arg

    if out_path.exists() and out_path.is_dir():
        raise ValidationError(f"--out points to an existing directory: {out_path}")
    out_real = Path(os.path.realpath(out_path))
    for ancestor in out_real.parents:
        if ancestor.exists() and not ancestor.is_dir():
            raise ValidationError(f"--out parent component is not a directory: {ancestor}")

    protected_dirs: list[tuple[str, Path]] = []
    for protected in ("images", "versions"):
        prot_path = root_real / protected
        protected_dirs.append((protected, prot_path))
        if prot_path.exists():
            try:
                prot_real = Path(os.path.realpath(prot_path, strict=True))
                if prot_real != prot_path:
                    protected_dirs.append((protected, prot_real))
            except OSError:
                pass

    for protected, pc in protected_dirs:
        if out_real == pc or out_real.is_relative_to(pc):
            raise ValidationError(f"--out must not point inside '{protected}/': {out_path}")

    if out_path.name:
        out_link_path = Path(os.path.realpath(out_path.parent)) / out_path.name
        if out_link_path.is_relative_to(root_real) and out_link_path.is_symlink():
            rel_hit = out_link_path.relative_to(root_real).as_posix()
            raise ValidationError(f"--out would overwrite existing symlink inside project directory: {rel_hit}")

    if (
        out_real.exists()
        and out_real.is_relative_to(root_real)
        and not _is_allowed_self_archive(out_real, root_real)
    ):
        rel_hit = out_real.relative_to(root_real).as_posix()
        raise ValidationError(f"--out would overwrite existing file inside project directory: {rel_hit}")

    if out_path.suffix.casefold() != ".zip":
        _warn(f"Output path {out_path} does not end with '.zip'.")

    copy_to_real: Path | None = None
    copy_skipped_same_dir = False
    if copy_to_arg is not None:
        if not copy_to_arg.exists():
            raise ValidationError(f"--copy-to directory does not exist: {copy_to_arg}")
        if not copy_to_arg.is_dir():
            raise ValidationError(f"--copy-to is not a directory: {copy_to_arg}")
        copy_to_real = Path(os.path.realpath(copy_to_arg))
        for protected, pc in protected_dirs:
            if copy_to_real == pc or copy_to_real.is_relative_to(pc):
                raise ValidationError(f"--copy-to must not point inside '{protected}/': {copy_to_arg}")
        if copy_to_real == out_real.parent:
            copy_skipped_same_dir = True
            _info(f"--copy-to resolves to same directory as --out parent ({copy_to_real}); skipping copy.")
        else:
            dest_candidate = copy_to_real / out_path.name
            if dest_candidate.exists() and dest_candidate.is_dir():
                raise ValidationError(f"--copy-to destination is an existing directory: {dest_candidate}")
            if copy_to_real.is_relative_to(root_real):
                if os.path.lexists(dest_candidate):
                    rel_dest = dest_candidate.relative_to(root_real).as_posix()
                    if dest_candidate.is_symlink():
                        raise ValidationError(
                            f"--copy-to destination would overwrite existing symlink inside project directory: "
                            f"{rel_dest}"
                        )
                    dest_real = Path(os.path.realpath(dest_candidate))
                    if dest_real != out_real:
                        raise ValidationError(
                            f"--copy-to destination would overwrite existing file inside project directory: "
                            f"{rel_dest}"
                        )
                _warn(
                    f"--copy-to resolves to inside --project-dir ({copy_to_real}); "
                    f"placing nested archive '{out_path.name}' inside project directory "
                    f"(excluded on future re-packaging as 'nested-zip')."
                )

    return out_path, out_real, copy_to_real, copy_skipped_same_dir


# ---------------------------------------------------------------------------
# Project collector
# ---------------------------------------------------------------------------


def _audit_tree_safety(root_real: Path) -> None:
    """Reject any escaping, broken, or cyclic symlink and special files anywhere in project-dir."""
    st_root = os.stat(root_real)
    root_key = (st_root.st_dev, st_root.st_ino)

    def _scan(dp: Path, rel_posix: PurePosixPath, ancestors: frozenset[tuple[int, int]]) -> None:
        try:
            items = sorted(os.scandir(dp), key=lambda e: e.name)
        except OSError as exc:
            where = rel_posix.as_posix() if rel_posix.parts else "."
            raise ValidationError(f"Cannot scan directory {where}: {exc}") from exc

        for entry in items:
            p = Path(entry.path)
            rel = (rel_posix / entry.name).as_posix() if rel_posix.parts else entry.name
            if entry.is_symlink():
                rp = resolve_and_check_contained(p, root_real, expect_dir=None, label=rel)
                st_rp = os.stat(rp)
                if stat.S_ISDIR(st_rp.st_mode):
                    if (st_rp.st_dev, st_rp.st_ino) in ancestors:
                        raise ValidationError(f"Cyclic directory symlink inside project directory: {rel}")
                    continue
                if not stat.S_ISREG(st_rp.st_mode):
                    raise ValidationError(f"Special file refused via symlink: {rel}")
                continue
            try:
                st_l = os.lstat(p)
            except OSError as exc:
                raise ValidationError(f"Cannot stat {rel}: {exc}") from exc
            if stat.S_ISDIR(st_l.st_mode):
                dir_key = (st_l.st_dev, st_l.st_ino)
                if dir_key in ancestors:
                    raise ValidationError(f"Directory cycle detected inside project directory: {rel}")
                _scan(p, PurePosixPath(rel), ancestors | {dir_key})
            elif not stat.S_ISREG(st_l.st_mode):
                raise ValidationError(f"Special file refused in project directory: {rel}")

    _scan(root_real, PurePosixPath(), frozenset({root_key}))


def _collect_entries(
    root_real: Path,
    out_real: Path,
    *,
    include_versions: bool,
    require_pptx: bool,
) -> tuple[list[PackEntry], list[dict[str, str]], list[str]]:
    _audit_tree_safety(root_real)

    entries: list[PackEntry] = []
    excluded: list[dict[str, str]] = []
    warnings_list: list[str] = []
    missing_errors: list[str] = []

    def add_file(path: Path, arcname: str, *, allow_empty_warn: bool = False, require_nonempty: bool = False) -> PackEntry:
        validate_arcname(arcname)
        is_sym = path.is_symlink()
        real_path = resolve_and_check_contained(path, root_real, expect_dir=False, label=arcname)
        if real_path == out_real:
            raise ValidationError(f"--out would overwrite packaged input file: {arcname}")
        size = os.stat(real_path).st_size
        if size == 0:
            if require_nonempty:
                raise ValidationError(f"Required/present file is empty (0 bytes): {arcname}")
            if allow_empty_warn:
                msg = f"{arcname} is empty (0 bytes)."
                warnings_list.append(msg)
                _warn(msg)
        entry = PackEntry(arcname=arcname, real_path=real_path, size_bytes=size, is_symlink=is_sym)
        entries.append(entry)
        return entry

    # Root entries scan.
    try:
        root_items = {e.name: Path(e.path) for e in os.scandir(root_real)}
    except OSError as exc:
        raise ValidationError(f"Cannot scan project directory {root_real}: {exc}") from exc

    # 1. Required root docs.
    for req in REQUIRED_ROOT_FILES:
        if req not in root_items:
            missing_errors.append(req)
        else:
            add_file(root_items[req], req, allow_empty_warn=True)

    # 2. Optional root files (deck.pptx required if --require-pptx).
    root_thumb_matches: list[str] = []
    handled_root: set[str] = set(REQUIRED_ROOT_FILES)

    for opt in OPTIONAL_ROOT_FILES:
        if opt in root_items:
            handled_root.add(opt)
            add_file(root_items[opt], opt, require_nonempty=(opt == "deck.pptx"))
        elif opt == "deck.pptx" and require_pptx:
            missing_errors.append("deck.pptx (--require-pptx)")

    for name in sorted(root_items.keys()):
        if name in handled_root or name in ("images", "versions"):
            continue
        p = root_items[name]
        if _is_thumbnail_board(p):
            handled_root.add(name)
            root_thumb_matches.append(name)
            is_sym = p.is_symlink()
            rp = resolve_and_check_contained(p, root_real, expect_dir=False, label=name)
            if rp == out_real:
                raise ValidationError(f"--out would overwrite existing file inside project directory: {name}")
            reason = _exclusion_reason(name, rp, out_real, root_real)
            if reason is not None:
                excluded.append({"path": name, "reason": reason})
            else:
                add_file(p, name)
            continue
        if ROOT_THUMBNAIL_SEARCH_SUGGESTIONS_RE.match(name) and not (p.is_dir() and not p.is_symlink()):
            handled_root.add(name)
            rp = resolve_and_check_contained(p, root_real, expect_dir=False, label=name)
            if rp == out_real:
                raise ValidationError(f"--out would overwrite existing file inside project directory: {name}")
            reason = _exclusion_reason(name, rp, out_real, root_real)
            if reason is not None:
                excluded.append({"path": name, "reason": reason})
            else:
                add_file(p, name)
            continue
        if p.is_dir() and not p.is_symlink() and name.casefold() in EXCLUDED_DIR_NAMES:
            excluded.append({"path": name, "reason": "excluded-dir"})
            continue
        rp = Path(os.path.realpath(p)) if p.exists() else None
        if rp is not None and rp == out_real and not _is_allowed_self_archive(rp, root_real):
            raise ValidationError(f"--out would overwrite existing file inside project directory: {name}")
        reason = _exclusion_reason(name, rp, out_real, root_real)
        excluded.append({"path": name, "reason": reason or "not-in-whitelist"})

    if len(root_thumb_matches) > 1:
        msg = f"Multiple root thumbnail-board files found: {root_thumb_matches}"
        warnings_list.append(msg)
        _warn(msg)

    # 3. images/ directory.
    slide_count = 0
    images_thumb_matches: list[str] = []
    if "images" not in root_items:
        missing_errors.append("images/ (with at least 1 slide image)")
    else:
        images_dir = root_items["images"]
        images_real = resolve_and_check_contained(images_dir, root_real, expect_dir=True, label="images")
        try:
            img_entries = sorted(os.scandir(images_real), key=lambda e: e.name)
        except OSError as exc:
            raise ValidationError(f"Cannot list images/: {exc}") from exc

        for entry in img_entries:
            p = Path(entry.path)
            rel = f"images/{entry.name}"
            is_sym = entry.is_symlink()
            # Inspect symlink containment BEFORE whitelist filtering so escaping/broken links always fail.
            if is_sym:
                rp = resolve_and_check_contained(p, root_real, expect_dir=None, label=rel)
                if stat.S_ISDIR(os.stat(rp).st_mode):
                    excluded.append({"path": rel, "reason": "subdirectory"})
                    continue
            else:
                try:
                    st_l = os.lstat(p)
                except OSError as exc:
                    raise ValidationError(f"Cannot stat {rel}: {exc}") from exc
                if stat.S_ISDIR(st_l.st_mode):
                    reason = "excluded-dir" if entry.name.casefold() in EXCLUDED_DIR_NAMES else "subdirectory"
                    excluded.append({"path": rel, "reason": reason})
                    continue
                if not stat.S_ISREG(st_l.st_mode):
                    raise ValidationError(f"Special file refused in images/: {rel}")
                rp = resolve_and_check_contained(p, root_real, expect_dir=False, label=rel)

            if rp == out_real:
                raise ValidationError(f"--out would overwrite existing file inside project directory: {rel}")
            ex_reason = _exclusion_reason(entry.name, rp, out_real, root_real)
            if ex_reason is not None:
                excluded.append({"path": rel, "reason": ex_reason})
                continue

            if SLIDE_IMAGE_RE.match(entry.name):
                add_file(p, rel)
                slide_count += 1
            elif SLIDE_SVG_RE.match(entry.name):
                add_file(p, rel)
                slide_count += 1
            elif _is_thumbnail_board(p):
                add_file(p, rel)
                images_thumb_matches.append(rel)
            elif entry.name.casefold() == "generation-log.json":
                add_file(p, rel)
            elif SLIDE_SEARCH_SUGGESTIONS_RE.match(entry.name):
                add_file(p, rel)
            else:
                excluded.append({"path": rel, "reason": "not-in-whitelist"})

        if slide_count == 0:
            missing_errors.append(
                "images/slide-<N>.(png|jpg|jpeg|webp|svg) (or -preview/-layer-<K> companion; at least 1 required)"
            )

    if root_thumb_matches and images_thumb_matches:
        msg = (
            f"thumbnail-board found at both root ({root_thumb_matches}) and "
            f"images/ ({images_thumb_matches})."
        )
        warnings_list.append(msg)
        _warn(msg)

    # 4. versions/ directory.
    if "versions" in root_items:
        if not include_versions:
            excluded.append({"path": "versions", "reason": "versions-disabled"})
        else:
            versions_path = root_items["versions"]
            versions_real = resolve_and_check_contained(
                versions_path, root_real, expect_dir=True, label="versions"
            )
            visited_dirs: set[tuple[int, int]] = set()
            st_v = os.stat(versions_real)
            visited_dirs.add((st_v.st_dev, st_v.st_ino))

            for dirpath, dirnames, filenames in os.walk(versions_real, followlinks=False):
                dp = Path(dirpath)
                rel_dir = dp.relative_to(versions_real)
                rel_dir_posix = PurePosixPath("versions") / PurePosixPath(*rel_dir.parts) if rel_dir.parts else PurePosixPath("versions")

                kept_dirs: list[str] = []
                for dname in sorted(dirnames):
                    sub = dp / dname
                    sub_rel = (rel_dir_posix / dname).as_posix()
                    if sub.is_symlink():
                        sub_real = resolve_and_check_contained(sub, root_real, expect_dir=None, label=sub_rel)
                        sub_st = os.stat(sub_real)
                        if stat.S_ISDIR(sub_st.st_mode):
                            key = (sub_st.st_dev, sub_st.st_ino)
                            if key in visited_dirs:
                                raise ValidationError(f"Cyclic directory symlink inside versions/: {sub_rel}")
                            visited_dirs.add(key)
                            excluded.append({"path": sub_rel, "reason": "symlink-dir-not-recursed"})
                        else:
                            excluded.append({"path": sub_rel, "reason": "not-in-whitelist"})
                        continue
                    if dname.casefold() in EXCLUDED_DIR_NAMES:
                        excluded.append({"path": sub_rel, "reason": "excluded-dir"})
                        continue
                    resolve_and_check_contained(sub, root_real, expect_dir=True, label=sub_rel)
                    kept_dirs.append(dname)
                dirnames[:] = kept_dirs

                for fname in sorted(filenames):
                    fpath = dp / fname
                    f_rel = (rel_dir_posix / fname).as_posix()
                    rp = resolve_and_check_contained(fpath, root_real, expect_dir=False, label=f_rel)
                    if rp == out_real:
                        raise ValidationError(f"--out would overwrite existing file inside project directory: {f_rel}")
                    ex_reason = _exclusion_reason(fname, rp, out_real, root_real)
                    if ex_reason is not None:
                        excluded.append({"path": f_rel, "reason": ex_reason})
                        continue
                    add_file(fpath, f_rel)
    elif include_versions:
        _info("--include-versions passed, but no versions/ directory exists.")

    if missing_errors:
        raise ValidationError(
            "Missing required delivery artifact(s): " + ", ".join(missing_errors)
        )

    # Sort deterministically and check duplicate / case-colliding archive names.
    entries.sort(key=lambda e: (_natural_sort_key(e.arcname), e.arcname))
    seen_exact: set[str] = set()
    seen_lower: dict[str, str] = {}
    for e in entries:
        if e.arcname in seen_exact:
            raise ValidationError(f"Duplicate archive member name detected: {e.arcname!r}")
        seen_exact.add(e.arcname)
        low = e.arcname.casefold()
        if low in seen_lower:
            msg = f"Case-insensitive archive name collision: {seen_lower[low]!r} vs {e.arcname!r}"
            warnings_list.append(msg)
            _warn(msg)
        else:
            seen_lower[low] = e.arcname

    return entries, excluded, warnings_list


# ---------------------------------------------------------------------------
# Atomic ZIP creation & optional atomic --copy-to
# ---------------------------------------------------------------------------


def _write_verified_zip(entries: list[PackEntry], out_path: Path) -> None:
    out_abs = Path(os.path.abspath(os.fspath(out_path)))
    out_parent = out_abs.parent
    out_parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=out_parent, prefix=f".{out_abs.stem}.", suffix=".tmp.zip")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with zipfile.ZipFile(
            tmp_path,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            allowZip64=True,
            strict_timestamps=False,
        ) as zf:
            for entry in entries:
                zf.write(entry.real_path, arcname=entry.arcname)

        with zipfile.ZipFile(tmp_path, mode="r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimePackageError(f"ZIP integrity check failed on member: {bad}")
            expected_names = [e.arcname for e in entries]
            if zf.namelist() != expected_names:
                raise RuntimePackageError("ZIP member list mismatch after write.")

        os.chmod(tmp_path, 0o644)
        with open(tmp_path, "rb") as f:
            os.fsync(f.fileno())
        os.replace(tmp_path, out_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _atomic_copy_zip(src_zip: Path, copy_to_real: Path) -> Path:
    dest = copy_to_real / src_zip.name
    fd, tmp_name = tempfile.mkstemp(dir=copy_to_real, prefix=f".{src_zip.stem}.", suffix=".tmp.zip")
    os.close(fd)
    tmp_copy = Path(tmp_name)
    try:
        shutil.copyfile(src_zip, tmp_copy)
        os.chmod(tmp_copy, 0o644)
        st = os.stat(src_zip)
        try:
            os.utime(tmp_copy, (st.st_atime, st.st_mtime))
        except OSError:
            pass
        if os.stat(tmp_copy).st_size != st.st_size:
            raise RuntimePackageError("Copied ZIP byte size does not match source archive.")
        with zipfile.ZipFile(tmp_copy, mode="r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise RuntimePackageError(f"Copied ZIP integrity check failed on member: {bad}")
        with open(tmp_copy, "rb") as f:
            os.fsync(f.fileno())
        os.replace(tmp_copy, dest)
        return dest
    except BaseException:
        tmp_copy.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------------------
# CLI & main
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Safely package presentation delivery artifacts into a verified .zip archive (stdlib only).",
    )
    p.add_argument("--project-dir", type=Path, required=True, help="Output project directory to package.")
    p.add_argument("--out", type=Path, default=None, help="Output ZIP path (default: <project-dir>/<name>.zip).")
    p.add_argument("--copy-to", type=Path, default=None, help="Optional secondary directory to COPY (never move) ZIP to.")
    p.add_argument("--include-versions", action="store_true", help="Include versions/ directory if present.")
    p.add_argument("--require-pptx", action="store_true", help="Fail if deck.pptx is missing or empty.")
    p.add_argument("--dry-run", action="store_true", help="Validate and list planned archive contents as JSON.")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if not args.project_dir.exists():
            raise ValidationError(f"--project-dir does not exist: {args.project_dir}")
        if not args.project_dir.is_dir():
            raise ValidationError(f"--project-dir is not a directory: {args.project_dir}")
        try:
            root_real = Path(os.path.realpath(args.project_dir, strict=True))
        except OSError as exc:
            raise ValidationError(f"Cannot resolve --project-dir {args.project_dir}: {exc}") from exc

        out_path, out_real, copy_to_real, copy_skipped = _validate_out_and_copy_to(
            args.project_dir, root_real, args.out, args.copy_to
        )
        entries, excluded, warnings_list = _collect_entries(
            root_real,
            out_real,
            include_versions=args.include_versions,
            require_pptx=args.require_pptx,
        )
        total_bytes = sum(e.size_bytes for e in entries)
        if total_bytes > 2 * 1024**3:
            msg = f"Archive uncompressed size ({total_bytes:,} bytes) exceeds 2 GiB; Zip64 enabled."
            warnings_list.append(msg)
            _warn(msg)

        if args.dry_run:
            report = {
                "dry_run": True,
                "project_dir": str(root_real),
                "out": str(out_real),
                "copy_to": str(copy_to_real) if copy_to_real is not None else None,
                "copy_to_path": (
                    str(copy_to_real / out_path.name)
                    if (copy_to_real is not None and not copy_skipped)
                    else None
                ),
                "copy_skipped_same_dir": copy_skipped,
                "include_versions": args.include_versions,
                "require_pptx": args.require_pptx,
                "file_count": len(entries),
                "total_uncompressed_bytes": total_bytes,
                "files": [
                    {
                        "arcname": e.arcname,
                        "source_path": str(e.real_path),
                        "size_bytes": e.size_bytes,
                        "is_symlink": e.is_symlink,
                    }
                    for e in entries
                ],
                "excluded": excluded,
                "warnings": warnings_list,
            }
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        _write_verified_zip(entries, out_path)
        print(f"Packaged {len(entries)} file(s) ({total_bytes:,} bytes uncompressed) -> {out_path}")

        if copy_to_real is not None and not copy_skipped:
            copied_dest = _atomic_copy_zip(out_path, copy_to_real)
            print(f"Copied archive -> {copied_dest}")
        return 0

    except ScriptError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    except OSError as exc:
        print(f"ERROR: IO failure ({exc})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
