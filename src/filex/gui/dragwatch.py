"""Notice a drag made while Ctrl is held, so the wheel can wait under the pointer.

Windows does not announce drags to other programs, so this polls the mouse and keyboard
(no system-wide hooks): the left button held, the pointer moved, and Ctrl down. That is
also true of some drags that carry no file (Ctrl-dragging selected text, say), so the wheel
starts out invisible and only shows itself once files are dragged into it.
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QObject, QTimer, Signal

_POLL_MS = 30
_START_DISTANCE = 6

_VK_LBUTTON, _VK_RBUTTON, _VK_CONTROL = 0x01, 0x02, 0x11
_SM_SWAPBUTTON = 23
_GA_ROOT = 2


class _Win32:
    def __init__(self) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.GetAsyncKeyState = user32.GetAsyncKeyState
        self.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self.GetAsyncKeyState.restype = ctypes.c_short
        self.GetCursorPos = user32.GetCursorPos
        self.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self.WindowFromPoint = user32.WindowFromPoint
        self.WindowFromPoint.argtypes = [wintypes.POINT]
        self.WindowFromPoint.restype = wintypes.HWND
        self.GetAncestor = user32.GetAncestor
        self.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
        self.GetAncestor.restype = wintypes.HWND
        self.GetSystemMetrics = user32.GetSystemMetrics

    def down(self, key: int) -> bool:
        return bool(self.GetAsyncKeyState(key) & 0x8000)

    def cursor(self) -> tuple[int, int]:
        point = wintypes.POINT()
        self.GetCursorPos(ctypes.byref(point))
        return point.x, point.y

    def root_window_at(self, x: int, y: int) -> int:
        hwnd = self.WindowFromPoint(wintypes.POINT(x, y))
        return int(self.GetAncestor(hwnd, _GA_ROOT) or hwnd or 0)


class DragWatcher(QObject):
    """Emits ``started`` once a Ctrl-drag is under way, ``ended`` when the button is released."""

    started = Signal()
    ended = Signal()

    def __init__(self, own_windows, parent: QObject | None = None) -> None:
        """``own_windows()`` returns the native handles of FileX's own windows, to ignore."""
        super().__init__(parent)
        self._own_windows = own_windows
        self._win = _Win32() if sys.platform == "win32" else None
        self._state = "idle"
        self._origin: tuple[int, int] = (0, 0)
        self._from_outside = False
        self._timer = QTimer(self, interval=_POLL_MS, timeout=self._tick)

    @property
    def supported(self) -> bool:
        return self._win is not None

    def start(self) -> None:
        if self._win is not None:
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        if self._state == "active":
            self.ended.emit()
        self._state = "idle"

    def _button(self) -> int:
        return _VK_RBUTTON if self._win.GetSystemMetrics(_SM_SWAPBUTTON) else _VK_LBUTTON

    def _tick(self) -> None:
        win = self._win
        pressed = win.down(self._button())
        if self._state == "idle":
            if pressed:
                self._origin = win.cursor()
                self._from_outside = win.root_window_at(*self._origin) not in self._own_windows()
                self._state = "pressed"
        elif self._state == "pressed":
            if not pressed:
                self._state = "idle"
                return
            x, y = win.cursor()
            moved = abs(x - self._origin[0]) + abs(y - self._origin[1]) >= _START_DISTANCE
            if moved and self._from_outside and win.down(_VK_CONTROL):
                self._state = "active"
                self.started.emit()
        elif self._state == "active" and not pressed:
            self._state = "idle"
            self.ended.emit()
