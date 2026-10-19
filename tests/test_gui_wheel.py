"""The wheel: which option sits where, flipping rings, and drops taken as copies."""

import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf  # noqa: E402
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from filex.gui.wheel import INNER, OUTER, SIZE, RadialWheel, WheelWindow  # noqa: E402

_app = QApplication.instance() or QApplication([])


def _at(degrees: float) -> QPointF:
    """A point on the option ring, 0 degrees at the top, clockwise."""
    radians = math.radians(degrees - 90)
    radius = (OUTER + INNER) / 2
    return QPointF(SIZE / 2 + math.cos(radians) * radius, SIZE / 2 + math.sin(radians) * radius)


class WheelTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.pdf = Path(self._tmp.name) / "Page 001.pdf"
        doc = pymupdf.open()
        doc.new_page()
        doc.save(self.pdf)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_options_sit_clockwise_from_the_top(self) -> None:
        wheel = RadialWheel()
        wheel.show_files([self.pdf])
        labels = [wheel.action_at(_at(angle)).label for angle in (0, 90, 180, 270)]
        self.assertEqual(labels, ["DOCX", "JPG", "PNG", "TXT"])
        self.assertIsNone(wheel.action_at(QPointF(SIZE / 2, SIZE / 2)))

    def test_back_into_the_hub_flips_to_tools(self) -> None:
        wheel = RadialWheel()
        wheel.show_files([self.pdf])
        wheel.pop_open()
        centre = QPointF(SIZE / 2, SIZE / 2)
        wheel.point(centre)  # opened on the file: no flip yet
        self.assertEqual(wheel.actions[0].id, "to:docx")
        wheel.point(_at(0))
        wheel.point(centre)
        self.assertEqual(wheel.actions[0].id, "compress")

    def _mime(self) -> QMimeData:
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.pdf))])
        return mime

    _ACTIONS = Qt.DropAction.CopyAction | Qt.DropAction.MoveAction

    def _enter(self, window: WheelWindow, mime: QMimeData, point: QPointF) -> QDragEnterEvent:
        event = QDragEnterEvent(point.toPoint(), self._ACTIONS, mime, Qt.MouseButton.LeftButton,
                                Qt.KeyboardModifier.ControlModifier)
        window.dragEnterEvent(event)
        return event

    def test_armed_wheel_stays_hidden_until_files_arrive(self) -> None:
        window = WheelWindow()
        window.arm(window.pos())
        self.assertTrue(window.isVisible())
        self.assertFalse(window.revealed)
        self.assertTrue(window.wheel.armed)
        # Hidden by painting alpha 1/255 everywhere: invisible, yet still something Windows
        # drops onto. The window's own opacity stays at 1 (mixing the two drew black bands).
        self.assertEqual(window.windowOpacity(), 1.0)
        image = window.wheel.grab().toImage()
        alphas = {image.pixelColor(x, y).alpha() for x, y in ((0, 0), (SIZE // 2, SIZE // 2), (SIZE - 1, SIZE - 1))}
        self.assertEqual(alphas, {1})
        self._enter(window, self._mime(), _at(0))
        self.assertTrue(window.revealed)
        self.assertFalse(window.wheel.armed)
        window.hide()

    def test_a_drag_without_files_makes_the_wheel_step_aside(self) -> None:
        window = WheelWindow()
        window.arm(window.pos())
        text = QMimeData()
        text.setText("just some selected text")
        event = self._enter(window, text, _at(0))
        self.assertFalse(event.isAccepted())
        self.assertFalse(window.isVisible())

    def test_released_without_a_drop_vanishes_at_once(self) -> None:
        window = WheelWindow()
        window.arm(window.pos())
        window.disarm()
        self.assertFalse(window.isVisible())

    def test_drop_is_a_copy_and_runs_the_option_under_it(self) -> None:
        window = WheelWindow()
        window.arm(window.pos())
        chosen = []
        window.chosen.connect(lambda action, paths: chosen.append((action.id, paths)))
        mime = self._mime()
        point = _at(90)
        enter = self._enter(window, mime, point)
        self.assertTrue(enter.isAccepted())
        self.assertEqual(enter.dropAction(), Qt.DropAction.CopyAction)
        drop = QDropEvent(point, self._ACTIONS, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier)
        window.dropEvent(drop)
        self.assertEqual(drop.dropAction(), Qt.DropAction.CopyAction)
        self.assertEqual(chosen, [("to:jpg", [self.pdf])])
        window.hide()


if __name__ == "__main__":
    unittest.main()
