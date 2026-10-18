"""Crop: drag the handles (or draw a new box), pick an aspect ratio, type exact pixels."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSpinBox, QWidget

from ...services.image_edit import SAVE_FORMATS, open_image, save_image
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner
from .base import Chips, EditorDialog, ImageCanvas, pil_to_qimage, preview_copy, section

RATIOS = {"Free": None, "1:1": 1.0, "16:9": 16 / 9, "9:16": 9 / 16, "4:3": 4 / 3, "3:4": 3 / 4}
_HANDLE = 9
_MIN = 8


class CropCanvas(ImageCanvas):
    """The image with a movable, resizable crop box (in image pixels)."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.crop = QRectF()
        self.ratio: float | None = None
        self.full_size = (1, 1)   # crop works in full-resolution pixels
        self._drag: tuple[str, QPointF, QRectF] | None = None

    # full-resolution <-> preview pixels
    def _preview_scale(self) -> float:
        return self.image.width() / self.full_size[0] if not self.image.isNull() else 1.0

    def _crop_on_screen(self) -> QRectF:
        s = self._preview_scale()
        r = self.crop
        return self.rect_to_widget(QRectF(r.left() * s, r.top() * s, r.width() * s, r.height() * s))

    def _to_full(self, widget_point: QPointF) -> QPointF:
        p = self.to_image(widget_point)
        s = self._preview_scale()
        return QPointF(p.x() / s, p.y() / s)

    def set_crop(self, rect: QRectF) -> None:
        bounds = QRectF(0, 0, *self.full_size)
        rect = rect.normalized().intersected(bounds)
        if rect.width() < _MIN or rect.height() < _MIN:
            return
        self.crop = QRectF(round(rect.left()), round(rect.top()), round(rect.width()), round(rect.height()))
        self.update()
        self.changed.emit()

    def fit_ratio(self, ratio: float | None) -> None:
        """Largest box of ``ratio`` inside the image, centred on the current box."""
        self.ratio = ratio
        if ratio is None:
            return
        width, height = self.full_size
        w = min(width, height * ratio)
        h = w / ratio
        centre = self.crop.center() if not self.crop.isNull() else QPointF(width / 2, height / 2)
        x = min(max(centre.x() - w / 2, 0), width - w)
        y = min(max(centre.y() - h / 2, 0), height - h)
        self.set_crop(QRectF(x, y, w, h))

    # --- mouse -------------------------------------------------------------------------

    def _handle_at(self, pos: QPointF) -> str | None:
        r = self._crop_on_screen()
        if r.isNull():
            return None
        points = {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}
        if self.ratio is None:
            points.update({"t": QPointF(r.center().x(), r.top()), "b": QPointF(r.center().x(), r.bottom()),
                           "l": QPointF(r.left(), r.center().y()), "r": QPointF(r.right(), r.center().y())})
        for name, point in points.items():
            if abs(pos.x() - point.x()) <= _HANDLE + 3 and abs(pos.y() - point.y()) <= _HANDLE + 3:
                return name
        return "move" if r.contains(pos) else None

    _CURSORS = {"tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
                "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor,
                "t": Qt.CursorShape.SizeVerCursor, "b": Qt.CursorShape.SizeVerCursor,
                "l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor,
                "move": Qt.CursorShape.SizeAllCursor}

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        mode = self._handle_at(pos)
        if mode is None and self.image_rect().contains(pos):
            mode = "new"
        if mode:
            self._drag = (mode, self._to_full(pos), QRectF(self.crop))

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        if self._drag is None:
            self.setCursor(self._CURSORS.get(self._handle_at(pos), Qt.CursorShape.CrossCursor))
            return
        mode, start, rect = self._drag
        point = self._to_full(pos)
        width, height = self.full_size
        if mode == "move":
            moved = rect.translated(point - start)
            dx = min(max(moved.left(), 0), width - moved.width()) - moved.left()
            dy = min(max(moved.top(), 0), height - moved.height()) - moved.top()
            self.set_crop(moved.translated(dx, dy))
            return
        point = QPointF(min(max(point.x(), 0), width), min(max(point.y(), 0), height))
        if mode == "new":
            self.set_crop(self._with_ratio(start, point))
            return
        left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
        if mode in ("t", "b", "l", "r"):
            if mode == "t":
                top = point.y()
            elif mode == "b":
                bottom = point.y()
            elif mode == "l":
                left = point.x()
            else:
                right = point.x()
            self.set_crop(QRectF(QPointF(left, top), QPointF(right, bottom)))
            return
        anchor = QPointF(right if "l" in mode else left, bottom if "t" in mode else top)
        self.set_crop(self._with_ratio(anchor, point))

    def _with_ratio(self, anchor: QPointF, point: QPointF) -> QRectF:
        if self.ratio is None:
            return QRectF(anchor, point)
        w, h = abs(point.x() - anchor.x()), abs(point.y() - anchor.y())
        if h == 0 or w / h > self.ratio:
            w = h * self.ratio
        else:
            h = w / self.ratio
        sx = 1 if point.x() >= anchor.x() else -1
        sy = 1 if point.y() >= anchor.y() else -1
        return QRectF(anchor, QPointF(anchor.x() + sx * w, anchor.y() + sy * h))

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None

    # --- painting -------------------------------------------------------------------------

    def paint_overlay(self, painter: QPainter, image_rect: QRectF) -> None:
        if self.crop.isNull():
            return
        box = self._crop_on_screen()
        shade = QPainterPath()
        shade.addRect(image_rect)
        hole = QPainterPath()
        hole.addRect(box)
        painter.fillPath(shade.subtracted(hole), QColor(30, 20, 15, 140))
        painter.setPen(QPen(QColor(255, 255, 255, 110), 1))
        for i in (1, 2):  # rule of thirds
            x = box.left() + box.width() * i / 3
            y = box.top() + box.height() * i / 3
            painter.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom()))
            painter.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
        painter.setPen(QPen(theme.ACCENT, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(box)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.ACCENT)
        corners = [box.topLeft(), box.topRight(), box.bottomLeft(), box.bottomRight()]
        if self.ratio is None:
            corners += [QPointF(box.center().x(), box.top()), QPointF(box.center().x(), box.bottom()),
                        QPointF(box.left(), box.center().y()), QPointF(box.right(), box.center().y())]
        for corner in corners:
            painter.drawRoundedRect(QRectF(corner.x() - _HANDLE / 2, corner.y() - _HANDLE / 2, _HANDLE, _HANDLE), 2, 2)


class CropDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Crop Image", source, runner, primary="Apply", parent=parent)
        self.full = open_image(source)
        preview, _ = preview_copy(self.full)
        self.canvas = CropCanvas()
        self.canvas.full_size = self.full.size
        self.canvas.set_image(pil_to_qimage(preview))
        self.set_canvas(self.canvas)

        self.panel.addWidget(section("Aspect ratio"))
        self.ratios = Chips(list(RATIOS))
        self.ratios.selected.connect(lambda name: self.canvas.fit_ratio(RATIOS[name]))
        self.panel.addWidget(self.ratios)

        self.panel.addSpacing(8)
        self.panel.addWidget(section("Size"))
        self.width_box, self.height_box = QSpinBox(), QSpinBox()
        for box in (self.width_box, self.height_box):
            box.setRange(_MIN, 100_000)
            box.setSuffix(" px")
            box.setKeyboardTracking(False)
        self.width_box.valueChanged.connect(lambda v: self._resize(width=v))
        self.height_box.valueChanged.connect(lambda v: self._resize(height=v))
        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("W"))
        size_row.addWidget(self.width_box, 1)
        size_row.addWidget(QLabel("H"))
        size_row.addWidget(self.height_box, 1)
        self.panel.addLayout(size_row)
        tip = QLabel("Drag the corners or edges, drag inside to move,\nor draw a new box on the image.")
        tip.setObjectName("Subtle")
        self.panel.addSpacing(6)
        self.panel.addWidget(tip)
        self.panel.addStretch()

        self.canvas.changed.connect(self._sync_boxes)
        self.reset()

    def reset(self) -> None:
        self.ratios.set("Free")
        self.canvas.ratio = None
        self.canvas.set_crop(QRectF(0, 0, *self.full.size))

    def _sync_boxes(self) -> None:
        for box, value in ((self.width_box, self.canvas.crop.width()), (self.height_box, self.canvas.crop.height())):
            box.blockSignals(True)
            box.setValue(int(value))
            box.blockSignals(False)

    def _resize(self, width: int | None = None, height: int | None = None) -> None:
        rect = QRectF(self.canvas.crop)
        ratio = self.canvas.ratio
        if width is not None:
            rect.setWidth(width)
            if ratio:
                rect.setHeight(width / ratio)
        if height is not None:
            rect.setHeight(height)
            if ratio:
                rect.setWidth(height * ratio)
        self.canvas.set_crop(rect)
        self._sync_boxes()

    def save(self) -> None:
        box = self.canvas.crop
        area = (int(box.left()), int(box.top()), int(box.right()), int(box.bottom()))
        suffix = self.source.suffix.lower() if self.source.suffix.lower() in SAVE_FORMATS else ".png"
        target = paths.output_path(self.source, suffix, "Cropped")
        image = self.full

        def work(progress) -> JobResult:
            save_image(image.crop(area), target)
            return JobResult([target], f"Saved {target.name}")

        self.submit("Cropping…", work)
