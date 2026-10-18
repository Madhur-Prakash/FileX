"""Favicon (.ico) generation via ImageMagick."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from ..exceptions import ConvertXError, UnsupportedFormatError
from ..utils import ensure_parent
from .image_tools import convert_image

DEFAULT_SIZES = [16, 32, 48, 64, 256]

_SOURCE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".svg"}

_MAGICK_DEFAULT_PATHS_STATIC = [
    # macOS (Homebrew)
    Path("/opt/homebrew/bin/magick"),
    Path("/usr/local/bin/magick"),
    # Linux
    Path("/usr/bin/magick"),
]


def _windows_default_paths() -> list[Path]:
    try:
        return sorted(Path(r"C:\Program Files").glob("ImageMagick-*/magick.exe"), reverse=True)
    except OSError:
        return []


def _candidate_paths(explicit_path: str | None = None) -> list[tuple[Path, str]]:
    from .. import config as _cfg

    candidates: list[tuple[Path, str]] = []
    if explicit_path:
        candidates.append((Path(explicit_path), "flag"))
    saved = _cfg.get(_cfg.IMAGEMAGICK_PATH_KEY)
    if saved:
        candidates.append((Path(saved), "config"))
    env_path = os.environ.get("IMAGEMAGICK_PATH") or os.environ.get("MAGICK_PATH")
    if env_path:
        candidates.append((Path(env_path), "env"))
    which = shutil.which("magick")
    if which:
        candidates.append((Path(which), "PATH"))
    for p in _windows_default_paths():
        candidates.append((p, "default"))
    for p in _MAGICK_DEFAULT_PATHS_STATIC:
        candidates.append((p, "default"))
    return candidates


def resolve_imagemagick_path(explicit_path: str | None = None) -> tuple[Path, str] | None:
    for candidate, source in _candidate_paths(explicit_path):
        if candidate.exists():
            return candidate, source
    return None


def find_magick(explicit_path: str | None = None) -> str:
    result = resolve_imagemagick_path(explicit_path)
    if result:
        return str(result[0])
    raise FileNotFoundError(
        "ImageMagick not found. Install it and add it to your PATH, "
        "or run: filex imagemagick set-path <path>"
    )


def _parse_sizes(sizes: str | list[int] | None) -> list[int]:
    if sizes is None:
        return list(DEFAULT_SIZES)
    parts = [p.strip() for p in sizes.split(",")] if isinstance(sizes, str) else sizes
    parts = [p for p in parts if str(p).strip()]
    try:
        parsed = sorted({int(p) for p in parts})
    except (TypeError, ValueError) as exc:
        raise ConvertXError(
            f"Invalid favicon size list {sizes!r} - use comma-separated integers, e.g. 16,32,48,64,256"
        ) from exc
    if not parsed:
        raise ConvertXError("At least one icon size is required")
    if any(size <= 0 for size in parsed):
        raise ConvertXError("Icon sizes must be positive integers")
    return parsed


def generate_favicon(
    input_path: Path,
    output_path: Path,
    sizes: str | list[int] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    if input_path.suffix.lower() not in _SOURCE_EXTS:
        raise UnsupportedFormatError(
            f"Unsupported favicon source: {input_path.suffix or '<none>'} - use jpg, png, webp, bmp, tiff, or svg"
        )

    size_list = _parse_sizes(sizes)
    ensure_parent(output_path)
    magick = find_magick()

    # ImageMagick's icon:auto-resize wants a single consistent raster input -
    # normalize anything that isn't already a PNG (including rasterizing SVG)
    # via the same conversion path the img-convert command uses.
    if input_path.suffix.lower() == ".png":
        png_path = input_path
        cleanup_png = False
    else:
        png_path = output_path.parent / f"_{output_path.stem}_favicon_source.png"
        convert_image(input_path, png_path)
        cleanup_png = True

    if on_progress:
        on_progress(1, 2)

    try:
        size_arg = ",".join(str(size) for size in size_list)
        cmd = [magick, str(png_path), "-define", f"icon:auto-resize={size_arg}", str(output_path)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise ConvertXError(f"ImageMagick error:\n{result.stderr[-800:]}")
    finally:
        if cleanup_png:
            png_path.unlink(missing_ok=True)

    if on_progress:
        on_progress(2, 2)
