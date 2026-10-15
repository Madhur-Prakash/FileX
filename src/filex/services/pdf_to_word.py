"""Layout-preserving PDF to DOCX conversion.

Uses pdf2docx, which rebuilds each PDF page as editable Word content — fonts, sizes,
colours, bold/italic/underline, alignment, spacing, tables, images, columns, page size
and margins — instead of extracting plain text. Around it:

* running headers, footers and page numbers are lifted off a working copy of the PDF
  and come back as real Word headers and footers (``pdf_running_heads``);
* pdf2docx's column and paragraph detection is corrected (``pdf2docx_layout``);
* its page-by-page output is turned into text that flows like a Word document
  (``docx_flow``).
"""

from __future__ import annotations

import logging
import statistics
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Callable

from ..utils import ensure_parent
from .docx_flow import reflow
from .pdf_running_heads import strip_running_heads, write_running_heads

_log = logging.getLogger(__name__)

# pdf2docx reports progress by logging this line once per page, first while parsing
# the pages and again while writing them to the document.
_PAGE_PROGRESS_MSG = "(%d/%d) Page %d"
# Running text ends at least this far down the page; with margins of an inch or more
# it is still around 85-93%, while slides and forms stop well short.
_MIN_TEXT_FOOT = 0.8


class _Pdf2DocxLogHandler(logging.Handler):
    """Turns pdf2docx's log output into progress callbacks and keeps its errors.

    pdf2docx logs through the root logger: INFO for every step and page, WARNING for
    benign layout noise, and ERROR when a page fails and is skipped.
    """

    def __init__(self, on_progress: Callable[[int, int], None] | None) -> None:
        super().__init__()
        self.on_progress = on_progress
        self.errors: list[str] = []
        self._writing = False

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno >= logging.ERROR:
            self.errors.append(record.getMessage())
        elif "Creating pages" in record.getMessage():
            self._writing = True
        elif record.msg == _PAGE_PROGRESS_MSG and self.on_progress is not None:
            done, total, _ = record.args
            # Parsing fills the first half of the bar, writing the second.
            self.on_progress(done + (total if self._writing else 0), 2 * total)


@contextmanager
def _capture_pdf2docx_logs(
    on_progress: Callable[[int, int], None] | None,
) -> Iterator[_Pdf2DocxLogHandler]:
    """Route root-logger output to a capturing handler, then restore it untouched.

    This also keeps pdf2docx's import-time ``logging.basicConfig(level=INFO)`` from
    taking effect, since basicConfig is a no-op while the root logger has a handler.
    """
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    handler = _Pdf2DocxLogHandler(on_progress)
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    try:
        yield handler
    finally:
        root.handlers = saved_handlers
        root.setLevel(saved_level)


def _load_converter():
    import pymupdf

    # pdf2docx imports the deprecated `fitz` shim, which prints a warning on import.
    # The shim only re-exports pymupdf, so alias it to keep the import quiet.
    sys.modules.setdefault("fitz", pymupdf)
    try:
        from pdf2docx import Converter
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("PDF to DOCX conversion requires the 'pdf2docx' package") from exc
    try:
        from . import pdf2docx_layout
    except ImportError:  # pragma: no cover - pdf2docx internals moved; keep its own layout
        _log.debug("pdf2docx internals not found; using its built-in layout analysis")
    else:
        pdf2docx_layout.install()
    return Converter


def _full_pages(doc) -> list[bool]:
    """Whether each page's text runs to the foot of the page, and so on to the next one.

    The foot of the text area is taken as the line most pages end on (the 75th
    percentile, so a stray low line cannot move it), and a page is full when its last
    line is within a few lines of it. Unless that foot lies near the bottom of the page
    and most pages reach it, the document is not running text (slides, forms, a
    scrapbook of pages) and every page break stays.
    """
    bottoms, heights = [], []
    for page in doc:
        lines = [line["bbox"] for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])]
        heights.extend(y1 - y0 for _, y0, _, y1 in lines)
        bottoms.append(max((y1 for *_, y1 in lines), default=None))
    known = sorted(bottom for bottom in bottoms if bottom is not None)
    if not known:
        return [False] * len(bottoms)
    foot = known[int(0.75 * (len(known) - 1))]
    if foot < _MIN_TEXT_FOOT * doc[0].rect.height:
        return [False] * len(bottoms)
    reach = 2.5 * statistics.median(heights)
    full = [bottom is not None and bottom >= foot - reach for bottom in bottoms]
    return full if sum(full) * 2 > len(full) else [False] * len(full)


def pdf_to_docx(
    input_path: Path,
    output_path: Path,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    import pymupdf
    from docx import Document

    ensure_parent(output_path)

    # Running headers/footers are taken off a working copy of the PDF and written back
    # as real Word headers/footers afterwards.
    with pymupdf.open(input_path) as source:
        heads = None if source.needs_pass else strip_running_heads(source)
        stream = source.tobytes() if heads else None
        full_pages = [] if source.needs_pass else _full_pages(source)
    settings = {}
    if heads and heads.header.default is not None:
        # pdf2docx halves the top margin and makes up the rest with paragraph spacing;
        # keep the true margin so the restored header fits above the text.
        settings["page_margin_factor_top"] = 1.0

    with _capture_pdf2docx_logs(on_progress) as captured:
        converter = _load_converter()(str(input_path), stream=stream)
        try:
            converter.convert(str(output_path), **settings)
        finally:
            converter.close()

    document = Document(str(output_path))
    reflow(document, full_pages)
    if heads:
        write_running_heads(document, heads)
    document.save(str(output_path))

    # Pages that fail to convert are skipped rather than aborting the whole document,
    # so surface them instead of letting a page go missing silently.
    for message in captured.errors:
        _log.error("%s", message)
