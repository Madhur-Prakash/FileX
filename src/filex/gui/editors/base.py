"""Building blocks shared by the editors: the dialog frame, an image canvas, chip rows
and labelled sliders."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider,
                               QVBoxLayout, QWidget)

from .. import theme
from ..runner import Runner


def pil_to_qimage(image: Image.Image) -> QImage:
    rgba = image.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    return QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888).copy()


def qimage_to_pil(image: QImage) -> Image.Image:
    converted = image.convertToFormat(QImage.Format.Format_RGBA8888)
    data = bytes(converted.constBits())[: converted.sizeInBytes()]
    return Image.frombuffer("RGBA", (converted.width(), converted.height()), data, "raw", "RGBA",
                            converted.bytesPerLine(), 1).copy()


def preview_copy(image: Image.Image, longest: int = 1400) -> tuple[Image.Image, float]:
    """A smaller copy for live previews, and the scale it was taken at."""
    scale = min(1.0, longest / max(image.size))
    if scale >= 1.0:
        return image.copy(), 1.0
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS), scale


class ImageCanvas(QWidget):
    """Shows an image fitted to the widget; maps between widget and image coordinates."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.image = QImage()
        self.setMinimumSize(420, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

    def set_image(self, image: QImage) -> None:
        self.image = image
        self.update()

    def image_rect(self) -> QRectF:
        """Where the image is drawn, letterboxed with a margin."""
        if self.image.isNull():
            return QRectF()
        margin = 18
        area = QRectF(self.rect()).adjusted(margin, margin, -margin, -margin)
        scale = min(area.width() / self.image.width(), area.height() / self.image.height())
        width, height = self.image.width() * scale, self.image.height() * scale
        return QRectF(area.center().x() - width / 2, area.center().y() - height / 2, width, height)

    def scale(self) -> float:
        rect = self.image_rect()
        return rect.width() / self.image.width() if not self.image.isNull() else 1.0

    def to_image(self, point: QPointF) -> QPointF:
        rect, scale = self.image_rect(), self.scale()
        return QPointF((point.x() - rect.left()) / scale, (point.y() - rect.top()) / scale)

    def to_widget(self, point: QPointF) -> QPointF:
        rect, scale = self.image_rect(), self.scale()
        return QPointF(rect.left() + point.x() * scale, rect.top() + point.y() * scale)

    def rect_to_widget(self, rect: QRectF) -> QRectF:
        return QRectF(self.to_widget(rect.topLeft()), self.to_widget(rect.bottomRight()))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#e8e3dc"))
        target = self.image_rect()
        if not target.isNull():
            self._checkerboard(painter, target)
            painter.drawImage(target, self.image)
        self.paint_overlay(painter, target)
        painter.end()

    def paint_overlay(self, painter: QPainter, image_rect: QRectF) -> None:
        """Subclasses draw handles, shapes and selections here."""

    @staticmethod
    def _checkerboard(painter: QPainter, rect: QRectF) -> None:
        painter.save()
        painter.setClipRect(rect)
        painter.fillRect(rect, QColor("#ffffff"))
        cell = 10
        top, left = int(rect.top()), int(rect.left())
        for y in range(top, int(rect.bottom()) + cell, cell):
            for x in range(left + ((y - top) // cell % 2) * cell, int(rect.right()) + cell, 2 * cell):
                painter.fillRect(x, y, cell, cell, QColor("#ece7e1"))
        painter.restore()


class Chips(QWidget):
    """A row of exclusive pill buttons (aspect ratios, modes...)."""

    selected = Signal(str)

    def __init__(self, labels: list[str], current: str | None = None, parent: QWidget | None = None,
                 vertical: bool = False) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self._group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for label in labels:
            button = QPushButton(label)
            button.setObjectName("Chip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(button)
            layout.addWidget(button)
            self.buttons[label] = button
            button.clicked.connect(lambda checked=False, value=label: self.selected.emit(value))
        layout.addStretch()
        self.set(current or labels[0])

    def set(self, label: str) -> None:
        if label in self.buttons:
            self.buttons[label].setChecked(True)

    def value(self) -> str:
        button = self._group.checkedButton()
        return button.text() if button else ""


class LabeledSlider(QWidget):
    """``Label ──●── 120 px``"""

    changed = Signal(int)

    def __init__(self, label: str, minimum: int, maximum: int, value: int, suffix: str = "",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._suffix = suffix
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setValue(value)
        name = QLabel(label)
        name.setFixedWidth(78)
        self._value = QLabel()
        self._value.setObjectName("Subtle")
        self._value.setFixedWidth(58)
        self._value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(name)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self._value)
        self.slider.valueChanged.connect(self._update)
        self._update(value)

    def _update(self, value: int) -> None:
        self._value.setText(f"{value} {self._suffix}".strip())
        self.changed.emit(value)

    def value(self) -> int:
        return self.slider.value()

    def set_value(self, value: int) -> None:
        self.slider.setValue(value)

    def set_maximum(self, maximum: int) -> None:
        self.slider.setMaximum(maximum)


def section(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setObjectName("Section")
    return label


class EditorDialog(QDialog):
    """Frame shared by the editors: canvas on the left, controls on the right, actions below."""

    def __init__(self, title: str, source: Path, runner: Runner, primary: str = "Save",
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.source = source
        self.runner = runner
        self.setWindowTitle(f"{title} - {source.name}")
        self.setWindowIcon(theme.app_icon())
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(1080, 720)

        heading = QLabel(title)
        heading.setObjectName("Title")
        file_label = QLabel(source.name)
        file_label.setObjectName("Subtle")
        header = QHBoxLayout()
        header.addWidget(heading)
        header.addSpacing(10)
        header.addWidget(file_label, 1, Qt.AlignmentFlag.AlignBottom)

        self.body = QHBoxLayout()
        self.body.setSpacing(16)
        self.panel = QVBoxLayout()
        self.panel.setSpacing(10)
        panel_widget = QWidget()
        panel_widget.setLayout(self.panel)
        panel_widget.setFixedWidth(320)
        self._panel_widget = panel_widget

        self.reset_button = QPushButton("Reset")
        self.reset_button.clicked.connect(self.reset)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.primary_button = QPushButton(primary)
        self.primary_button.setObjectName("Primary")
        self.primary_button.setDefault(True)
        self.primary_button.clicked.connect(self.save)
        footer = self.footer = QHBoxLayout()  # editors may add buttons beside Save
        footer.addWidget(self.reset_button)
        footer.addStretch()
        footer.addWidget(cancel)
        footer.addWidget(self.primary_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addLayout(self.body, 1)
        layout.addLayout(footer)

    def set_canvas(self, canvas: QWidget) -> None:
        self.body.addWidget(canvas, 1)
        self.body.addWidget(self._panel_widget)

    def sizeHint(self) -> QSize:
        return QSize(1080, 720)

    def reset(self) -> None:
        """Back to how the editor opened."""

    def save(self) -> None:
        """Write the result; subclasses implement it."""

    def submit(self, title: str, work: Callable) -> None:
        """Run the save on a worker thread, report it in a toast and close."""
        self.runner.submit(title, work)
        self.accept()
