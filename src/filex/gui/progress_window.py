"""The Progress window: every job of this session, running and finished. The corner card
can be closed; the job, its progress and its result stay here."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from . import shell, theme
from .runner import DONE, FAILED, NOTE, WAITING, WORKING, Job, Runner

_STYLE = f"""
#JobRow {{ background: {theme.SURFACE.name()}; border: 1px solid {theme.BORDER.name()}; border-radius: 12px; }}
#JobRow[state="working"] {{ border: 1px solid {theme.BORDER_STRONG.name()}; }}
QPushButton#Small {{ padding: 4px 12px; }}
QPushButton#SmallPrimary {{
    color: {theme.ON_ACCENT.name()}; border: none; font-weight: 600; padding: 4px 14px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {theme.ACCENT.name()}, stop:1 {theme.ACCENT_SOFT.name()});
}}
"""

_BADGES = {  # glyph, colour
    WAITING: ("", theme.TEXT_FAINT),   # stopwatch
    WORKING: ("", theme.ACCENT),       # sync
    DONE: ("", theme.SUCCESS),         # check
    NOTE: ("", theme.TEXT_SOFT),       # info
    FAILED: ("", theme.DANGER),        # error
}


def _clock(seconds: float) -> str:
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


def _short(folder: Path, limit: int = 56) -> str:
    """A long folder shortened in the middle, keeping the drive and the last folders."""
    text = str(folder)
    if len(text) <= limit:
        return text
    keep = limit - 1
    return text[:keep // 3] + "…" + text[-(keep - keep // 3):]


def _small(text: str, primary: bool = False) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("SmallPrimary" if primary else "Small")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class JobRow(QFrame):
    """One job: what it is, what it's doing, how far, how long, and what you can do with it."""

    def __init__(self, job: Job, runner: Runner) -> None:
        super().__init__()
        self.job = job
        self.setObjectName("JobRow")
        self.badge = QLabel()
        self.badge.setFont(theme.icon_font(13))
        self.badge.setFixedWidth(24)
        self.title = QLabel()
        self.title.setFont(theme.text_font(10, QFont.Weight.DemiBold))
        self.title.setWordWrap(True)
        self.time = QLabel()
        self.time.setObjectName("Subtle")
        self.time.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        self.time.setToolTip("Time taken so far")
        self.text = QLabel()
        self.text.setObjectName("Subtle")
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.percent = QLabel()
        self.percent.setObjectName("Subtle")
        self.percent.setFixedWidth(38)
        self.percent.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.skip = _small("Skip file")
        self.skip.clicked.connect(job.skip)
        self.cancel = _small("Cancel")
        self.cancel.clicked.connect(job.cancel)
        self.details = _small("Details")
        self.details.clicked.connect(lambda: runner.show_details(job))
        self.reveal = _small("Show in folder")
        self.reveal.clicked.connect(lambda: self._outputs() and shell.reveal(self._outputs()[0]))
        self.open = _small("Open", primary=True)
        self.open.clicked.connect(self._open)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.title, 1)
        top.addWidget(self.time, 0, Qt.AlignmentFlag.AlignTop)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(self.bar, 1)
        bar.addWidget(self.percent)
        self._bar_row = QWidget()
        self._bar_row.setLayout(bar)
        bar.setContentsMargins(32, 0, 0, 0)
        self.text.setContentsMargins(32, 0, 0, 0)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 2, 0, 0)
        buttons.addStretch()
        for button in (self.details, self.skip, self.cancel, self.reveal, self.open):
            buttons.addWidget(button)
        self._buttons = QWidget()
        self._buttons.setLayout(buttons)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        layout.addLayout(top)
        layout.addWidget(self.text)
        layout.addWidget(self._bar_row)
        layout.addWidget(self._buttons)
        job.changed.connect(self.refresh)
        self.refresh()

    def _outputs(self) -> list[Path]:
        return [path for path in self.job.outputs if path.exists()]

    def _open(self) -> None:
        outputs = self._outputs()
        if outputs:
            shell.open_path(outputs[0].parent if len(outputs) > 1 else outputs[0])

    def tick(self) -> None:
        job = self.job
        if job.state == WAITING:
            self.time.setText("Waiting")
            self.time.setToolTip("It starts when one of the running jobs finishes")
        elif job.running:
            self.time.setText(_clock(job.elapsed()))
            self.time.setToolTip("Time taken so far")
        else:
            at = job.ended_at.strftime("%H:%M") if job.ended_at else ""
            took = job.elapsed()
            self.time.setText(f"{at} · took {_clock(took)}" if took >= 1 else at)
            self.time.setToolTip(f"Finished at {at}" + (f", after {_clock(took)}" if took >= 1 else ""))

    def refresh(self) -> None:
        job = self.job
        glyph, colour = _BADGES[job.state]
        self.badge.setText(glyph)
        self.badge.setStyleSheet(f"color: {colour.name()};")
        self.setProperty("state", job.state)
        self.style().unpolish(self)
        self.style().polish(self)
        running = job.running

        if running:
            self.title.setText(job.title)
            if job.cancelling:
                text = "Cancelling… it stops at the next safe point."
            elif job.state == WAITING:
                text = "Waiting: two jobs run at a time, and this one starts when one finishes."
            else:
                text = job.status or "Working…"
            self.text.setText(text)
            fraction = job.fraction()
            if job.state == WAITING:
                self.bar.setRange(0, 1000)
                self.bar.setValue(0)
                self.percent.setText("")
            elif fraction is None:
                self.bar.setRange(0, 0)  # busy
                self.percent.setText("")
            else:
                self.bar.setRange(0, 1000)
                self.bar.setValue(int(fraction * 1000))
                self.percent.setText(f"{fraction:.0%}")
        else:
            self.title.setText(job.message or job.title)
            outputs = self._outputs()
            if job.state == FAILED:
                self.text.setText(f"{job.title.rstrip('…')} didn't work.")
            elif outputs:
                names = ", ".join(path.name for path in outputs[:3]) + (" …" if len(outputs) > 3 else "")
                self.text.setText(f"{names}\nin {_short(outputs[0].parent)}")
                self.text.setToolTip(str(outputs[0].parent))
            elif job.outputs:
                self.text.setText("Moved or deleted since.")
            elif job.message == "Cancelled":
                self.text.setText(f"{job.title.rstrip('…')}: stopped, and nothing half-finished was kept.")
            else:
                self.text.setText(job.title.rstrip("…"))
        self.text.setVisible(bool(self.text.text()))
        self._bar_row.setVisible(running)

        self.cancel.setVisible(running and job._controls is not None)
        self.cancel.setEnabled(job.can_cancel)
        self.cancel.setText("Cancelling…" if job.cancelling else "Cancel")
        self.skip.setVisible(job.can_skip or (running and job.cancelling and job._controls is not None
                                                 and job._controls.batch))
        self.skip.setEnabled(job.can_skip)
        self.details.setVisible(not running and bool(job.details))
        has_outputs = not running and bool(self._outputs())
        self.reveal.setVisible(has_outputs)
        self.open.setVisible(has_outputs)
        if has_outputs:
            self.open.setText("Open folder" if len(self._outputs()) > 1 or self._outputs()[0].is_dir() else "Open")
        self._buttons.setVisible(any(not b.isHidden() for b in (self.details, self.skip, self.cancel,
                                                                 self.reveal, self.open)))
        self.tick()


