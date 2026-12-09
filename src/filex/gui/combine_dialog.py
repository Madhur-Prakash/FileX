"""Order and name: before several files become one (Merge, images to one PDF or DOCX, a
ZIP of several files, a folder's PDFs or images), show the order they go in, let it be
changed, and let the new file be named. Explorer never tells an app the order files
were clicked in, so this is where the order is decided."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileInfo, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QImage, QImageReader, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFileIconProvider, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from ..services import ordering
from . import paths as out
from . import shell, theme
from .editors.base import Chips, section

_ROLE = Qt.ItemDataRole.UserRole
_THUMB = QSize(44, 56)
_SORTS = {"As dropped": ordering.GIVEN, "Name": ordering.NAME, "Date modified": ordering.DATE,
          "Size": ordering.SIZE}

# What each action makes: (suffix, title, whether order matters, the default name's tag)
_MAKES = {
    "merge": (".pdf", "Merge PDFs", True, "Merged"),
    "combine:pdf": (".pdf", "Images to one PDF", True, "Combined"),
    "combine:docx": (".docx", "Images to one Word document", True, "Combined"),
    "zip": (".zip", "ZIP", False, ""),
    "folder:merge": (".pdf", "Merge the PDFs in a folder", True, "Merged"),
    "folder:pdf": (".pdf", "One PDF from a folder's images", True, ""),
}


def wants_dialog(action_id: str, files: list[Path]) -> bool:
    """Several files into one, or one folder's files into one."""
    if action_id in ("merge", "combine:pdf", "combine:docx", "zip"):
        return len(files) > 1
    return action_id in ("folder:merge", "folder:pdf") and len(files) == 1


