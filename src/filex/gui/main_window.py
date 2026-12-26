"""The FileX settings window: how to use the wheel, recent results, settings and the
external programs some options need. It only opens when asked for (tray icon, or
starting FileX again); the wheel itself only ever comes from a Ctrl-drag."""

from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QFileInfo, QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFileIconProvider, QGridLayout,
                               QHBoxLayout, QLabel, QStyle, QStyledItemDelegate,
                               QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from .. import config
from . import catalog, shell, theme
from .feedback_dialog import FeedbackDialog

_RECENT_LIMIT = 30


class HowToCard(QWidget):
    """'Hold Ctrl + drag a file' with a little wheel, so the one gesture is never forgotten."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(150)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0, theme.RAISED)
        fill.setColorAt(1, theme.SURFACE)
        card = QPainterPath()
        card.addRoundedRect(rect, 18, 18)
        painter.fillPath(card, fill)
        painter.setPen(QPen(theme.BORDER, 1))
        painter.drawPath(card)

        key = QRectF(rect.left() + 26, rect.center().y() - 26, 92, 52)
        glow = QColor(theme.ACCENT)
        for spread in (8, 5, 2):  # the key is held
            glow.setAlpha(18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawRoundedRect(key.adjusted(-spread, -spread, spread, spread), 10 + spread, 10 + spread)
        painter.setPen(QPen(theme.BORDER_STRONG, 1.2))
        painter.setBrush(theme.BORDER_STRONG)
        painter.drawRoundedRect(key.translated(0, 4), 10, 10)
        painter.setPen(QPen(theme.ACCENT, 1.4))
        painter.setBrush(theme.RAISED)
        painter.drawRoundedRect(key, 10, 10)
        painter.setPen(theme.ACCENT)
        painter.setFont(theme.text_font(11, QFont.Weight.DemiBold))
        painter.drawText(key, Qt.AlignmentFlag.AlignCenter, "Ctrl")
        painter.setPen(theme.TEXT_SOFT)
        painter.setFont(theme.text_font(16, QFont.Weight.Light))
        painter.drawText(QRectF(key.right(), key.top(), 34, key.height()), Qt.AlignmentFlag.AlignCenter, "+")
        page = QRectF(key.right() + 40, key.top() - 6, 40, 52)
        fold = 11.0
        sheet = QPainterPath(page.topLeft())
        sheet.lineTo(page.right() - fold, page.top())
        sheet.lineTo(page.right(), page.top() + fold)
        sheet.lineTo(page.bottomRight())
        sheet.lineTo(page.bottomLeft())
        sheet.closeSubpath()
        painter.setPen(QPen(theme.BORDER_STRONG, 1.2))
        painter.setBrush(theme.SURFACE)
        painter.drawPath(sheet)
        corner = QPainterPath(QPointF(page.right() - fold, page.top()))
        corner.lineTo(page.right() - fold, page.top() + fold)
        corner.lineTo(page.right(), page.top() + fold)
        corner.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.PAPER)
        painter.drawPath(corner)
        painter.setPen(theme.ACCENT)
        painter.setFont(theme.icon_font(13))
        painter.drawText(QRectF(page.right() - 10, page.bottom() - 16, 30, 30), Qt.AlignmentFlag.AlignCenter, "\ue8b0")

        centre = QPointF(page.right() + 78, rect.center().y())
        for index in range(6):  # a little wheel
            path = QPainterPath()
            outer, inner, span = 46.0, 24.0, 60.0
            start = -90 - span / 2 + index * span + 3
            path.arcMoveTo(QRectF(centre.x() - outer, centre.y() - outer, 2 * outer, 2 * outer), -start)
            path.arcTo(QRectF(centre.x() - outer, centre.y() - outer, 2 * outer, 2 * outer), -start, -(span - 6))
            path.arcTo(QRectF(centre.x() - inner, centre.y() - inner, 2 * inner, 2 * inner), -(start + span - 6), span - 6)
            path.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.ACCENT if index == 1 else theme.HOVER)
            painter.drawPath(path)
        painter.setBrush(theme.SURFACE)
        painter.setPen(QPen(theme.ACCENT, 1.5))
        painter.drawEllipse(centre, 20, 20)

        text = QRectF(centre.x() + 66, rect.top() + 22, rect.right() - centre.x() - 86, rect.height() - 44)
        painter.setPen(theme.TEXT)
        painter.setFont(theme.text_font(12, QFont.Weight.DemiBold))
        painter.drawText(text, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, "Hold Ctrl and drag any file or folder")
        painter.setPen(theme.TEXT_SOFT)
        painter.setFont(theme.text_font(9.5))
        painter.drawText(text.adjusted(0, 28, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
                         "From Explorer, the desktop or any app. The wheel opens around the file; "
                         "drop it on what you want done. Move back to the middle to switch between "
                         "Convert and Tools.")


class RecentDelegate(QStyledItemDelegate):
    """Draws a 'Show in folder' button at the end of each recent result."""

    BUTTON = 28

    def __init__(self, view: QListWidget) -> None:
        super().__init__(view)
        self._view = view

    def button_rect(self, row: QRect) -> QRect:
        return QRect(row.right() - self.BUTTON - 8, row.center().y() - self.BUTTON // 2 + 1, self.BUTTON, self.BUTTON)

    def paint(self, painter: QPainter, option, index) -> None:
        super().paint(painter, option, index)
        rect = self.button_rect(option.rect)
        on_row = bool(option.state & QStyle.StateFlag.State_MouseOver)
        on_button = on_row and rect.contains(self._view.viewport().mapFromGlobal(QCursor.pos()))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if on_row:
            painter.setPen(QPen(theme.BORDER_STRONG if on_button else theme.BORDER, 1))
            painter.setBrush(theme.BORDER_STRONG if on_button else theme.HOVER)
            painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        painter.setPen(theme.ACCENT if on_button else theme.TEXT_SOFT if on_row else theme.TEXT_FAINT)
        painter.setFont(theme.icon_font(11))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "\ue838")  # folder
        painter.restore()


class ToolRow(QWidget):
    """One external program: what it is for, whether it was found, and Locate… / Reset."""

    changed = Signal()

    def __init__(self, title: str, purpose: str, key: str, resolve, extra_found=None, parent=None) -> None:
        super().__init__(parent)
        self._key, self._resolve, self._extra_found = key, resolve, extra_found
        name = QLabel(title)
        name.setFont(theme.text_font(10, QFont.Weight.DemiBold))
        what = QLabel(purpose)
        what.setObjectName("Subtle")
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.locate = QPushButton("Locate…")
        self.locate.clicked.connect(self._locate)
        self.reset = QPushButton("Reset")
        self.reset.clicked.connect(self._reset)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(name)
        text.addWidget(what)
        text.addWidget(self.status)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.addLayout(text, 1)
        layout.addWidget(self.locate, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.reset, 0, Qt.AlignmentFlag.AlignTop)
        self.refresh()

    def refresh(self) -> None:
        found = self._resolve()
        if found:
            path, source = found
            bundled = "included with FileX" if getattr(sys, "frozen", False) else "environment variable"
            where = {"config": "chosen by you", "env": bundled, "PATH": "on PATH",
                     "default": "standard location", "bundled": "included with FileX"}.get(source, source)
            self.status.setText(f"✓ {path}  ({where})")
            self.status.setStyleSheet(f"color: {theme.SUCCESS.name()};")
        elif self._extra_found and self._extra_found():
            self.status.setText(f"✓ {self._extra_found()}")
            self.status.setStyleSheet(f"color: {theme.SUCCESS.name()};")
        else:
            self.status.setText("Not found. These options stay greyed out on the wheel.")
            self.status.setStyleSheet(f"color: {theme.WARNING.name()};")
        self.reset.setVisible(bool(config.get(self._key)))

    def _locate(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "Locate the program", "", "Programs (*.exe);;All files (*)")
        if name:
            config.set_value(self._key, name)
            self._changed()

    def _reset(self) -> None:
        config.unset(self._key)
        self._changed()

    def _changed(self) -> None:
        for check in (catalog.has_ffmpeg, catalog.has_tesseract, catalog.has_office, catalog.has_magick):
            check.cache_clear()
        self.refresh()
        self.changed.emit()


class MainWindow(QMainWindow):
    """Emits requests; the app object decides what to do with them."""

    settings_changed = Signal()
    quit_requested = Signal()
    progress_requested = Signal()

    def __init__(self, settings, tray_available: bool) -> None:
        super().__init__()
        self.settings = settings
        self.tray_available = tray_available
        self.setWindowTitle("FileX")
        self.setWindowIcon(theme.app_icon())
        self.resize(820, 760)
        self.setMinimumSize(660, 560)

        surface = QWidget()
        surface.setObjectName("Surface")
        layout = QVBoxLayout(surface)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(14)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(surface)
        self.setCentralWidget(scroll)

        logo = QLabel()
        logo.setPixmap(theme.app_icon().pixmap(44, 44))
        title = QLabel("FileX")
        title.setObjectName("Title")
        title.setFont(theme.text_font(20, QFont.Weight.Bold))
        subtitle = QLabel("Convert, compress, crop, redact and more - offline, right where your files are.")
        subtitle.setObjectName("Subtle")
        heading = QVBoxLayout()
        heading.setSpacing(0)
        heading.addWidget(title)
        heading.addWidget(subtitle)
        self.progress_button = QPushButton("Progress")
        self.progress_button.setToolTip("Every job, running and finished, with its progress")
        self.progress_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.progress_button.clicked.connect(self.progress_requested)
        header = QHBoxLayout()
        header.addWidget(logo)
        header.addSpacing(6)
        header.addLayout(heading, 1)
        header.addWidget(self.progress_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)
        layout.addWidget(HowToCard())

        layout.addWidget(self._section("Recent results"))
        self.recent = QListWidget()
        self.recent.setObjectName("Recent")
        self.recent.setIconSize(self.recent.iconSize() * 1.6)
        self.recent.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.recent.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.recent.setMinimumHeight(150)
        self.recent.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.recent.customContextMenuRequested.connect(self._recent_menu)
        # A click opens the result; the folder button at the end of the row shows it in Explorer.
        self._recent_buttons = RecentDelegate(self.recent)
        self.recent.setItemDelegate(self._recent_buttons)
        self.recent.viewport().setMouseTracking(True)
        self.recent.viewport().installEventFilter(self)
        self._last_open: tuple[str, float] = ("", 0.0)
        self._empty = QLabel("Files you make with FileX show up here.")
        self._empty.setObjectName("Subtle")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setMinimumHeight(60)
        layout.addWidget(self.recent)
        layout.addWidget(self._empty)

        layout.addWidget(self._section("Settings"))
        layout.addWidget(self._settings_panel())
        layout.addWidget(self._section("External programs"))
        layout.addWidget(self._tools_panel())
        layout.addStretch()

        quit_row = QHBoxLayout()
        version = QLabel(f"FileX {self._version()}")
        version.setObjectName("Subtle")
        quit_button = QPushButton("Quit FileX")
        quit_button.clicked.connect(self.quit_requested)
        quit_row.addWidget(version)
        quit_row.addStretch()
        quit_row.addWidget(quit_button)
        layout.addLayout(quit_row)

        self._icons = QFileIconProvider()
        for path in self._stored_recent():
            self._add_recent(path, store=False)
        self._update_empty()

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("Section")
        return label

    @staticmethod
    def _version() -> str:
        try:
            from importlib.metadata import version

            return version("filex")
        except Exception:
            return ""

    def set_running(self, count: int) -> None:
        """The Progress button says how many jobs are running, in the accent when any are."""
        self.progress_button.setText(f"Progress · {count} running" if count else "Progress")
        self.progress_button.setObjectName("Primary" if count else "")
        self.progress_button.style().unpolish(self.progress_button)
        self.progress_button.style().polish(self.progress_button)

    # --- settings -------------------------------------------------------------------

    def _settings_panel(self) -> QWidget:
        panel = QWidget()
        grid = QVBoxLayout(panel)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        self.ctrl_drag = QCheckBox("Open the wheel when I hold Ctrl while dragging a file")
        self.ctrl_drag.setChecked(self.settings.value("ctrl_drag", True, bool))
        self.ctrl_drag.toggled.connect(lambda on: self._store("ctrl_drag", on))
        self.autostart = QCheckBox("Start FileX with Windows (it waits in the tray)")
        self.autostart.setChecked(shell.autostart_enabled())
        self.autostart.toggled.connect(self._set_autostart)
        grid.addWidget(self.ctrl_drag)
        grid.addWidget(self.autostart)

        row = QHBoxLayout()
        row.addWidget(QLabel("Save results"))
        self.output_mode = QComboBox()
        self.output_mode.addItems(["Next to the original file", "In a folder I choose…"])
        folder = self.settings.value("output_folder", "", str)
        self.output_mode.setCurrentIndex(1 if folder else 0)
        self.output_mode.activated.connect(self._output_mode_changed)
        self.folder_label = QLabel(folder)
        self.folder_label.setObjectName("Subtle")
        row.addWidget(self.output_mode)
        row.addWidget(self.folder_label, 1)
        grid.addLayout(row)
        feedback = QPushButton("Report a bug / Share feedback")
        feedback.setObjectName("FeedbackButton")
        feedback.clicked.connect(self._open_feedback)
        grid.addWidget(feedback)
        return panel

    def _open_feedback(self) -> None:
        FeedbackDialog(self._version(), self.settings, self).exec()

    def _tools_panel(self) -> QWidget:
        from ..services.favicon_tools import resolve_imagemagick_path
        from ..services.upscale import resolve_realesrgan
        from ..services.libreoffice_tools import resolve_libreoffice_path
        from ..services.ocr import resolve_tesseract_path
        from ..services.video_tools import resolve_ffmpeg_path

        def office() -> str | None:
            if catalog.has_office("Word") and not resolve_libreoffice_path():
                return "Microsoft Office (used for Word, Excel and PowerPoint to PDF)"
            return None

        panel = QWidget()
        layout = QGridLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        rows = [
            ToolRow("ffmpeg", "Video and audio: convert, GIF, MP3, compress, mute", config.FFMPEG_PATH_KEY,
                    resolve_ffmpeg_path),
            ToolRow("Tesseract OCR", "Reading text out of images and scanned PDFs", config.TESSERACT_PATH_KEY,
                    resolve_tesseract_path),
            ToolRow("LibreOffice", "Word, Excel and PowerPoint to PDF when Microsoft Office is not installed",
                    config.LIBREOFFICE_PATH_KEY, resolve_libreoffice_path, extra_found=office),
            ToolRow("ImageMagick", "Magick effects, and contact sheets, strips and GIFs from several images",
                    config.IMAGEMAGICK_PATH_KEY, resolve_imagemagick_path),
            ToolRow("Real-ESRGAN", "AI upscaling of photos and videos (Standard upscaling needs nothing)",
                    config.REALESRGAN_PATH_KEY, resolve_realesrgan),
        ]
        for index, row in enumerate(rows):
            layout.addWidget(row, index, 0)
        return panel

    def _store(self, key: str, value) -> None:
        self.settings.setValue(key, value)
        self.settings_changed.emit()

    def _set_autostart(self, on: bool) -> None:
        try:
            shell.set_autostart(on)
        except OSError:
            self.autostart.blockSignals(True)
            self.autostart.setChecked(shell.autostart_enabled())
            self.autostart.blockSignals(False)

    def _output_mode_changed(self, index: int) -> None:
        folder = ""
        if index == 1:
            folder = QFileDialog.getExistingDirectory(self, "Save FileX results in",
                                                      self.settings.value("output_folder", "", str))
            if not folder:
                self.output_mode.setCurrentIndex(1 if self.settings.value("output_folder", "", str) else 0)
                return
        self.folder_label.setText(folder)
        self._store("output_folder", folder)

    # --- recent results ------------------------------------------------------------

    def _stored_recent(self) -> list[Path]:
        values = self.settings.value("recent", [], list) or []
        return [Path(value) for value in values if value and Path(value).exists()]

    def add_results(self, outputs: list[Path]) -> None:
        for path in outputs:
            self._add_recent(path)
        self._update_empty()

    def _add_recent(self, path: Path, store: bool = True) -> None:
        for row in range(self.recent.count()):
            if self.recent.item(row).data(Qt.ItemDataRole.UserRole) == str(path):
                self.recent.takeItem(row)
                break
        item = QListWidgetItem(self._icons.icon(QFileInfo(str(path))), f"{path.name}\n{path.parent}")
        item.setData(Qt.ItemDataRole.UserRole, str(path))
        item.setToolTip(f"{path}\nClick to open it. The folder button shows it in File Explorer.")
        self.recent.insertItem(0, item)
        while self.recent.count() > _RECENT_LIMIT:
            self.recent.takeItem(self.recent.count() - 1)
        if store:
            self._store_recent()

    def _store_recent(self) -> None:
        self.settings.setValue("recent", [self.recent.item(r).data(Qt.ItemDataRole.UserRole)
                                          for r in range(self.recent.count())])

    def _forget(self, item: QListWidgetItem) -> None:
        self.recent.takeItem(self.recent.row(item))
        self._store_recent()
        self._update_empty()

    def _update_empty(self) -> None:
        has_items = self.recent.count() > 0
        self.recent.setVisible(has_items)
        self._empty.setVisible(not has_items)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.recent.viewport():
            kind = event.type()
            if kind == QEvent.Type.MouseMove:
                over = self.recent.itemAt(event.position().toPoint()) is not None
                watched.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
                watched.update()  # the folder button lights up under the pointer
            elif kind == QEvent.Type.Leave:
                watched.update()
            elif kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                point = event.position().toPoint()
                item = self.recent.itemAt(point)
                if item is not None:
                    on_button = self._recent_buttons.button_rect(self.recent.visualItemRect(item)).contains(point)
                    self._go_to(item, reveal=on_button)
        return super().eventFilter(watched, event)

    def _go_to(self, item: QListWidgetItem, reveal: bool) -> None:
        """Open a recent result, or show it in Explorer."""
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        key, now = f"{reveal}:{path}", time.monotonic()
        if key == self._last_open[0] and now - self._last_open[1] < QApplication.doubleClickInterval() / 1000:
            return  # the second click of a double-click
        self._last_open = (key, now)
        if not path.exists():
            self._forget(item)  # moved or deleted since
            return
        if reveal:
            shell.reveal(path)
        else:
            shell.open_path(path)

    def _recent_menu(self, point: QPoint) -> None:
        item = self.recent.itemAt(point)
        if item is None:
            return
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        menu = QMenu(self)
        menu.addAction("Open", lambda: shell.open_path(path))
        menu.addAction("Show in folder", lambda: shell.reveal(path))
        menu.addSeparator()
        menu.addAction("Remove from this list", lambda: self._forget(item))
        menu.exec(self.recent.mapToGlobal(point))

    # --- closing -----------------------------------------------------------------

    def closeEvent(self, event) -> None:
        """Closing hides the window; FileX keeps waiting in the tray for Ctrl-drags."""
        if self.tray_available:
            event.ignore()
            self.hide()
        else:
            event.accept()
            self.quit_requested.emit()

    def bring_forward(self) -> None:
        shell.bring_to_front(self)
