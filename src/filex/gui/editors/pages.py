"""Pages: reorder (drag), rotate, delete or extract the pages of a PDF."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QLabel, QListView, QListWidget, QListWidgetItem, QPushButton, QWidget

from ...services.pdf_edit import PageEdit, organize
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner
from .base import EditorDialog, section

_THUMB = 150
_ROLE = Qt.ItemDataRole.UserRole


class PagesDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Organize Pages", source, runner, parent=parent)
        self.doc = pymupdf.open(source)
        self.thumbs: dict[int, QPixmap] = {}

        # List mode wrapping left to right looks like a grid, and unlike icon mode a drag
        # there really reorders the rows.
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.ViewMode.ListMode)
        self.grid.setFlow(QListView.Flow.LeftToRight)
        self.grid.setWrapping(True)
        self.grid.setUniformItemSizes(True)
        self.grid.setIconSize(QSize(_THUMB, int(_THUMB * 1.3)))
        self.grid.setGridSize(QSize(_THUMB + 24, int(_THUMB * 1.3) + 24))
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.grid.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.setSpacing(8)
        self.grid.itemSelectionChanged.connect(self._selection_changed)
        self.grid.model().rowsMoved.connect(self._renumber)
        self.set_canvas(self.grid)

        self.panel.addWidget(section("Selected pages"))
        row = QHBoxLayout()
        self.rotate_left = QPushButton("Rotate left")
        self.rotate_left.clicked.connect(lambda: self._rotate(-90))
        self.rotate_right = QPushButton("Rotate right")
        self.rotate_right.clicked.connect(lambda: self._rotate(90))
        row.addWidget(self.rotate_left)
        row.addWidget(self.rotate_right)
        self.panel.addLayout(row)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self._delete)
        self.extract_button = QPushButton("Extract to a new PDF")
        self.extract_button.clicked.connect(self._extract)
        select_all = QPushButton("Select all")
        select_all.clicked.connect(self.grid.selectAll)
        for button in (self.delete_button, self.extract_button, select_all):
            self.panel.addWidget(button)
        self.status = QLabel()
        self.status.setObjectName("Subtle")
        self.panel.addSpacing(6)
        self.panel.addWidget(self.status)
        tip = QLabel("Drag pages to reorder them.\nCtrl or Shift + click selects several.")
        tip.setObjectName("Subtle")
        self.panel.addWidget(tip)
        self.panel.addStretch()

        self._pending: list[int] = []
        self._timer = QTimer(self, interval=0, timeout=self._render_some)
        self.reset()

    def reset(self) -> None:
        self.grid.clear()
        for index in range(len(self.doc)):
            item = QListWidgetItem()
            item.setData(_ROLE, (index, 0))
            item.setToolTip(f"Page {index + 1} of the original")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            self.grid.addItem(item)
        self._pending = list(range(len(self.doc)))
        self._timer.start()
        self._selection_changed()

    def _render_some(self) -> None:
        """Draw a few thumbnails per event-loop turn so large PDFs open at once."""
        for _ in range(4):
            if not self._pending:
                self._timer.stop()
                return
            index = self._pending.pop(0)
            page = self.doc[index]
            zoom = _THUMB / max(page.rect.width, page.rect.height) * 1.3
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            image = QImage(pixmap.samples, pixmap.width, pixmap.height, pixmap.stride, QImage.Format.Format_RGB888)
            self.thumbs[index] = QPixmap.fromImage(image.copy())
            for row in range(self.grid.count()):
                item = self.grid.item(row)
                if item.data(_ROLE)[0] == index:
                    self._paint_item(item)

    def _paint_item(self, item: QListWidgetItem) -> None:
        """The thumbnail, turned by its rotation, with its current page number on a badge."""
        index, rotation = item.data(_ROLE)
        pixmap = self.thumbs.get(index)
        if pixmap is None:
            return
        page = pixmap.transformed(QTransform().rotate(rotation), Qt.TransformationMode.SmoothTransformation)
        canvas = QPixmap(QSize(_THUMB, int(_THUMB * 1.3)))
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scaled = page.scaled(canvas.size() - QSize(8, 8), Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        x, y = (canvas.width() - scaled.width()) // 2, (canvas.height() - scaled.height()) // 2
        painter.fillRect(QRectF(x + 2, y + 3, scaled.width(), scaled.height()), QColor(80, 30, 10, 40))
        painter.drawPixmap(x, y, scaled)
        number = str(self.grid.row(item) + 1)
        badge = QRectF(canvas.width() / 2 - 14, canvas.height() - 24, 28, 18)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.ACCENT)
        painter.drawRoundedRect(badge, 9, 9)
        painter.setPen(QColor("white"))
        painter.setFont(theme.text_font(8, QFont.Weight.Bold))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, number)
        painter.end()
        item.setIcon(QIcon(canvas))

    def _selected(self) -> list[QListWidgetItem]:
        return sorted(self.grid.selectedItems(), key=self.grid.row)

    def _selection_changed(self) -> None:
        count = len(self.grid.selectedItems())
        for button in (self.rotate_left, self.rotate_right, self.delete_button, self.extract_button):
            button.setEnabled(count > 0)
        self.delete_button.setEnabled(0 < count < self.grid.count())
        self.status.setText(f"{self.grid.count()} pages · {count} selected")

    def _rotate(self, degrees: int) -> None:
        for item in self._selected():
            index, rotation = item.data(_ROLE)
            item.setData(_ROLE, (index, (rotation + degrees) % 360))
            self._paint_item(item)

    def _delete(self) -> None:
        for item in self._selected():
            self.grid.takeItem(self.grid.row(item))
        self._renumber()
        self._selection_changed()

    def _renumber(self, *args) -> None:
        for row in range(self.grid.count()):
            self._paint_item(self.grid.item(row))

    def _edits(self, items: list[QListWidgetItem]) -> list[PageEdit]:
        return [PageEdit(*item.data(_ROLE)) for item in items]

    def _write(self, edits: list[PageEdit], tag: str, verb: str) -> None:
        source = self.source
        target = paths.output_path(source, ".pdf", tag)

        def work(progress) -> JobResult:
            organize(source, target, edits)
            return JobResult([target], f"{verb} {target.name}")

        self.submit("Saving pages…", work)

    def _extract(self) -> None:
        self._write(self._edits(self._selected()), "Extract", "Saved")

    def save(self) -> None:
        items = [self.grid.item(row) for row in range(self.grid.count())]
        self._write(self._edits(items), "Organized", "Saved")

    def done(self, result: int) -> None:
        self._timer.stop()
        self.doc.close()
        super().done(result)
