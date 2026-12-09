"""Combining several files into one: the order they go in, and the name of the new file,
on the command line, in the app's jobs, in the Order and name window and in Organize Pages."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from filex.cli import build_parser  # noqa: E402
from filex.gui import jobs  # noqa: E402
from filex.gui import paths as gui_paths  # noqa: E402
from filex.operations import run_operation  # noqa: E402
from filex.services import ordering  # noqa: E402

_app = QApplication.instance() or QApplication([])


def _pdf(path: Path, text: str, age_days: int = 0) -> Path:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), text)
    doc.save(path)
    stamp = time.time() - age_days * 86400
    os.utime(path, (stamp, stamp))
    return path


def _texts(path: Path) -> list[str]:
    with pymupdf.open(path) as doc:
        return [page.get_text().strip() for page in doc]


class OrderingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        # oldest first: intro, page 10, page 2
        self.intro = _pdf(self.folder / "intro.pdf", "intro", 3)
        self.ten = _pdf(self.folder / "page 10.pdf", "page 10", 2)
        self.two = _pdf(self.folder / "page 2.pdf", "page 2", 1)
        self.given = [self.ten, self.intro, self.two]
        gui_paths.output_folder = None

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_sorts(self) -> None:
        names = lambda paths: [p.name for p in paths]  # noqa: E731
        self.assertEqual(names(ordering.order_paths(self.given)), ["page 10.pdf", "intro.pdf", "page 2.pdf"])
        self.assertEqual(names(ordering.order_paths(self.given, "name")), ["intro.pdf", "page 2.pdf", "page 10.pdf"])
        self.assertEqual(names(ordering.order_paths(self.given, "date")), ["intro.pdf", "page 10.pdf", "page 2.pdf"])
        self.assertEqual(names(ordering.order_paths(self.given, "date", reverse=True)),
                         ["page 2.pdf", "page 10.pdf", "intro.pdf"])
        with self.assertRaises(ValueError):
            ordering.order_paths(self.given, "colour")

    def test_names_are_checked(self) -> None:
        self.assertEqual(ordering.clean_name("  Report.pdf ", ".pdf"), "Report")
        self.assertEqual(ordering.clean_name("Notes v1.2", ".pdf"), "Notes v1.2")
        for bad in ("", "   ", "a/b", "what?", "CON", "x" * 201):
            with self.assertRaises(ValueError):
                ordering.clean_name(bad, ".pdf")

    def test_command_line_merge_follows_sort(self) -> None:
        args = build_parser().parse_args(["merge", "b.pdf", "a.pdf", "--sort", "name", "--reverse", "-o", "x.pdf"])
        self.assertEqual((args.sort, args.reverse), ("name", True))
        self.assertEqual(build_parser().parse_args(["merge", "b.pdf", "a.pdf"]).sort, "given")
        out = self.folder / "byname.pdf"
        result = run_operation(SimpleNamespace(command="merge", inputs=[str(p) for p in self.given], output=str(out),
                                               sort="name", reverse=False, verbose=False))
        self.assertEqual(_texts(out), ["intro", "page 2", "page 10"])
        self.assertIn("intro.pdf, page 2.pdf, page 10.pdf", result.message)
        given = self.folder / "given.pdf"
        run_operation(SimpleNamespace(command="merge", inputs=[str(p) for p in self.given], output=str(given),
                                      verbose=False))
        self.assertEqual(_texts(given), ["page 10", "intro", "page 2"])

    def test_app_merge_uses_the_chosen_order_and_name(self) -> None:
        options = {"order": [str(self.two), str(self.intro), str(self.ten)], "name": "Semester 3"}
        result = jobs.run("merge", self.given, options)
        self.assertEqual(result.outputs[0].name, "Semester 3.pdf")
        self.assertEqual(_texts(result.outputs[0]), ["page 2", "intro", "page 10"])
        again = jobs.run("merge", self.given, options)  # never over a file
        self.assertEqual(again.outputs[0].name, "Semester 3 (2).pdf")
        automatic = jobs.run("merge", self.given, {})
        self.assertEqual(automatic.outputs[0].name, "page 10 Merged.pdf")

    def test_folder_merge_with_order_and_name(self) -> None:
        options = {"order": [str(self.two), str(self.ten)], "name": "Chosen"}
        result = jobs.run("folder:merge", [self.folder], options)
        self.assertEqual(result.outputs[0], self.folder.parent / "Chosen.pdf")
        self.assertEqual(_texts(result.outputs[0]), ["page 2", "page 10"])
        result.outputs[0].unlink()

    def test_the_order_and_name_window(self) -> None:
        from filex.gui.combine_dialog import CombineDialog, wants_dialog

        self.assertTrue(wants_dialog("merge", self.given))
        self.assertFalse(wants_dialog("merge", [self.two]))
        self.assertTrue(wants_dialog("folder:merge", [self.folder]))
        self.assertTrue(wants_dialog("zip", self.given))
        dialog = CombineDialog("merge", self.given)
        self.assertEqual(dialog.result_options()["name"], "page 10 Merged")
        dialog.sort.buttons["Name"].click()
        self.assertEqual([Path(p).name for p in dialog.result_options()["order"]],
                         ["intro.pdf", "page 2.pdf", "page 10.pdf"])
        dialog.reverse.click()
        self.assertEqual(Path(dialog.result_options()["order"][0]).name, "page 10.pdf")
        dialog.list.setCurrentRow(2)
        dialog.up.click()
        self.assertEqual([Path(p).name for p in dialog.result_options()["order"]],
                         ["page 10.pdf", "intro.pdf", "page 2.pdf"])
        dialog.remove.click()  # leave out the current file
        self.assertEqual(len(dialog.result_options()["order"]), 2)
        self.assertFalse(dialog.remove.isEnabled())  # two are needed
        dialog.name.setText("bad|name")
        self.assertFalse(dialog.go.isEnabled())
        dialog.name.setText("Good name")
        self.assertTrue(dialog.go.isEnabled())
        dialog.deleteLater()

    def test_organize_pages_saves_under_the_name_typed(self) -> None:
        from filex.gui.editors.pages import PagesDialog
        from filex.gui.runner import Runner
        from filex.gui.toast import ToastStack

        source = self.folder / "three.pdf"
        doc = pymupdf.open()
        for text in ("one", "two", "three"):
            doc.new_page().insert_text((72, 72), text)
        doc.save(source)
        runner = Runner(ToastStack())
        dialog = PagesDialog(source, runner)
        dialog.resize(1100, 760)
        dialog.show()
        QApplication.processEvents()
        fitted = dialog.view.current_zoom()
        dialog.zoom_in.click()  # zoom: one step up, and neither Fit option stays on
        self.assertGreater(dialog.view.current_zoom(), fitted)
        self.assertEqual(dialog.fit.value(), "")
        self.assertEqual(dialog.zoom_label.text(), f"{dialog.view.current_zoom():.0%}")
        for _ in range(20):
            dialog.zoom_in.click()
        self.assertAlmostEqual(dialog.view.current_zoom(), 4.0, places=2)  # 400 % at most
        self.assertGreater(dialog.view.horizontalScrollBar().maximum(), 0)  # wider than the view: scrolls across
        dialog.fit.buttons["Fit page"].click()
        self.assertAlmostEqual(dialog.view.current_zoom(), fitted, places=2)
        item = dialog.grid.takeItem(2)  # three to the front
        dialog.grid.insertItem(0, item)
        dialog._moved()
        dialog.name.setText("Reordered")
        done = []
        runner.completed.connect(done.append)
        dialog.save()
        runner._pool.waitForDone(5000)
        QApplication.processEvents()
        self.assertEqual(_texts(self.folder / "Reordered.pdf"), ["three", "one", "two"])
        for job in runner.jobs:
            if job.toast is not None:
                job.toast.dismiss()


if __name__ == "__main__":
    unittest.main()
