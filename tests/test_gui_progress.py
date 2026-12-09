"""The Progress window: jobs stay visible after their corner card is closed, a waiting job
says so, Cancel reads as cancelled rather than failed, and Clear finished keeps running jobs."""

import os
import tempfile
import threading
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from filex.gui import runner as runner_module  # noqa: E402
from filex.gui.jobs import JobControls, JobResult  # noqa: E402
from filex.gui.progress_window import ProgressWindow  # noqa: E402
from filex.gui.toast import ToastStack  # noqa: E402
from filex.services.compression.models import CancelToken, Cancelled  # noqa: E402

_app = QApplication.instance() or QApplication([])


def _wait_until(condition, timeout_ms: int = 5000) -> bool:
    waited = 0
    while not condition() and waited < timeout_ms:
        loop = QEventLoop()
        QTimer.singleShot(20, loop.quit)
        loop.exec()
        waited += 20
    return condition()


class ProgressTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        self.stack = ToastStack()
        self.runner = runner_module.Runner(self.stack)
        self.window = ProgressWindow(self.runner)
        self.runner.show_progress = self.window.bring_forward
        self.gates: list[threading.Event] = []

    def tearDown(self) -> None:
        for gate in self.gates:
            gate.set()
        _wait_until(lambda: self.runner.running_count() == 0)
        for job in self.runner.jobs:
            if job.toast is not None:
                job.toast.dismiss()
        self.window.deleteLater()
        QApplication.processEvents()
        self._tmp.cleanup()

    def _held_job(self, name: str, controls: JobControls | None = None):
        """A job that reports progress and then waits until its gate opens."""
        gate = threading.Event()
        self.gates.append(gate)
        output = self.folder / name

        def work(progress):
            progress(3, 10)
            if controls is not None:
                controls.status(f"Working on {name}")
            while not gate.wait(0.02):
                if controls is not None and controls.cancel.cancelled:
                    raise Cancelled()
            output.write_text("done")
            return JobResult([output], f"Made {name}")

        return self.runner.submit(f"Make · {name}…", work, controls), gate

    def test_a_closed_card_leaves_the_job_on_the_page_and_comes_back_when_it_ends(self) -> None:
        job, gate = self._held_job("a.txt")
        self.assertTrue(_wait_until(lambda: job.state == runner_module.WORKING and job.total == 10))
        job.toast.dismiss()
        QApplication.processEvents()
        self.assertIsNone(job.toast)
        self.window.show()
        row = self.window._rows[job.id]
        self.assertTrue(row._bar_row.isVisible())
        self.assertEqual(row.percent.text(), "30%")
        gate.set()
        self.assertTrue(_wait_until(lambda: job.state == runner_module.DONE))
        self.assertIsNotNone(job.toast)  # the result card came back
        self.assertTrue(row.open.isVisible())
        self.assertFalse(row._bar_row.isVisible())

    def test_a_third_job_waits_and_says_so(self) -> None:
        first, _ = self._held_job("1.txt")
        second, _ = self._held_job("2.txt")
        third, _ = self._held_job("3.txt")
        self.assertTrue(_wait_until(lambda: first.state == second.state == runner_module.WORKING))
        self.assertEqual(third.state, runner_module.WAITING)
        self.assertEqual(self.runner.running_count(), 3)
        self.window.show()
        self.assertEqual(self.window._rows[third.id].time.text(), "Waiting")
        self.assertIn("3 running", self.window.summary.text())

    def test_cancel_from_the_page_reads_as_cancelled(self) -> None:
        controls = JobControls(CancelToken())
        job, _ = self._held_job("c.txt", controls)
        self.assertTrue(_wait_until(lambda: job.status == "Working on c.txt"))
        self.window.show()
        row = self.window._rows[job.id]
        self.assertTrue(row.cancel.isVisible())
        row.cancel.click()
        self.assertTrue(job.cancelling)
        self.assertFalse(row.cancel.isEnabled())
        self.assertTrue(_wait_until(lambda: not job.running))
        self.assertEqual((job.state, job.message), (runner_module.NOTE, "Cancelled"))

    def test_clear_finished_keeps_running_jobs(self) -> None:
        done = self.runner.submit("Quick…", lambda progress: JobResult([], "Nothing to do"))
        running, _ = self._held_job("r.txt")
        self.assertTrue(_wait_until(lambda: not done.running))
        self.runner.clear_finished()
        self.assertEqual(self.runner.jobs, [running])
        self.assertEqual(set(self.window._rows), {running.id})

    def test_a_failure_is_kept_with_its_message(self) -> None:
        def broken(progress):
            raise ValueError("the file can't be read")

        job = self.runner.submit("Convert · x.mov…", broken)
        self.assertTrue(_wait_until(lambda: job.state == runner_module.FAILED))
        self.assertEqual(job.message, "the file can't be read")
        self.window.show()
        self.assertIn("1 didn't work", self.window.summary.text())


if __name__ == "__main__":
    unittest.main()
