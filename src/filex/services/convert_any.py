"""Convert any file FileX knows to any format it offers for it: the conversions behind the
desktop app's Convert ring and ``filex convert``, so both make the same file.

``target`` is the file to write. PDFs and presentations to JPG or PNG make one image per
page; with more than one page they go into ``pages_dir`` instead."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Callable

from ..exceptions import ConvertXError
from .kinds import file_kind, targets_for

Progress = Callable[[int, int], None]

_PDF_TO_DOCX = threading.Lock()  # pdf2docx isn't safe to run twice at once


def convert_to(source: Path, target: Path, pages_dir: Path | None = None,
               progress: Progress | None = None) -> list[Path]:
    """Convert ``source`` to ``target``'s format. Returns the files written."""
    progress = progress or (lambda done, total: None)
    suffix = target.suffix.lower()
    suffix = {".jpeg": ".jpg", ".tif": ".tiff"}.get(suffix, suffix)
    kind = file_kind(source)
    offered = targets_for(source)
    if suffix not in offered:
        what = ", ".join(s.lstrip(".").upper() for s in offered) or "nothing"
        raise ConvertXError(f"{source.name} can't be converted to {suffix.lstrip('.').upper() or 'that'}: "
                            f"it converts to {what}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if kind == "pdf":
        return _from_pdf(source, target, suffix, pages_dir, progress)
    if kind == "image":
        return [_from_image(source, target, suffix)]
    if kind == "svg":
        return [_from_svg(source, target, suffix)]
    if kind in ("word", "excel"):
        return [_from_office(source, target, suffix)]
    if kind == "presentation":
        return _from_presentation(source, target, suffix, pages_dir, progress)
    if kind in ("video", "audio"):
        from .media_tools import convert_media

        convert_media(source, target, progress)
        return [target]
    if kind == "text":
        return [_from_text(source, target, suffix)]
    raise ConvertXError(f"Cannot convert {source.name}")


def _pages(pdf: Path, target: Path, suffix: str, pages_dir: Path | None, stem: str, progress: Progress,
           dpi: int | None = None) -> list[Path]:
    from . import pdf_edit

    extra = {"dpi": dpi} if dpi else {}
    if pdf_edit.page_count(pdf) == 1:
        return pdf_edit.pages_to_images(pdf, target.parent, suffix, on_progress=progress,
                                        name=lambda index: target.stem, **extra)
    folder = pages_dir or target.with_suffix("")
    folder.mkdir(parents=True, exist_ok=True)
    return pdf_edit.pages_to_images(pdf, folder, suffix, on_progress=progress,
                                    name=lambda index: f"{stem} {index + 1:03d}", **extra)


def _from_pdf(source: Path, target: Path, suffix: str, pages_dir: Path | None, progress: Progress) -> list[Path]:
    from . import pdf_edit

    if suffix == ".docx":
        from .pdf_to_word import pdf_to_docx

        with _PDF_TO_DOCX:
            pdf_to_docx(source, target, on_progress=progress)
        return [target]
    if suffix in (".jpg", ".png"):
        return _pages(source, target, suffix, pages_dir, source.stem, progress)
    # .txt: the text layer, or the page images read with OCR for a scan
    text = pdf_edit.extract_text(source)
    if not text:
        from .ocr import ocr_pdf

        text = ocr_pdf(source, progress)
    target.write_text(text + "\n", encoding="utf-8")
    return [target]


def _from_image(source: Path, target: Path, suffix: str) -> Path:
    if suffix == ".pdf":
        from .image_tools import images_to_pdf

        images_to_pdf([source], target)
    elif suffix == ".docx":
        from .image_tools import images_to_docx

        images_to_docx([source], target)
    elif suffix == ".txt":
        from .ocr import extract_text_from_image

        target.write_text(extract_text_from_image(source).strip() + "\n", encoding="utf-8")
    else:
        from .image_edit import convert_file

        convert_file(source, target)
    return target


def _from_svg(source: Path, target: Path, suffix: str) -> Path:
    if suffix == ".pdf":
        import pymupdf

        with pymupdf.open(source) as svg:
            pdf = pymupdf.open("pdf", svg.convert_to_pdf())
            pdf.save(target)
            pdf.close()
        return target
    from .image_edit import save_image
    from .image_tools import _rasterize_svg

    save_image(_rasterize_svg(source, 4.0 if suffix == ".ico" else 2.0), target)
    return target


def _from_office(source: Path, target: Path, suffix: str) -> Path:
    if suffix == ".txt":
        from docx import Document

        text = "\n".join(paragraph.text for paragraph in Document(str(source)).paragraphs)
        target.write_text(text + "\n", encoding="utf-8")
        return target
    from ..operations import _convert_with_libreoffice

    with com_apartment():
        _convert_with_libreoffice(source, target)
    return target


def _from_presentation(source: Path, target: Path, suffix: str, pages_dir: Path | None,
                       progress: Progress) -> list[Path]:
    """A deck to PDF, or every slide to an image (one image, or a folder of them)."""
    import tempfile

    from .presentation_tools import presentation_to_pdf

    if suffix == ".pdf":
        with com_apartment():
            presentation_to_pdf(source, target)
        return [target]
    with tempfile.TemporaryDirectory(prefix="filex-slides-") as scratch:
        pdf = Path(scratch) / "slides.pdf"
        progress(0, 1)
        with com_apartment():
            presentation_to_pdf(source, pdf)
        return _pages(pdf, target, suffix, pages_dir, source.stem, progress, dpi=150)


def _from_text(source: Path, target: Path, suffix: str) -> Path:
    if suffix == ".pdf":
        from .pdf_edit import text_to_pdf

        text_to_pdf(source, target)
    else:
        from docx import Document

        document = Document()
        for line in source.read_text(encoding="utf-8", errors="replace").splitlines():
            document.add_paragraph(line)
        document.save(str(target))
    return target


@contextmanager
def com_apartment():
    """Word/Excel/PowerPoint automation on a worker thread needs COM set up first."""
    try:
        import pythoncom
    except ImportError:
        yield
        return
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()
