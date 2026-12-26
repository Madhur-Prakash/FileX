"""OCR: reading text from images, and from scanned PDFs page by page."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from types import ModuleType

import pymupdf

from ..utils import NO_WINDOW


TESSERACT_DEFAULT_PATHS = [
    # Windows
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    # macOS (Homebrew)
    Path("/opt/homebrew/bin/tesseract"),
    Path("/usr/local/bin/tesseract"),
]


def _prevent_tesseract_console_window(module: ModuleType) -> None:
    if getattr(module, "_filex_no_window", False):
        return
    subprocess_args = getattr(module, "subprocess_args")

    def hidden_subprocess_args(include_stdout: bool = True) -> dict[str, object]:
        args = subprocess_args(include_stdout)
        args["creationflags"] = NO_WINDOW
        return args

    setattr(module, "subprocess_args", hidden_subprocess_args)
    setattr(module, "_filex_no_window", True)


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

    _prevent_tesseract_console_window(pytesseract.pytesseract)
    result = resolve_tesseract_path(explicit_path)
    if result:
        pytesseract.pytesseract.tesseract_cmd = str(result[0])


def available_tesseract_languages(explicit_path: str | None = None) -> list[str]:
    """Installed OCR language packs, excluding orientation detection."""
    from ..exceptions import ConvertXError

    resolved = resolve_tesseract_path(explicit_path)
    if resolved is None:
        return []
    try:
        import pytesseract
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise ConvertXError("OCR requires the 'pytesseract' package.") from exc

    configure_tesseract(explicit_path=explicit_path)
    try:
        result = subprocess.run([str(resolved[0]), "--list-langs"], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace", timeout=20,
                                creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ConvertXError("FileX couldn't start Tesseract OCR. Check its path in Settings.") from exc
    if result.returncode not in (0, 1):
        raise ConvertXError(f"FileX couldn't list Tesseract language data: {result.stdout.strip()}")
    return sorted({language for line in result.stdout.splitlines()
                   if re.fullmatch(r"[a-z_]+", language := line.strip()) and language != "osd"})


def extract_text_from_image(image_path: Path, tesseract_path: str | None = None) -> str:
    try:
        import pytesseract
        from PIL import Image
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("OCR requires the 'pytesseract' and 'Pillow' packages") from exc

    configure_tesseract(explicit_path=tesseract_path)
    return pytesseract.image_to_string(Image.open(image_path))


def ocr_page_text(page: pymupdf.Page, tesseract_path: str | None = None, dpi: int = 250,
                  language: str = "eng") -> str:
    """Recognize one rendered PDF page for display and copying, without changing the PDF."""
    from ..exceptions import ConvertXError

    if resolve_tesseract_path(tesseract_path) is None:
        raise ConvertXError("Reading image text needs Tesseract OCR. Install it or set its path in Settings.")
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - dependencies are part of the application
        raise ConvertXError("Reading image text needs the pytesseract and Pillow packages.") from exc

    languages = available_tesseract_languages(tesseract_path)
    missing = sorted(set(language.split("+")) - set(languages))
    if missing:
        raise ConvertXError(f"Tesseract language data is not installed for: {', '.join(missing)}.")
    pixmap = page.get_pixmap(dpi=dpi, alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    try:
        return pytesseract.image_to_string(image, lang=language).strip()
    except pytesseract.TesseractNotFoundError as exc:
        raise ConvertXError("FileX couldn't start Tesseract OCR. Check its path in Settings.") from exc
    except pytesseract.TesseractError as exc:
        raise ConvertXError(f"Tesseract couldn't recognize this page: {exc}") from exc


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
