"""Edit Text: click a PDF text run, choose a safe layout, and preview the replacement.

The page shows every run of text as something to click. The chosen one opens an edit box
right on the page, in a matching font; the side panel shows what the PDF says about the run
(its font, size and colour) and which font the new text will be written in, with size,
colour, bold, italic, alignment and overflow format. Scanned pages can show OCR in a
read-only, copyable field. The preview is made by the same code that saves, on a copy of the
page, so what is shown is what is saved. Saving writes a copy.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QToolButton,
                               QWidget)

from ...exceptions import ConvertXError
from ...services import pdf_text_edit as pte
from ...utils import NO_WINDOW
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner, friendly_error
from .base import Chips, EditorDialog, ImageCanvas, section

_ALIGN = {"Left": pte.LEFT, "Right": pte.RIGHT, "Centre": pte.CENTRE}
_LAYOUT = {"Keep line": pte.KEEP_LINE, "Shrink to fit": pte.SHRINK_TO_FIT,
           "Wrap if clear": pte.WRAP_IF_CLEAR}


def _pdf_worker_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--pdf-worker"]
    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")
    return [str(pythonw if pythonw.exists() else python), "-m", "filex.gui", "--pdf-worker"]


def _run_pdf_worker(request: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="filex-pdf-") as folder:
        request_path, response_path = Path(folder) / "request.json", Path(folder) / "response.json"
        request_path.write_text(json.dumps(request), encoding="utf-8")
        completed = subprocess.run(
            [*_pdf_worker_command(), str(request_path), str(response_path)],
            capture_output=True, creationflags=NO_WINDOW,
        )
        if not response_path.exists():
            raise ConvertXError(f"PDF background worker exited with code {completed.returncode}.")
        try:
            response = json.loads(response_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ConvertXError(f"Couldn't read the PDF background worker result: {friendly_error(exc)}") from exc
        if not isinstance(response, dict):
            raise ConvertXError("PDF background worker returned an invalid result.")
        if "error" in response:
            raise ConvertXError(str(response["error"]))
        if completed.returncode:
            raise ConvertXError(f"PDF background worker exited with code {completed.returncode}.")
        return response


class _SnapshotDirectory:
    def __init__(self) -> None:
        self._temporary = tempfile.TemporaryDirectory(prefix="filex-pdf-source-")
        self.path = Path(self._temporary.name)
        self._active = 0
        self._closing = False
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            self._active += 1

    def release(self) -> None:
        with self._lock:
            self._active -= 1
            self._cleanup_if_ready()

    def close(self) -> None:
        with self._lock:
            self._closing = True
            self._cleanup_if_ready()

    def _cleanup_if_ready(self) -> None:
        if self._closing and not self._active:
            self._temporary.cleanup()


class _PdfWorkerProcess(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, operation: str, request: dict, snapshot: _SnapshotDirectory) -> None:
        super().__init__()
        self.operation = operation
        self._snapshot = snapshot
        self._snapshot_acquired = False
        self._temporary = tempfile.TemporaryDirectory(prefix="filex-pdf-")
        self._cancelled = threading.Event()
        self._process: subprocess.Popen | None = None
        folder = Path(self._temporary.name)
        request_path, response_path = folder / "request.json", folder / "response.json"
        request_path.write_text(json.dumps(request), encoding="utf-8")
        command = _pdf_worker_command()
        self._command = [*command, str(request_path), str(response_path)]
        self._response_path = response_path

    def start(self) -> None:
        self._snapshot.acquire()
        self._snapshot_acquired = True
        try:
            threading.Thread(target=self._run, name=f"filex-pdf-{self.operation}", daemon=True).start()
        except RuntimeError as exc:
            self.failed.emit(friendly_error(exc))
            self._cleanup()

    def cancel(self) -> None:
        self._cancelled.set()
        process = self._process
        if process is not None and process.poll() is None:
            process.kill()

    def _run(self) -> None:
        try:
            process = subprocess.Popen(
                self._command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=NO_WINDOW,
            )
            self._process = process
            if self._cancelled.is_set():
                process.kill()
            _stdout, stderr = process.communicate()
            if not self._response_path.exists():
                detail = stderr.decode("utf-8", errors="replace").strip()
                message = detail[:400] or f"PDF background worker exited with code {process.returncode}."
                self.failed.emit(message)
                return
            response = json.loads(self._response_path.read_text(encoding="utf-8"))
            if not isinstance(response, dict):
                raise ValueError("PDF background worker returned an invalid result.")
            if "error" in response:
                self.failed.emit(str(response["error"]))
            elif process.returncode:
                self.failed.emit(f"PDF background worker exited with code {process.returncode}.")
            else:
                self.finished.emit(response)
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as exc:
            self.failed.emit(friendly_error(exc))
        finally:
            self._cleanup()

    def _cleanup(self) -> None:
        self._temporary.cleanup()
        if self._snapshot_acquired:
            self._snapshot.release()
            self._snapshot_acquired = False


def page_content_notice(has_text: bool, has_images: bool) -> str:
    if has_text and has_images:
        return ("Mixed page: selectable PDF text can be edited. Text baked into images cannot be edited; "
                "OCR is read-only.")
    if has_images:
        return ("Image page: OCR can recognize and copy text, but editing text inside the image is not supported.")
    if not has_text:
        return ("No selectable PDF text was found. Outlined or vector text may be visible, but this editor "
                "cannot edit it.")
    return ""


def _qt_family(font: str) -> str:
    """``ABCDEF+Calibri-Bold`` or ``ArialMT`` as a family Qt can find: ``Calibri``, ``Arial``."""
    base = re.split(r"[-,+]", font.split("+")[-1])[0]
    base = re.sub(r"(MT|PSMT|Bold|Italic|Oblique|Regular)+$", "", base)
    return {"Helvetica": "Arial", "HelveticaNeue": "Arial", "TimesNewRoman": "Times New Roman",
            "Times": "Times New Roman", "Courier": "Courier New"}.get(base, base) or "Arial"


class InlineEditor(QLineEdit):
    """The box that opens on the page over the line being fixed. Enter keeps the text, Esc
    puts the line back as it was; it grows as the text does."""

    committed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setFrame(False)
        self.setStyleSheet(f"QLineEdit {{ background: #ffffff; border: 2px solid {theme.ACCENT.name()}; "
                           "border-radius: 3px; padding: 0 3px; }")
        self.textChanged.connect(self._fit)
        self.hide()
        self._min_width = 40

    def open_at(self, rect: QRectF, text: str, font: QFont, color: QColor) -> None:
        self.setFont(font)
        palette = self.palette()
        palette.setColor(palette.ColorRole.Text, color)
        self.setPalette(palette)
        height = max(18, round(QFontMetricsF(font).height() + 6))
        self._min_width = max(40, round(rect.width() + 12))
        self.setGeometry(round(rect.left() - 5), round(rect.center().y() - height / 2), self._min_width, height)
        self.setText(text)
        self.show()
        self.raise_()
        self.setFocus()
        self.selectAll()

    def reposition(self, rect: QRectF) -> None:
        height = max(18, round(QFontMetricsF(self.font()).height() + 6))
        self._min_width = max(40, round(rect.width() + 12))
        self.setGeometry(round(rect.left() - 5), round(rect.center().y() - height / 2), self._min_width, height)
        self._fit(self.text())

    def _fit(self, text: str) -> None:
        width = QFontMetricsF(self.font()).horizontalAdvance(text + "  ") + 12
        self.resize(max(self._min_width, round(width)), self.height())

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.committed.emit(self.text())
            self.hide()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            self.hide()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        if self.isVisible():  # clicking elsewhere keeps what was typed, as in a document
            self.committed.emit(self.text())
            self.hide()


class TextCanvas(ImageCanvas):
    """The page, with every run of text something to point at and click."""

    picked = Signal(int)  # a run's index, or -1 for none

    def __init__(self) -> None:
        super().__init__()
        self.zoom = 1.0                       # image pixels per PDF point
        self.runs: list[pte.TextRun] = []
        self.edited: set[int] = set()
        self.hover = -1
        self.selected = -1
        self.inline = InlineEditor(self)
        self.inline_run: pte.TextRun | None = None   # the line the edit box sits on
        self.inline_font = QFont()
        self.inline_points = 12.0                    # its text size, in PDF points
        self.setCursor(Qt.CursorShape.IBeamCursor)

    def open_inline(self, run: pte.TextRun, text: str, font: QFont, points: float, color: QColor) -> None:
        self.inline_run, self.inline_font, self.inline_points = run, QFont(font), points
        self.inline.open_at(self.rect_for(run), text, self._scaled_font(), color)

    def _scaled_font(self) -> QFont:
        font = QFont(self.inline_font)
        font.setPixelSize(max(8, round(self.inline_points * self.zoom * self.scale())))
        return font

    def place_inline(self) -> None:
        """Keep the edit box on its line, at the page's scale, when the page moves or resizes."""
        if self.inline.isVisible() and self.inline_run is not None:
            self.inline.setFont(self._scaled_font())
            self.inline.reposition(self.rect_for(self.inline_run))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.place_inline()

    def rect_for(self, run: pte.TextRun) -> QRectF:
        x0, y0, x1, y1 = run.bbox
        return QRectF(self.to_widget(QPointF(x0 * self.zoom, y0 * self.zoom)),
                      self.to_widget(QPointF(x1 * self.zoom, y1 * self.zoom)))

    def run_at(self, pos: QPointF) -> int:
        for run in self.runs:
            if self.rect_for(run).adjusted(-2, -2, 2, 2).contains(pos):
                return run.index
        return -1

    def mouseMoveEvent(self, event) -> None:
        hover = self.run_at(event.position())
        if hover != self.hover:
            self.hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover >= 0 else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:
        self.hover = -1
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.picked.emit(self.run_at(event.position()))

    def paint_overlay(self, painter: QPainter, image_rect: QRectF) -> None:
        if image_rect.isNull():
            return
        for run in self.runs:
            rect = self.rect_for(run).adjusted(-2, -1, 2, 1)
            if run.index == self.selected:
                painter.setPen(QPen(theme.ACCENT, 2))
                painter.setBrush(QColor(225, 29, 72, 22))
            elif run.index in self.edited:
                painter.setPen(QPen(QColor(225, 29, 72, 140), 1))
                painter.setBrush(QColor(225, 29, 72, 14))
            elif run.index == self.hover:
                painter.setPen(QPen(theme.ACCENT, 1, Qt.PenStyle.DashLine))
                painter.setBrush(QColor(225, 29, 72, 10))
            else:
                continue
            painter.drawRoundedRect(rect, 3, 3)


