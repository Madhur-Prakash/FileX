"""The radial wheel: options for the file arranged in a ring around it.

It waits, invisible, under a Ctrl-drag and shows itself once files are dragged into it,
centred on the file. Moving outward highlights an option, dropping runs it, and moving
back into the hub flips between the Convert and Tools rings.
"""

from __future__ import annotations

import ctypes
import math
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer,
                            Signal, Property)
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QGuiApplication, QLinearGradient,
                           QPainter, QPainterPath, QPen, QRadialGradient)
from PySide6.QtWidgets import QWidget

from . import theme
from .catalog import CONVERT, Action, actions_for, describe_selection, rings

OUTER = 172          # outer radius of the option ring
INNER = 80           # inner radius of the option ring
HUB = 66             # radius of the centre hub
GLASS = OUTER + 12   # frosted disc behind everything
SIZE = 2 * (GLASS + 22)
_GAP_DEGREES = 2.4
# The whole window is filled at alpha 1/255: invisible, yet still something Windows will
# drop onto. Pixels whose alpha is zero let the mouse, and drags, fall through to the
# window underneath. Fades are painted rather than done with the window's opacity, which
# Windows mixes badly with per-pixel alpha (black bands while dragging).
_HIT_FILL = QColor(255, 255, 255, 1)
_RING_NAMES = {CONVERT: "Convert", "tools": "Tools"}
# Windows draws a picture of the dragged file, with "+ Copy", in a window of its own next
# to the pointer. Over the wheel it would cover the options (the hub already shows the
# file), so while the drag is over the wheel that window gets an empty visible area.
_DRAG_WINDOW_FORMAT = 'application/x-qt-windows-mime;value="DragWindow"'
_DRAG_WINDOW_CLASS = "SysDragImage"

if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32")
    _gdi32 = ctypes.WinDLL("gdi32")
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    _gdi32.CreateRectRgn.restype = wintypes.HRGN
    _gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]


