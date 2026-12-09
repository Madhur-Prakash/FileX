"""OCR: reading text from images, and from scanned PDFs page by page."""

from __future__ import annotations

import os
from pathlib import Path


TESSERACT_DEFAULT_PATHS = [
    # Windows
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    # macOS (Homebrew)
    Path("/opt/homebrew/bin/tesseract"),
    Path("/usr/local/bin/tesseract"),
]


def _candidate_paths(explicit_path: str | None = None) -> list[tuple[Path, str]]:
    """Return (path, source-label) pairs in resolution order."""
    from .. import config as _cfg

    candidates: list[tuple[Path, str]] = []
    if explicit_path:
        candidates.append((Path(explicit_path), "flag"))
    saved = _cfg.get(_cfg.TESSERACT_PATH_KEY)
    if saved:
        candidates.append((Path(saved), "config"))
    env_path = os.environ.get("TESSERACT_CMD") or os.environ.get("TESSERACT_PATH")
    if env_path:
        candidates.append((Path(env_path), "env"))
    for p in TESSERACT_DEFAULT_PATHS:
        candidates.append((p, "default"))
    return candidates


def resolve_tesseract_path(explicit_path: str | None = None) -> tuple[Path, str] | None:
    """Return the first existing (path, source) or None if nothing found."""
    for candidate, source in _candidate_paths(explicit_path):
        if candidate.exists():
            return candidate, source
    return None


def configure_tesseract(explicit_path: str | None = None) -> None:
    """Point pytesseract at a Tesseract binary (resolution order: flag > config > env > default)."""
    try:
        import pytesseract
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("OCR requires the 'pytesseract' package") from exc

    result = resolve_tesseract_path(explicit_path)
    if result:
        pytesseract.pytesseract.tesseract_cmd = str(result[0])


def extract_text_from_image(image_path: Path, tesseract_path: str | None = None) -> str:
    try:
        import pytesseract
        from PIL import Image
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("OCR requires the 'pytesseract' and 'Pillow' packages") from exc

    configure_tesseract(explicit_path=tesseract_path)
    return pytesseract.image_to_string(Image.open(image_path))


def ocr_pdf(source: Path, progress=None, tesseract_path: str | None = None) -> str:
    """Read a scanned PDF, which has no text layer, by OCR on each page's image."""
    from ..exceptions import ConvertXError

    if resolve_tesseract_path(tesseract_path) is None:
        raise ConvertXError("This PDF has no text layer, and reading scans needs Tesseract OCR")
    import pymupdf
    import pytesseract
    from PIL import Image

    configure_tesseract(explicit_path=tesseract_path)
    pages = []
    with pymupdf.open(source) as doc:
        for index, page in enumerate(doc):
            pixmap = page.get_pixmap(dpi=300, alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            pages.append(pytesseract.image_to_string(image).strip())
            if progress:
                progress(index + 1, len(doc))
    return "\n\n".join(pages).strip()
