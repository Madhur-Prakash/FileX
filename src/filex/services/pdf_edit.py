"""PDF helpers behind the GUI: page images, reorganising pages, watermarks, true
redaction, metadata and plain-text round trips. Free of any UI toolkit."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pymupdf

from ..utils import ensure_parent

METADATA_FIELDS = ("title", "author", "subject", "keywords", "creator", "producer")


def page_count(path: Path) -> int:
    with pymupdf.open(path) as doc:
        return len(doc)


def is_encrypted(path: Path) -> bool:
    with pymupdf.open(path) as doc:
        return bool(doc.needs_pass)


def render_page(path: Path, index: int, width: int) -> tuple[bytes, int, int]:
    """RGB samples of one page scaled to ``width`` pixels: (samples, width, height)."""
    with pymupdf.open(path) as doc:
        page = doc[index]
        zoom = width / page.rect.width
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return bytes(pixmap.samples), pixmap.width, pixmap.height


def page_size(path: Path, index: int) -> tuple[float, float]:
    with pymupdf.open(path) as doc:
        rect = doc[index].rect
        return rect.width, rect.height


def pages_to_images(
    source: Path,
    target_dir: Path,
    suffix: str,
    dpi: int = 200,
    on_progress: Callable[[int, int], None] | None = None,
    name: Callable[[int], str] | None = None,
) -> list[Path]:
    """Render every page to an image file; ``name(i)`` gives each file's stem."""
    from PIL import Image

    from .image_edit import save_image

    outputs: list[Path] = []
    with pymupdf.open(source) as doc:
        total = len(doc)
        for index, page in enumerate(doc):
            pixmap = page.get_pixmap(dpi=dpi, alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            target = target_dir / f"{name(index) if name else f'{source.stem} {index + 1:03d}'}{suffix}"
            save_image(image, target)
            outputs.append(target)
            if on_progress:
                on_progress(index + 1, total)
    return outputs


def extract_text(source: Path) -> str:
    with pymupdf.open(source) as doc:
        return "\n\n".join(page.get_text().strip() for page in doc).strip()


@dataclass(slots=True)
class PageEdit:
    """One page of the reorganised document: which source page, and extra rotation."""

    index: int
    rotation: int = 0


def organize(source: Path, target: Path, pages: list[PageEdit]) -> None:
    """Write ``pages`` (reordered, rotated, some dropped) as a new PDF."""
    if not pages:
        raise ValueError("A PDF needs at least one page")
    with pymupdf.open(source) as doc:
        doc.select([page.index for page in pages])
        for page, edit in zip(doc, pages):
            if edit.rotation:
                page.set_rotation((page.rotation + edit.rotation) % 360)
        ensure_parent(target)
        doc.save(target, garbage=3, deflate=True)


def watermark(source: Path, target: Path, text: str, opacity: float = 0.15) -> None:
    """Stamp ``text`` diagonally across every page."""
    with pymupdf.open(source) as doc:
        for page in doc:
            rect = page.rect
            size = max(24, min(rect.width, rect.height) / max(4, len(text) * 0.55))
            length = pymupdf.get_text_length(text, fontname="helv", fontsize=size)
            centre = pymupdf.Point(rect.width / 2, rect.height / 2)
            start = pymupdf.Point(centre.x - length / 2, centre.y + size / 3)
            page.insert_text(start, text, fontname="helv", fontsize=size, color=(0.5, 0.5, 0.5),
                             fill_opacity=opacity, stroke_opacity=opacity,
                             morph=(centre, pymupdf.Matrix(-45)), overlay=True)
        ensure_parent(target)
        doc.save(target, garbage=3, deflate=True)


def redact(source: Path, target: Path, boxes: dict[int, list[tuple[float, float, float, float]]]) -> None:
    """Remove the text, images and drawings under ``boxes`` (PDF points, per page) for good."""
    with pymupdf.open(source) as doc:
        for index, rects in boxes.items():
            page = doc[index]
            for rect in rects:
                page.add_redact_annot(pymupdf.Rect(*rect), fill=(0, 0, 0))
            if rects:
                page.apply_redactions()
        ensure_parent(target)
        doc.save(target, garbage=4, deflate=True)


def read_metadata(source: Path) -> dict[str, str]:
    with pymupdf.open(source) as doc:
        meta = doc.metadata or {}
        return {key: meta.get(key) or "" for key in METADATA_FIELDS}


def write_metadata(source: Path, target: Path, values: dict[str, str]) -> None:
    with pymupdf.open(source) as doc:
        meta = dict(doc.metadata or {})
        meta.update({key: values.get(key, "") for key in METADATA_FIELDS})
        doc.set_metadata(meta)
        if not any(values.values()):
            doc.del_xml_metadata()
        ensure_parent(target)
        doc.save(target, garbage=3, deflate=True)


def text_to_pdf(source: Path, target: Path, font_size: float = 11) -> None:
    """Typeset a plain-text file onto A4 pages."""
    text = source.read_text(encoding="utf-8", errors="replace")
    doc = pymupdf.open()
    margin = 56
    width, height = pymupdf.paper_size("a4")
    remaining = text or " "
    while remaining:
        page = doc.new_page(width=width, height=height)
        box = pymupdf.Rect(margin, margin, width - margin, height - margin)
        writer = pymupdf.TextWriter(page.rect)
        rest = writer.fill_textbox(box, remaining, fontsize=font_size, font=pymupdf.Font("helv"))
        writer.write_text(page)
        remaining = "\n".join(line for line, _ in rest) if rest else ""
    ensure_parent(target)
    doc.save(target, garbage=3, deflate=True)
    doc.close()
