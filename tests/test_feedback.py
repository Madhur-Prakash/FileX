"""User-controlled feedback report creation and sharing."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from filex.gui.feedback_dialog import FeedbackDialog, email_draft_url, format_feedback  # noqa: E402

_app = QApplication.instance() or QApplication([])


class FeedbackReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.settings = QSettings(str(Path(self._tmp.name) / "settings.ini"), QSettings.Format.IniFormat)

    def dialog(self) -> FeedbackDialog:
        return FeedbackDialog("2.6.0", self.settings)

    def test_report_contains_only_version_category_and_user_message(self) -> None:
        report = format_feedback("2.6.0", "Bug report", "Preview doesn't match the saved file.")
        self.assertEqual(report, ("FileX version: 2.6.0\nCategory: Bug report\n\n"
                                 "Preview doesn't match the saved file.\n"))
        self.assertNotIn("filename", report.lower())

    def test_email_url_prefills_both_recipients_and_report(self) -> None:
        parsed = urlsplit(email_draft_url("2.6.0", "Feature request", "Add keyboard shortcuts."))
        query = parse_qs(parsed.query)
        self.assertEqual(parsed.scheme, "mailto")
        self.assertEqual(parsed.path, "nandiika.gupta@gmail.com,madhurprakash2005@gmail.com")
        self.assertEqual(query["subject"], ["Feature request: FileX"])
        self.assertIn("FileX version: 2.6.0", query["body"][0])
        self.assertIn("Add keyboard shortcuts.", query["body"][0])

    def test_dialog_requires_a_message_and_keeps_recipients_out_of_its_ui(self) -> None:
        dialog = self.dialog()
        self.assertFalse(dialog.open_button.isEnabled())
        self.assertFalse(dialog.save_draft_button.isEnabled())
        visible_text = " ".join(label.text() for label in dialog.findChildren(QLabel))
        self.assertNotIn("nandiika.gupta@gmail.com", visible_text)
        self.assertNotIn("madhurprakash2005@gmail.com", visible_text)
        dialog.description.setPlainText("It failed to save my result.")
        self.assertTrue(dialog.open_button.isEnabled())
        self.assertIn("It failed to save my result.", dialog.report())
        dialog.reject()

    def test_opening_an_email_draft_uses_the_user_supplied_description(self) -> None:
        dialog = self.dialog()
        dialog.category.setCurrentText("Bug report")
        dialog.description.setPlainText("The preview overlaps nearby text.")
        with patch("filex.gui.feedback_dialog.QDesktopServices.openUrl", return_value=True) as open_url:
            dialog.open_button.click()
        url = urlsplit(open_url.call_args.args[0].toString())
        query = parse_qs(url.query)
        self.assertEqual(url.scheme, "mailto")
        self.assertEqual(url.path, "nandiika.gupta@gmail.com,madhurprakash2005@gmail.com")
        self.assertEqual(query["subject"], ["Bug report: FileX"])
        self.assertIn("The preview overlaps nearby text.", query["body"][0])
        self.assertIn("not sent", dialog.status.text())
        dialog.reject()

    def test_local_draft_can_be_saved_reloaded_updated_and_deleted(self) -> None:
        dialog = self.dialog()
        dialog.category.setCurrentText("Feature request")
        dialog.description.setPlainText("Add keyboard shortcuts.")
        dialog.save_draft_button.click()
        self.assertIn("saved in FileX on this device", dialog.status.text())
        self.assertEqual(len(self.settings.value("feedback_drafts", [], list)), 1)
        dialog.reject()

        reopened = self.dialog()
        self.assertEqual(reopened.saved_drafts.count(), 2)
        reopened.saved_drafts.setCurrentIndex(1)
        reopened._load_saved_draft(1)
        self.assertEqual(reopened.category.currentText(), "Feature request")
        self.assertEqual(reopened.description.toPlainText(), "Add keyboard shortcuts.")
        reopened.description.setPlainText("Add configurable keyboard shortcuts.")
        reopened.save_draft_button.click()
        self.assertEqual(len(self.settings.value("feedback_drafts", [], list)), 1)

        reopened.delete_draft_button.click()
        self.assertEqual(self.settings.value("feedback_drafts", [], list), [])
        self.assertEqual(reopened.saved_drafts.count(), 1)
        reopened.reject()


if __name__ == "__main__":
    unittest.main()
