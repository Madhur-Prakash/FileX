"""FileX for Windows: stays out of sight until you Ctrl-drag a file.

Run ``filex-gui`` (or the installed FileX.exe). It starts in the tray. Hold Ctrl while
dragging a file and the wheel of options opens under it; nothing else ever pops up.
Starting it again while it runs opens its settings. ``--self-test REPORT`` checks an
installation without showing anything and writes what it found to REPORT.
"""

from __future__ import annotations

import ctypes
import getpass
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QTimer
from PySide6.QtGui import QAction, QCursor
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import jobs, paths, shell, theme
from .catalog import EDITOR, PROMPT, Action, describe_selection
from .dragwatch import DragWatcher
from .main_window import MainWindow
from .runner import Runner, friendly_error
from .toast import ToastStack
from .wheel import WheelWindow

_SERVER = f"filex-gui-{getpass.getuser()}"
_APP_ID = "FileX.Desktop"
# Named so the installer can tell FileX is running (Inno Setup's AppMutex).
MUTEX_NAME = "FileXDesktopRunning"


def _verb(action: Action, files: list[Path]) -> str:
    what = describe_selection(files)
    if action.id.startswith(("to:", "combine:")) or action.id == "folder:pdf":
        return f"Converting {what} to {action.label}…"
    return f"{action.label.capitalize()} · {what}…"


def _warm_up_encoders() -> None:
    """Find the encoders (and try the GPU's) in the background at start, so the Compress
    dialog opens at once."""
    import threading

    def find() -> None:
        try:
            from ..services.compression import encoder_registry

            encoder_registry.capabilities()
        except Exception:  # found again, with the error shown, when the dialog needs it
            pass

    threading.Thread(target=find, name="filex-encoders", daemon=True).start()


