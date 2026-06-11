"""Image conversion helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from docx import Document
from docx.shared import Inches
from PIL import Image

from ..utils import ensure_parent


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
