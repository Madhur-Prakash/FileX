"""The settings window's recent results: a click opens the file, the folder button shows it."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from filex.gui import main_window  # noqa: E402

_app = QApplication.instance() or QApplication([])


class RecentResultsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.file = Path(self._tmp.name) / "result.pdf"
        self.file.write_bytes(b"%PDF-1.4\n")
        settings = QSettings(str(Path(self._tmp.name) / "settings.ini"), QSettings.Format.IniFormat)
        self.window = main_window.MainWindow(settings, tray_available=True)
        self.window.add_results([self.file])
        self.window.show()
        QApplication.processEvents()
        self.row = self.window.recent.visualItemRect(self.window.recent.item(0))
        self.button = self.window._recent_buttons.button_rect(self.row).center()

    def tearDown(self) -> None:
        self.window.hide()
        self.window.deleteLater()
        QApplication.processEvents()
        self._tmp.cleanup()

    def _shell(self):
        return (mock.patch.object(main_window.shell, "open_path"), mock.patch.object(main_window.shell, "reveal"))

    def test_clicking_a_result_opens_it(self) -> None:
        patch_open, patch_reveal = self._shell()
        with patch_open as open_path, patch_reveal as reveal:
            QTest.mouseClick(self.window.recent.viewport(), Qt.MouseButton.LeftButton,
                             pos=QPoint(self.row.left() + 60, self.row.center().y()))
        open_path.assert_called_once_with(self.file)
        reveal.assert_not_called()

    def test_the_folder_button_shows_it_in_explorer(self) -> None:
        patch_open, patch_reveal = self._shell()
        with patch_open as open_path, patch_reveal as reveal:
            QTest.mouseClick(self.window.recent.viewport(), Qt.MouseButton.LeftButton, pos=self.button)
        reveal.assert_called_once_with(self.file)
        open_path.assert_not_called()

    def test_a_double_click_opens_it_once(self) -> None:
        patch_open, patch_reveal = self._shell()
        point = QPoint(self.row.left() + 60, self.row.center().y())
        with patch_open as open_path, patch_reveal:
            QTest.mouseClick(self.window.recent.viewport(), Qt.MouseButton.LeftButton, pos=point)
            QTest.mouseDClick(self.window.recent.viewport(), Qt.MouseButton.LeftButton, pos=point)
        open_path.assert_called_once_with(self.file)

    def test_a_result_that_is_gone_leaves_the_list(self) -> None:
        self.file.unlink()
        patch_open, patch_reveal = self._shell()
        with patch_open as open_path, patch_reveal:
            QTest.mouseClick(self.window.recent.viewport(), Qt.MouseButton.LeftButton,
                             pos=QPoint(self.row.left() + 60, self.row.center().y()))
        open_path.assert_not_called()
        self.assertEqual(self.window.recent.count(), 0)

    def test_settings_feedback_button_opens_the_feedback_dialog(self) -> None:
        button = self.window.findChild(QPushButton, "FeedbackButton")
        self.assertIsNotNone(button)
        with mock.patch.object(main_window, "FeedbackDialog") as dialog:
            button.click()
        dialog.assert_called_once_with(self.window._version(), self.window.settings, self.window)
        dialog.return_value.exec.assert_called_once()


if __name__ == "__main__":
    unittest.main()