class FileXApp(QObject):
    def __init__(self, app: QApplication, args: list[str]) -> None:
        super().__init__()
        self.app = app
        self.settings = QSettings("FileX", "FileX")
        self.toasts = ToastStack()
        self.runner = Runner(self.toasts)
        self.runner.show_progress = self.show_progress
        self._progress = None  # the Progress window, made the first time it's asked for
        self._windows: list[QWidget] = []

        self.wheel = WheelWindow()
        self.wheel.chosen.connect(self.perform)

        self.tray = QSystemTrayIcon(theme.app_icon(), self) if QSystemTrayIcon.isSystemTrayAvailable() else None
        self.main = MainWindow(self.settings, tray_available=self.tray is not None)
        self.main.settings_changed.connect(self.apply_settings)
        self.main.quit_requested.connect(self.quit)
        self.main.progress_requested.connect(self.show_progress)
        self.runner.jobs_changed.connect(self._jobs_changed)
        self.runner.completed.connect(lambda result: self.main.add_results(result.outputs))

        self.watcher = DragWatcher(self._own_windows, self)
        self.watcher.started.connect(self._ctrl_drag_started)
        self.watcher.ended.connect(self._ctrl_drag_ended)

        self._build_tray()
        self.apply_settings()
        _warm_up_encoders()
        self._server = QLocalServer(self)
        QLocalServer.removeServer(_SERVER)
        self._server.listen(_SERVER)
        self._server.newConnection.connect(self._remote_request)

        if self.tray is None or "--settings" in args:
            self.main.bring_forward()
        elif not self.settings.value("tray_tip_shown", False, bool):
            self.settings.setValue("tray_tip_shown", True)
            self.tray.showMessage("FileX is running", "Hold Ctrl while you drag a file to open the wheel.",
                                  theme.app_icon(), 6000)

    # --- settings ---------------------------------------------------------------------

    def apply_settings(self) -> None:
        folder = self.settings.value("output_folder", "", str)
        paths.output_folder = Path(folder) if folder else None
        ctrl_drag = self.settings.value("ctrl_drag", True, bool)
        if ctrl_drag and self.watcher.supported:
            self.watcher.start()
        else:
            self.watcher.stop()
        if self.tray is not None:
            self._ctrl_action.blockSignals(True)
            self._ctrl_action.setChecked(ctrl_drag)
            self._ctrl_action.blockSignals(False)

    # --- tray -----------------------------------------------------------------------------

    def _build_tray(self) -> None:
        if self.tray is None:
            return
        menu = QMenu()
        self._progress_action = menu.addAction("Progress", self.show_progress)
        menu.addAction("Settings and recent files", self.main.bring_forward)
        menu.addSeparator()
        self._ctrl_action = QAction("Ctrl-drag wheel", menu, checkable=True)
        self._ctrl_action.toggled.connect(self._toggle_ctrl_drag)
        menu.addAction(self._ctrl_action)
        menu.addSeparator()
        menu.addAction("Quit FileX", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("FileX - hold Ctrl while dragging a file")
        self.tray.activated.connect(self._tray_clicked)
        self.tray.show()
        self._tray_menu = menu

    # --- progress ----------------------------------------------------------------------

    def show_progress(self) -> None:
        if self._progress is None:
            from .progress_window import ProgressWindow

            self._progress = ProgressWindow(self.runner)
        self._progress.bring_forward()

    def _jobs_changed(self) -> None:
        """Say how many jobs are running in the tray menu, its tooltip and the main window."""
        running = self.runner.running_count()
        self.main.set_running(running)
        if self.tray is None:
            return
        self._progress_action.setText(f"Progress · {running} running" if running else "Progress")
        jobs = f"{running} job{'s' if running != 1 else ''} running" if running else "hold Ctrl while dragging a file"
        self.tray.setToolTip(f"FileX - {jobs}")

    def _tray_clicked(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.main.bring_forward()

    def _toggle_ctrl_drag(self, on: bool) -> None:
        self.settings.setValue("ctrl_drag", on)
        self.main.ctrl_drag.blockSignals(True)
        self.main.ctrl_drag.setChecked(on)
        self.main.ctrl_drag.blockSignals(False)
        self.apply_settings()

    # --- the wheel --------------------------------------------------------------------

    def _own_windows(self) -> set[int]:
        return {int(widget.winId()) for widget in self.app.topLevelWidgets()
                if widget.isVisible() and widget is not self.wheel}

    def _ctrl_drag_started(self) -> None:
        if not self.wheel.active:
            self.wheel.arm(QCursor.pos())

    def _ctrl_drag_ended(self) -> None:
        # A drop on the wheel puts it away itself; otherwise the drag ended elsewhere.
        QTimer.singleShot(200, self.wheel.disarm)

    def perform(self, action: Action, files: list[Path]) -> None:
        try:
            if action.kind == EDITOR:
                self._open_editor(action, files[0])
                return
            options: dict = {}
            from .combine_dialog import ask_combine, wants_dialog

            if wants_dialog(action.id, files):  # several files into one: their order and the new name
                chosen = ask_combine(action.id, files)
                if chosen is None:
                    return
                options.update(chosen)
            if action.kind == PROMPT:
                from .prompts import PROMPTS

                options = PROMPTS[action.id](files, None)
                if options is None:
                    return
        except Exception as exc:  # a file that cannot be opened, for example
            self.toasts.start(action.label).fail(friendly_error(exc))
            return
        controls = None
        if action.id in jobs.CANCELLABLE:  # long jobs: a status line, Cancel, and Skip file for a batch
            from ..services.compression.models import CancelToken

            controls = jobs.JobControls(CancelToken(), batch=action.id in ("compress", "upscale") and len(files) > 1)
            options["controls"] = controls
        self.runner.submit(_verb(action, files), lambda progress: jobs.run(action.id, files, options, progress),
                           controls)

    def _open_editor(self, action: Action, source: Path) -> None:
        from .editors import EDITORS

        dialog = EDITORS[action.id](source, self.runner)
        self._windows.append(dialog)
        dialog.finished.connect(lambda *_: self._windows.remove(dialog) if dialog in self._windows else None)
        shell.bring_to_front(dialog)

    # --- single instance -----------------------------------------------------------------

    def _remote_request(self) -> None:
        """Another launch while running: show the settings window."""
        socket = self._server.nextPendingConnection()
        if socket is None:
            return

        def answer() -> None:
            self.main.bring_forward()
            socket.disconnectFromServer()

        socket.readyRead.connect(answer)

    def quit(self) -> None:
        self.watcher.stop()
        if self.tray is not None:
            self.tray.hide()
        self.app.quit()


def use_bundled_tools() -> None:
    """In the installed app, point FileX at the ffmpeg, Tesseract and background-removal
    model shipped with it. Paths saved in FileX's settings still take precedence."""
    if not getattr(sys, "frozen", False):
        return
    home = Path(sys.executable).parent
    bundle = Path(getattr(sys, "_MEIPASS", home))
    ffmpeg = home / "tools" / "ffmpeg" / "ffmpeg.exe"
    tesseract = home / "tools" / "tesseract" / "tesseract.exe"
    magick = home / "tools" / "imagemagick" / "magick.exe"
    models = bundle / "models"
    if magick.exists():
        # An ImageMagick installed on this computer is used first; the bundled copy is the
        # fallback, so the two never mix their modules.
        from ..services.favicon_tools import resolve_imagemagick_path

        if resolve_imagemagick_path() is None:
            os.environ.setdefault("IMAGEMAGICK_PATH", str(magick))
    if ffmpeg.exists():
        os.environ.setdefault("FFMPEG_PATH", str(ffmpeg))
    if tesseract.exists():
        os.environ.setdefault("TESSERACT_CMD", str(tesseract))
        os.environ.setdefault("TESSDATA_PREFIX", str(tesseract.parent / "tessdata"))
    if (models / "u2net.onnx").exists():
        os.environ.setdefault("U2NET_HOME", str(models))


def _hand_over(args: list[str]) -> bool:
    """If FileX is already running, ask it to show its settings and report True."""
    socket = QLocalSocket()
    socket.connectToServer(_SERVER)
    if not socket.waitForConnected(300):
        return False
    socket.write(json.dumps(args).encode("utf-8"))
    socket.flush()
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    return True


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # A windowed build has no console: give libraries that print progress somewhere to write.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if args and args[0] == "--pdf-worker":
        use_bundled_tools()
        from .editors.pdf_text_worker import main as run_pdf_worker

        return run_pdf_worker(args[1:])
    use_bundled_tools()
    if "--self-test" in args:
        from .selftest import run_self_test

        index = args.index("--self-test")
        report = Path(args[index + 1]) if index + 1 < len(args) else Path("filex-self-test.txt")
        return run_self_test(report)

    if sys.platform == "win32":
        # Our own taskbar icon and grouping instead of python.exe's.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(_APP_ID)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("FileX")
    app.setOrganizationName("FileX")
    app.setWindowIcon(theme.app_icon())
    theme.apply(app)
    app.setQuitOnLastWindowClosed(False)
    if _hand_over(args):
        return 0
    if sys.platform == "win32":
        # Held for the life of the process; Windows releases it on exit.
        app.setProperty("filex_mutex", ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME))
    controller = FileXApp(app, args)
    app.aboutToQuit.connect(controller.watcher.stop)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
