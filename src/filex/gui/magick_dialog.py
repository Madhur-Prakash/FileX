"""The Magick dialog: ImageMagick's effects, picked from a list and stacked in order, with a
live preview. And the Sheet prompt, for several images into one.

Both only build options for a job (``jobs._magick`` and ``jobs._montage``); everything
ImageMagick does lives in ``services.magick_tools``, whose catalogue this dialog is drawn
from, so an effect added there shows up here, in ``filex magick`` and in the menu.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QSlider, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from ..services import magick_tools
from ..services.magick_tools import Effect, Param
from . import shell, theme
from .editors.base import Chips, ImageCanvas, pil_to_qimage, preview_copy, section

_KEY = "magick/steps"
_SHEET_KEY = "magick/sheet"
_PREVIEW_LONGEST = 900
_RATIOS = ["1:1", "4:3", "3:2", "16:9", "9:16", "3:4", "2:3", "21:9"]
_GLYPH_REMOVE, _GLYPH_UP = chr(0xE711), chr(0xE70E)


def _subtle(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Subtle")
    label.setWordWrap(True)
    return label


# --- one setting ------------------------------------------------------------------------


class NumberField(QWidget):
    """A slider and a number box showing the same value; drag for a feel, type for exact."""

    changed = Signal()

    def __init__(self, param: Param, value: float) -> None:
        super().__init__()
        self._param = param
        self._step = param.step or 1.0
        decimals = 0 if float(self._step).is_integer() else (2 if self._step < 0.1 else 1)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(round(param.low / self._step), round(param.high / self._step))
        self.box = QDoubleSpinBox()
        self.box.setDecimals(decimals)
        self.box.setRange(param.low, param.high)
        self.box.setSingleStep(self._step)
        self.box.setSuffix(param.unit if param.unit in ("%", "°") else f" {param.unit}" if param.unit else "")
        self.box.setFixedWidth(84)
        self.box.setValue(value)
        self.slider.setValue(round(value / self._step))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.box)
        self.slider.valueChanged.connect(self._from_slider)
        self.box.valueChanged.connect(self._from_box)

    def _from_slider(self, position: int) -> None:
        value = min(self._param.high, max(self._param.low, position * self._step))
        if abs(value - self.box.value()) >= self._step / 2:
            self.box.setValue(value)  # the box then reports the change

    def _from_box(self, value: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round(value / self._step))
        self.slider.blockSignals(False)
        self.changed.emit()

    def value(self) -> float:
        return self.box.value()


class ColorField(QPushButton):
    """A swatch that opens the colour picker."""

    changed = Signal()

    def __init__(self, value: str) -> None:
        super().__init__()
        self._value = value
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(self._pick)
        self._show()

    def _show(self) -> None:
        color = QColor(self._value)
        shown = color.name() if color.isValid() else self._value
        dark = color.isValid() and color.lightness() < 140
        self.setText(shown)
        self.setStyleSheet(
            f"QPushButton {{ background: {shown if color.isValid() else theme.RAISED.name()}; "
            f"color: {'#ffffff' if dark else theme.TEXT.name()}; border: 1px solid {theme.BORDER_STRONG.name()}; "
            "border-radius: 7px; padding: 4px 10px; }")

    def _pick(self) -> None:
        color = QColorDialog.getColor(QColor(self._value), self, "Colour")
        if color.isValid():
            self._value = color.name()
            self._show()
            self.changed.emit()

    def value(self) -> str:
        return self._value


class RatioField(QComboBox):
    """Common aspect ratios, or one typed in."""

    changed = Signal()

    def __init__(self, value: str) -> None:
        super().__init__()
        self.setEditable(True)
        self.addItems(_RATIOS)
        self.setCurrentText(value)
        self.currentTextChanged.connect(lambda _: self.changed.emit())

    def value(self) -> str:
        return self.currentText().strip()


def _field(param: Param, value) -> QWidget:
    if param.kind == "color":
        return ColorField(str(value))
    if param.kind == "ratio":
        return RatioField(str(value))
    return NumberField(param, float(value))


# --- one applied effect -------------------------------------------------------------------


class StepCard(QFrame):
    """An effect in the stack: its name, its settings, and buttons to move it up or remove it."""

    changed = Signal()
    removed = Signal(object)
    raised = Signal(object)

    def __init__(self, effect: Effect, values: dict) -> None:
        super().__init__()
        self.effect = effect
        self.setObjectName("StepCard")
        self.setStyleSheet(f"#StepCard {{ background: {theme.SURFACE.name()}; border: 1px solid {theme.BORDER.name()}; "
                           "border-radius: 10px; }")
        name = QLabel(effect.label)
        name.setFont(theme.text_font(10, QFont.Weight.DemiBold))
        up = self._button(_GLYPH_UP, "Apply earlier")
        up.clicked.connect(lambda: self.raised.emit(self))
        remove = self._button(_GLYPH_REMOVE, "Remove")
        remove.clicked.connect(lambda: self.removed.emit(self))
        head = QHBoxLayout()
        head.addWidget(name, 1)
        head.addWidget(up)
        head.addWidget(remove)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 8, 10)
        layout.setSpacing(4)
        layout.addLayout(head)
        self.fields: dict[str, QWidget] = {}
        form = QFormLayout()
        form.setContentsMargins(0, 0, 4, 0)
        form.setVerticalSpacing(4)
        for param in effect.params:
            field = _field(param, values.get(param.name, param.default))
            field.changed.connect(self.changed)
            self.fields[param.name] = field
            form.addRow(param.label, field)
        if effect.params:
            layout.addLayout(form)
        else:
            layout.addWidget(_subtle(effect.hint))

    @staticmethod
    def _button(glyph: str, tip: str) -> QToolButton:
        button = QToolButton()
        button.setText(glyph)
        button.setFont(theme.icon_font(9))
        button.setToolTip(tip)
        button.setFixedSize(26, 24)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def step(self) -> tuple[str, dict]:
        return (self.effect.id, {name: field.value() for name, field in self.fields.items()})


# --- the preview ------------------------------------------------------------------------


class _Previewer(QObject):
    """Renders the preview with ImageMagick on a worker thread. Only the newest request
    matters: one that arrives while another is being rendered waits, replacing any older
    one that was waiting."""

    ready = Signal(int, object)   # request number, QImage
    failed = Signal(int, str)

    def __init__(self, source: Path, scale: float, folder: Path, parent: QObject) -> None:
        super().__init__(parent)
        self._source, self._scale, self._folder = source, scale, folder
        self._lock = threading.Lock()
        self._busy = False
        self._waiting: tuple[int, list] | None = None
        self.latest = 0

    def request(self, steps: list) -> int:
        self.latest += 1
        with self._lock:
            if self._busy:
                self._waiting = (self.latest, steps)
                return self.latest
            self._busy = True
        self._start(self.latest, steps)
        return self.latest

    @staticmethod
    def _tell(signal, *args) -> None:
        """Report back, unless the dialog closed while the picture was being rendered."""
        try:
            signal.emit(*args)
        except RuntimeError:  # the dialog, and this object with it, is gone
            pass

    def _start(self, number: int, steps: list) -> None:
        threading.Thread(target=self._render, args=(number, steps), name="filex-magick-preview", daemon=True).start()

    def _render(self, number: int, steps: list) -> None:
        target = self._folder / f"preview-{number}.png"
        try:
            magick_tools.apply_effects(self._source, target, magick_tools.steps_from(steps), scale=self._scale)
            image = QImage(str(target))
            target.unlink(missing_ok=True)
            if image.isNull():
                raise ValueError("The preview could not be read")
            self._tell(self.ready, number, image)
        except Exception as exc:  # shown under the preview, never raised into Qt
            self._tell(self.failed, number, str(exc).strip()[:300] or exc.__class__.__name__)
        with self._lock:
            waiting, self._waiting = self._waiting, None
            if waiting is None:
                self._busy = False
        if waiting is not None:
            self._start(*waiting)


# --- the dialog -------------------------------------------------------------------------


class MagickDialog(QDialog):
    """Pick effects, see them on the picture, and apply them to every image that was dragged."""

    def __init__(self, paths: list[Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.paths = paths
        self.setWindowTitle("Magick")
        self.setWindowIcon(theme.app_icon())
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1040, 700)
        self.setMinimumSize(820, 560)
        self._store = QSettings("FileX", "FileX")
        self._cards: list[StepCard] = []
        self._scratch = Path(tempfile.mkdtemp(prefix="filex-magick-preview-"))
        self._original = QImage()
        self._previewer: _Previewer | None = None

        heading = QLabel("Magick")
        heading.setObjectName("Title")
        names = paths[0].name if len(paths) == 1 else f"{len(paths)} images (showing {paths[0].name})"
        header = QHBoxLayout()
        header.addWidget(heading)
        header.addSpacing(10)
        header.addWidget(_subtle(f"ImageMagick effects for {names}"), 1, Qt.AlignmentFlag.AlignBottom)

        # --- the picture ----------------------------------------------------------------------
        self.canvas = ImageCanvas()
        self.status = _subtle("")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left = QVBoxLayout()
        left.addWidget(self.canvas, 1)
        left.addWidget(self.status)

        # --- the effects to choose from --------------------------------------------------------
        self.catalogue = QListWidget()
        self.catalogue.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.catalogue.setMinimumHeight(190)
        for group in magick_tools.GROUPS:
            title = QListWidgetItem(group.upper())
            title.setFlags(Qt.ItemFlag.NoItemFlags)
            title.setForeground(theme.ACCENT)
            title.setFont(theme.text_font(8, QFont.Weight.DemiBold))
            self.catalogue.addItem(title)
            for effect in magick_tools.EFFECTS:
                if effect.group == group:
                    item = QListWidgetItem(f"   {effect.label}")
                    item.setData(Qt.ItemDataRole.UserRole, effect.id)
                    item.setToolTip(effect.hint)
                    self.catalogue.addItem(item)
        self.catalogue.itemClicked.connect(self._picked)
        self.catalogue.setCursor(Qt.CursorShape.PointingHandCursor)

        # --- the effects chosen, in order ------------------------------------------------------
        self.stack = QVBoxLayout()
        self.stack.setContentsMargins(0, 0, 6, 0)
        self.stack.setSpacing(8)
        self.stack.addStretch()
        holder = QWidget()
        holder.setLayout(self.stack)
        scroll = QScrollArea()
        scroll.setWidget(holder)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.empty = _subtle("Click an effect above to add it. Effects are applied from the top down, "
                             "so their order changes the result.")
        self.clear = QPushButton("Clear all")
        self.clear.clicked.connect(self._clear)
        applied = QHBoxLayout()
        applied.addWidget(section("Applied, in order"), 1)
        applied.addWidget(self.clear)

        panel = QVBoxLayout()
        panel.setSpacing(8)
        panel.addWidget(section("Add an effect"))
        panel.addWidget(self.catalogue, 2)
        panel.addLayout(applied)
        panel.addWidget(self.empty)
        panel.addWidget(scroll, 3)
        side = QWidget()
        side.setLayout(panel)
        side.setFixedWidth(360)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(left, 1)
        body.addWidget(side)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.apply_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.apply_button.setObjectName("Primary")
        self.apply_button.setText("Apply" if len(paths) == 1 else f"Apply to {len(paths)} images")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addLayout(header)
        layout.addLayout(body, 1)
        layout.addWidget(self.buttons)

        self._debounce = QTimer(self, interval=220, singleShot=True, timeout=self._render)
        self._load_preview()
        self._restore()
        self._refresh()
        self.finished.connect(self._cleanup)

    # --- the stack ------------------------------------------------------------------------

    def _picked(self, item: QListWidgetItem) -> None:
        effect_id = item.data(Qt.ItemDataRole.UserRole)
        if effect_id:
            self._add(magick_tools.get_effect(effect_id), {})
            self._refresh()

    def _add(self, effect: Effect, values: dict) -> None:
        card = StepCard(effect, values)
        card.changed.connect(self._refresh)
        card.removed.connect(self._remove)
        card.raised.connect(self._raise)
        self._cards.append(card)
        self.stack.insertWidget(self.stack.count() - 1, card)  # above the stretch

    def _remove(self, card: StepCard) -> None:
        self._cards.remove(card)
        self.stack.removeWidget(card)
        card.deleteLater()
        self._refresh()

    def _raise(self, card: StepCard) -> None:
        index = self._cards.index(card)
        if index == 0:
            return
        self._cards.insert(index - 1, self._cards.pop(index))
        self.stack.removeWidget(card)
        self.stack.insertWidget(index - 1, card)
        self._refresh()

    def _clear(self) -> None:
        for card in list(self._cards):
            self.stack.removeWidget(card)
            card.deleteLater()
        self._cards.clear()
        self._refresh()

    def steps(self) -> list[list]:
        """The stack as plain lists, as a job's options and the settings store hold it."""
        return [[effect_id, values] for effect_id, values in (card.step() for card in self._cards)]

    def _problem(self) -> str:
        """Why the stack can't be applied as it is, or ''."""
        try:
            magick_tools.steps_from(self.steps())
        except Exception as exc:
            return str(exc)
        return ""

    def _refresh(self) -> None:
        has_steps = bool(self._cards)
        problem = self._problem() if has_steps else ""
        self.empty.setVisible(not has_steps)
        self.clear.setVisible(has_steps)
        self.apply_button.setEnabled(has_steps and not problem)
        if problem:
            self.status.setText(problem)
            return
        if not has_steps:
            self.status.setText("" if not self._original.isNull() else self.status.text())
            if not self._original.isNull():
                self.canvas.set_image(self._original)
            return
        self._debounce.start()

    # --- the preview -------------------------------------------------------------------------

    def _load_preview(self) -> None:
        """A smaller copy of the first image, upright, for ImageMagick to work on while
        effects are tried out."""
        try:
            from ..services.image_edit import open_image

            preview, scale = preview_copy(open_image(self.paths[0]), _PREVIEW_LONGEST)
            if preview.mode not in ("RGB", "RGBA", "L", "LA"):
                preview = preview.convert("RGBA")
            source = self._scratch / "source.png"
            preview.save(source)
        except Exception:
            self.status.setText("No preview for this file. The effects can still be applied.")
            return
        self._original = pil_to_qimage(preview)
        self.canvas.set_image(self._original)
        self._previewer = _Previewer(source, scale, self._scratch, self)
        self._previewer.ready.connect(self._show)
        self._previewer.failed.connect(self._failed)

    def _render(self) -> None:
        if self._previewer is None or not self._cards or self._problem():
            return
        self.status.setText("Updating the preview…")
        self._previewer.request(self.steps())

    def _show(self, number: int, image: QImage) -> None:
        if self._previewer is not None and number == self._previewer.latest and self._cards:
            self.canvas.set_image(image)
            self.status.setText("")

    def _failed(self, number: int, message: str) -> None:
        if self._previewer is not None and number == self._previewer.latest:
            self.status.setText(message)

    # --- remembering, and tidying up --------------------------------------------------------

    def _restore(self) -> None:
        try:
            saved = json.loads(self._store.value(_KEY, "", str) or "[]")
            for effect_id, values in magick_tools.steps_from(saved):
                self._add(magick_tools.get_effect(effect_id), values)
        except Exception:  # an effect renamed or removed since: start with an empty stack
            self._clear()

    def accept(self) -> None:
        self._store.setValue(_KEY, json.dumps(self.steps()))
        super().accept()

    def _cleanup(self, *_) -> None:
        self._debounce.stop()
        shutil.rmtree(self._scratch, ignore_errors=True)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Opened right after a drop, while Explorer is still the program in use.
        QTimer.singleShot(0, lambda: shell.bring_to_front(self))


