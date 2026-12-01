"""Small questions some options need before they run: a password, watermark text, a page
count, how to compress (its own dialog, in compress_dialog), a background colour, and
which ImageMagick effects to apply or how to combine images (in magick_dialog)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from . import shell, theme
from .editors.base import LabeledSlider


class _Prompt(QDialog):
    def __init__(self, title: str, intro: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(theme.app_icon())
        self.setMinimumWidth(380)
        heading = QLabel(title)
        heading.setObjectName("Title")
        text = QLabel(intro)
        text.setObjectName("Subtle")
        text.setWordWrap(True)
        self.form = QFormLayout()
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("Primary")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(heading)
        layout.addWidget(text)
        layout.addLayout(self.form)
        layout.addWidget(self.buttons)

    def ok_button(self):
        return self.buttons.button(QDialogButtonBox.StandardButton.Ok)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Opened right after a drop, while Explorer is still the program in use.
        QTimer.singleShot(0, lambda: shell.bring_to_front(self))


def ask_password(paths: list[Path], lock: bool, parent: QWidget | None = None) -> dict | None:
    names = paths[0].name if len(paths) == 1 else f"{len(paths)} PDFs"
    dialog = _Prompt("Lock PDF" if lock else "Unlock PDF",
                     f"Choose a password for {names}. Anyone opening the copy will need it." if lock
                     else f"Enter the password of {names}. The unlocked copy opens without one.", parent)
    password = QLineEdit()
    password.setEchoMode(QLineEdit.EchoMode.Password)
    dialog.form.addRow("Password", password)
    confirm = QLineEdit()
    confirm.setEchoMode(QLineEdit.EchoMode.Password)
    show = QCheckBox("Show password")
    def reveal(on: bool) -> None:
        for box in (password, confirm):
            box.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)

    show.toggled.connect(reveal)
    if lock:
        dialog.form.addRow("Confirm", confirm)
    dialog.form.addRow("", show)

    def validate() -> None:
        ok = bool(password.text()) and (not lock or password.text() == confirm.text())
        dialog.ok_button().setEnabled(ok)

    password.textChanged.connect(validate)
    confirm.textChanged.connect(validate)
    validate()
    return {"password": password.text()} if dialog.exec() == QDialog.DialogCode.Accepted else None


def ask_watermark(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    dialog = _Prompt("Watermark", "The text is stamped diagonally across every page.", parent)
    text = QLineEdit("CONFIDENTIAL")
    dialog.form.addRow("Text", text)
    opacity = LabeledSlider("Opacity", 5, 60, 15, "%")
    dialog.form.addRow(opacity)
    text.textChanged.connect(lambda value: dialog.ok_button().setEnabled(bool(value.strip())))
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return {"text": text.text().strip(), "opacity": opacity.value() / 100}


def ask_split(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    from ..services.pdf_edit import page_count

    most = max(page_count(path) for path in paths)
    dialog = _Prompt("Split PDF", f"Each new PDF gets this many pages (the longest has {most}).", parent)
    chunk = QSpinBox()
    chunk.setRange(1, max(1, most))
    chunk.setValue(1)
    chunk.setSuffix(" page(s) per file")
    dialog.form.addRow("Split every", chunk)
    return {"chunk": chunk.value()} if dialog.exec() == QDialog.DialogCode.Accepted else None


def ask_compress(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    """The Compress dialog (modes and Advanced settings): see compress_dialog."""
    from .compress_dialog import ask_compress as dialog

    return dialog(paths, parent)


BACKGROUND_COLORS = ["#ffffff", "#000000", "#f2f2f2", "#ef476f", "#ffd166", "#06d6a0", "#118ab2", "#8338ec"]


def ask_new_background(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    dialog = _Prompt("New background", "The subject is cut out and placed on this colour.", parent)
    chosen = {"color": BACKGROUND_COLORS[0]}
    row = QHBoxLayout()
    group = QButtonGroup(dialog)
    for index, color in enumerate(BACKGROUND_COLORS):
        swatch = QPushButton()
        swatch.setCheckable(True)
        swatch.setChecked(index == 0)
        swatch.setFixedSize(30, 30)
        swatch.setStyleSheet(f"QPushButton {{ background: {color}; border: 2px solid {theme.BORDER_STRONG.name()}; border-radius: 15px; }}"
                             f"QPushButton:checked {{ border: 3px solid {theme.ACCENT.name()}; }}")
        swatch.clicked.connect(lambda checked=False, c=color: chosen.update(color=c))
        group.addButton(swatch)
        row.addWidget(swatch)
    pick = QPushButton("Pick any colour…")

    def pick_color() -> None:
        color = QColorDialog.getColor(QColor(chosen["color"]), dialog, "Background colour")
        if color.isValid():
            chosen["color"] = color.name()
            group.setExclusive(False)  # an exclusive group will not let every swatch go unchecked
            for button in group.buttons():
                button.setChecked(False)
            group.setExclusive(True)
            pick.setText(f"Custom: {color.name()}")

    pick.clicked.connect(pick_color)
    dialog.form.addRow(row)
    dialog.form.addRow(pick)
    return dict(chosen) if dialog.exec() == QDialog.DialogCode.Accepted else None


def ask_magick(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    """The Magick dialog (ImageMagick effects with a live preview): see magick_dialog."""
    from .magick_dialog import ask_magick as dialog

    return dialog(paths, parent)


def ask_sheet(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    """How to combine several images (sheet, row, column or GIF): see magick_dialog."""
    from .magick_dialog import ask_sheet as dialog

    return dialog(paths, parent)


def ask_upscale(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    """The Upscale dialog (AI or standard, and how big): see upscale_dialog."""
    from .upscale_dialog import ask_upscale as dialog

    return dialog(paths, parent)


PROMPTS = {
    "upscale": ask_upscale,
    "magick": ask_magick,
    "montage": ask_sheet,
    "lock": lambda paths, parent: ask_password(paths, True, parent),
    "unlock": lambda paths, parent: ask_password(paths, False, parent),
    "watermark": ask_watermark,
    "split": ask_split,
    "compress": ask_compress,
    "newbg": ask_new_background,
}
