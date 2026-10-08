"""Image conversion helpers."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Callable, Sequence

from docx import Document
from docx.shared import Inches
from PIL import Image

from ..exceptions import UnsupportedFormatError
from ..utils import ensure_parent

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


def _rasterize_svg(input_path: Path, scale: float) -> Image.Image:
    import pymupdf

    doc = pymupdf.open(str(input_path))
    try:
        page = doc[0]
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=True)
        mode = "RGBA" if pixmap.alpha else "RGB"
        return Image.frombytes(mode, [pixmap.width, pixmap.height], pixmap.samples)
    finally:
        doc.close()


def convert_image(
    input_path: Path,
    output_path: Path,
    svg_scale: float = 2.0,
) -> None:
    dst_suffix = output_path.suffix.lower()
    if dst_suffix not in _IMAGE_EXTS:
        raise UnsupportedFormatError(
            f"Unsupported image conversion target: {output_path.suffix or '<none>'}"
        )

    ensure_parent(output_path)

    if input_path.suffix.lower() == ".svg":
        image = _rasterize_svg(input_path, svg_scale)
    else:
        image = Image.open(input_path)

    if image.mode not in ("RGB", "RGBA", "L"):
        image = image.convert("RGBA")

    if dst_suffix in _NO_ALPHA_EXTS and image.mode == "RGBA":
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.split()[3])
        image = background

    save_kwargs: dict = {}
    if dst_suffix in (".jpg", ".jpeg"):
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        save_kwargs = {"quality": 95, "optimize": True}
    elif dst_suffix == ".webp":
        save_kwargs = {"quality": 95, "method": 6}
    elif dst_suffix == ".png":
        save_kwargs = {"optimize": True}

    image.save(output_path, format=_SAVE_FORMAT[dst_suffix], **save_kwargs)


def compress_image(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    ensure_parent(output_path)
    orig_bytes = input_path.read_bytes()
    with Image.open(io.BytesIO(orig_bytes)) as img:
        suffix = output_path.suffix.lower()
        buf = io.BytesIO()
        if suffix in (".jpg", ".jpeg"):
            out = img.convert("RGB") if img.mode not in ("RGB", "L") else img
            out.save(buf, format="JPEG", quality=quality, optimize=True)
        elif suffix == ".webp":
            img.save(buf, format="WEBP", quality=quality, method=6)
        elif suffix == ".png":
            compress_level = max(1, min(9, 9 - round(quality * 8 / 100)))
            img.save(buf, format="PNG", optimize=True, compress_level=compress_level)
        else:
            img.save(buf, optimize=True)
    compressed = buf.getvalue()
    output_path.write_bytes(compressed if len(compressed) < len(orig_bytes) else orig_bytes)
    if on_progress:
        on_progress(1, 1)


def reencode_image_bytes(data: bytes, ext: str, quality: int) -> bytes | None:
    """Re-encode in-memory image bytes at `quality`.

    Returns the new bytes only when they are smaller than the originals, else None.
    """
    if quality >= 100 or ext not in _IMAGE_EXTS:
        return None
    try:
        with Image.open(io.BytesIO(data)) as img:
            buf = io.BytesIO()
            if ext in (".jpg", ".jpeg"):
                out = img.convert("RGB") if img.mode not in ("RGB", "L") else img
                out.save(buf, format="JPEG", quality=quality, optimize=True)
            elif ext == ".webp":
                img.save(buf, format="WEBP", quality=quality, method=6)
            else:
                img.save(buf, format=img.format or "PNG", optimize=True)
    except Exception:
        return None
    encoded = buf.getvalue()
    return encoded if len(encoded) < len(data) else None


def compress_docx(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    ensure_parent(output_path)
    with zipfile.ZipFile(input_path, "r") as src:
        items = src.infolist()
        total = max(1, len(items))
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as dst:
            for i, item in enumerate(items, 1):
                data = src.read(item.filename)
                if item.filename.startswith("word/media/"):
                    # Only replace if re-encoded bytes are actually smaller
                    encoded = reencode_image_bytes(data, Path(item.filename).suffix.lower(), quality)
                    if encoded is not None:
                        data = encoded
                dst.writestr(item, data)
                if on_progress:
                    on_progress(i, total)


def images_to_pdf(image_paths: Sequence[Path], output_path: Path) -> None:
    if not image_paths:
        raise ValueError("At least one image is required")

    converted_images: list[Image.Image] = []
    for image_path in image_paths:
        with Image.open(image_path) as source_image:
            converted_images.append(source_image.convert("RGB"))

    ensure_parent(output_path)
    first_image, remaining_images = converted_images[0], converted_images[1:]
    first_image.save(
        output_path,
        format="PDF",
        save_all=True,
        append_images=remaining_images,
    )

    for image in converted_images:
        image.close()


def images_to_docx(image_paths: Sequence[Path], output_path: Path) -> None:
    if not image_paths:
        raise ValueError("At least one image is required")

    document = Document()
    for index, image_path in enumerate(image_paths):
        if index:
            document.add_page_break()
        document.add_picture(str(image_path), width=Inches(6.5))

    ensure_parent(output_path)
    document.save(str(output_path))
