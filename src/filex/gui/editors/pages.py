"""Organize Pages: the PDF large on the left, page by page as it will be saved, and the
pages small on the right to reorder (drag), rotate, delete or extract. The new file can
be named before it is saved."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QListView, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from ...services.ordering import clean_name
from ...services.pdf_edit import PageEdit, organize
from .. import paths, theme
from ..jobs import JobResult
from ..runner import Runner
from .base import Chips, EditorDialog, section

_THUMB = 112
_ROLE = Qt.ItemDataRole.UserRole
_GAP = 18           # between pages in the large view
_MARGIN = 22        # around them
_MAX_WIDTH = 980    # pages never get wider than this, however wide the window
_CACHE = 24         # large pages kept rendered
_SCREEN = 96 / 72   # PDF points to screen pixels at 100 %
_ZOOMS = (0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0)


class DocumentView(QAbstractScrollArea):
    """Every page, large and in the order and rotation they will be saved in. Pages are
    drawn as they scroll into view; clicking one picks it in the strip."""

    page_clicked = Signal(int, object)  # row, Qt.KeyboardModifiers
    page_shown = Signal(int)            # the row mostly in view
    zoom_changed = Signal(float)        # the zoom of the page in view, 1.0 = actual size
    zoomed_by_hand = Signal()           # Ctrl + wheel

    def __init__(self, doc: pymupdf.Document) -> None:
        super().__init__()
        self.doc = doc
        self.pages: list[tuple[int, int]] = []  # (page index in the PDF, rotation), in order
        self.selected: set[int] = set()         # rows
        self.fit_page = True                    # the whole page in view; False: as wide as the view
        self.zoom: float | None = None          # a chosen zoom, 1.0 = actual size; None: fit
        self._content_width = 0.0
        self._cache: dict[tuple[int, int, int], QPixmap] = {}
        self._tops: list[float] = []
        self._sizes: list[tuple[float, float]] = []
        self.viewport().setStyleSheet(f"background: {theme.RAISED.name()};")
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.verticalScrollBar().setSingleStep(40)
        self.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.horizontalScrollBar().setSingleStep(40)
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.viewport().update())
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)

    # --- layout -----------------------------------------------------------------------------

    def set_pages(self, pages: list[tuple[int, int]], selected: set[int]) -> None:
        self.pages, self.selected = pages, selected
        self._layout()
        self.viewport().update()

    def _page_width(self) -> float:
        return max(120.0, min(_MAX_WIDTH, self.viewport().width() - 2 * _MARGIN))

    def set_fit_page(self, on: bool) -> None:
        row = self.current_row()
        self.fit_page, self.zoom = on, None
        self._layout()
        self.scroll_to(row)
        self.viewport().update()

    def current_zoom(self) -> float:
        """The zoom of the page in view, as a share of its actual size."""
        if not self.pages:
            return 1.0
        row = min(self.current_row(), len(self.pages) - 1)
        index, rotation = self.pages[row]
        rect = self.doc[index].rect
        w = rect.height if rotation % 180 else rect.width
        return self._sizes[row][0] / (w * _SCREEN) if w and self._sizes else 1.0

    def set_zoom(self, zoom: float) -> None:
        row = self.current_row()
        self.zoom = max(_ZOOMS[0], min(_ZOOMS[-1], zoom))
        self._layout()
        self.scroll_to(row)
        self.viewport().update()

    def zoom_in(self) -> None:
        now = self.current_zoom()
        self.set_zoom(next((z for z in _ZOOMS if z > now + 0.005), _ZOOMS[-1]))

    def zoom_out(self) -> None:
        now = self.current_zoom()
        self.set_zoom(next((z for z in reversed(_ZOOMS) if z < now - 0.005), _ZOOMS[0]))

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:  # Ctrl + wheel zooms
            (self.zoom_in if event.angleDelta().y() > 0 else self.zoom_out)()
            self.zoomed_by_hand.emit()
            event.accept()
            return
        super().wheelEvent(event)

    def current_row(self) -> int:
        middle = self.verticalScrollBar().value() + self.viewport().height() / 3
        for row, (top, (_, height)) in enumerate(zip(self._tops, self._sizes)):
            if top + height + _GAP >= middle:
                return row
        return 0

    def _layout(self) -> None:
        widest = self._page_width()
        tallest = max(120.0, self.viewport().height() - 2 * _MARGIN - 18)
        self._tops, self._sizes = [], []
        y = float(_MARGIN)
        for index, rotation in self.pages:
            rect = self.doc[index].rect
            w, h = (rect.height, rect.width) if rotation % 180 else (rect.width, rect.height)
            if self.zoom is not None:
                width = w * _SCREEN * self.zoom
            else:
                width = min(widest, tallest * w / h) if self.fit_page and h else widest
            height = width * h / w if w else width
            self._tops.append(y)
            self._sizes.append((width, height))
            y += height + _GAP + 18  # room for the page number below
        total = int(y + _MARGIN - _GAP)
        bar = self.verticalScrollBar()
        bar.setPageStep(self.viewport().height())
        bar.setRange(0, max(0, total - self.viewport().height()))
        self._content_width = max((width for width, _ in self._sizes), default=0.0) + 2 * _MARGIN
        across = self.horizontalScrollBar()
        across.setPageStep(self.viewport().width())
        across.setRange(0, max(0, int(self._content_width - self.viewport().width())))
        self.zoom_changed.emit(self.current_zoom())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout()

    def scroll_to(self, row: int) -> None:
        if 0 <= row < len(self._tops):
            self.verticalScrollBar().setValue(int(self._tops[row] - _MARGIN))

    def _left(self, width: float) -> float:
        """Where a page starts across: centred, and scrolled sideways when zoomed past the view."""
        span = max(float(self.viewport().width()), self._content_width)
        return (span - width) / 2 - self.horizontalScrollBar().value()

    def row_at(self, point: QPoint) -> int | None:
        y = point.y() + self.verticalScrollBar().value()
        for row, (top, (width, height)) in enumerate(zip(self._tops, self._sizes)):
            left = self._left(width)
            if top <= y <= top + height and left <= point.x() <= left + width:
                return row
        return None

    def _scrolled(self, value: int) -> None:
        if self._tops:
            self.page_shown.emit(self.current_row())
            self.zoom_changed.emit(self.current_zoom())

    # --- drawing ---------------------------------------------------------------------------

    def _render(self, index: int, rotation: int, width: float) -> QPixmap:
        key = (index, rotation, int(width))
        pixmap = self._cache.get(key)
        if pixmap is None:
            page = self.doc[index]
            longest = page.rect.height if rotation % 180 else page.rect.width
            zoom = width / longest * self.devicePixelRatioF()
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom).prerotate(rotation), alpha=False)
            image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
            pixmap = QPixmap.fromImage(image)
            pixmap.setDevicePixelRatio(self.devicePixelRatioF())
            if len(self._cache) >= _CACHE:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = pixmap
        return pixmap

    def paintEvent(self, event) -> None:
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        offset = self.verticalScrollBar().value()
        visible = QRectF(0, offset, self.viewport().width(), self.viewport().height())
        for row, ((index, rotation), top, (width, height)) in enumerate(zip(self.pages, self._tops, self._sizes)):
            if top > visible.bottom() or top + height + 18 < visible.top():
                continue
            rect = QRectF(self._left(width), top - offset, width, height)
            painter.fillRect(rect.translated(2, 3), QColor(0, 0, 0, 40))
            painter.drawPixmap(rect.toRect(), self._render(index, rotation, width))
            if row in self.selected:
                painter.setPen(QPen(theme.ACCENT, 3))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(rect.adjusted(-2, -2, 2, 2))
            painter.setPen(theme.ACCENT if row in self.selected else theme.TEXT_SOFT)
            painter.setFont(theme.text_font(9, QFont.Weight.DemiBold))
            painter.drawText(QRectF(rect.left(), rect.bottom() + 2, rect.width(), 18), Qt.AlignmentFlag.AlignCenter,
                             f"{row + 1}" + (f"   ·   page {index + 1} of the original" if index != row else ""))

    def mousePressEvent(self, event) -> None:
        row = self.row_at(event.position().toPoint())
        if row is not None:
            self.page_clicked.emit(row, event.modifiers())


class PagesDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        super().__init__("Organize Pages", source, runner, parent=parent)
        self.doc = pymupdf.open(source)
        self.thumbs: dict[int, QPixmap] = {}
        self.resize(1180, 780)
        self._panel_widget.setFixedWidth(330)

        self.view = DocumentView(self.doc)
        self.view.page_clicked.connect(self._view_clicked)
        self.view.page_shown.connect(self._page_shown)
        self.where = QLabel()
        self.where.setObjectName("Subtle")
        self.fit = Chips(["Fit page", "Fit width"], "Fit page")
        self.fit.selected.connect(lambda label: self.view.set_fit_page(label == "Fit page"))
        self.zoom_out = QPushButton("\u2212")
        self.zoom_out.setToolTip("Zoom out (Ctrl + mouse wheel)")
        self.zoom_out.clicked.connect(self._zoom_out)
        self.zoom_in = QPushButton("+")
        self.zoom_in.setToolTip("Zoom in (Ctrl + mouse wheel)")
        self.zoom_in.clicked.connect(self._zoom_in)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setMinimumWidth(44)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setToolTip("Zoom, as a share of the page's actual size")
        for button in (self.zoom_out, self.zoom_in):
            button.setObjectName("Chip")
            button.setFixedWidth(34)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.view.zoom_changed.connect(lambda zoom: self.zoom_label.setText(f"{zoom:.0%}"))
        self.view.zoomed_by_hand.connect(self._clear_fit)
        bar = QHBoxLayout()
        bar.addWidget(self.fit)
        bar.addSpacing(10)
        bar.addWidget(self.zoom_out)
        bar.addWidget(self.zoom_label)
        bar.addWidget(self.zoom_in)
        bar.addStretch()
        bar.addWidget(self.where)
        canvas = QWidget()
        canvas_layout = QVBoxLayout(canvas)
        canvas_layout.setContentsMargins(0, 0, 0, 0)
        canvas_layout.setSpacing(8)
        canvas_layout.addWidget(self.view, 1)
        canvas_layout.addLayout(bar)
        self.set_canvas(canvas)

        # The pages, small, two to a row. List mode wrapping left to right looks like a
        # grid, and unlike icon mode a drag there really reorders the rows.
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.ViewMode.ListMode)
        self.grid.setFlow(QListView.Flow.LeftToRight)
        self.grid.setWrapping(True)
        self.grid.setUniformItemSizes(True)
        self.grid.setIconSize(QSize(_THUMB, int(_THUMB * 1.3)))
        self.grid.setGridSize(QSize(_THUMB + 26, int(_THUMB * 1.3) + 14))
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.grid.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.grid.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.grid.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.grid.itemSelectionChanged.connect(self._selection_changed)
        self.grid.model().rowsMoved.connect(self._moved)

        self.panel.addWidget(section("Pages · drag to reorder"))
        self.panel.addWidget(self.grid, 1)
        row = QHBoxLayout()
        self.rotate_left = QPushButton("Rotate left")
        self.rotate_left.clicked.connect(lambda: self._rotate(-90))
        self.rotate_right = QPushButton("Rotate right")
        self.rotate_right.clicked.connect(lambda: self._rotate(90))
        row.addWidget(self.rotate_left)
        row.addWidget(self.rotate_right)
        self.panel.addLayout(row)
        row = QHBoxLayout()
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self._delete)
        self.extract_button = QPushButton("Extract…")
        self.extract_button.setToolTip("Save the selected pages as a new PDF")
        self.extract_button.clicked.connect(self._extract)
        select_all = QPushButton("Select all")
        select_all.clicked.connect(self.grid.selectAll)
        for button in (self.delete_button, self.extract_button, select_all):
            row.addWidget(button)
        self.panel.addLayout(row)
        self.status = QLabel()
        self.status.setObjectName("Subtle")
        self.status.setWordWrap(True)
        self.panel.addWidget(self.status)

        self.panel.addSpacing(4)
        self.panel.addWidget(section("Save as"))
        self.name = QLineEdit(f"{paths.base_name(source)} Organized")
        self.name.textChanged.connect(self._check_name)
        extension = QLabel(".pdf")
        extension.setObjectName("Subtle")
        name_row = QHBoxLayout()
        name_row.addWidget(self.name, 1)
        name_row.addWidget(extension)
        self.panel.addLayout(name_row)
        self.name_note = QLabel()
        self.name_note.setObjectName("Subtle")
        self.name_note.setWordWrap(True)
        self.panel.addWidget(self.name_note)

        self._from_view = False
        self._pending: list[int] = []
        self._timer = QTimer(self, interval=0, timeout=self._render_some)
        self.reset()
        self._check_name()

    # --- the pages ---------------------------------------------------------------------------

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
        self._sync_view()
        self._selection_changed()

    def _items(self) -> list[QListWidgetItem]:
        return [self.grid.item(row) for row in range(self.grid.count())]

    def _sync_view(self) -> None:
        """The large view shows the pages as the strip has them."""
        selected = {self.grid.row(item) for item in self.grid.selectedItems()}
        self.view.set_pages([item.data(_ROLE) for item in self._items()], selected)

    def _render_some(self) -> None:
        """Draw a few thumbnails per event-loop turn so large PDFs open at once."""
        for _ in range(4):
            if not self._pending:
                self._timer.stop()
                return
            index = self._pending.pop(0)
            page = self.doc[index]
            zoom = _THUMB / max(page.rect.width, page.rect.height) * 1.6
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            image = QImage(pixmap.samples, pixmap.width, pixmap.height, pixmap.stride, QImage.Format.Format_RGB888)
            self.thumbs[index] = QPixmap.fromImage(image.copy())
            for item in self._items():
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
        scaled = page.scaled(canvas.size() - QSize(8, 22), Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        x, y = (canvas.width() - scaled.width()) // 2, 2
        painter.fillRect(QRectF(x + 2, y + 3, scaled.width(), scaled.height()), QColor(0, 0, 0, 70))
        painter.drawPixmap(x, y, scaled)
        number = str(self.grid.row(item) + 1)
        badge = QRectF(canvas.width() / 2 - 14, y + scaled.height() + 3, 28, 17)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.ACCENT)
        painter.drawRoundedRect(badge, 8.5, 8.5)
        painter.setPen(theme.ON_ACCENT)
        painter.setFont(theme.text_font(8, QFont.Weight.Bold))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, number)
        painter.end()
        item.setIcon(QIcon(canvas))

    def _selected(self) -> list[QListWidgetItem]:
        return sorted(self.grid.selectedItems(), key=self.grid.row)

    def _selection_changed(self) -> None:
        count = len(self.grid.selectedItems())
        for button in (self.rotate_left, self.rotate_right, self.extract_button):
            button.setEnabled(count > 0)
        self.delete_button.setEnabled(0 < count < self.grid.count())
        total = self.grid.count()
        self.status.setText(f"{total} pages · {count} selected. Ctrl or Shift + click selects several; "
                            f"click a page on the left to pick it.")
        self.view.selected = {self.grid.row(item) for item in self.grid.selectedItems()}
        self.view.viewport().update()
        current = self._selected()
        if count == 1 and not self._from_view:  # picked in the strip: show it large
            self.view.scroll_to(self.grid.row(current[0]))

    def _view_clicked(self, row: int, modifiers) -> None:
        item = self.grid.item(row)
        if item is None:
            return
        self._from_view = True  # it is already in view: don't jump to its top
        try:
            if modifiers & Qt.KeyboardModifier.ControlModifier:
                item.setSelected(not item.isSelected())
            else:
                self.grid.clearSelection()
                item.setSelected(True)
        finally:
            self._from_view = False
        self.grid.scrollToItem(item)

    def _zoom_in(self) -> None:
        self._clear_fit()
        self.view.zoom_in()

    def _zoom_out(self) -> None:
        self._clear_fit()
        self.view.zoom_out()

    def _clear_fit(self) -> None:
        """A chosen zoom: neither Fit option is on any more."""
        group = self.fit._group
        group.setExclusive(False)
        for button in self.fit.buttons.values():
            button.setChecked(False)
        group.setExclusive(True)

    def _page_shown(self, row: int) -> None:
        self.where.setText(f"Page {row + 1} of {self.grid.count()}")

    def _rotate(self, degrees: int) -> None:
        for item in self._selected():
            index, rotation = item.data(_ROLE)
            item.setData(_ROLE, (index, (rotation + degrees) % 360))
            self._paint_item(item)
        self._sync_view()

    def _delete(self) -> None:
        for item in self._selected():
            self.grid.takeItem(self.grid.row(item))
        self._moved()
        self._selection_changed()

    def _moved(self, *args) -> None:
        for item in self._items():
            self._paint_item(item)
        self._sync_view()

    # --- saving ---------------------------------------------------------------------------------

    def _check_name(self) -> None:
        try:
            name = clean_name(self.name.text(), ".pdf")
        except ValueError as exc:
            self.name_note.setText(str(exc))
            self.name_note.setStyleSheet(f"color: {theme.DANGER.name()};")
            self.primary_button.setEnabled(False)
            return
        target = paths.named_path(self.source, name, ".pdf")
        self.name_note.setText(f"Saved as {target.name} beside the original, which stays as it is."
                               if target.parent == self.source.parent else f"Saved as {target.name} in {target.parent}.")
        self.name_note.setStyleSheet("")
        self.primary_button.setEnabled(True)

    def _edits(self, items: list[QListWidgetItem]) -> list[PageEdit]:
        return [PageEdit(*item.data(_ROLE)) for item in items]

    def _write(self, edits: list[PageEdit], name: str, verb: str) -> None:
        source = self.source
        target = paths.named_path(source, name, ".pdf")

        def work(progress) -> JobResult:
            organize(source, target, edits)
            return JobResult([target], f"{verb} {target.name}")

        self.submit("Saving pages…", work)

    def _extract(self) -> None:
        selected = self._selected()
        numbers = [self.grid.row(item) + 1 for item in selected]
        label = f"page {numbers[0]}" if len(numbers) == 1 else f"{len(numbers)} pages"
        default, problem = f"{paths.base_name(self.source)} Extract", ""
        while True:
            name, ok = QInputDialog.getText(self, "Extract pages", f"{problem}Name of the new PDF with {label}:",
                                            QLineEdit.EchoMode.Normal, default)
            if not ok:
                return
            try:
                name = clean_name(name, ".pdf")
                break
            except ValueError as exc:
                default, problem = name, f"{exc}.\n\n"
        self._write(self._edits(selected), name, "Saved")

    def save(self) -> None:
        self._write(self._edits(self._items()), clean_name(self.name.text(), ".pdf"), "Saved")

    def done(self, result: int) -> None:
        self._timer.stop()
        self.doc.close()
        super().done(result)