def ask_magick(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    dialog = MagickDialog(paths, parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return {"steps": dialog.steps()}


# --- several images into one ------------------------------------------------------------

_LAYOUTS = [("Contact sheet", "grid"), ("Row", "row"), ("Column", "column"), ("Animated GIF", "gif")]
_LAYOUT_HINTS = {
    "grid": "A grid of thumbnails, all the same size.",
    "row": "The pictures side by side, in name order.",
    "column": "The pictures stacked, in name order.",
    "gif": "An animation that shows one picture after another.",
}


class SheetDialog(QDialog):
    """How to combine the images: the layout, and the few settings each layout has."""

    def __init__(self, paths: list[Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Combine images")
        self.setWindowIcon(theme.app_icon())
        self.setMinimumWidth(440)
        self._store = QSettings("FileX", "FileX")
        try:
            saved = json.loads(self._store.value(_SHEET_KEY, "", str) or "{}")
        except ValueError:
            saved = {}

        folders = all(path.is_dir() for path in paths)
        if folders:
            what = f"the images in {paths[0].name}" if len(paths) == 1 else f"the images in each of {len(paths)} folders"
        else:
            what = f"{len(paths)} images"
        heading = QLabel("Combine images")
        heading.setObjectName("Title")

        labels = [label for label, _ in _LAYOUTS]
        current = next((label for label, value in _LAYOUTS if value == saved.get("layout")), labels[0])
        self.layouts = Chips(labels, current)
        self.hint = _subtle("")

        self.size_box = QSpinBox()
        self.size_box.setRange(16, 8000)
        self.size_box.setSuffix(" px")
        self.auto_size = QCheckBox("Keep each picture's own size")
        self.columns = QSpinBox()
        self.columns.setRange(0, 100)
        self.columns.setSpecialValueText("Automatic")
        self.columns.setValue(int(saved.get("columns") or 0))
        self.gap = QSpinBox()
        self.gap.setRange(0, 400)
        self.gap.setSuffix(" px")
        self.gap.setValue(int(saved.get("gap", 8)))
        self.labels = QCheckBox("Print each file's name under its picture")
        self.labels.setChecked(bool(saved.get("labels")))
        self.delay = QDoubleSpinBox()
        self.delay.setRange(0.02, 60)
        self.delay.setDecimals(2)
        self.delay.setSingleStep(0.1)
        self.delay.setSuffix(" s per picture")
        self.delay.setValue(float(saved.get("delay_ms", 500)) / 1000)
        self.background = ColorField(str(saved.get("background", "#ffffff")))
        self.format = QComboBox()
        for label, suffix in (("JPG (smaller)", ".jpg"), ("PNG (lossless)", ".png"), ("WEBP", ".webp")):
            self.format.addItem(label, suffix)
        self.format.setCurrentIndex(max(0, self.format.findData(saved.get("suffix", ".jpg"))))

        self.form = QFormLayout()
        self.form.addRow("Size", self.size_box)
        self.form.addRow("", self.auto_size)
        self.form.addRow("Across", self.columns)
        self.form.addRow("Gap", self.gap)
        self.form.addRow("", self.labels)
        self.form.addRow("Speed", self.delay)
        self.form.addRow("Background", self.background)
        self.form.addRow("Save as", self.format)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Combine")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(heading)
        layout.addWidget(_subtle(f"How should {what} be put together?"))
        layout.addWidget(self.layouts)
        layout.addWidget(self.hint)
        layout.addLayout(self.form)
        layout.addWidget(buttons)

        self._sizes: dict[str, int] = {"grid": 320, "row": 600, "column": 800, "gif": 480}
        self._sizes.update({key: int(value) for key, value in (saved.get("sizes") or {}).items() if key in self._sizes})
        self._keep_size = bool(saved.get("keep_size", True))
        self._layout = self.layout_value()
        self.layouts.selected.connect(self._switched)
        self.auto_size.toggled.connect(lambda on: self.size_box.setEnabled(not on))
        self._show_layout()

    def layout_value(self) -> str:
        return dict(_LAYOUTS)[self.layouts.value()]

    def _switched(self, _label: str) -> None:
        self._remember_size()
        self._layout = self.layout_value()
        self._show_layout()

    def _remember_size(self) -> None:
        self._sizes[self._layout] = self.size_box.value()
        if self._layout in ("row", "column"):
            self._keep_size = self.auto_size.isChecked()

    def _show_layout(self) -> None:
        """Show only the settings the layout uses, and name the size for what it measures."""
        layout = self._layout
        strip = layout in ("row", "column")
        self.hint.setText(_LAYOUT_HINTS[layout])
        self.size_box.setValue(self._sizes[layout])
        self.form.labelForField(self.size_box).setText(
            {"grid": "Thumbnail", "row": "Height", "column": "Width", "gif": "Frame"}[layout])
        self.auto_size.setChecked(strip and self._keep_size)
        self.size_box.setEnabled(not self.auto_size.isChecked())
        for field, shown in ((self.auto_size, strip), (self.columns, layout == "grid"), (self.gap, layout == "grid"),
                             (self.labels, layout == "grid"), (self.delay, layout == "gif"),
                             (self.format, layout != "gif")):
            self.form.setRowVisible(field, shown)

    def options(self) -> dict:
        self._remember_size()
        layout = self._layout
        keep = layout in ("row", "column") and self.auto_size.isChecked()
        return {
            "layout": layout,
            "size": None if keep else self.size_box.value(),
            "columns": self.columns.value() or None,
            "gap": self.gap.value(),
            "labels": self.labels.isChecked(),
            "delay_ms": round(self.delay.value() * 1000),
            "background": self.background.value(),
            "suffix": self.format.currentData(),
        }

    def accept(self) -> None:
        saved = dict(self.options(), sizes=self._sizes, keep_size=self._keep_size)
        self._store.setValue(_SHEET_KEY, json.dumps(saved))
        super().accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, lambda: shell.bring_to_front(self))


def ask_sheet(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    dialog = SheetDialog(paths, parent)
    return dialog.options() if dialog.exec() == QDialog.DialogCode.Accepted else None
