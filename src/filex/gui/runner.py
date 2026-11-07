"""Runs wheel jobs on worker threads and reports them through toasts."""

from __future__ import annotations

import logging
import traceback
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from ..exceptions import ConvertXError
from .jobs import JobControls, JobResult, Progress
from .toast import ToastStack

_log = logging.getLogger(__name__)


class _Signals(QObject):
    progress = Signal(int, int)
    status = Signal(str)
    finished = Signal(object)
    failed = Signal(str)


class _Task(QRunnable):
    def __init__(self, work: Callable[[Progress], JobResult], signals: _Signals) -> None:
        super().__init__()
        self._work = work
        self._signals = signals

    def run(self) -> None:
        try:
            result = self._work(lambda done, total: self._signals.progress.emit(done, total))
        except Exception as exc:  # reported to the user, never raised into Qt
            _log.debug("job failed\n%s", traceback.format_exc())
            self._signals.failed.emit(friendly_error(exc))
        else:
            self._signals.finished.emit(result)


def friendly_error(exc: BaseException) -> str:
    if isinstance(exc, (ConvertXError, FileNotFoundError, PermissionError)):
        return str(exc)
    if isinstance(exc, MemoryError):
        return "The file is too large to process in memory."
    text = str(exc).strip() or exc.__class__.__name__
    return text[:400]


class Runner(QObject):
    """Starts jobs and keeps the result list for the main window."""

    completed = Signal(object)  # JobResult

    def __init__(self, toasts: ToastStack) -> None:
        super().__init__()
        self._toasts = toasts
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._live: set[_Signals] = set()

    def submit(self, title: str, work: Callable[[Progress], JobResult], controls: JobControls | None = None) -> None:
        toast = self._toasts.start(title)
        signals = _Signals()
        self._live.add(signals)
        signals.progress.connect(toast.set_progress)
        if controls is not None:  # a job that reports what it's doing and can be stopped
            controls.status = signals.status.emit  # safe from the worker thread: queued to the UI
            signals.status.connect(toast.set_status)
            toast.allow_cancel(controls.cancel.cancel, controls.cancel.skip if controls.batch else None)

        def finished(result: JobResult) -> None:
            if result.details:
                from . import compress_results

                details = result.details
                toast.set_details(lambda: compress_results.show(details))
            if result.outputs:
                toast.succeed(result.message, result.outputs)
            elif result.details and all(r.status == "failed" for r in result.details):
                toast.fail(result.message)
            else:  # nothing to show, e.g. a file that was already as small as it gets
                toast.note(result.message)
            self.completed.emit(result)
            self._live.discard(signals)

        def failed(message: str) -> None:
            toast.fail(message)
            self._live.discard(signals)

        signals.finished.connect(finished)
        signals.failed.connect(failed)
        self._pool.start(_Task(work, signals))

    def saved(self, message: str, outputs: list[Path]) -> None:
        """Report a file an editor wrote itself."""
        toast = self._toasts.start(message)
        toast.succeed(message, outputs)
        self.completed.emit(JobResult(outputs, message))
