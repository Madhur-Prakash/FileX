"""What a compression job did, file by file: measured sizes, format and codec, time, metadata,
quality scores, and a before/after preview of the selected file."""

from __future__ import annotations

import io
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from ..services.compression.engine import kind_of
from ..services.compression.models import CompressionResult
from ..utils import human_size
from . import shell, theme

_STATUS = {"compressed": "Compressed", "kept": "Original kept", "failed": "Failed", "skipped": "Skipped",
           "cancelled": "Cancelled"}
_PREVIEW = 360


def _png_of(path: Path, at: float | None) -> bytes | None:
    """A preview of ``path`` as PNG bytes: the picture itself, or a frame of a video."""
    try:
        if kind_of(path) == "video":
            from ..services.compression import encoder_registry
            from ..services.compression.video_engine import frame_png

            caps = encoder_registry.capabilities()
            return frame_png(caps.ffmpeg, path, at or 0.0) if caps.ffmpeg else None
        from PIL import Image, ImageOps

        from ..services.image_edit import heif_supported

        if path.suffix.lower() in (".heic", ".heif"):
            heif_supported()
        with Image.open(path) as image:
            image.load()
            image = ImageOps.exif_transpose(image)
            image.thumbnail((_PREVIEW * 2, _PREVIEW * 2))
            buf = io.BytesIO()
            image.convert("RGBA").save(buf, "PNG")
            return buf.getvalue()
    except Exception:  # JPEG XL without a decoder, a file that moved: no preview
        return None


class _Loaded(QObject):
    done = Signal(int, object, object)  # row, before png, after png


class _Preview(QRunnable):
    def __init__(self, row: int, result: CompressionResult, signals: _Loaded) -> None:
        super().__init__()
        self.row, self.result, self.signals = row, result, signals

    def run(self) -> None:
        middle = None
        if kind_of(self.result.source) == "video":
            from ..services.compression import encoder_registry
            from ..services.compression.video_engine import probe

            try:
                middle = probe(self.result.source, encoder_registry.capabilities()).duration / 2
            except Exception:
                middle = 1.0
        before = _png_of(self.result.source, middle)
        after = _png_of(self.result.output, middle) if self.result.output else None
        self.signals.done.emit(self.row, before, after)


class CompressionResultsDialog(QDialog):
    def __init__(self, results: list[CompressionResult], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.results = results
        self.setWindowTitle("Compression results")
        self.setWindowIcon(theme.app_icon())
        self.resize(980, 640)

        done = [r for r in results if r.status == "compressed"]
        before = sum(r.original_size for r in done)
        after = sum(r.output_size or 0 for r in done)
        heading = QLabel("Compression results")
        heading.setObjectName("Title")
        if done:
            saved = before - after
            line = (f"Saved {human_size(max(0, saved))} ({round(saved * 100 / before) if before else 0}%): "
                    f"{human_size(before)} → {human_size(after)} across {len(done)} file{'s' if len(done) != 1 else ''}.")
        else:
            line = "No smaller copies were made."
        others = [f"{sum(1 for r in results if r.status == s)} {_STATUS[s].lower()}"
                  for s in ("kept", "failed", "skipped", "cancelled") if any(r.status == s for r in results)]
        summary = QLabel(line + (" " + ", ".join(others).capitalize() + "." if others else ""))
        summary.setObjectName("Subtle")
        summary.setWordWrap(True)

        columns = ["File", "Original", "Compressed", "Saved", "Format · codec", "Time", "Metadata", "Quality", "Result"]
        table = QTableWidget(len(results), len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.verticalHeader().hide()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for row, r in enumerate(results):
            saved = f"{human_size(r.saved)} ({r.percent}%)" if r.status == "compressed" and r.saved >= 0 else (
                f"+{human_size(-r.saved)}" if r.status == "compressed" else "")
            quality = ", ".join(f"{k.upper()} {v:g}" for k, v in sorted(r.quality.items()) if k in ("vmaf", "ssim"))
            meta = {True: "Kept", False: "Partly lost", None: ""}[r.metadata_kept]
            cells = [r.source.name, human_size(r.original_size),
                     human_size(r.output_size) if r.output_size is not None else "", saved,
                     " · ".join(x for x in (r.output_format, r.codec) if x), f"{r.seconds:.1f} s", meta, quality,
                     _STATUS.get(r.status, r.status)]
            for column, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if column in (1, 2, 3, 5):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if column == 8 and r.status == "failed":
                    item.setForeground(theme.DANGER)
                elif column == 8 and r.status == "compressed":
                    item.setForeground(theme.SUCCESS)
                table.setItem(row, column, item)
        self.table = table

        self.before = self._pane("Before")
        self.after = self._pane("After")
        previews = QHBoxLayout()
        previews.addWidget(self.before[0])
        previews.addWidget(self.after[0])
        self.details = QLabel()
        self.details.setObjectName("Subtle")
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        open_folder = QPushButton("Open folder")
        open_folder.clicked.connect(self._open_folder)
        close = QPushButton("Close")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(open_folder)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(heading)
        layout.addWidget(summary)
        layout.addWidget(table, 1)
        layout.addWidget(self.details)
        layout.addLayout(previews)
        layout.addLayout(buttons)

        self._pool = QThreadPool(self)
        self._signals = _Loaded()
        self._signals.done.connect(self._show_preview)
        table.itemSelectionChanged.connect(self._selected)
        if results:
            table.selectRow(0)

    def _pane(self, title: str) -> tuple[QWidget, QLabel, QLabel]:
        box = QWidget()
        caption = QLabel(title)
        caption.setObjectName("Section")
        picture = QLabel()
        picture.setFixedHeight(_PREVIEW // 2 + 40)
        picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        picture.setStyleSheet(f"background: {theme.RAISED.name()}; border-radius: 8px;")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(caption)
        layout.addWidget(picture)
        return box, caption, picture

    def _selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        r = self.results[row]
        lines = [r.message] + [f"• {note}" for note in r.notes]
        if r.target_met is False:
            lines.append("• The size you asked for was not reached.")
        self.details.setText("\n".join(line for line in lines if line))
        for _, caption, picture in (self.before, self.after):
            picture.setText("Loading…")
            picture.setPixmap(QPixmap())
        self.before[1].setText(f"Before · {human_size(r.original_size)}")
        self.after[1].setText(f"After · {human_size(r.output_size)}" if r.output else "After · no copy was made")
        self._pool.start(_Preview(row, r, self._signals))

    def _show_preview(self, row: int, before: bytes | None, after: bytes | None) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or rows[0].row() != row:
            return  # the user has moved on to another file
        for (_, _, picture), data in ((self.before, before), (self.after, after)):
            if not data:
                picture.setText("No preview")
                continue
            image = QImage.fromData(data)
            pixmap = QPixmap.fromImage(image).scaled(picture.width() - 12, picture.height() - 12,
                                                     Qt.AspectRatioMode.KeepAspectRatio,
                                                     Qt.TransformationMode.SmoothTransformation)
            picture.setPixmap(pixmap)

    def _open_folder(self) -> None:
        target = next((r.output for r in self.results if r.output), None) or (self.results[0].source if self.results
                                                                               else None)
        if target is not None:
            shell.reveal(target)


_open: list[CompressionResultsDialog] = []  # kept alive while open: they have no parent


def show(results: list[CompressionResult], parent: QWidget | None = None) -> CompressionResultsDialog:
    dialog = CompressionResultsDialog(results, parent)
    _open.append(dialog)
    dialog.finished.connect(lambda *_: _open.remove(dialog) if dialog in _open else None)
    dialog.show()
    shell.bring_to_front(dialog)
    return dialog
