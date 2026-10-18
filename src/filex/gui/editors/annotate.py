"""Annotate: pen, highlighter, arrows, boxes, ellipses and text, drawn at full resolution."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QHBoxLayout, QInputDialog, QPushButton, QToolButton, QWidget

from ...services.image_edit import SAVE_FORMATS, open_image, save_image
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner
from .base import EditorDialog, ImageCanvas, LabeledSlider, pil_to_qimage, preview_copy, qimage_to_pil, section

TOOLS = [("pen", "\uee56", "Pen"), ("highlighter", "\ued63", "Highlighter"), ("arrow", "\ue72a", "Arrow"),
         ("rect", "\ue739", "Rectangle"), ("ellipse", "\uea3a", "Ellipse"), ("text", "\ue8d2", "Text")]
COLORS = ["#e8412f", "#f4602c", "#ffd166", "#06d6a0", "#118ab2", "#8338ec", "#1b1b1f", "#ffffff"]


@dataclass
class Mark:
    tool: str
    color: QColor
    width: float
    points: list[QPointF] = field(default_factory=list)
    text: str = ""


def draw_marks(painter: QPainter, marks: list[Mark]) -> None:
    """Draw marks in image coordinates (the painter is already scaled to the image)."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    for mark in marks:
        if not mark.points:
            continue
        color = QColor(mark.color)
        if mark.tool == "highlighter":
            color.setAlpha(110)
        width = mark.width * (4 if mark.tool == "highlighter" else 1)
        cap = Qt.PenCapStyle.FlatCap if mark.tool == "highlighter" else Qt.PenCapStyle.RoundCap
        painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, cap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        first, last = mark.points[0], mark.points[-1]
        if mark.tool in ("pen", "highlighter"):
            path = QPainterPath(first)
            for point in mark.points[1:]:
                path.lineTo(point)
            painter.drawPath(path)
        elif mark.tool == "rect":
            painter.drawRect(QRectF(first, last).normalized())
        elif mark.tool == "ellipse":
            painter.drawEllipse(QRectF(first, last).normalized())
        elif mark.tool == "arrow":
            painter.drawLine(first, last)
            angle = math.atan2(last.y() - first.y(), last.x() - first.x())
            head = max(10.0, mark.width * 4)
            wing = math.radians(26)
            tip = QPolygonF([last,
                             QPointF(last.x() - head * math.cos(angle - wing), last.y() - head * math.sin(angle - wing)),
                             QPointF(last.x() - head * math.cos(angle + wing), last.y() - head * math.sin(angle + wing))])
            painter.setBrush(color)
            painter.drawPolygon(tip)
        elif mark.tool == "text" and mark.text:
            font = QFont(theme.text_font(10, QFont.Weight.Bold))
            font.setPixelSize(max(8, round(mark.width * 6)))
            painter.setFont(font)
            painter.drawText(first, mark.text)


class AnnotateCanvas(ImageCanvas):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.full_size = (1, 1)
        self.marks: list[Mark] = []
        self.undone: list[Mark] = []
        self.tool = "pen"
        self.color = QColor(COLORS[0])
        self.width = 6.0
        self._current: Mark | None = None
        self.setCursor(Qt.CursorShape.CrossCursor)

    def _to_full(self, pos: QPointF) -> QPointF:
        p = self.to_image(pos)
        s = self.image.width() / self.full_size[0]
        return QPointF(p.x() / s, p.y() / s)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or not self.image_rect().contains(event.position()):
            return
        point = self._to_full(event.position())
        if self.tool == "text":
            text, ok = QInputDialog.getText(self, "Add text", "Text:")
            if ok and text.strip():
                self._commit(Mark("text", QColor(self.color), self.width, [point], text.strip()))
            return
        self._current = Mark(self.tool, QColor(self.color), self.width, [point, point])

    def mouseMoveEvent(self, event) -> None:
        if self._current is None:
            return
        point = self._to_full(event.position())
        if self._current.tool in ("pen", "highlighter"):
            self._current.points.append(point)
        else:
            self._current.points[-1] = point
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._current is not None:
            self._commit(self._current)
            self._current = None

    def _commit(self, mark: Mark) -> None:
        self.marks.append(mark)
        self.undone.clear()
        self.update()
        self.changed.emit()

    def undo(self) -> None:
        if self.marks:
            self.undone.append(self.marks.pop())
            self.update()
            self.changed.emit()

    def redo(self) -> None:
        if self.undone:
            self.marks.append(self.undone.pop())
            self.update()
            self.changed.emit()

    def clear(self) -> None:
        self.marks.clear()
        self.undone.clear()
        self.update()
        self.changed.emit()

    def paint_overlay(self, painter: QPainter, image_rect: QRectF) -> None:
        if image_rect.isNull():
            return
        painter.save()
        painter.setClipRect(image_rect)
        painter.translate(image_rect.topLeft())
        scale = image_rect.width() / self.full_size[0]
        painter.scale(scale, scale)
        draw_marks(painter, self.marks + ([self._current] if self._current else []))
        painter.restore()


class AnnotateDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Annotate", source, runner, parent=parent)
        self.full = open_image(source)
        preview, _ = preview_copy(self.full)
        self.canvas = AnnotateCanvas()
        self.canvas.full_size = self.full.size
        self.canvas.width = max(2.0, max(self.full.size) / 250)
        self.canvas.set_image(pil_to_qimage(preview))
        self.set_canvas(self.canvas)

        self.panel.addWidget(section("Tool"))
        tools = QHBoxLayout()
        group = QButtonGroup(self)
        for name, glyph, tip in TOOLS:
            button = QToolButton()
            button.setText(glyph)
            button.setFont(theme.icon_font(14))
            button.setToolTip(tip)
            button.setCheckable(True)
            button.setFixedSize(42, 38)
            button.setChecked(name == "pen")
            button.clicked.connect(lambda checked=False, n=name: setattr(self.canvas, "tool", n))
            group.addButton(button)
            tools.addWidget(button)
        tools.addStretch()
        self.panel.addLayout(tools)

        self.panel.addSpacing(6)
        self.panel.addWidget(section("Colour"))
        colors = QGridLayout()
        color_group = QButtonGroup(self)
        for index, hex_color in enumerate(COLORS):
            button = QPushButton()
            button.setCheckable(True)
            button.setFixedSize(28, 28)
            button.setStyleSheet(f"QPushButton {{ background: {hex_color}; border: 2px solid {theme.BORDER_STRONG.name()}; border-radius: 14px; }}"
                                 f"QPushButton:checked {{ border: 3px solid {theme.ACCENT.name()}; }}")
            button.setChecked(index == 0)
            button.clicked.connect(lambda checked=False, c=hex_color: setattr(self.canvas, "color", QColor(c)))
            color_group.addButton(button)
            colors.addWidget(button, 0, index)
        self.panel.addLayout(colors)

        self.panel.addSpacing(6)
        longest = max(self.full.size)
        self.stroke = LabeledSlider("Stroke", 1, max(20, longest // 40), round(self.canvas.width), "px")
        self.stroke.changed.connect(lambda value: setattr(self.canvas, "width", float(value)))
        self.panel.addWidget(self.stroke)

        history = QHBoxLayout()
        for glyph, tip, slot in (("\ue7a7", "Undo", self.canvas.undo), ("\ue7a6", "Redo", self.canvas.redo),
                                 ("\ue74d", "Clear all", self.canvas.clear)):
            button = QToolButton()
            button.setText(glyph)
            button.setFont(theme.icon_font(13))
            button.setToolTip(tip)
            button.setFixedSize(42, 36)
            button.clicked.connect(slot)
            history.addWidget(button)
        history.addStretch()
        self.panel.addSpacing(6)
        self.panel.addLayout(history)
        self.panel.addStretch()

        self.canvas.changed.connect(lambda: self.primary_button.setEnabled(bool(self.canvas.marks)))
        self.primary_button.setEnabled(False)

    def reset(self) -> None:
        self.canvas.clear()

    def save(self) -> None:
        suffix = self.source.suffix.lower() if self.source.suffix.lower() in SAVE_FORMATS else ".png"
        target = paths.output_path(self.source, suffix, "Annotated")
        marks = list(self.canvas.marks)
        image = pil_to_qimage(self.full)
        # QPainter needs the GUI thread for fonts, so draw here and save on the worker.
        painter = QPainter(image)
        draw_marks(painter, marks)
        painter.end()
        result = qimage_to_pil(image)

        def work(progress) -> JobResult:
            save_image(result, target)
            return JobResult([target], f"Saved {target.name}")

        self.submit("Saving annotations…", work)
