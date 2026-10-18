"""Edit: rotate, flip, black & white, brightness/contrast/saturation/sharpness, resize."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QSpinBox, QToolButton, QWidget

from ...services.image_edit import SAVE_FORMATS, Adjustments, adjust, open_image, save_image
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner
from .base import EditorDialog, ImageCanvas, LabeledSlider, pil_to_qimage, preview_copy, section


def _tool_button(glyph: str, tip: str) -> QToolButton:
    button = QToolButton()
    button.setText(glyph)
    button.setFont(theme.icon_font(14))
    button.setToolTip(tip)
    button.setFixedSize(42, 38)
    return button


class AdjustDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Edit Image", source, runner, parent=parent)
        self.full = open_image(source)
        self.preview, self.preview_scale = preview_copy(self.full, 1000)
        self.settings = Adjustments()
        self.canvas = ImageCanvas()
        self.set_canvas(self.canvas)

        self.panel.addWidget(section("Rotate & flip"))
        row = QHBoxLayout()
        for glyph, tip, change in (
            ("\ue7a7", "Rotate left", lambda s: replace(s, quarter_turns=s.quarter_turns - 1)),
            ("\ue7a6", "Rotate right", lambda s: replace(s, quarter_turns=s.quarter_turns + 1)),
            ("\ue8ab", "Flip horizontally", lambda s: replace(s, flip_h=not s.flip_h)),
            ("\ue8cb", "Flip vertically", lambda s: replace(s, flip_v=not s.flip_v)),
        ):
            button = _tool_button(glyph, tip)
            button.clicked.connect(lambda checked=False, f=change: self._change(f))
            row.addWidget(button)
        row.addStretch()
        self.panel.addLayout(row)
        self.grayscale = QCheckBox("Black and white")
        self.grayscale.toggled.connect(lambda on: self._change(lambda s: replace(s, grayscale=on)))
        self.panel.addWidget(self.grayscale)

        self.panel.addSpacing(6)
        self.panel.addWidget(section("Adjust"))
        self.sliders: dict[str, LabeledSlider] = {}
        for name in ("brightness", "contrast", "saturation", "sharpness"):
            slider = LabeledSlider(name.capitalize(), -100, 100, 0)
            slider.changed.connect(lambda value, n=name: self._change(lambda s: replace(s, **{n: value})))
            self.sliders[name] = slider
            self.panel.addWidget(slider)

        self.panel.addSpacing(6)
        self.panel.addWidget(section("Resize"))
        self.width_box, self.height_box = QSpinBox(), QSpinBox()
        for box in (self.width_box, self.height_box):
            box.setRange(1, 40_000)
            box.setSuffix(" px")
            box.setKeyboardTracking(False)
        self.keep_ratio = QCheckBox("Keep proportions")
        self.keep_ratio.setChecked(True)
        self.width_box.valueChanged.connect(lambda v: self._resize(width=v))
        self.height_box.valueChanged.connect(lambda v: self._resize(height=v))
        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("W"))
        size_row.addWidget(self.width_box, 1)
        size_row.addWidget(QLabel("H"))
        size_row.addWidget(self.height_box, 1)
        self.panel.addLayout(size_row)
        self.panel.addWidget(self.keep_ratio)
        self.panel.addStretch()

        self._timer = QTimer(self, singleShot=True, interval=30, timeout=self._render)
        self.reset()

    def _oriented_size(self) -> tuple[int, int]:
        w, h = self.full.size
        return (h, w) if self.settings.quarter_turns % 2 else (w, h)

    def _change(self, change) -> None:
        before = self._oriented_size()
        self.settings = change(self.settings)
        if self._oriented_size() != before and self.settings.size:  # a quarter turn swaps the target size
            self.settings = replace(self.settings, size=(self.settings.size[1], self.settings.size[0]))
        self._sync_size()
        self._timer.start()

    def _sync_size(self) -> None:
        width, height = self.settings.size or self._oriented_size()
        for box, value in ((self.width_box, width), (self.height_box, height)):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)

    def _resize(self, width: int | None = None, height: int | None = None) -> None:
        base_w, base_h = self._oriented_size()
        w, h = self.settings.size or (base_w, base_h)
        if width is not None:
            w = width
            if self.keep_ratio.isChecked():
                h = max(1, round(width * base_h / base_w))
        if height is not None:
            h = height
            if self.keep_ratio.isChecked():
                w = max(1, round(height * base_w / base_h))
        self.settings = replace(self.settings, size=None if (w, h) == (base_w, base_h) else (w, h))
        self._sync_size()
        self._timer.start()

    def _render(self) -> None:
        preview_settings = replace(self.settings, size=None)  # the preview shows the look, not the pixel size
        self.canvas.set_image(pil_to_qimage(adjust(self.preview, preview_settings)))

    def reset(self) -> None:
        self.settings = Adjustments()
        for slider in self.sliders.values():
            slider.blockSignals(True)
            slider.set_value(0)
            slider.blockSignals(False)
        self.grayscale.blockSignals(True)
        self.grayscale.setChecked(False)
        self.grayscale.blockSignals(False)
        self._sync_size()
        self._render()

    def save(self) -> None:
        suffix = self.source.suffix.lower() if self.source.suffix.lower() in SAVE_FORMATS else ".png"
        target = paths.output_path(self.source, suffix, "Edited")
        image, settings = self.full, self.settings

        def work(progress) -> JobResult:
            save_image(adjust(image, settings), target)
            return JobResult([target], f"Saved {target.name}")

        self.submit("Saving edits…", work)