class ProgressWindow(QWidget):
    """Running jobs first, then what finished, newest first. Closing it only hides it."""

    def __init__(self, runner: Runner) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.runner = runner
        self.setWindowTitle("FileX · Progress")
        self.setWindowIcon(theme.app_icon())
        self.setObjectName("Surface")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(_STYLE)
        self.resize(560, 620)
        self.setMinimumSize(440, 360)
        self._rows: dict[int, JobRow] = {}

        title = QLabel("Progress")
        title.setObjectName("Title")
        self.summary = QLabel()
        self.summary.setObjectName("Subtle")
        heading = QVBoxLayout()
        heading.setSpacing(0)
        heading.addWidget(title)
        heading.addWidget(self.summary)
        self.clear = QPushButton("Clear finished")
        self.clear.clicked.connect(runner.clear_finished)
        header = QHBoxLayout()
        header.addLayout(heading, 1)
        header.addWidget(self.clear, 0, Qt.AlignmentFlag.AlignBottom)

        self.running_title = self._section("Running")
        self.running_list = QVBoxLayout()
        self.running_list.setSpacing(8)
        self.finished_title = self._section("Finished")
        self.finished_list = QVBoxLayout()
        self.finished_list.setSpacing(8)
        self.empty = QLabel("Nothing has run yet.\nJobs you start from the wheel show up here, with their "
                            "progress, even after you close their card.")
        self.empty.setObjectName("Subtle")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setMinimumHeight(140)

        body = QWidget()
        body.setObjectName("Surface")
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 6, 0)
        column.setSpacing(8)
        column.addWidget(self.running_title)
        column.addLayout(self.running_list)
        column.addSpacing(6)
        column.addWidget(self.finished_title)
        column.addLayout(self.finished_list)
        column.addWidget(self.empty)
        column.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(body)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 18, 20)
        layout.setSpacing(14)
        layout.addLayout(header)
        layout.addWidget(scroll, 1)

        self._ticker = QTimer(self, interval=1000, timeout=self._tick)
        runner.jobs_changed.connect(self._place)
        self._place()

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("Section")
        return label

    def _place(self) -> None:
        """Put each job's row in its section, in order, and drop rows of cleared jobs."""
        jobs = self.runner.jobs
        alive = {job.id for job in jobs}
        for job_id in list(self._rows):
            if job_id not in alive:
                self._rows.pop(job_id).deleteLater()
        running = [job for job in jobs if job.running]
        finished = [job for job in reversed(jobs) if not job.running]
        for target, group in ((self.running_list, running), (self.finished_list, finished)):
            for index, job in enumerate(group):
                row = self._rows.get(job.id)
                if row is None:
                    row = self._rows[job.id] = JobRow(job, self.runner)
                if target.indexOf(row) != index:
                    target.insertWidget(index, row)
        self.running_title.setVisible(bool(running))
        self.finished_title.setVisible(bool(finished))
        self.empty.setVisible(not jobs)
        self.clear.setEnabled(bool(finished))
        failed = sum(job.state == FAILED for job in finished)
        parts = [f"{len(running)} running" if running else "Nothing running",
                 f"{len(finished)} finished" if finished else ""]
        if failed:
            parts.append(f"{failed} didn't work")
        self.summary.setText(" · ".join(part for part in parts if part))
        if running and self.isVisible():
            self._ticker.start()
        elif not running:
            self._ticker.stop()

    def _tick(self) -> None:
        for row in self._rows.values():
            if row.job.running:
                row.tick()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._place()
        self._tick()
        if self.runner.running_count():
            self._ticker.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._ticker.stop()

    def bring_forward(self) -> None:
        shell.bring_to_front(self)
