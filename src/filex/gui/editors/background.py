"""Add BG: frame the image on a gradient, colour or picture, with padding, rounded
corners and a soft shadow."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QColorDialog, QFileDialog, QGridLayout, QMessageBox,
                               QWidget)

from ...services.image_edit import GRADIENTS, RATIOS, SOLIDS, Background, add_background, open_image, save_image
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner
from .base import Chips, EditorDialog, ImageCanvas, LabeledSlider, pil_to_qimage, preview_copy, section


class Swatch(QAbstractButton):
    """A round button painted with the background it stands for."""

    def __init__(self, background: Background, glyph: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.background = background
        self.glyph = glyph
        self.setCheckable(True)
        self.setFixedSize(30, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:
        return QSize(30, 30)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(3, 3, 24, 24)
        if self.glyph:
            painter.setPen(QPen(theme.BORDER_STRONG, 1))
            painter.setBrush(theme.RAISED)
            painter.drawRoundedRect(rect, 7, 7)
            painter.setFont(theme.icon_font(9))
            painter.setPen(theme.TEXT)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.glyph)
        else:
            colors = self.background.colors
            if len(colors) > 1:
                gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
                for i, color in enumerate(colors):
                    gradient.setColorAt(i / (len(colors) - 1), QColor(color))
                painter.setBrush(gradient)
            else:
                painter.setBrush(QColor(colors[0]))
            painter.setPen(QPen(QColor(255, 255, 255, 40), 1))
            painter.drawRoundedRect(rect, 7, 7)
        if self.isChecked():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(theme.ACCENT, 2))
            painter.drawRoundedRect(QRectF(1, 1, 28, 28), 9, 9)


class BackgroundDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Add Background", source, runner, primary="Save with Background", parent=parent)
        self.full = open_image(source)
        self.preview, self.preview_scale = preview_copy(self.full, 900)
        self.canvas = ImageCanvas()
        self.set_canvas(self.canvas)
        self.background = Background()

        self.panel.addWidget(section("Background"))
        grid = QGridLayout()
        grid.setSpacing(4)
        self._swatches = QButtonGroup(self)
        options = [Background("gradient", colors) for colors in GRADIENTS] + [Background("solid", (c,)) for c in SOLIDS]
        for index, option in enumerate(options):
            swatch = Swatch(option)
            swatch.clicked.connect(lambda checked=False, b=option: self._use(b))
            self._swatches.addButton(swatch)
            grid.addWidget(swatch, index // 9, index % 9)
        self._custom_color = Swatch(Background("solid", ("#ffffff",)), "\ue790")
        self._custom_color.setToolTip("Pick any colour")
        self._custom_color.clicked.connect(self._pick_color)
        self._custom_image = Swatch(Background("solid", ("#ffffff",)), "\ue91b")
        self._custom_image.setToolTip("Use a picture as the background")
        self._custom_image.clicked.connect(self._pick_image)
        for extra in (self._custom_color, self._custom_image):
            self._swatches.addButton(extra)
        grid.addWidget(self._custom_color, 2, 0)
        grid.addWidget(self._custom_image, 2, 1)
        self.panel.addLayout(grid)
        self._swatches.buttons()[0].setChecked(True)

        self.panel.addSpacing(8)
        longest = max(self.full.size)
        self.padding = LabeledSlider("Padding", 0, max(40, longest // 2), longest // 10, "px")
        self.corners = LabeledSlider("Corners", 0, max(10, min(self.full.size) // 2), min(self.full.size) // 25, "px")
        self.shadow = LabeledSlider("Shadow", 0, max(10, longest // 15), longest // 60, "px")
        for slider in (self.padding, self.corners, self.shadow):
            slider.changed.connect(self._schedule)
            self.panel.addWidget(slider)

        self.panel.addSpacing(8)
        self.panel.addWidget(section("Ratio"))
        self.ratio = Chips(list(RATIOS))
        self.ratio.selected.connect(self._schedule)
        self.panel.addWidget(self.ratio)
        self.panel.addStretch()

        self._defaults = (self.padding.value(), self.corners.value(), self.shadow.value())
        self._timer = QTimer(self, singleShot=True, interval=40, timeout=self._render)
        self._render()

    def _use(self, background: Background) -> None:
        self.background = background
        self._schedule()

    def _pick_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.background.colors[0]), self, "Background colour")
        if color.isValid():
            self._custom_color.background = Background("solid", (color.name(),))
            self._custom_color.update()
            self._use(self._custom_color.background)

    def _pick_image(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "Background picture", str(self.source.parent),
                                              "Images (*.png *.jpg *.jpeg *.webp *.bmp *.heic *.avif)")
        if name:
            self._use(Background("image", image_path=Path(name)))

    def _schedule(self, *args) -> None:
        self._timer.start()

    def _settings(self, scale: float) -> dict:
        return {"background": self.background, "padding": round(self.padding.value() * scale),
                "radius": round(self.corners.value() * scale), "shadow": round(self.shadow.value() * scale),
                "ratio": RATIOS[self.ratio.value()]}

    def _render(self) -> None:
        try:
            composed = add_background(self.preview, **self._settings(self.preview_scale))
        except Exception as exc:  # e.g. an unreadable background picture
            QMessageBox.warning(self, "Add Background", f"Could not use that background.\n\n{exc}")
            self.background = Background()
            return
        self.canvas.set_image(pil_to_qimage(composed))

    def reset(self) -> None:
        self.padding.set_value(self._defaults[0])
        self.corners.set_value(self._defaults[1])
        self.shadow.set_value(self._defaults[2])
        self.ratio.set("Auto")
        self._swatches.buttons()[0].setChecked(True)
        self._use(Background())

    def save(self) -> None:
        target = paths.output_path(self.source, ".png", "With Background")
        image, settings = self.full, self._settings(1.0)

        def work(progress) -> JobResult:
            save_image(add_background(image, **settings), target)
            return JobResult([target], f"Saved {target.name}")

        self.submit("Adding background…", work)
