"""Runs wheel jobs on worker threads. Each job is a ``Job`` the corner card and the
Progress window both show: closing the card hides it, the job and its progress stay."""

from __future__ import annotations

import itertools
import logging
import time
from datetime import datetime
import traceback
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from ..exceptions import ConvertXError
from .jobs import JobControls, JobResult, Progress
from .toast import Toast, ToastStack

_log = logging.getLogger(__name__)

WAITING, WORKING, DONE, NOTE, FAILED = "waiting", "working", "done", "note", "failed"
_FINISHED_LIMIT = 50  # finished jobs kept on the Progress page


class _Signals(QObject):
    started = Signal()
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
        self._signals.started.emit()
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


class Job(QObject):
    """One job, from waiting to finished. Lives in the UI thread; ``changed`` fires on
    every update, for the Progress window."""

    changed = Signal()
    _ids = itertools.count(1)

    def __init__(self, title: str, controls: JobControls | None = None) -> None:
        super().__init__()
        self.id = next(self._ids)
        self.title = title
        self.state = WAITING
        self.done = 0
        self.total = 0
        self.status = ""
        self.message = ""
        self.outputs: list[Path] = []
        self.details: list | None = None
        self.created = time.monotonic()
        self.started: float | None = None
        self.ended: float | None = None
        self.ended_at: datetime | None = None  # the clock time, shown on the Progress page
        self.cancelling = False
        self._controls = controls
        self.toast: Toast | None = None

    # --- what the job can do -------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self.state in (WAITING, WORKING)

    @property
    def can_cancel(self) -> bool:
        return self._controls is not None and self.running and not self.cancelling

    @property
    def can_skip(self) -> bool:
        return self.can_cancel and self._controls.batch and self.state == WORKING

    def cancel(self) -> None:
        if self.can_cancel:
            self.cancelling = True
            self._controls.cancel.cancel()
            if self.toast is not None:
                self.toast.show_cancelling()
            self.changed.emit()

    def skip(self) -> None:
        if self.can_skip:
            self._controls.cancel.skip()

    # --- how long it has taken -------------------------------------------------------------

    def elapsed(self) -> float:
        if self.started is None:
            return 0.0
        return (self.ended or time.monotonic()) - self.started

    def fraction(self) -> float | None:
        """How far it is, 0 to 1, or None when the job doesn't say."""
        return min(1.0, self.done / self.total) if self.total > 0 else None


class Runner(QObject):
    """Starts jobs, keeps them for the Progress window, and reports them in corner cards."""

    completed = Signal(object)  # JobResult
    job_added = Signal(object)  # Job
    jobs_changed = Signal()  # any job started, moved on or finished

    def __init__(self, toasts: ToastStack) -> None:
        super().__init__()
        self._toasts = toasts
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._live: set[_Signals] = set()
        self.jobs: list[Job] = []
        self.show_progress: Callable[[], None] | None = None  # opens the Progress window

    # --- the list ---------------------------------------------------------------------------------

    def running_count(self) -> int:
        return sum(job.running for job in self.jobs)

    def clear_finished(self) -> None:
        self.jobs = [job for job in self.jobs if job.running]
        self.jobs_changed.emit()

    def _add(self, job: Job) -> None:
        self.jobs.append(job)
        finished = [j for j in self.jobs if not j.running]
        for old in finished[:max(0, len(finished) - _FINISHED_LIMIT)]:
            self.jobs.remove(old)
        job.changed.connect(self.jobs_changed)
        self.job_added.emit(job)
        self.jobs_changed.emit()

    # --- starting and reporting -------------------------------------------------------------------

    def submit(self, title: str, work: Callable[[Progress], JobResult], controls: JobControls | None = None) -> Job:
        job = Job(title, controls)
        signals = _Signals()
        self._live.add(signals)
        if controls is not None:  # a job that reports what it's doing and can be stopped
            controls.status = signals.status.emit  # safe from the worker thread: queued to the UI
        self._show_card(job)
        self._add(job)

        def started() -> None:
            job.state, job.started = WORKING, time.monotonic()
            job.changed.emit()

        def progress(done: int, total: int) -> None:
            job.done, job.total = done, total
            if job.toast is not None:
                job.toast.set_progress(done, total)
            job.changed.emit()

        def status(text: str) -> None:
            job.status = text
            if job.toast is not None:
                job.toast.set_status(text)
            job.changed.emit()

        def finished(result: JobResult) -> None:
            job.message, job.outputs, job.details = result.message, list(result.outputs), result.details
            if result.outputs:
                job.state = DONE
            elif result.details and all(r.status == "failed" for r in result.details):
                job.state = FAILED
            else:  # nothing to show, e.g. a file that was already as small as it gets
                job.state = NOTE
            self._end(job, signals)
            self.completed.emit(result)

        def failed(message: str) -> None:
            if job.cancelling:  # stopped on request: not a failure
                job.message, job.state = "Cancelled", NOTE
            else:
                job.message, job.state = message, FAILED
            self._end(job, signals)

        signals.started.connect(started)
        signals.progress.connect(progress)
        signals.status.connect(status)
        signals.finished.connect(finished)
        signals.failed.connect(failed)
        self._pool.start(_Task(work, signals))
        return job

    def _end(self, job: Job, signals: _Signals) -> None:
        job.ended, job.ended_at = time.monotonic(), datetime.now()
        if job.started is None:
            job.started = job.ended
        # A card closed while the job ran comes back with the result, so it isn't missed.
        if job.toast is None:
            self._show_card(job)
        self._report(job)
        job.changed.emit()
        self._live.discard(signals)

    def _show_card(self, job: Job) -> None:
        toast = self._toasts.start(job.title)
        job.toast = toast
        toast.dismissed.connect(lambda: setattr(job, "toast", None) if job.toast is toast else None)
        if self.show_progress is not None:
            toast.allow_progress_page(self.show_progress)
        if job.running and job._controls is not None:
            toast.allow_cancel(job.cancel, job.skip if job._controls.batch else None)
            if job.status:
                toast.set_status(job.status)
        if job.total:
            toast.set_progress(job.done, job.total)

    def _report(self, job: Job) -> None:
        toast = job.toast
        if toast is None:
            return
        if job.details:
            from . import compress_results

            details = job.details
            toast.set_details(lambda: compress_results.show(details))
        if job.state == DONE:
            toast.succeed(job.message, job.outputs)
        elif job.state == FAILED:
            toast.fail(job.message)
        else:
            toast.note(job.message)

    def show_details(self, job: Job) -> None:
        if job.details:
            from . import compress_results

            compress_results.show(job.details)

    def saved(self, message: str, outputs: list[Path]) -> None:
        """Report a file an editor wrote itself."""
        job = Job(message)
        job.state, job.message, job.outputs = DONE, message, list(outputs)
        job.started = job.ended = time.monotonic()
        job.ended_at = datetime.now()
        self._show_card(job)
        self._report(job)
        self._add(job)
        self.completed.emit(JobResult(outputs, message))
