"""Redact: draw boxes over what must go. Images: black box, pixelate or blur.
PDFs: the text, images and drawings under each box are removed from the file."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from ...services import pdf_edit
from ...services.image_edit import SAVE_FORMATS, open_image, redact, save_image
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner
from .base import Chips, EditorDialog, ImageCanvas, pil_to_qimage, preview_copy, section

MODES = {"Black box": "black", "Pixelate": "pixelate", "Blur": "blur"}


class BoxCanvas(ImageCanvas):
    """Draw rectangles; they are kept in 'units' (full-size pixels, or PDF points)."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.units = (1.0, 1.0)
        self.boxes: list[QRectF] = []
        self.mode = "black"
        self._start: QPointF | None = None
        self._live: QRectF | None = None
        self.setCursor(Qt.CursorShape.CrossCursor)

    def _to_units(self, pos: QPointF) -> QPointF:
        p = self.to_image(pos)
        s = self.image.width() / self.units[0]
        return QPointF(min(max(p.x() / s, 0), self.units[0]), min(max(p.y() / s, 0), self.units[1]))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.image_rect().contains(event.position()):
            self._start = self._to_units(event.position())
            self._live = QRectF(self._start, self._start)

    def mouseMoveEvent(self, event) -> None:
        if self._start is not None:
            self._live = QRectF(self._start, self._to_units(event.position())).normalized()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._live is not None and self._live.width() > 2 and self._live.height() > 2:
            self.boxes.append(self._live)
            self.changed.emit()
        self._start = self._live = None
        self.update()

    def paint_overlay(self, painter: QPainter, image_rect: QRectF) -> None:
        if image_rect.isNull():
            return
        s = image_rect.width() / self.units[0]
        for box in self.boxes + ([self._live] if self._live else []):
            on_screen = QRectF(image_rect.left() + box.left() * s, image_rect.top() + box.top() * s,
                               box.width() * s, box.height() * s)
            if self.mode == "black":
                painter.fillRect(on_screen, QColor(0, 0, 0, 235))
            else:
                painter.fillRect(on_screen, QBrush(QColor(40, 40, 40, 150), Qt.BrushStyle.DiagCrossPattern))
                painter.fillRect(on_screen, QColor(255, 255, 255, 60))
            painter.setPen(QPen(theme.ACCENT, 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(on_screen)


class RedactDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Redact", source, runner, parent=parent)
        self.is_pdf = source.suffix.lower() == ".pdf"
        self.canvas = BoxCanvas()
        self.set_canvas(self.canvas)
        self.page = 0
        self.page_boxes: dict[int, list[QRectF]] = {}

        if self.is_pdf:
            self.pages = pdf_edit.page_count(source)
            self.panel.addWidget(section("Page"))
            nav = QHBoxLayout()
            self.prev_button = self._icon_button("\ue72b", "Previous page", lambda: self._go(self.page - 1))
            self.next_button = self._icon_button("\ue72a", "Next page", lambda: self._go(self.page + 1))
            self.page_label = QLabel()
            nav.addWidget(self.prev_button)
            nav.addWidget(self.page_label, 1, Qt.AlignmentFlag.AlignCenter)
            nav.addWidget(self.next_button)
            self.panel.addLayout(nav)
            note = QLabel("Everything under a box (text, pictures, drawings) is\nremoved from the PDF for good, not just covered.")
            note.setObjectName("Subtle")
            self.panel.addWidget(note)
        else:
            self.full = open_image(source)
            preview, _ = preview_copy(self.full)
            self.canvas.units = self.full.size
            self.canvas.set_image(pil_to_qimage(preview))
            self.panel.addWidget(section("Style"))
            self.modes = Chips(list(MODES))
            self.modes.selected.connect(self._set_mode)
            self.panel.addWidget(self.modes)

        self.panel.addSpacing(6)
        row = QHBoxLayout()
        row.addWidget(self._icon_button("\ue7a7", "Undo last box", self._undo))
        row.addWidget(self._icon_button("\ue74d", "Remove all boxes", self.reset))
        row.addStretch()
        self.panel.addLayout(row)
        tip = QLabel("Drag on the page to cover an area.")
        tip.setObjectName("Subtle")
        self.panel.addWidget(tip)
        self.panel.addStretch()

        self.canvas.changed.connect(self._refresh)
        if self.is_pdf:
            self._go(0)
        self._refresh()

    def _icon_button(self, glyph: str, tip: str, slot) -> QToolButton:
        button = QToolButton()
        button.setText(glyph)
        button.setFont(theme.icon_font(13))
        button.setToolTip(tip)
        button.setFixedSize(42, 36)
        button.clicked.connect(slot)
        return button

    def _set_mode(self, name: str) -> None:
        self.canvas.mode = MODES[name]
        self.canvas.update()

    def _go(self, page: int) -> None:
        if not 0 <= page < self.pages:
            return
        self.page_boxes[self.page] = self.canvas.boxes
        self.page = page
        width, height = pdf_edit.page_size(self.source, page)
        samples, w, h = pdf_edit.render_page(self.source, page, 1100)
        self.canvas.units = (width, height)
        self.canvas.set_image(QImage(samples, w, h, w * 3, QImage.Format.Format_RGB888).copy())
        self.canvas.boxes = self.page_boxes.get(page, [])
        self.page_label.setText(f"Page {page + 1} of {self.pages}")
        self.prev_button.setEnabled(page > 0)
        self.next_button.setEnabled(page < self.pages - 1)
        self._refresh()

    def _undo(self) -> None:
        if self.canvas.boxes:
            self.canvas.boxes.pop()
            self.canvas.update()
            self._refresh()

    def _all_boxes(self) -> dict[int, list[QRectF]]:
        boxes = dict(self.page_boxes)
        boxes[self.page] = self.canvas.boxes
        return {page: rects for page, rects in boxes.items() if rects}

    def _refresh(self) -> None:
        self.primary_button.setEnabled(bool(self._all_boxes()) if self.is_pdf else bool(self.canvas.boxes))

    def reset(self) -> None:
        self.canvas.boxes = []
        self.page_boxes = {}
        self.canvas.update()
        self._refresh()

    def save(self) -> None:
        if self.is_pdf:
            target = paths.output_path(self.source, ".pdf", "Redacted")
            boxes = {page: [(r.left(), r.top(), r.right(), r.bottom()) for r in rects]
                     for page, rects in self._all_boxes().items()}
            source = self.source

            def work(progress) -> JobResult:
                pdf_edit.redact(source, target, boxes)
                return JobResult([target], f"Saved {target.name}")
        else:
            suffix = self.source.suffix.lower() if self.source.suffix.lower() in SAVE_FORMATS else ".png"
            target = paths.output_path(self.source, suffix, "Redacted")
            boxes_px = [(r.left(), r.top(), r.right(), r.bottom()) for r in self.canvas.boxes]
            image, mode = self.full, self.canvas.mode

            def work(progress) -> JobResult:
                save_image(redact(image, boxes_px, mode), target)
                return JobResult([target], f"Saved {target.name}")

        self.submit("Redacting…", work)
