"""Image conversion helpers."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Callable, Sequence

from docx import Document
from docx.shared import Inches
from PIL import Image

from ..utils import ensure_parent

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}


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
                if quality < 100 and item.filename.startswith("word/media/"):
                    ext = Path(item.filename).suffix.lower()
                    if ext in (".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"):
                        try:
                            pil_img = Image.open(io.BytesIO(data))
                            buf = io.BytesIO()
                            if ext in (".jpg", ".jpeg"):
                                out = pil_img.convert("RGB") if pil_img.mode not in ("RGB", "L") else pil_img
                                out.save(buf, format="JPEG", quality=quality, optimize=True)
                            else:
                                pil_img.save(buf, format=pil_img.format or "PNG", optimize=True)
                            # Only replace if re-encoded bytes are actually smaller
                            if len(buf.getvalue()) < len(data):
                                data = buf.getvalue()
                        except Exception:
                            pass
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