def _human(size: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024
    return ""


def _thumbnail(path: Path, icons: QFileIconProvider) -> QIcon:
    """A small picture of the file: the image itself, a PDF's first page, or its icon."""
    canvas = QPixmap(_THUMB)
    canvas.fill(Qt.GlobalColor.transparent)
    picture: QImage | None = None
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            import pymupdf

            with pymupdf.open(path) as doc:
                page = doc[0]
                zoom = _THUMB.height() * 2 / max(page.rect.width, page.rect.height)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                picture = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
        elif not path.is_dir():
            reader = QImageReader(str(path))
            reader.setAutoTransform(True)
            if reader.canRead():
                size = reader.size()
                if size.isValid():
                    reader.setScaledSize(size.scaled(_THUMB * 2, Qt.AspectRatioMode.KeepAspectRatio))
                image = reader.read()
                picture = image if not image.isNull() else None
    except Exception:  # a damaged or locked file still gets its icon
        picture = None
    if picture is None:
        return icons.icon(QFileInfo(str(path)))
    scaled = QPixmap.fromImage(picture).scaled(_THUMB - QSize(4, 4), Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation)
    painter = QPainter(canvas)
    x, y = (canvas.width() - scaled.width()) // 2, (canvas.height() - scaled.height()) // 2
    painter.fillRect(x + 1, y + 2, scaled.width(), scaled.height(), theme.BORDER_STRONG)
    painter.drawPixmap(x, y, scaled)
    painter.end()
    return QIcon(canvas)


class CombineDialog(QDialog):
    def __init__(self, action_id: str, files: list[Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.action_id = action_id
        self.suffix, title, self.ordered, tag = _MAKES[action_id]
        self._minimum = 1 if action_id == "folder:pdf" else 2
        self.folder_job = action_id.startswith("folder:")
        self.setWindowTitle(title)
        self.setWindowIcon(theme.app_icon())
        self.setMinimumWidth(560)

        if self.folder_job:
            from ..services.image_edit import READ_SUFFIXES

            source = files[0]
            wanted = {".pdf"} if action_id == "folder:merge" else READ_SUFFIXES
            try:
                inside = [p for p in source.iterdir() if p.is_file() and p.suffix.lower() in wanted]
            except OSError:
                inside = []
            self.files = ordering.order_paths(inside, ordering.NAME)
            self.where = out.output_folder or source.parent
            default = f"{source.name} {tag}".strip()
            what = f"{len(self.files)} {'PDFs' if action_id == 'folder:merge' else 'images'} inside {source.name}"
        else:
            self.files = list(files)
            self.where = out.output_folder or files[0].parent
            first = out.base_name(files[0])
            default = f"{first} {tag}".strip() if tag else (f"{first} + {len(files) - 1} more" if len(files) > 1
                                                             else first)
            what = f"{len(files)} files"

        heading = QLabel(title)
        heading.setObjectName("Title")
        intro = QLabel(f"{what}. Drag them into the order you want, or sort them, then name the new file."
                       if self.ordered else f"{what}. Name the new file.")
        intro.setObjectName("Subtle")
        intro.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)
        layout.addWidget(heading)
        layout.addWidget(intro)

        self.list = QListWidget()
        self.list.setIconSize(_THUMB)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setMinimumHeight(min(360, 70 + 62 * len(self.files)))
        self.list.model().rowsMoved.connect(self._renumber)
        self.list.currentRowChanged.connect(self._update_buttons)
        self._icons = QFileIconProvider()
        for path in self.files:
            item = QListWidgetItem()
            item.setData(_ROLE, str(path))
            item.setSizeHint(QSize(0, _THUMB.height() + 10))
            try:
                stat = path.stat()
                item.setToolTip(f"{path}\n{_human(stat.st_size)} · modified "
                                f"{datetime.fromtimestamp(stat.st_mtime):%d %b %Y, %H:%M}")
            except OSError:
                item.setToolTip(str(path))
            self.list.addItem(item)
        if self.ordered:
            self.sort = Chips(list(_SORTS), "As dropped" if not self.folder_job else "Name")
            self.sort.selected.connect(self._sort)
            self.reverse = QPushButton("Reverse")
            self.reverse.setObjectName("Chip")
            self.reverse.setCursor(Qt.CursorShape.PointingHandCursor)
            self.reverse.clicked.connect(self._reverse)
            sort_row = QHBoxLayout()
            sort_row.addWidget(QLabel("Sort by"))
            sort_row.addWidget(self.sort)
            sort_row.addStretch()
            sort_row.addWidget(self.reverse)
            self.up = QPushButton("Move up")
            self.up.clicked.connect(lambda: self._move(-1))
            self.down = QPushButton("Move down")
            self.down.clicked.connect(lambda: self._move(1))
            self.remove = QPushButton("Leave out")
            self.remove.setToolTip("Don't include this file")
            self.remove.clicked.connect(self._leave_out)
            moves = QHBoxLayout()
            moves.addWidget(self.up)
            moves.addWidget(self.down)
            moves.addStretch()
            moves.addWidget(self.remove)
            layout.addSpacing(4)
            layout.addWidget(section("Order"))
            layout.addLayout(sort_row)
            layout.addWidget(self.list, 1)
            layout.addLayout(moves)
        else:
            self.list.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
            self.list.setMinimumHeight(min(220, 70 + 62 * len(self.files)))
            layout.addSpacing(4)
            layout.addWidget(section("Files"))
            layout.addWidget(self.list, 1)

        layout.addSpacing(6)
        layout.addWidget(section("New file"))
        self.name = QLineEdit(default)
        self.name.setPlaceholderText("Name of the new file")
        self.name.textChanged.connect(self._check_name)
        extension = QLabel(self.suffix)
        extension.setObjectName("Subtle")
        name_row = QHBoxLayout()
        name_row.addWidget(self.name, 1)
        name_row.addWidget(extension)
        layout.addLayout(name_row)
        self.name_note = QLabel()
        self.name_note.setObjectName("Subtle")
        self.name_note.setWordWrap(True)
        layout.addWidget(self.name_note)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.go = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.go.setObjectName("Primary")
        self.go.setText({"zip": "Make ZIP", "merge": "Merge", "folder:merge": "Merge"}.get(action_id, "Combine"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addSpacing(4)
        layout.addWidget(self.buttons)

        # Thumbnails after the window shows, so a long list opens at once.
        self._pending = list(range(self.list.count()))
        self._renumber()
        self._check_name()
        if self.list.count():
            self.list.setCurrentRow(0)
        self._update_buttons()
        self._painter = QTimer(self, interval=0, timeout=self._paint_some)
        self._painter.start()

    # --- the list -------------------------------------------------------------------------------

    def _paint_some(self) -> None:
        for _ in range(3):
            if not self._pending:
                self._painter.stop()
                return
            row = self._pending.pop(0)
            if row < self.list.count():
                item = self.list.item(row)
                item.setIcon(_thumbnail(Path(item.data(_ROLE)), self._icons))

    def _renumber(self, *args) -> None:
        for row in range(self.list.count()):
            item = self.list.item(row)
            path = Path(item.data(_ROLE))
            lead = f"{row + 1}.  " if self.ordered else ""
            try:
                stat = path.stat()
                info = f"{_human(stat.st_size)} · {datetime.fromtimestamp(stat.st_mtime):%d %b %Y, %H:%M}"
            except OSError:
                info = ""
            item.setText(f"{lead}{path.name}\n      {info}" if info else f"{lead}{path.name}")
        if self.ordered and args:  # moved by hand: no sort describes the order any more
            group = self.sort._group
            group.setExclusive(False)
            for button in self.sort.buttons.values():
                button.setChecked(False)
            group.setExclusive(True)
        self._update_buttons()
        if hasattr(self, "go"):
            self._check_name()

    def _current_paths(self) -> list[Path]:
        return [Path(self.list.item(row).data(_ROLE)) for row in range(self.list.count())]

    def _fill(self, ordered: list[Path]) -> None:
        current = self.list.currentItem().data(_ROLE) if self.list.currentItem() else None
        icons = {self.list.item(r).data(_ROLE): self.list.item(r).icon() for r in range(self.list.count())}
        tips = {self.list.item(r).data(_ROLE): self.list.item(r).toolTip() for r in range(self.list.count())}
        self.list.clear()
        for path in ordered:
            item = QListWidgetItem(icons.get(str(path), QIcon()), "")
            item.setData(_ROLE, str(path))
            item.setToolTip(tips.get(str(path), str(path)))
            item.setSizeHint(QSize(0, _THUMB.height() + 10))
            self.list.addItem(item)
            if str(path) == current:
                self.list.setCurrentItem(item)
        self._renumber()

    def _sort(self, label: str) -> None:
        base = self.files if _SORTS[label] == ordering.GIVEN else self._current_paths()
        kept = set(map(str, self._current_paths()))
        base = [p for p in base if str(p) in kept]
        self._fill(ordering.order_paths(base, _SORTS[label]))

    def _reverse(self) -> None:
        self._fill(list(reversed(self._current_paths())))

    def _move(self, step: int) -> None:
        row = self.list.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(target, item)
        self.list.setCurrentRow(target)
        self._renumber(True)

    def _leave_out(self) -> None:
        row = self.list.currentRow()
        if row >= 0 and self.list.count() > self._minimum:
            self.list.takeItem(row)
            self._renumber()

    def _update_buttons(self, *args) -> None:
        if not self.ordered:
            return
        row, count = self.list.currentRow(), self.list.count()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < count - 1)
        self.remove.setEnabled(row >= 0 and count > self._minimum)
        self.remove.setToolTip("Don't include this file" if count > self._minimum
                               else "At least two files are needed" if self._minimum == 2 else "")

    # --- the name -------------------------------------------------------------------------------

    def _check_name(self) -> None:
        try:
            name = ordering.clean_name(self.name.text(), self.suffix)
        except ValueError as exc:
            self.name_note.setText(str(exc))
            self.name_note.setStyleSheet(f"color: {theme.DANGER.name()};")
            self.go.setEnabled(False)
            return
        target = self.where / f"{name}{self.suffix}"
        if target.exists():
            free = out.unique(target)
            self.name_note.setText(f"A file called {target.name} is already there, so this one will be {free.name}. "
                                   f"Saved in {self.where}.")
            self.name_note.setStyleSheet(f"color: {theme.WARNING.name()};")
        else:
            self.name_note.setText(f"Saved as {target.name} in {self.where}.")
            self.name_note.setStyleSheet("")
        self.go.setEnabled(self.list.count() >= self._minimum)

    def result_options(self) -> dict:
        return {"order": [str(p) for p in self._current_paths()],
                "name": ordering.clean_name(self.name.text(), self.suffix)}

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, lambda: shell.bring_to_front(self))


def ask_combine(action_id: str, files: list[Path], parent: QWidget | None = None) -> dict | None:
    dialog = CombineDialog(action_id, files, parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return dialog.result_options()
