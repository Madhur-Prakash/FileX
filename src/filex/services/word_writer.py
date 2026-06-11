"""DOCX writing helpers."""

from __future__ import annotations

from pathlib import Path

from ..utils import ensure_parent
from .docling_processor import normalize_pages


def write_docx(pages: list[str], output_path: Path) -> None:
    try:
        from docx import Document
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("DOCX writing requires the 'python-docx' package") from exc

    document = Document()
    for page in normalize_pages(pages):
        if page.index > 1:
            document.add_page_break()
        if page.text:
            for paragraph in page.text.splitlines():
                document.add_paragraph(paragraph)
        else:
            document.add_paragraph("")

    ensure_parent(output_path)
    document.save(str(output_path))
