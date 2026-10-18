"""Background removal and background replacement helpers."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageColor

from ..exceptions import ConvertXError, UnsupportedFormatError
from ..utils import ensure_parent

_INPUT_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}
_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}
_NO_ALPHA_EXTS = {".jpg", ".jpeg", ".bmp"}
_SAVE_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".bmp": "BMP",
    ".tiff": "TIFF",
    ".tif": "TIFF",
}

_session = None


def _get_session():
    global _session
    if _session is None:
        from rembg import new_session

        _session = new_session("u2net")
    return _session


def _cutout(input_path: Path) -> Image.Image:
    """Return an RGBA image with the background removed."""
    if input_path.suffix.lower() not in _INPUT_EXTS:
        raise UnsupportedFormatError(
            f"Unsupported image source: {input_path.suffix or '<none>'} - use jpg, png, webp, bmp, or tiff"
        )

    from rembg import remove

    with Image.open(input_path) as source:
        source.load()
        result = remove(source, session=_get_session())
    return result.convert("RGBA")


def parse_color(value: str) -> tuple[int, int, int]:
    """Parse a color name (e.g. 'red') or hex code (e.g. '#ff5733') into RGB."""
    try:
        return ImageColor.getrgb(value)[:3]
    except ValueError as exc:
        raise ConvertXError(
            f"Unrecognized color {value!r} - use a color name (e.g. 'red') or a hex code (e.g. '#ff5733')"
        ) from exc


def remove_background(input_path: Path, output_path: Path) -> None:
    dst_suffix = output_path.suffix.lower()
    if dst_suffix not in _IMAGE_EXTS:
        raise UnsupportedFormatError(
            f"Unsupported image conversion target: {output_path.suffix or '<none>'}"
        )
    if dst_suffix in _NO_ALPHA_EXTS:
        raise UnsupportedFormatError(
            f"Background removal needs a transparent output format - use .png, .webp, or .tiff instead of {output_path.suffix}"
        )

    ensure_parent(output_path)
    cutout = _cutout(input_path)

    save_kwargs: dict = {}
    if dst_suffix == ".png":
        save_kwargs = {"optimize": True}
    elif dst_suffix == ".webp":
        save_kwargs = {"quality": 95, "method": 6}

    cutout.save(output_path, format=_SAVE_FORMAT[dst_suffix], **save_kwargs)


def change_background(input_path: Path, output_path: Path, color: str) -> None:
    dst_suffix = output_path.suffix.lower()
    if dst_suffix not in _IMAGE_EXTS:
        raise UnsupportedFormatError(
            f"Unsupported image conversion target: {output_path.suffix or '<none>'}"
        )

    ensure_parent(output_path)
    cutout = _cutout(input_path)
    rgb = parse_color(color)

    background = Image.new("RGB", cutout.size, rgb)
    background.paste(cutout, mask=cutout.split()[3])

    save_kwargs: dict = {}
    if dst_suffix in (".jpg", ".jpeg"):
        save_kwargs = {"quality": 95, "optimize": True}
    elif dst_suffix == ".webp":
        save_kwargs = {"quality": 95, "method": 6}
    elif dst_suffix == ".png":
        save_kwargs = {"optimize": True}

    background.save(output_path, format=_SAVE_FORMAT[dst_suffix], **save_kwargs)