class PageView(QScrollArea):
    """The page, either fitted whole or as wide as the view and scrolled: at its full width
    text is big enough to read and to click."""

    def __init__(self, canvas: TextCanvas) -> None:
        super().__init__()
        self.canvas = canvas
        self.fit_width = True
        self.aspect = 1.414  # height / width of the page
        self.setWidget(canvas)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def fit(self) -> None:
        width = self.viewport().width()
        self.canvas.setMinimumHeight(round(width * self.aspect) if self.fit_width else 0)
        if not self.fit_width:
            self.canvas.setMinimumHeight(self.canvas.minimumSizeHint().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()


class PdfTextDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Edit Text", source, runner, primary="Save copy", parent=parent)
        self._snapshot_dir = _SnapshotDirectory()
        self._snapshot = self._snapshot_dir.path / source.name
        self.pages = 0
        self.page = 0
        self.edits: dict[tuple[int, int], pte.Edit] = {}
        self.runs: list[pte.TextRun] = []
        self._runs_by_page: dict[int, list[pte.TextRun]] = {}
        self.current: pte.TextRun | None = None
        self._loading = False
        self._page_loading = True
        self._page_preview_ready = False
        self._page_generation = 0
        self._preview_generation = 0
        self._font_generation = 0
        self._ocr_generation = 0
        self._pending_selection: int | None = None
        self._preview_notes: list[str] = []
        self._languages_loading = False
        self._needs_ocr = False
        self._closing = False
        self._tasks: set[_PdfWorkerProcess] = set()

        self.canvas = TextCanvas()
        self.view = PageView(self.canvas)
        self.set_canvas(self.view)
        self.canvas.picked.connect(self._pick)
        self.canvas.inline.committed.connect(self._typed)
        self.canvas.inline.cancelled.connect(lambda: self._select(self.canvas.selected))
        self.canvas.inline.textEdited.connect(self._typing)

        # --- page --------------------------------------------------------------------------
        self.panel.addWidget(section("Page"))
        nav = QHBoxLayout()
        self.prev_button = self._icon_button("", "Previous page", lambda: self._go(self.page - 1))
        self.next_button = self._icon_button("", "Next page", lambda: self._go(self.page + 1))
        self.page_label = QLabel("Loading PDF…")
        nav.addWidget(self.prev_button)
        nav.addWidget(self.page_label, 1, Qt.AlignmentFlag.AlignCenter)
        nav.addWidget(self.next_button)
        self.panel.addLayout(nav)
        self.zoom = Chips(["Fit width", "Whole page"])
        self.zoom.selected.connect(self._zoomed)
        self.panel.addWidget(self.zoom)
        self.page_notice = QLabel()
        self.page_notice.setObjectName("Subtle")
        self.page_notice.setWordWrap(True)
        self.page_notice.setStyleSheet(f"color: {theme.WARNING.name()};")
        self.page_notice.hide()
        self.panel.addWidget(self.page_notice)

        # --- the line being fixed ------------------------------------------------------------
        self.panel.addSpacing(4)
        self.panel.addWidget(section("Text"))
        self.hint = QLabel("Click any line on the page, then type the fix.")
        self.hint.setObjectName("Subtle")
        self.hint.setWordWrap(True)
        self.panel.addWidget(self.hint)
        self.ocr_button = QPushButton("Recognize image text (read-only)")
        self.ocr_button.clicked.connect(self._ocr_page)
        self.panel.addWidget(self.ocr_button)
        self.ocr_language = QComboBox()
        self.ocr_language.setToolTip("OCR language; additional choices need the matching Tesseract language data.")
        self.ocr_language.hide()
        self.panel.addWidget(self.ocr_language)
        self._ocr_languages: list[str] | None = None
        self.ocr_text = QPlainTextEdit()
        self.ocr_text.setReadOnly(True)
        self.ocr_text.setPlaceholderText("Recognized text appears here so you can select and copy it.")
        self.ocr_text.setMaximumHeight(130)
        self.ocr_text.hide()
        self.panel.addWidget(self.ocr_text)
        self.text = QLineEdit()
        self.text.textEdited.connect(lambda _: self._changed())
        self.original = QLabel()
        self.original.setObjectName("Subtle")
        self.original.setWordWrap(True)
        self.panel.addWidget(self.text)
        self.panel.addWidget(self.original)

        self.details = QWidget()
        grid = QGridLayout(self.details)
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        self.font_label = self._value_label()
        self.written_label = self._value_label()
        self.size = QDoubleSpinBox()
        self.size.setRange(1, 400)
        self.size.setDecimals(1)
        self.size.setSuffix(" pt")
        self.size.valueChanged.connect(lambda _: self._changed())
        self.layout_choice = Chips(list(_LAYOUT), vertical=True)
        self.layout_choice.selected.connect(lambda _: self._changed())
        self.color = QPushButton()
        self.color.setCursor(Qt.CursorShape.PointingHandCursor)
        self.color.clicked.connect(self._pick_color)
        self._color_value = "#000000"
        self.bold = self._style_button("B", "Bold")
        self.italic = self._style_button("I", "Italic")
        style = QHBoxLayout()
        style.setSpacing(4)
        style.addWidget(self.bold)
        style.addWidget(self.italic)
        style.addStretch()
        self.align = Chips(list(_ALIGN))
        self.align.selected.connect(lambda _: self._changed())
        for row, (name, widget) in enumerate((("Font", self.font_label), ("Written in", self.written_label),
                                              ("Size", self.size), ("Colour", self.color),
                                              ("Format", self.layout_choice))):
            grid.addWidget(self._name(name), row, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(widget, row, 1)
        grid.addWidget(self._name("Style"), 5, 0)
        grid.addLayout(style, 5, 1)
        grid.addWidget(self._name("Keep"), 6, 0)
        grid.addWidget(self.align, 6, 1)
        self.panel.addWidget(self.details)
        self.revert = QPushButton("Put this line back")
        self.revert.clicked.connect(self._revert_current)
        self.panel.addWidget(self.revert)

        # --- every change --------------------------------------------------------------------
        self.panel.addSpacing(6)
        self.changes_title = section("Changes")
        self.panel.addWidget(self.changes_title)
        self.changes = QListWidget()
        self.changes.setMinimumHeight(90)
        self.changes.itemClicked.connect(self._jump)
        self.panel.addWidget(self.changes, 1)
        self.status = QLabel()
        self.status.setObjectName("Subtle")
        self.status.setWordWrap(True)
        self.panel.addWidget(self.status)

        self.save_as = QPushButton("Save as…")
        self.save_as.clicked.connect(self._save_as)
        self.footer.insertWidget(self.footer.count() - 1, self.save_as)
        self.reset_button.setText("Undo all")

        self._preview_timer = QTimer(self, interval=120, singleShot=True, timeout=self._render)
        self._font_timer = QTimer(self, interval=120, singleShot=True, timeout=self._check_font)
        self._list_changes()
        self._go(0)
        self._select(-1)

    # --- small builders -------------------------------------------------------------------

    def _icon_button(self, glyph: str, tip: str, slot) -> QToolButton:
        button = QToolButton()
        button.setText(glyph)
        button.setFont(theme.icon_font(13))
        button.setToolTip(tip)
        button.setFixedSize(42, 36)
        button.clicked.connect(slot)
        return button

    def _style_button(self, text: str, tip: str) -> QToolButton:
        button = QToolButton()
        button.setText(text)
        font = theme.text_font(10, QFont.Weight.Bold)
        font.setItalic(text == "I")
        button.setFont(font)
        button.setToolTip(tip)
        button.setCheckable(True)
        button.setFixedSize(34, 30)
        button.toggled.connect(lambda _: self._changed())
        return button

    @staticmethod
    def _name(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("Subtle")
        return label

    @staticmethod
    def _value_label() -> QLabel:
        label = QLabel()
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return label

    # --- pages -----------------------------------------------------------------------------

    def _worker(self, operation: str, request: dict, finished, failed=None) -> _PdfWorkerProcess | None:
        try:
            task = _PdfWorkerProcess(operation, request, self._snapshot_dir)
        except (OSError, TypeError, ValueError) as exc:
            if failed is not None:
                failed(friendly_error(exc))
            return None
        self._tasks.add(task)

        def complete(result: object) -> None:
            self._tasks.discard(task)
            if not self._closing:
                finished(result)

        def error(message: str) -> None:
            self._tasks.discard(task)
            if not self._closing and failed is not None:
                failed(message)

        task.finished.connect(complete, Qt.ConnectionType.QueuedConnection)
        task.failed.connect(error, Qt.ConnectionType.QueuedConnection)
        task.start()
        return task

    def _cancel_tasks(self, operation: str) -> None:
        for task in tuple(self._tasks):
            if task.operation == operation:
                task.cancel()

    def _go(self, page: int, select_index: int | None = None) -> None:
        if self.pages:
            if not 0 <= page < self.pages:
                return
        elif page != 0:
            return
        self.canvas.inline.hide()
        self._preview_timer.stop()
        self._font_timer.stop()
        self._cancel_tasks("preview")
        self._cancel_tasks("page-info")
        self._cancel_tasks("render")
        self._preview_generation += 1
        self._font_generation += 1
        self._ocr_generation += 1
        self._cancel_tasks("ocr")
        self.ocr_button.setText("Recognize image text (read-only)")
        self.ocr_button.setEnabled(True)
        self._page_generation += 1
        generation = self._page_generation
        initial = self.pages == 0
        self._page_loading = True
        self._page_preview_ready = False
        self._needs_ocr = False
        self._pending_selection = select_index
        self.page = page
        self.runs = []
        self.canvas.runs = []
        self.canvas.edited = {index for (p, index) in self.edits if p == page}
        self.canvas.set_image(QImage())
        self.page_label.setText(f"Loading page {page + 1}…" if not self.pages
                                else f"Loading page {page + 1} of {self.pages}…")
        self.prev_button.setEnabled(False)
        self.next_button.setEnabled(False)
        self.ocr_text.clear()
        self.ocr_text.hide()
        self.page_notice.hide()
        self.ocr_button.setVisible(False)
        self.ocr_button.setEnabled(False)
        self.ocr_language.setVisible(False)
        self._select(-1)
        self.status.setText("Opening the PDF page preview…")
        request = {
            "operation": "preview",
            "source": str(self.source),
            "snapshot": str(self._snapshot),
            "page": page,
            "edits": [edit.to_dict() for (edit_page, _), edit in self.edits.items() if edit_page == page],
        }

        def loaded(result: dict) -> None:
            if generation == self._page_generation:
                self._preview_loaded(result, generation)

        def failed(message: str) -> None:
            if generation == self._page_generation:
                self._page_loading = False
                self._page_preview_ready = False
                self.page_label.setText("Couldn't load PDF" if initial else f"Couldn't load page {page + 1}")
                self.status.setText(message)
                self.hint.setText("FileX couldn't load this PDF page. Close the editor and try again.")
                self.prev_button.setEnabled(bool(self.pages and page > 0))
                self.next_button.setEnabled(bool(self.pages and page < self.pages - 1))

        self._worker("preview", request, loaded, failed)

    def _preview_loaded(self, result: dict, generation: int) -> None:
        self.pages = int(result["page_count"])
        self.page = int(result["page"])
        self._page_preview_ready = True
        self.page_label.setText(f"Page {self.page + 1} of {self.pages}")
        self.prev_button.setEnabled(self.page > 0)
        self.next_button.setEnabled(self.page < self.pages - 1)
        self._preview_notes = list(result.get("notes", []))
        self._apply_preview(result)
        self.status.setText("Loading selectable text in the background…")

        page = self.page

        def loaded(info: dict) -> None:
            if generation == self._page_generation and page == self.page:
                self._page_info_loaded(info)

        def failed(message: str) -> None:
            if generation == self._page_generation and page == self.page:
                self._page_loading = False
                self._pending_selection = None
                self.status.setText(message)
                self.hint.setText("The PDF preview is ready, but selectable text details couldn't be loaded.")

        self._worker("page-info", {
            "operation": "page-info",
            "snapshot": str(self._snapshot),
            "page": page,
        }, loaded, failed)

    def _page_info_loaded(self, result: dict) -> None:
        self.runs = [
            pte.TextRun(**{
                key: tuple(value) if key in {"bbox", "origin", "color", "font_xrefs"} else value
                for key, value in item.items()
            })
            for item in result["runs"]
        ]
        self._runs_by_page[self.page] = self.runs
        self.canvas.runs = self.runs
        self.canvas.edited = {index for (page, index) in self.edits if page == self.page}
        self.page_label.setText(f"Page {self.page + 1} of {self.pages}")
        self.prev_button.setEnabled(self.page > 0)
        self.next_button.setEnabled(self.page < self.pages - 1)
        self._page_loading = False
        self.status.setText("\n".join(self._preview_notes))
        has_images = bool(result["has_images"])
        notice = page_content_notice(bool(self.runs), has_images)
        self.page_notice.setText(notice)
        self.page_notice.setVisible(bool(notice))
        needs_ocr = not self.runs or has_images
        self._needs_ocr = needs_ocr
        self.ocr_button.setVisible(needs_ocr)
        self.ocr_button.setEnabled(True)
        self.ocr_language.setVisible(False)
        if needs_ocr:
            self._load_ocr_languages()
        if not self.runs:
            self.hint.setText("This page has no searchable text. Use OCR below to recognize its image text; "
                              "the scan itself will not be changed.")
        else:
            self.hint.setText("Click any line on the page, then type the fix.")
        pending = self._pending_selection
        self._pending_selection = None
        self._select(pending if pending is not None else -1)
        self._list_changes()

    def _render(self) -> None:
        """The page with this page's edits made, by the same code that saves."""
        if self._page_loading or not self.pages:
            return
        self._cancel_tasks("render")
        self._preview_generation += 1
        generation = self._preview_generation
        page = self.page
        request = {
            "operation": "render",
            "snapshot": str(self._snapshot),
            "page": page,
            "edits": [edit.to_dict() for (edit_page, _), edit in self.edits.items() if edit_page == page],
        }
        self.status.setText("Updating preview…")

        def rendered(result: dict) -> None:
            if generation == self._preview_generation and page == self.page:
                self._apply_preview(result)

        def failed(message: str) -> None:
            if generation == self._preview_generation and page == self.page:
                self.status.setText(message)

        self._worker("render", request, rendered, failed)

    def _apply_preview(self, result: dict) -> None:
        image = QImage.fromData(base64.b64decode(result["image"]), "PNG")
        if image.isNull():
            self.status.setText("The PDF worker returned an invalid preview image.")
            return
        self.canvas.zoom = float(result["zoom"])
        self.view.aspect = float(result["aspect"])
        self.canvas.set_image(image)
        self.view.fit()
        self.canvas.place_inline()
        self.status.setText("\n".join(result.get("notes", [])))

    def _zoomed(self, name: str) -> None:
        self.canvas.inline.hide()
        self.view.fit_width = name == "Fit width"
        self.view.fit()

    # --- choosing and changing a line ---------------------------------------------------------

    def _pick(self, index: int) -> None:
        if self._page_loading:
            return
        self._select(index)
        if self.current is not None:
            self._open_inline()

    def _select(self, index: int) -> None:
        self.current = self.runs[index] if 0 <= index < len(self.runs) else None
        self.canvas.selected = index if self.current else -1
        self.canvas.update()
        chosen = self.current is not None
        for widget in (self.text, self.original, self.details, self.revert):
            widget.setVisible(chosen)
        self.hint.setVisible(not chosen)
        if not chosen:
            self.hint.setText("Click any line on the page, then type the fix.")
            return
        run = self.current
        edit = self.edits.get((self.page, run.index))
        self._loading = True
        self.text.setText(edit.text if edit else run.text)
        self.original.setText(f"Was: “{run.text.strip()}”" if edit else "")
        self.font_label.setText(run.font_label)
        self.size.setValue(edit.size if edit and edit.size else run.size)
        self._set_color(self._hex(edit.color) if edit and edit.color else run.hex_color)
        self.bold.setChecked(edit.bold if edit and edit.bold is not None else run.bold)
        self.italic.setChecked(edit.italic if edit and edit.italic is not None else run.italic)
        align = edit.align if edit else pte.default_align(run.text)
        self.align.set(next(name for name, value in _ALIGN.items() if value == align))
        layout = edit.layout if edit else pte.KEEP_LINE
        self.layout_choice.set(next(name for name, value in _LAYOUT.items() if value == layout))
        self._loading = False
        self.revert.setEnabled(edit is not None)
        self._show_font()

    def _open_inline(self) -> None:
        run = self.current
        font = QFont(_qt_family(run.font))
        font.setBold(self.bold.isChecked())
        font.setItalic(self.italic.isChecked())
        self.canvas.open_inline(run, self.text.text(), font, self.size.value(), QColor(self._color_value))
        self.view.ensureWidgetVisible(self.canvas.inline, 40, 80)

    def _typing(self, text: str) -> None:
        """As each letter is typed in the box: the panel follows, and says at once if the
        PDF's own font lacks a letter."""
        self._loading = True
        self.text.setText(text)
        self._loading = False
        self._show_font()

    def _typed(self, text: str) -> None:
        if self.current is None:
            return
        self.text.setText(text)
        self._changed()

    def _changed(self) -> None:
        """Record the line as the panel now has it, or forget it if it is back as it was."""
        if self._loading or self.current is None:
            return
        run = self.current
        size = round(self.size.value(), 2)
        color = self._rgb(self._color_value)
        edit = pte.Edit(
            page=self.page, index=run.index, text=self.text.text(),
            size=None if abs(size - run.size) < 0.05 else size,
            color=None if self._color_value.upper() == run.hex_color.upper() else color,
            bold=None if self.bold.isChecked() == run.bold else self.bold.isChecked(),
            italic=None if self.italic.isChecked() == run.italic else self.italic.isChecked(),
            align=_ALIGN[self.align.value() or "Left"],
            layout=_LAYOUT[self.layout_choice.value() or "Keep line"])
        unchanged = (edit.text == run.text and edit.size is None and edit.color is None and edit.bold is None
                     and edit.italic is None and edit.layout == pte.KEEP_LINE)
        key = (self.page, run.index)
        if unchanged:
            self.edits.pop(key, None)
        else:
            self.edits[key] = edit
        self.original.setText(f"Was: “{run.text.strip()}”" if not unchanged else "")
        self.revert.setEnabled(not unchanged)
        self.canvas.edited = {index for (p, index) in self.edits if p == self.page}
        self._show_font()
        self._list_changes()
        self._preview_timer.start()

    def _show_font(self) -> None:
        """Which font the new text is written in: the PDF's own, or why not."""
        self._font_generation += 1
        self._font_timer.start()

    def _check_font(self) -> None:
        run = self.current
        if run is None or self._page_loading:
            return
        generation, page, index = self._font_generation, self.page, run.index
        request = {
            "operation": "font",
            "snapshot": str(self._snapshot),
            "page": page,
            "index": index,
            "text": self.text.text() or run.text,
            "bold": self.bold.isChecked(),
            "italic": self.italic.isChecked(),
        }
        self.written_label.setText("Checking font…")
        self.written_label.setStyleSheet("")
        self._cancel_tasks("font")

        def display(result: dict) -> None:
            if generation != self._font_generation or page != self.page or self.current is None \
                    or self.current.index != index:
                return
            if result["note"]:
                self.written_label.setText(f"{result['label']}\n{result['note'][0].upper()}{result['note'][1:]}.")
                self.written_label.setStyleSheet(f"color: {theme.WARNING.name()};")
            else:
                self.written_label.setText(f"{result['label']}  ✓")
                self.written_label.setStyleSheet(f"color: {theme.SUCCESS.name()};")

        def failed(message: str) -> None:
            if generation == self._font_generation and page == self.page:
                self.written_label.setText(message)
                self.written_label.setStyleSheet(f"color: {theme.DANGER.name()};")

        self._worker("font", request, display, failed)

    def _ocr_page(self) -> None:
        if self._page_loading:
            return
        self._ocr_generation += 1
        generation, page = self._ocr_generation, self.page
        self.ocr_button.setEnabled(False)
        self.ocr_button.setText("Recognizing image text…")

        def restore_button() -> None:
            self.ocr_button.setEnabled(True)
            self.ocr_button.setText("Recognize image text (read-only)")

        def recognized(result: dict) -> None:
            if generation != self._ocr_generation or page != self.page:
                return
            self.ocr_text.setPlainText(result["text"] or "No text was recognized on this page.")
            self.ocr_text.setVisible(True)
            if self._ocr_languages == ["eng"]:
                self.status.setText("Only English OCR data is installed; other scripts may not be recognized accurately.")
            restore_button()

        def failed(message: str) -> None:
            if generation == self._ocr_generation and page == self.page:
                self.status.setText(message)
                restore_button()

        self._worker("ocr", {
            "operation": "ocr",
            "snapshot": str(self._snapshot),
            "page": page,
            "language": str(self.ocr_language.currentData() or "eng"),
        }, recognized, failed)

    def _load_ocr_languages(self) -> None:
        if self._ocr_languages is None:
            if self._languages_loading:
                return
            self._languages_loading = True

            def loaded(result: dict) -> None:
                self._languages_loading = False
                self._ocr_languages = list(result["languages"])
                self._set_ocr_languages()

            def failed(message: str) -> None:
                self._languages_loading = False
                self._ocr_languages = []
                self.status.setText(message)
                self._set_ocr_languages()

            self._worker("languages", {"operation": "languages", "snapshot": str(self._snapshot)},
                         loaded, failed)
            return
        self._set_ocr_languages()

    def _set_ocr_languages(self) -> None:
        languages = self._ocr_languages or []
        self.ocr_language.clear()
        if "eng" in languages:
            self.ocr_language.addItem("English (eng)", "eng")
            for language in languages:
                if language != "eng":
                    self.ocr_language.addItem(f"English + {language}", f"eng+{language}")
        else:
            for language in languages:
                self.ocr_language.addItem(language, language)
        needs_ocr = not self._page_loading and self._needs_ocr
        self.ocr_language.setVisible(needs_ocr and self.ocr_language.count() > 1)

    def _revert_current(self) -> None:
        if self.current is not None:
            self.edits.pop((self.page, self.current.index), None)
            index = self.current.index
            self.canvas.edited.discard(index)
            self._list_changes()
            self._select(index)
            self._render()

    # --- colour ------------------------------------------------------------------------------

    @staticmethod
    def _hex(color: tuple[float, float, float]) -> str:
        return "#" + "".join(f"{round(channel * 255):02X}" for channel in color)

    @staticmethod
    def _rgb(value: str) -> tuple[float, float, float]:
        color = QColor(value)
        return (color.redF(), color.greenF(), color.blueF())

    def _set_color(self, value: str) -> None:
        self._color_value = value
        color = QColor(value)
        text = "#ffffff" if color.lightness() < 140 else theme.TEXT.name()
        self.color.setText(value.upper())
        self.color.setStyleSheet(f"QPushButton {{ background: {value}; color: {text}; "
                                 f"border: 1px solid {theme.BORDER_STRONG.name()}; border-radius: 8px; padding: 4px; }}")

    def _pick_color(self) -> None:
        from PySide6.QtWidgets import QColorDialog

        color = QColorDialog.getColor(QColor(self._color_value), self, "Text colour")
        if color.isValid():
            self._set_color(color.name())
            self._changed()

    # --- the list of changes --------------------------------------------------------------------

    def _list_changes(self) -> None:
        self.changes.clear()
        for (page, index), edit in sorted(self.edits.items()):
            runs = self._runs_by_page.get(page, [])
            was = runs[index].text.strip() if index < len(runs) else ""
            item = QListWidgetItem(f"p{page + 1}   {was[:22]}  →  {edit.text.strip()[:22]}")
            item.setData(Qt.ItemDataRole.UserRole, (page, index))
            item.setToolTip(f"Page {page + 1}: “{was}” → “{edit.text.strip()}”")
            self.changes.addItem(item)
        count = len(self.edits)
        self.changes_title.setText(f"CHANGES · {count}" if count else "CHANGES")
        self.primary_button.setEnabled(bool(count))
        self.save_as.setEnabled(bool(count))
        self.reset_button.setEnabled(bool(count))

    def _jump(self, item: QListWidgetItem) -> None:
        page, index = item.data(Qt.ItemDataRole.UserRole)
        if page != self.page:
            self._go(page, index)
        elif self._page_loading:
            self._pending_selection = index
        else:
            self._select(index)

    # --- reset and save --------------------------------------------------------------------

    def reset(self) -> None:
        self.edits.clear()
        self.canvas.edited.clear()
        self._list_changes()
        self._select(-1)
        self._render()

    def _work(self, target: Path, replace_original: bool = False):
        source, edits = self.source, list(self.edits.values())

        def work(progress) -> JobResult:
            response = _run_pdf_worker({
                "operation": "save",
                "source": str(source),
                "target": str(target),
                "edits": [edit.to_dict() for edit in edits],
                "replace_original": replace_original,
            })
            notes = response["notes"]
            verb = "Replaced" if replace_original else "Saved"
            message = f"{verb} {target.name} ({len(edits)} change{'s' if len(edits) != 1 else ''})"
            font_changes = sum("written in " in note for note in notes)
            layout_changes = sum("reduced to " in note or "wrapped into " in note for note in notes)
            if font_changes:
                message += f"; {font_changes} written in another font"
            if layout_changes:
                message += f"; {layout_changes} layout adjustment{'s' if layout_changes != 1 else ''}"
            return JobResult([target], message)

        return work

    def save(self) -> None:
        if self.edits:
            self.submit("Saving edited PDF…", self._work(paths.output_path(self.source, ".pdf", "Edited")))

    def _save_as(self) -> None:
        """Save anywhere, under any name: a new file, another existing one, or the original
        itself, which is then replaced by the edited version once that is confirmed."""
        if not self.edits:
            return
        suggested = paths.output_path(self.source, ".pdf", "Edited")
        # FileX asks about replacing a file itself, so the question can say when it is the original.
        name, _ = QFileDialog.getSaveFileName(self, "Save the edited PDF as", str(suggested), "PDF (*.pdf)",
                                              options=QFileDialog.Option.DontConfirmOverwrite)
        if not name:
            return
        target = Path(name)
        if target.suffix.lower() != ".pdf":
            target = target.with_name(target.name + ".pdf")
        original = pte.same_file(target, self.source)
        if original:
            question = (f"Replace “{target.name}” with the edited version?",
                        "The original PDF is overwritten and can't be recovered. To keep it, choose "
                        "Save copy or another name instead.")
        elif target.exists():
            question = (f"Replace “{target.name}”?", "A file with this name is already in that folder.")
        else:
            question = None
        if question is not None and not self._confirm_replace(*question):
            return
        self.submit("Replacing the original PDF…" if original else "Saving edited PDF…",
                    self._work(target, replace_original=original))

    def _confirm_replace(self, title: str, detail: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, "Replace file", title, parent=self)
        box.setInformativeText(detail)
        replace = box.addButton("Replace", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(box.buttons()[-1])  # Enter cancels: replacing must be chosen
        box.exec()
        return box.clickedButton() is replace

    def done(self, result: int) -> None:
        self._closing = True
        self._preview_timer.stop()
        self._font_timer.stop()
        for task in tuple(self._tasks):
            task.cancel()
        self._snapshot_dir.close()
        super().done(result)
