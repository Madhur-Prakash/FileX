"""Windows shell helpers: open or reveal files, and starting FileX with Windows."""

from __future__ import annotations

import ctypes
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE = "FileX"


def open_path(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def reveal(path: Path) -> None:
    """Open the folder in Explorer with the file selected."""
    if sys.platform == "win32" and path.exists() and not path.is_dir():
        if not _select_in_explorer(path):
            # Explorer reads its own command line: only the path may be quoted. Passed as a
            # list, "/select,<path with spaces>" gets quoted whole and opens Documents instead.
            subprocess.Popen(f'explorer /select,"{path.absolute()}"')
    else:
        open_path(path if path.is_dir() else path.parent)


def _select_in_explorer(path: Path) -> bool:
    """Have the shell open the file's folder with the file selected (reusing a window
    already showing that folder). Any name works, spaces and commas included."""
    shell32, ole32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    shell32.SHParseDisplayName.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                                           ctypes.c_ulong, ctypes.c_void_p]
    shell32.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_ulong]
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    item = ctypes.c_void_p()
    if shell32.SHParseDisplayName(str(path.absolute()), None, ctypes.byref(item), 0, None) != 0:
        return False
    try:
        return shell32.SHOpenFolderAndSelectItems(item, 0, None, 0) == 0
    finally:
        ole32.CoTaskMemFree(item)


def bring_to_front(widget) -> None:
    """Show a window in front of everything, though FileX is not the program in use.

    Windows lets only the program the user is working in hand out the foreground, and
    FileX never is: its wheel takes a drop without taking focus. So a window it opens
    after a drop would land behind Explorer. Sharing the foreground program's input
    state for a moment lets FileX take the foreground for its own window.
    """
    widget.show()
    widget.setWindowState(widget.windowState() & ~Qt.WindowState.WindowMinimized)
    widget.raise_()
    widget.activateWindow()
    if sys.platform != "win32":
        return
    user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_uint]
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    hwnd = int(widget.winId())
    own = kernel32.GetCurrentThreadId()
    foreground = user32.GetForegroundWindow()
    other = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
    attached = bool(other and other != own and user32.AttachThreadInput(own, other, True))
    try:
        flags = 0x0001 | 0x0002 | 0x0040  # SWP_NOSIZE | SWP_NOMOVE | SWP_SHOWWINDOW
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)  # HWND_TOPMOST, then back: on top, not pinned
        user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, flags)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(own, other, False)


def launch_command(*args: str) -> str:
    """How to start this GUI again: the frozen exe, or pythonw -m filex.gui."""
    if getattr(sys, "frozen", False):
        parts = [sys.executable]
    else:
        python = Path(sys.executable)
        windowless = python.with_name("pythonw.exe")
        parts = [str(windowless if windowless.exists() else python), "-m", "filex.gui"]
    return " ".join(f'"{part}"' if " " in part else part for part in [*parts, *args])


def autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, _RUN_VALUE)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool) -> None:
    """Add or remove FileX from the current user's startup programs."""
    if sys.platform != "win32":
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(key, _RUN_VALUE)
            except FileNotFoundError:
                pass
