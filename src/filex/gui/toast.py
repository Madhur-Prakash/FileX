"""Notification cards in the corner of the screen: progress, result, Open / Show in folder."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from . import shell, theme

_WIDTH = 360
_MARGIN = 16
_LINGER_MS = 4000  # how long a finished card stays; pointing at it keeps it open
_ZWSP = "​"  # an invisible chance to break a line


def _breakable(text: str) -> str:
    """Let long file names and paths wrap inside the card: a label only breaks lines at
    spaces, so give long runs a chance after _ . - \\ / and every 24 characters."""
    words = []
    for word in text.split(" "):
        if len(word) > 24:
            word = re.sub(r"([_.\-\\/])", "\\1" + _ZWSP, word)
            word = _ZWSP.join(_ZWSP.join(piece[i:i + 24] for i in range(0, len(piece), 24))
                              for piece in word.split(_ZWSP))
        words.append(word)
    return " ".join(words)


class _CloseButton(QPushButton):
    """The × in the card's corner, drawn rather than a font glyph: the app's button style
    (padding, font) left a glyph no room and it showed blank."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(26, 26)
        self.setToolTip("Close")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QPushButton { border: none; background: transparent; padding: 0; }")

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            circle = QPainterPath()
            circle.addEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
            painter.fillPath(circle, theme.HOVER)
        pen = QPen(theme.TEXT if self.underMouse() else theme.TEXT_SOFT, 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        c, r = self.width() / 2, 4.5
        painter.drawLine(QPointF(c - r, c - r), QPointF(c + r, c + r))
        painter.drawLine(QPointF(c - r, c + r), QPointF(c + r, c - r))


class Toast(QWidget):
    """One card. Starts as 'working', then becomes 'done' or 'failed'. Closing it while the
    job runs only hides it: the job goes on, and the Progress window shows it."""

    dismissed = Signal()

    def __init__(self, stack: "ToastStack", title: str) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFixedWidth(_WIDTH)
        self._stack = stack
        self._state = "working"
        self._outputs: list[Path] = []

        self._badge = QLabel("\ue895")  # sync
        self._badge.setFont(theme.icon_font(13))
        self._badge.setFixedWidth(26)
        self._title = QLabel(_breakable(title))
        self._title.setFont(theme.text_font(10, QFont.Weight.DemiBold))
        self._title.setWordWrap(True)
        close = _CloseButton()
        close.setToolTip("Hide this card. The job keeps running: see it in Progress.")
        close.clicked.connect(self.dismiss)
        self._close = close
        self._message = QLabel()
        self._message.setObjectName("Subtle")
        self._message.setWordWrap(True)
        self._message.hide()
        self._progress = QProgressBar()
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(6)
        self._progress.setRange(0, 0)
        self._open = QPushButton("Open")
        self._open.setObjectName("Primary")
        self._open.clicked.connect(lambda: self._outputs and shell.open_path(self._outputs[0]))
        self._reveal = QPushButton("Show in folder")
        self._reveal.clicked.connect(lambda: self._outputs and shell.reveal(self._outputs[0]))
        self._details = QPushButton("Details")
        self._details.hide()
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self._details)
        buttons.addWidget(self._reveal)
        buttons.addWidget(self._open)
        self._buttons = QWidget()
        self._buttons.setLayout(buttons)
        buttons.setContentsMargins(0, 4, 0, 0)
        self._buttons.hide()
        # while working: open the Progress window, stop the job, or skip the file it is on
        self._page = QPushButton("Show progress")
        self._page.setObjectName("Link")
        self._page.setCursor(Qt.CursorShape.PointingHandCursor)
        self._page.setToolTip("Every job, running and finished, in one window")
        self._page.hide()
        self._skip = QPushButton("Skip file")
        self._skip.hide()
        self._stop = QPushButton("Cancel")
        self._stop.hide()
        controls = QHBoxLayout()
        controls.addWidget(self._page)
        controls.addStretch()
        controls.addWidget(self._skip)
        controls.addWidget(self._stop)
        controls.setContentsMargins(0, 2, 0, 0)
        self._controls = QWidget()
        self._controls.setLayout(controls)
        self._controls.hide()

        header = QHBoxLayout()
        header.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignTop)
        header.addWidget(self._title, 1)
        header.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 14, 14)
        layout.setSpacing(6)
        layout.addLayout(header)
        layout.addWidget(self._message)
        layout.addWidget(self._progress)
        layout.addWidget(self._controls)
        layout.addWidget(self._buttons)

        self._linger = QTimer(self, singleShot=True, interval=_LINGER_MS, timeout=self.dismiss)
        self.slide = QPropertyAnimation(self, b"pos", self)
        self.slide.setDuration(220)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)

    # --- state ----------------------------------------------------------------

    def set_progress(self, done: int, total: int) -> None:
        if total > 0:
            self._progress.setRange(0, 1000)
            self._progress.setValue(min(1000, done * 1000 // total))

    def set_status(self, text: str) -> None:
        """What the job is doing right now (which file, which pass)."""
        if self._state != "working":
            return
        shown = self._message.isVisible()
        self._message.setText(_breakable(text))
        if not shown:
            self._message.show()
            self._relayout()

    def allow_cancel(self, cancel, skip=None) -> None:
        """Offer Cancel (and Skip file, for a batch) while the job runs."""
        self._stop.clicked.connect(cancel)
        self._stop.show()
        if skip is not None:
            self._skip.clicked.connect(skip)
            self._skip.show()
        self._controls.show()
        self._relayout()

    def allow_progress_page(self, show) -> None:
        """A link to the Progress window while the job runs."""
        self._page.clicked.connect(show)
        self._page.show()
        if self._state == "working":
            self._controls.show()
            self._relayout()

    def show_cancelling(self) -> None:
        self._stop.setEnabled(False)
        self._stop.setText("Cancelling…")
        self._skip.setEnabled(False)

    def _finished(self) -> None:
        """Out of the working state: no more Cancel or Progress link, and × now closes."""
        self._controls.hide()
        self._close.setToolTip("Close")

    def set_details(self, show) -> None:
        """A Details button that opens the full results."""
        self._details.clicked.connect(show)
        self._details.show()

    def succeed(self, message: str, outputs: list[Path]) -> None:
        self._state = "done"
        self._finished()
        self._outputs = [p for p in outputs if p.exists()]
        self._badge.setText("\ue73e")  # check
        self._badge.setStyleSheet(f"color: {theme.SUCCESS.name()};")
        self._title.setText(_breakable(message))
        self._progress.hide()
        if self._outputs:
            names = ", ".join(p.name for p in self._outputs[:3]) + (" …" if len(self._outputs) > 3 else "")
            self._message.setText(_breakable(f"{names}\nin {self._outputs[0].parent}"))
            self._message.show()
            self._open.setText("Open folder" if self._outputs[0].is_dir() or len(self._outputs) > 1 else "Open")
            if len(self._outputs) > 1:
                self._open.clicked.disconnect()
                self._open.clicked.connect(lambda: shell.open_path(self._outputs[0].parent))
            self._buttons.show()
        elif not self._details.isHidden():
            self._open.hide()
            self._reveal.hide()
            self._buttons.show()
        self._relayout()
        self._linger.start()

    def fail(self, message: str) -> None:
        self._state = "failed"
        self._finished()
        self._badge.setText("\ue783")  # error
        self._badge.setStyleSheet(f"color: {theme.DANGER.name()};")
        self._title.setText("That didn't work")
        self._message.setText(_breakable(message))
        self._message.show()
        if not self._details.isHidden():
            self._open.hide()
            self._reveal.hide()
            self._buttons.show()
        self._progress.hide()
        self._relayout()

    def note(self, title: str, message: str = "") -> None:
        self._state = "done"
        self._finished()
        self._badge.setText("\ue946")
        self._title.setText(_breakable(title))
        if message:
            self._message.setText(_breakable(message))
            self._message.show()
        else:
            self._message.hide()  # it held the job's status line
        if not self._details.isHidden():  # nothing to open, but the details are worth a look
            self._open.hide()
            self._reveal.hide()
            self._buttons.show()
        self._progress.hide()
        self._relayout()
        self._linger.start()

    def dismiss(self) -> None:
        self._stack.remove(self)
        self.dismissed.emit()
        self.close()

    def fit(self) -> None:
        """Take exactly the height the content needs at the card's fixed width. Wrapped
        text only knows its height once the width is known, which adjustSize misses: the
        card then grew after it was placed and slid down behind the taskbar."""
        layout = self.layout()
        layout.activate()
        if layout.hasHeightForWidth():
            height = layout.totalHeightForWidth(_WIDTH)
        else:
            height = layout.totalSizeHint().height()
        self.resize(_WIDTH, max(height, layout.totalMinimumSize().height()))

    def _relayout(self) -> None:
        self.fit()
        self._stack.arrange()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._stack.arrange()  # keep the bottom edge above the taskbar whatever the height

    # --- behaviour --------------------------------------------------------------

    def enterEvent(self, event) -> None:
        self._linger.stop()

    def leaveEvent(self, event) -> None:
        if self._state == "done":
            self._linger.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        for spread in range(4, 0, -1):  # soft shadow
            shadow = QPainterPath()
            shadow.addRoundedRect(rect.adjusted(-spread, -spread + 2, spread, spread + 2), 14 + spread, 14 + spread)
            painter.fillPath(shadow, QColor(0, 0, 0, 22))
        card = QPainterPath()
        card.addRoundedRect(rect, 14, 14)
        painter.fillPath(card, theme.SURFACE)
        painter.setPen(theme.BORDER_STRONG)
        painter.drawPath(card)


class ToastStack:
    """Keeps the cards stacked up from the bottom-right corner of the screen."""

    def __init__(self) -> None:
        self._toasts: list[Toast] = []

    def start(self, title: str) -> Toast:
        toast = Toast(self, title)
        self._toasts.append(toast)
        toast.fit()
        self.arrange(new=toast)
        toast.show()
        return toast

    def info(self, title: str, message: str = "") -> Toast:
        toast = self.start(title)
        toast.note(title, message)
        return toast

    def remove(self, toast: Toast) -> None:
        if toast in self._toasts:
            self._toasts.remove(toast)
            self.arrange()

    def arrange(self, new: Toast | None = None) -> None:
        """Stack the cards up from the bottom-right corner of the work area, the part of
        the screen the taskbar does not cover."""
        screen = QGuiApplication.primaryScreen().availableGeometry()
        bottom = screen.bottom() - _MARGIN
        for toast in reversed(self._toasts):
            y = max(screen.top() + _MARGIN, bottom - toast.height())
            target = QPoint(screen.right() - toast.width() - _MARGIN + 4, y)
            slide = toast.slide
            if toast is new:
                toast.move(target + QPoint(0, 24))
                slide.setEndValue(target)
                slide.start()
            elif slide.state() == QPropertyAnimation.State.Running:
                slide.setEndValue(target)  # still sliding in: land on the new spot
            else:
                toast.move(target)
            bottom = target.y() + 6