def _lerp(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(*(round(getattr(a, c)() + (getattr(b, c)() - getattr(a, c)()) * t)
                    for c in ("red", "green", "blue", "alpha")))


def _drag_image_window(event) -> int | None:
    """The window Windows shows the dragged file's picture in, if this drag has one."""
    if sys.platform != "win32":
        return None
    raw = bytes(event.mimeData().data(_DRAG_WINDOW_FORMAT))
    if len(raw) < 4:
        return None
    hwnd = int.from_bytes(raw[:4], "little")
    name = ctypes.create_unicode_buffer(32)
    _user32.GetClassNameW(hwnd, name, len(name))
    return hwnd if name.value == _DRAG_WINDOW_CLASS else None


def _nothing_on_offer(paths: list[Path]) -> str:
    """What the hub says when FileX has no options for what was dragged in."""
    suffixes = {path.suffix.lower() for path in paths}
    if len(suffixes) == 1 and "" not in suffixes:
        return f"No options for\n{suffixes.pop()} files yet"
    return "No options for\nthis file yet" if len(paths) == 1 else "No options for\nthese files yet"


_MEASURE_SECONDS = 0.12  # how long a dragged folder may be measured before the wheel shows


def _measure(paths: list[Path]) -> tuple[int, int, bool]:
    """``(bytes, files, complete)`` for what was dragged, folders walked. Measuring stops
    after a moment, so a huge folder never holds the wheel back; ``complete`` says whether
    everything was counted."""
    deadline = time.monotonic() + _MEASURE_SECONDS
    size = files = 0
    for path in paths:
        if not path.is_dir():
            size += path.stat().st_size
            files += 1
            continue
        for folder, _, names in os.walk(path):
            for name in names:
                try:
                    size += os.stat(os.path.join(folder, name)).st_size
                except OSError:
                    continue
                files += 1
                if files % 200 == 0 and time.monotonic() > deadline:
                    return size, files, False
            if time.monotonic() > deadline:
                return size, files, False
    return size, files, True


def _human_size(paths: list[Path]) -> str:
    """``1.4 MB`` for files; ``128 files · 1.4 MB`` when a folder was dragged."""
    size, files, complete = _measure(paths)
    text = ""
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            text = f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            break
        size /= 1024
    if not any(path.is_dir() for path in paths):
        return text
    if not complete:
        return f"{files:,}+ files"
    return f"{files:,} file{'' if files == 1 else 's'} · {text}"


class RadialWheel(QWidget):
    """Paints the wheel and works out which option is under the pointer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(SIZE, SIZE)
        self.paths: list[Path] = []
        self.armed = False  # waiting, invisibly, for files
        self._rings: list[list[Action]] = []
        self._ring = 0
        self._hover: int | None = None
        self._in_hub = True
        self._left_hub = False
        self._message = ""
        self._glow: dict[int, float] = {}
        self._opening = 0.0
        self._presence = 1.0  # fades the whole wheel out
        self._turn = 0.0  # 0..1 while the rings swap
        self._size_text = ""

        self._animator = QTimer(self, interval=16, timeout=self._animate)
        self._open_animation = QPropertyAnimation(self, b"opening", self)
        self._open_animation.setDuration(260)
        self._open_animation.setEasingCurve(QEasingCurve.Type.OutBack)
        self._turn_animation = QPropertyAnimation(self, b"turn", self)
        self._turn_animation.setDuration(280)
        self._turn_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    # --- animated properties -----------------------------------------------------

    def _get_opening(self) -> float:
        return self._opening

    def _set_opening(self, value: float) -> None:
        self._opening = value
        self.update()

    opening = Property(float, _get_opening, _set_opening)

    def _get_presence(self) -> float:
        return self._presence

    def _set_presence(self, value: float) -> None:
        self._presence = value
        self.update()

    presence = Property(float, _get_presence, _set_presence)

    def _get_turn(self) -> float:
        return self._turn

    def _set_turn(self, value: float) -> None:
        self._turn = value
        self.update()

    turn = Property(float, _get_turn, _set_turn)

    # --- content --------------------------------------------------------------------

    def show_files(self, paths: list[Path]) -> None:
        self.paths = list(paths)
        self._rings = rings(actions_for(self.paths))
        self._ring = 0
        self._hover = None
        self._glow.clear()
        self._message = "" if self._rings else _nothing_on_offer(self.paths)
        try:
            self._size_text = _human_size(self.paths)
        except OSError:
            self._size_text = ""
        self.update()

    def show_idle(self, message: str) -> None:
        self.paths = []
        self._rings = []
        self._hover = None
        self._message = message
        self._size_text = ""
        self.update()

    def pop_open(self) -> None:
        self._in_hub = True
        self._left_hub = False
        self._open_animation.stop()
        self._open_animation.setStartValue(0.0)
        self._open_animation.setEndValue(1.0)
        self._open_animation.start()
        self._animator.start()

    def switch_ring(self) -> None:
        if len(self._rings) < 2:
            return
        self._ring = (self._ring + 1) % len(self._rings)
        self._hover = None
        self._glow.clear()
        self._turn_animation.stop()
        self._turn_animation.setStartValue(0.0)
        self._turn_animation.setEndValue(1.0)
        self._turn_animation.start()

    @property
    def actions(self) -> list[Action]:
        return self._rings[self._ring] if self._rings else []

    # --- geometry -------------------------------------------------------------------

    def _centre(self) -> QPointF:
        return QPointF(self.width() / 2, self.height() / 2)

    def _segment_at(self, pos: QPointF) -> int | None:
        actions = self.actions
        if not actions:
            return None
        delta = pos - self._centre()
        distance = math.hypot(delta.x(), delta.y())
        if distance < INNER - 6 or distance > GLASS + 18:
            return None
        # 0 degrees at the top, growing clockwise.
        angle = (math.degrees(math.atan2(delta.y(), delta.x())) + 90) % 360
        span = 360 / len(actions)
        return int(((angle + span / 2) % 360) // span)

    def action_at(self, pos: QPointF) -> Action | None:
        index = self._segment_at(pos)
        return self.actions[index] if index is not None else None

    def point(self, pos: QPointF | None) -> None:
        """Track the pointer (mouse or drag) to highlight options and flip rings."""
        if pos is None:
            self._hover = None
            self.update()
            return
        delta = pos - self._centre()
        in_hub = math.hypot(delta.x(), delta.y()) < HUB + 4
        if in_hub and not self._in_hub and self._left_hub:
            self.switch_ring()
        if not in_hub:
            self._left_hub = True
        self._in_hub = in_hub
        hover = self._segment_at(pos)
        if hover != self._hover:
            self._hover = hover
            self._animator.start()
        self.update()

    # --- painting -------------------------------------------------------------------

    def _animate(self) -> None:
        busy = False
        for index in range(len(self.actions)):
            target = 1.0 if index == self._hover else 0.0
            current = self._glow.get(index, 0.0)
            if abs(target - current) > 0.01:
                self._glow[index] = current + (target - current) * 0.28
                busy = True
            else:
                self._glow[index] = target
        if not busy and self._open_animation.state() != QPropertyAnimation.State.Running:
            self._animator.stop()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), _HIT_FILL)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self.armed or self._presence <= 0:
            painter.end()
            return
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)

        centre = self._centre()
        scale = 0.72 + 0.28 * self._opening
        painter.translate(centre)
        painter.scale(scale, scale)
        painter.setOpacity(max(0.0, min(1.0, self._opening * 1.4)) * self._presence)

        self._paint_glass(painter)
        if self.actions:
            painter.save()
            if self._turn_animation.state() == QPropertyAnimation.State.Running:  # the rings swapping
                painter.rotate(-18 * (1 - self._turn))
                painter.setOpacity(painter.opacity() * (0.35 + 0.65 * self._turn))
            for index, action in enumerate(self.actions):
                self._paint_segment(painter, index, action)
            painter.restore()
        else:
            self._paint_empty_ring(painter)
        self._paint_hub(painter)
        painter.end()

    def _paint_glass(self, painter: QPainter) -> None:
        for spread in range(18, 0, -3):  # soft shadow
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 16))
            painter.drawEllipse(QPointF(0, 6), GLASS + spread, GLASS + spread)
        glass = QRadialGradient(QPointF(0, -GLASS * 0.35), GLASS * 1.5)
        glass.setColorAt(0, theme.GLASS[0])
        glass.setColorAt(1, theme.GLASS[1])
        painter.setBrush(glass)
        painter.setPen(QPen(QColor(28, 25, 23, 26), 1.2))
        painter.drawEllipse(QPointF(0, 0), GLASS, GLASS)

    def _sector(self, index: int, count: int, inset: float = 0.0) -> QPainterPath:
        span = 360 / count
        start = -90 - span / 2 + index * span + _GAP_DEGREES / 2
        sweep = span - _GAP_DEGREES
        outer, inner = OUTER - inset, INNER + inset
        path = QPainterPath()
        # Qt angles run counter-clockwise from 3 o'clock, so negate.
        path.arcMoveTo(QRectF(-outer, -outer, 2 * outer, 2 * outer), -start)
        path.arcTo(QRectF(-outer, -outer, 2 * outer, 2 * outer), -start, -sweep)
        path.arcTo(QRectF(-inner, -inner, 2 * inner, 2 * inner), -(start + sweep), sweep)
        path.closeSubpath()
        return path

    def _paint_segment(self, painter: QPainter, index: int, action: Action) -> None:
        count = len(self.actions)
        glow = self._glow.get(index, 0.0) if action.available else 0.0
        path = self._sector(index, count, inset=4)
        if action.available:
            base = theme.SEGMENT
            brush: QBrush | QColor = base
            if glow > 0.02:  # lit from the hub outward, raspberry into coral
                gradient = QRadialGradient(QPointF(0, 0), OUTER)
                gradient.setColorAt(INNER / OUTER, _lerp(base, theme.ACCENT, glow))
                gradient.setColorAt(1, _lerp(base, theme.ACCENT_SOFT, glow))
                brush = QBrush(gradient)
        else:
            brush = theme.SEGMENT_DISABLED
        # Fill, then stroke with a round join in the same brush: rounded corners.
        painter.setPen(QPen(QBrush(brush), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(brush)
        painter.drawPath(path)

        span = 360 / count
        middle = math.radians(-90 + index * span)
        radius = (OUTER + INNER) / 2 + glow * 4
        anchor = QPointF(math.cos(middle) * radius, math.sin(middle) * radius)
        colour = _lerp(theme.TEXT, theme.ON_ACCENT, glow) if action.available else theme.TEXT_FAINT
        if action.glyph:  # a tool: its icon in the accent, its name in plain text
            painter.setPen(_lerp(theme.ACCENT, theme.ON_ACCENT, glow) if action.available else theme.TEXT_FAINT)
            painter.setFont(theme.icon_font(13))
            painter.drawText(QRectF(anchor.x() - 30, anchor.y() - 24, 60, 22), Qt.AlignmentFlag.AlignCenter, action.glyph)
            painter.setPen(colour)
            font = theme.text_font(6.6, QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(QRectF(anchor.x() - 44, anchor.y() + 1, 88, 18), Qt.AlignmentFlag.AlignCenter, action.label)
        else:
            painter.setPen(colour)
            size = 10.5 if len(action.label) <= 4 else 9
            painter.setFont(theme.text_font(size + glow, QFont.Weight.Bold))
            painter.drawText(QRectF(anchor.x() - 44, anchor.y() - 14, 88, 28), Qt.AlignmentFlag.AlignCenter, action.label)

    def _paint_empty_ring(self, painter: QPainter) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor(107, 99, 91, 90), 2, Qt.PenStyle.DashLine)
        pen.setDashPattern([3, 5])
        painter.setPen(pen)
        painter.drawEllipse(QPointF(0, 0), (OUTER + INNER) / 2, (OUTER + INNER) / 2)

    def _paint_hub(self, painter: QPainter) -> None:
        hub = QRadialGradient(QPointF(0, -HUB * 0.5), HUB * 1.5)
        hub.setColorAt(0, theme.SURFACE)
        hub.setColorAt(1, QColor("#f1ece6"))
        ring = QLinearGradient(QPointF(0, -HUB), QPointF(0, HUB))  # the rim, rose at the top to raspberry
        ring.setColorAt(0, QColor("#fb7185"))
        ring.setColorAt(1, theme.ACCENT)
        painter.setBrush(hub)
        painter.setPen(QPen(QBrush(ring), 2.2))
        painter.drawEllipse(QPointF(0, 0), HUB, HUB)
        box = QRectF(-HUB + 10, -HUB + 12, 2 * HUB - 20, 2 * HUB - 24)

        hovered = self.actions[self._hover] if self._hover is not None and self._hover < len(self.actions) else None
        if hovered is not None:
            painter.setPen(theme.TEXT)
            painter.setFont(theme.text_font(9.5, QFont.Weight.Bold))
            title = hovered.label if hovered.ring != CONVERT else f"TO {hovered.label}"
            painter.drawText(QRectF(box.left(), box.top() + 6, box.width(), 22), Qt.AlignmentFlag.AlignCenter, title)
            painter.setPen(theme.TEXT_SOFT)
            painter.setFont(theme.text_font(7))
            hint = hovered.hint if hovered.available else hovered.reason
            painter.drawText(QRectF(box.left(), box.top() + 30, box.width(), box.height() - 34),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, hint)
            return

        if not self.paths:
            painter.setPen(theme.TEXT)
            painter.setFont(theme.icon_font(18))
            painter.drawText(QRectF(box.left(), box.top() + 2, box.width(), 30), Qt.AlignmentFlag.AlignCenter, "\ue8b5")
            painter.setFont(theme.text_font(8, QFont.Weight.DemiBold))
            painter.drawText(QRectF(box.left(), box.top() + 34, box.width(), box.height() - 34),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                             self._message)
            return

        self._paint_file_badge(painter, QPointF(0, -26))
        painter.setPen(theme.TEXT)
        painter.setFont(theme.text_font(7.6, QFont.Weight.DemiBold))
        name = QFontMetricsF(painter.font()).elidedText(describe_selection(self.paths), Qt.TextElideMode.ElideMiddle,
                                                        box.width() - 4)
        painter.drawText(QRectF(box.left(), 0, box.width(), 16), Qt.AlignmentFlag.AlignCenter, name)
        painter.setPen(theme.TEXT_SOFT)
        if self._message:  # nothing on offer: say so, wrapped inside the hub
            painter.setFont(theme.text_font(7))
            painter.drawText(QRectF(box.left() + 6, 16, box.width() - 12, 28),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                             self._message)
        else:
            painter.setFont(theme.text_font(7.2))
            painter.drawText(QRectF(box.left(), 15, box.width(), 14), Qt.AlignmentFlag.AlignCenter, self._size_text)
        if len(self._rings) > 1:
            self._paint_ring_dots(painter)

    def _paint_folder_badge(self, painter: QPainter, at: QPointF) -> None:
        """A folder, for when folders were dragged: a tab at the back, the front in the accent."""
        w, h = 30.0, 22.0
        x, y = at.x() - w / 2, at.y() - h / 2 - 1
        back = QPainterPath()
        back.addRoundedRect(QRectF(x, y, w * 0.46, 8), 2.5, 2.5)
        back.addRoundedRect(QRectF(x, y + 3.5, w, h - 3.5), 3, 3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.ACCENT_DEEP)
        painter.drawPath(back.simplified())
        front = QRectF(x, y + 7, w, h - 7)
        fill = QLinearGradient(front.topLeft(), front.bottomRight())
        fill.setColorAt(0, theme.ACCENT)
        fill.setColorAt(1, theme.ACCENT_SOFT)
        painter.setBrush(fill)
        painter.drawRoundedRect(front, 3, 3)
        if len(self.paths) > 1:  # how many folders
            painter.setPen(theme.ON_ACCENT)
            painter.setFont(theme.text_font(6.4, QFont.Weight.Bold))
            painter.drawText(front, Qt.AlignmentFlag.AlignCenter, str(len(self.paths)))

    def _paint_file_badge(self, painter: QPainter, at: QPointF) -> None:
        if self.paths and all(path.is_dir() for path in self.paths):
            self._paint_folder_badge(painter, at)
            return
        w, h, fold = 22.0, 28.0, 7.0
        x, y = at.x() - w / 2, at.y() - h / 2
        page = QPainterPath(QPointF(x, y))
        page.lineTo(x + w - fold, y)
        page.lineTo(x + w, y + fold)
        page.lineTo(x + w, y + h)
        page.lineTo(x, y + h)
        page.closeSubpath()
        painter.setPen(QPen(theme.BORDER_STRONG, 1))
        painter.setBrush(theme.SURFACE)
        painter.drawPath(page)
        corner = QPainterPath(QPointF(x + w - fold, y))
        corner.lineTo(x + w - fold, y + fold)
        corner.lineTo(x + w, y + fold)
        corner.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.PAPER)
        painter.drawPath(corner)
        mixed = len({p.suffix.lower() for p in self.paths}) > 1 or any(p.is_dir() for p in self.paths)
        suffix = "•••" if mixed else self.paths[0].suffix.lstrip(".").upper()[:4]
        badge = QRectF(x - 6, y + h - 13, w + 12, 11)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.ACCENT)
        painter.drawRoundedRect(badge, 3, 3)
        painter.setPen(theme.ON_ACCENT)
        painter.setFont(theme.text_font(5.6, QFont.Weight.Bold))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, suffix or "FILE")

    def _paint_ring_dots(self, painter: QPainter) -> None:
        names = [_RING_NAMES[ring[0].ring] for ring in self._rings]
        painter.setFont(theme.text_font(6.4, QFont.Weight.DemiBold))
        metrics = QFontMetricsF(painter.font())
        widths = [metrics.horizontalAdvance(name) + 12 for name in names]
        x = -sum(widths) / 2
        for index, (name, width) in enumerate(zip(names, widths)):
            active = index == self._ring
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.ACCENT if active else theme.RAISED)
            painter.drawRoundedRect(QRectF(x + 1, 34, width - 2, 14), 7, 7)
            painter.setPen(theme.ON_ACCENT if active else theme.TEXT_SOFT)
            painter.drawText(QRectF(x + 1, 34, width - 2, 14), Qt.AlignmentFlag.AlignCenter, name)
            x += width


class WheelWindow(QWidget):
    """The floating, always-on-top window the wheel lives in.

    ``arm`` puts it, invisible, under the pointer when a Ctrl-drag starts. If the drag
    carries files it shows itself and takes the drop; any other drag (text, a selection)
    makes it step aside. The drop is always accepted as a copy, so Explorer never moves
    or deletes the original.
    """

    chosen = Signal(object, list)  # Action, [Path]

    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setFixedSize(SIZE, SIZE)
        self.wheel = RadialWheel(self)
        self.revealed = False
        self._fade = QPropertyAnimation(self.wheel, b"presence", self)
        self._fade.setDuration(150)
        self._fade.finished.connect(self._fade_done)
        self._closing = False
        self._hidden_drag_image: int | None = None
        self.winId()  # create the native window now, so it is a drop target the moment it shows

    @property
    def active(self) -> bool:
        return self.isVisible() and not self._closing

    def arm(self, at: QPoint) -> None:
        """Wait, invisible, centred on ``at`` for files to be dragged in."""
        screen = QGuiApplication.screenAt(at) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = min(max(at.x() - SIZE // 2, area.left()), area.right() - SIZE)
        y = min(max(at.y() - SIZE // 2, area.top()), area.bottom() - SIZE)
        self.move(x, y)
        self.revealed = False
        self._closing = False
        self._fade.stop()
        self.wheel.show_idle("")
        self.wheel.armed = True
        self.wheel.repaint()
        self.show()
        self.raise_()

    def _reveal(self, paths: list[Path]) -> None:
        self.revealed = True
        self.wheel.armed = False
        self._fade.stop()
        self.wheel.presence = 1.0
        self.wheel.show_files(paths)
        self.wheel.pop_open()

    def disarm(self) -> None:
        """Go away: fade out if the wheel was showing, vanish at once if it never did."""
        self._restore_drag_image()
        if not self.isVisible() or self._closing:
            return
        if not self.revealed:
            self.hide()
            return
        self._closing = True
        self._fade.stop()
        self._fade.setStartValue(self.wheel.presence)
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _fade_done(self) -> None:
        if self._closing:
            self.hide()
            self._closing = False
            self.wheel.show_idle("")

    # --- drag and drop ----------------------------------------------------------------

    @staticmethod
    def _local_files(event) -> list[Path]:
        mime = event.mimeData()
        if not mime.hasUrls():
            return []
        return [Path(url.toLocalFile()) for url in mime.urls() if url.isLocalFile() and url.toLocalFile()]

    def _accept_copy(self, event) -> None:
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def _hide_drag_image(self, event) -> None:
        hwnd = _drag_image_window(event)
        if hwnd is None or hwnd == self._hidden_drag_image:
            return
        self._restore_drag_image()
        empty = _gdi32.CreateRectRgn(0, 0, 0, 0)
        if _user32.SetWindowRgn(hwnd, empty, True):
            self._hidden_drag_image = hwnd
        else:
            _gdi32.DeleteObject(empty)

    def _restore_drag_image(self) -> None:
        """Give the file's picture back, before the drag moves on or ends."""
        if self._hidden_drag_image is not None:
            _user32.SetWindowRgn(self._hidden_drag_image, None, True)
            self._hidden_drag_image = None

    def dragEnterEvent(self, event) -> None:
        paths = [path for path in self._local_files(event) if path.exists()]
        if not paths:
            event.ignore()
            self.hide()  # not a file: step aside for whatever is underneath
            return
        self._accept_copy(event)
        self._hide_drag_image(event)
        if not self.revealed or paths != self.wheel.paths:
            self._reveal(paths)
        self.wheel.point(event.position())

    def dragMoveEvent(self, event) -> None:
        self._accept_copy(event)
        self.wheel.point(event.position())

    def dragLeaveEvent(self, event) -> None:
        self._restore_drag_image()
        self.wheel.point(None)

    def dropEvent(self, event) -> None:
        self._restore_drag_image()
        self._accept_copy(event)
        action = self.wheel.action_at(event.position())
        paths = list(self.wheel.paths)
        self.disarm()
        if action is not None and action.available:
            self.chosen.emit(action, paths)
