"""The Upscale dialog: AI or standard, what the picture is, and how big, with the size it
will come out shown before anything starts. It only builds ``UpscaleSettings``; the work
is in ``services.upscale``."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QRadioButton,
                               QToolTip, QVBoxLayout, QWidget)

from ..exceptions import ConvertXError
from ..services import upscale as up
from . import shell, theme
from .editors.base import Chips, section

_KEY = "upscale/settings"
_SIZES = {"720p": (None, 720), "1080p": (None, 1080), "1440p": (None, 1440), "4K": (None, 2160),
          "2×": (2.0, None), "3×": (3.0, None), "4×": (4.0, None)}
# What it is. Photo and Video are the same model; only the one matching the files can be
# chosen, so a photo is never called a video. Anime / art suits both.
_MODELS = {"Photo": up.PHOTO, "Video": up.PHOTO, "Anime / art": up.ANIME}

_STYLE = f"""
#Choice {{ background: {theme.SURFACE.name()}; border: 1px solid {theme.BORDER.name()}; border-radius: 12px; }}
#Choice[chosen="true"] {{ border: 2px solid {theme.ACCENT.name()}; background: rgba(225, 29, 72, 10); }}
#Choice[enabled="false"] {{ background: {theme.RAISED.name()}; }}
#Result {{ background: {theme.RAISED.name()}; border-radius: 10px; padding: 10px 12px; }}
"""


def _subtle(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setObjectName("Subtle")
    label.setWordWrap(True)
    return label


def _duration(seconds: float) -> str:
    seconds = round(seconds)
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}" if seconds >= 3600 \
        else f"{seconds // 60}:{seconds % 60:02d}"


class MethodChoice(QFrame):
    """A method as a card: a radio button, a line saying what it does, and why it can't be
    chosen when it can't."""

    def __init__(self, title: str, text: str, group: QButtonGroup) -> None:
        super().__init__()
        self.setObjectName("Choice")
        self.radio = QRadioButton(title)
        self.radio.setFont(theme.text_font(10.5, QFont.Weight.DemiBold))
        group.addButton(self.radio)
        self.text = _subtle(text)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)
        layout.addWidget(self.radio)
        self.text.setContentsMargins(26, 0, 0, 0)
        layout.addWidget(self.text)
        self.radio.toggled.connect(self._mark)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _mark(self, on: bool) -> None:
        self.setProperty("chosen", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        if self.radio.isEnabled():
            self.radio.setChecked(True)

    def disable(self, reason: str) -> None:
        self.radio.setEnabled(False)
        self.setProperty("enabled", "false")
        self.text.setText(reason)
        self.text.setStyleSheet(f"color: {theme.WARNING.name()};")
        self.setCursor(Qt.CursorShape.ArrowCursor)


class UpscaleDialog(QDialog):
    def __init__(self, paths: list[Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.paths = paths
        self.setWindowTitle("Upscale")
        self.setWindowIcon(theme.app_icon())
        self.setMinimumWidth(520)
        self.setStyleSheet(_STYLE)
        self._store = QSettings("FileX", "FileX")
        try:
            saved = up.UpscaleSettings.from_dict(json.loads(self._store.value(_KEY, "", str) or "{}"))
        except ValueError:
            saved = up.UpscaleSettings()

        first = paths[0]
        self.is_video = up.kind_of(first) == "video"
        self.size: tuple[int, int] | None = None
        self.video_info: tuple[int, int, int, float] | None = None
        if self.is_video:
            self.video_info = up.frame_count(first)
            self.size = self.video_info[:2] if self.video_info else None
        else:
            self.size = up.image_size(first)

        heading = QLabel("Upscale")
        heading.setObjectName("Title")
        what = first.name if len(paths) == 1 else f"{len(paths)} files, starting with {first.name}"
        size = f" · {self.size[0]} × {self.size[1]}" if self.size else ""
        intro = _subtle(f"{what}{size}")

        # --- method ------------------------------------------------------------------------
        self.group = QButtonGroup(self)
        self.ai = MethodChoice("AI · Real-ESRGAN", "Rebuilds sharp edges and detail. Runs on the graphics card; "
                               "slower, especially for video.", self.group)
        self.standard = MethodChoice("Standard", "Fast and smooth. Bigger, but adds no new detail: a soft picture "
                                     "stays soft.", self.group)
        if not up.ai_available():
            self.ai.disable("Real-ESRGAN isn't installed, so AI upscaling isn't available. See Installing "
                            "Real-ESRGAN in the docs.")
        methods = QHBoxLayout()
        methods.setSpacing(10)
        methods.addWidget(self.ai, 1)
        methods.addWidget(self.standard, 1)

        # --- what it is (AI) ---------------------------------------------------------------------
        self._models = _MODELS
        kinds = {up.kind_of(path) for path in paths}
        real = "Video" if self.is_video else "Photo"
        self.model = Chips(list(self._models), "Anime / art" if saved.model == up.ANIME else real)
        # The other one stays readable but can't be chosen. It isn't disabled: Qt shows no
        # tooltip on a disabled button, and the tooltip says why.
        for label, kind, what in (("Photo", "image", "a video"), ("Video", "video", "a photo")):
            if kind not in kinds:
                button = self.model.buttons[label]
                why = f"Not available: this is {what}, not {'a photo' if label == 'Photo' else 'a video'}."
                button.setCheckable(False)
                button.setProperty("blocked", "true")
                button.setToolTip(why)
                button.setCursor(Qt.CursorShape.ForbiddenCursor)
                button.clicked.connect(lambda _=False, b=button, w=why: QToolTip.showText(
                    b.mapToGlobal(b.rect().bottomLeft()), w, b))
        self.model_hint = _subtle()

        # --- size -------------------------------------------------------------------------------
        current_size = next((label for label, (scale, target) in _SIZES.items()
                             if (target and target == saved.target) or (scale and scale == saved.scale)), "1080p")
        self.sizes = Chips(list(_SIZES), current_size)
        size_hint = _subtle("720p to 4K are the short side's height (1080p is 1920 × 1080 for a widescreen "
                            "picture). 4K is the most FileX makes.")

        # --- what will come out ----------------------------------------------------------------------
        self.result = QLabel()
        self.result.setObjectName("Result")
        self.result.setFont(theme.text_font(11, QFont.Weight.DemiBold))
        self.note = _subtle()
        self.video_note = _subtle()

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.go = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.go.setObjectName("Primary")
        self.go.setText("Upscale" if len(paths) == 1 else f"Upscale {len(paths)} files")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)
        layout.addWidget(heading)
        layout.addWidget(intro)
        layout.addSpacing(4)
        layout.addWidget(section("Method"))
        layout.addLayout(methods)
        layout.addSpacing(4)
        self.model_title = section("What is it?")
        layout.addWidget(self.model_title)
        layout.addWidget(self.model)
        layout.addWidget(self.model_hint)
        layout.addSpacing(4)
        layout.addWidget(section("Size"))
        layout.addWidget(self.sizes)
        layout.addWidget(size_hint)
        layout.addSpacing(6)
        layout.addWidget(self.result)
        layout.addWidget(self.note)
        layout.addWidget(self.video_note)
        layout.addWidget(self.buttons)

        (self.ai if saved.method == up.AI and up.ai_available() else self.standard).radio.setChecked(True)
        self.group.buttonToggled.connect(lambda *_: self._refresh())
        self.model.selected.connect(lambda _: self._refresh())
        self.sizes.selected.connect(lambda _: self._refresh())
        self._refresh()

    def settings(self) -> up.UpscaleSettings:
        scale, target = _SIZES[self.sizes.value() or "1080p"]
        return up.UpscaleSettings(method=up.AI if self.ai.radio.isChecked() else up.STANDARD,
                                  model=self._models.get(self.model.value(), up.PHOTO), scale=scale, target=target)

    def _refresh(self) -> None:
        settings = self.settings()
        ai = settings.method == up.AI
        for widget in (self.model_title, self.model, self.model_hint):
            widget.setVisible(ai)
        if self.is_video:
            self.model_hint.setText("Video is the sharpest for camera footage, but slow: every frame takes "
                                    "seconds. Anime / art is for cartoons, anime and screen recordings, and many "
                                    "times faster.")
        else:
            self.model_hint.setText("Photo for real photos; Anime / art for drawings, cartoons and screenshots.")
        self.note.setStyleSheet("")
        self.go.setEnabled(True)
        if self.size is None:
            self.result.setText("Each file is upscaled to the size chosen")
            self.note.setText("")
        else:
            try:
                width, height, factor, note = up.plan_size(*self.size, settings, video=self.is_video)
            except ConvertXError as exc:
                self.result.setText(f"{self.size[0]} × {self.size[1]}")
                self.note.setText(str(exc))
                self.note.setStyleSheet(f"color: {theme.DANGER.name()};")
                self.go.setEnabled(len(self.paths) > 1)  # other files may still be small enough
            else:
                self.result.setText(f"{self.size[0]} × {self.size[1]}   →   {width} × {height}   ({factor:.2g}×)")
                self.note.setText(note[0].upper() + note[1:] + "." if note else "")
                if note:
                    self.note.setStyleSheet(f"color: {theme.WARNING.name()};")
        if self.is_video and self.video_info:
            frames, seconds = self.video_info[2], self.video_info[3]
            how = ("AI upscales every frame, so this takes a while: the card shows the time left as it goes."
                   if ai else "Standard takes about as long as compressing the video.")
            self.video_note.setText(f"Video · {_duration(seconds)} · {frames:,} frames. {how} Audio is kept.")
        else:
            self.video_note.setText("")
        self.video_note.setVisible(bool(self.video_note.text()))
        self.note.setVisible(bool(self.note.text()))
        self.adjustSize()

    def accept(self) -> None:
        self._store.setValue(_KEY, json.dumps(self.settings().to_dict()))
        super().accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, lambda: shell.bring_to_front(self))


def ask_upscale(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    dialog = UpscaleDialog(paths, parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return {"settings": dialog.settings().to_dict()}
