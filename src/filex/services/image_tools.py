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
# Everything the compression engine takes (services.compression): every image FileX reads.
COMPRESSIBLE_EXTS = _IMAGE_EXTS | {".heic", ".heif", ".avif", ".gif", ".ico"}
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
        from .image_edit import SAVE_FORMATS, open_image, save_image

        if dst_suffix not in SAVE_FORMATS:
            raise UnsupportedFormatError(
                f"Unsupported image conversion target: {output_path.suffix or '<none>'}"
            )
        # HEIC, AVIF, ICO, GIF: written the way the desktop app writes them
        ensure_parent(output_path)
        if input_path.suffix.lower() == ".svg":
            image = _rasterize_svg(input_path, max(svg_scale, 4.0) if dst_suffix == ".ico" else svg_scale)
        else:
            image = open_image(input_path)
        save_image(image, output_path)
        return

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


def _legacy_settings(quality: int):
    """The quality number as before 2.0: the image's own format, at that quality, without the
    quality check (callers ask for an exact quality)."""
    from .compression.models import CompressionSettings, ImageFormat

    settings = CompressionSettings.from_quality(quality)
    settings.image.output_format = ImageFormat.ORIGINAL
    settings.check.enabled = False
    return settings


def compress_image(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    """Re-encode an image in its own format at ``quality`` (see ``services.compression``),
    keeping its metadata and frames; the original bytes when nothing smaller comes out."""
    from .compression import encoder_registry, image_engine
    from .compression.models import NotPossible

    ensure_parent(output_path)
    orig_bytes = input_path.read_bytes()
    try:
        outcome = image_engine.run_image(orig_bytes, input_path.name, _legacy_settings(quality),
                                         encoder_registry.capabilities())
        compressed = outcome.data
    except NotPossible as exc:
        if not exc.kept:
            raise UnsupportedFormatError(str(exc)) from exc
        compressed = orig_bytes
    output_path.write_bytes(compressed if len(compressed) < len(orig_bytes) else orig_bytes)
    if on_progress:
        on_progress(1, 1)


def reencode_image_bytes(data: bytes, ext: str, quality: int) -> bytes | None:
    """Re-encode in-memory image bytes at `quality` (images inside DOCX and ZIP files).

    Returns the new bytes only when they are smaller than the originals, else None.
    """
    if quality >= 100 or ext not in _IMAGE_EXTS:
        return None
    from .compression import encoder_registry, image_engine

    try:
        encoded = image_engine.run_image(data, "image" + ext, _legacy_settings(quality),
                                         encoder_registry.capabilities()).data
    except Exception:
        return None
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


DOCX_METADATA_FIELDS = ("title", "author", "subject", "keywords", "description", "category")


def read_docx_metadata(path: Path) -> dict[str, str]:
    doc = Document(str(path))
    props = doc.core_properties
    return {
        "title": props.title or "",
        "author": props.author or "",
        "subject": props.subject or "",
        "keywords": props.keywords or "",
        "description": props.comments or "",
        "category": props.category or "",
    }


def describe_docx(path: Path) -> list[tuple[str, str]]:
    doc = Document(str(path))
    props = doc.core_properties
    rows: list[tuple[str, str]] = []
    rows.append(("Title", props.title or "-"))
    rows.append(("Author", props.author or "-"))
    rows.append(("Subject", props.subject or "-"))
    rows.append(("Keywords", props.keywords or "-"))
    rows.append(("Description", props.comments or "-"))
    rows.append(("Category", props.category or "-"))
    if props.last_modified_by:
        rows.append(("Last modified by", props.last_modified_by))
    if props.created:
        rows.append(("Created", str(props.created)))
    if props.modified:
        rows.append(("Modified", str(props.modified)))
    if props.revision:
        rows.append(("Revision", str(props.revision)))
    import os
    size = os.path.getsize(path)
    rows.append(("File size", f"{size / 1024:.1f} KB"))
    return rows


def write_docx_metadata(source: Path, target: Path, values: dict[str, str]) -> None:
    import shutil
    ensure_parent(target)
    if source != target:
        shutil.copy2(source, target)
    doc = Document(str(target))
    props = doc.core_properties
    if "title" in values:
        props.title = values["title"]
    if "author" in values:
        props.author = values["author"]
    if "subject" in values:
        props.subject = values["subject"]
    if "keywords" in values:
        props.keywords = values["keywords"]
    if "description" in values:
        props.comments = values["description"]
    if "category" in values:
        props.category = values["category"]
    doc.save(str(target))
