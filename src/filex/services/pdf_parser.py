"""PDF parsing helpers."""

from __future__ import annotations

from pathlib import Path


def extract_pages_text(input_path: Path) -> list[str]:
    try:
        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("PDF parsing requires the 'pypdf' package") from exc

    reader = PdfReader(str(input_path))
    pages: list[str] = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return pages
