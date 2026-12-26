"""A private, user-controlled way to prepare feedback for the FileX maintainers."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote, urlencode
from uuid import uuid4

from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QPushButton, QVBoxLayout)

from . import theme

_FEEDBACK_RECIPIENTS = ("nandiika.gupta@gmail.com", "madhurprakash2005@gmail.com")
_CATEGORIES = ("Bug report", "Feature request", "General feedback")
_SUBJECTS = {
    "Bug report": "Bug report: FileX",
    "Feature request": "Feature request: FileX",
    "General feedback": "Feedback: FileX",
}
_DRAFTS_KEY = "feedback_drafts"
_DRAFT_LIMIT = 20


def format_feedback(version: str, category: str, description: str) -> str:
    """Build the exact report content; never include file or machine details."""
    return (f"FileX version: {version or 'unknown'}\n"
            f"Category: {category}\n\n"
            f"{description.strip()}\n")


def email_draft_url(version: str, category: str, description: str) -> str:
    body = format_feedback(version, category, description)
    query = urlencode({"subject": _SUBJECTS[category], "body": body}, quote_via=quote, safe="")
    return f"mailto:{','.join(_FEEDBACK_RECIPIENTS)}?{query}"


class FeedbackDialog(QDialog):
    def __init__(self, version: str, settings: QSettings, parent=None) -> None:
        super().__init__(parent)
        self.version = version
        self.settings = settings
        self._active_draft_id: str | None = None
        self.setWindowTitle("Report a bug / Share feedback")
        self.setWindowIcon(theme.app_icon())
        self.resize(560, 440)

        layout = QVBoxLayout(self)
        intro = QLabel(
            "Describe a FileX bug or share an idea. Save it locally to finish later, or open "
            "an email draft to review and send. The report contains only the FileX version, "
            "category and your message—never a PDF, filename, logs or screenshots."
        )
        intro.setObjectName("Subtle")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        saved_row = QHBoxLayout()
        saved_row.addWidget(QLabel("Saved drafts"))
        self.saved_drafts = QComboBox()
        self.saved_drafts.activated.connect(self._load_saved_draft)
        saved_row.addWidget(self.saved_drafts, 1)
        self.delete_draft_button = QPushButton("Delete")
        self.delete_draft_button.setEnabled(False)
        self.delete_draft_button.clicked.connect(self._delete_saved_draft)
        saved_row.addWidget(self.delete_draft_button)
        layout.addLayout(saved_row)

        layout.addWidget(QLabel("Feedback type"))
        self.category = QComboBox()
        self.category.addItems(_CATEGORIES)
        layout.addWidget(self.category)

        layout.addWidget(QLabel("What would you like to report?"))
        self.description = QPlainTextEdit()
        self.description.setPlaceholderText("Describe what happened or what you would like to see.")
        layout.addWidget(self.description, 1)

        self.status = QLabel("Saved drafts stay on this device. Email drafts open in your default email app.")
        self.status.setObjectName("Subtle")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        self.save_draft_button = QPushButton("Save draft")
        self.open_button = QPushButton("Open email draft")
        self.open_button.setObjectName("Primary")
        close_button = QPushButton("Close")
        buttons.addStretch()
        buttons.addWidget(self.save_draft_button)
        buttons.addWidget(close_button)
        buttons.addWidget(self.open_button)
        layout.addLayout(buttons)

        self.description.textChanged.connect(self._update_buttons)
        self.save_draft_button.clicked.connect(self._save_draft)
        self.open_button.clicked.connect(self._open_email_draft)
        close_button.clicked.connect(self.reject)
        self._refresh_saved_drafts()
        self._update_buttons()

    def report(self) -> str:
        return format_feedback(self.version, self.category.currentText(), self.description.toPlainText())

    def _update_buttons(self) -> None:
        enabled = bool(self.description.toPlainText().strip())
        self.save_draft_button.setEnabled(enabled)
        self.open_button.setEnabled(enabled)

    def _stored_drafts(self) -> list[dict[str, str]]:
        drafts = self.settings.value(_DRAFTS_KEY, [], list) or []
        return [draft for draft in drafts if isinstance(draft, dict) and draft.get("id")]

    def _refresh_saved_drafts(self, selected_id: str | None = None) -> None:
        self.saved_drafts.blockSignals(True)
        self.saved_drafts.clear()
        self.saved_drafts.addItem("Choose a saved draft…", "")
        selected_index = 0
        for index, draft in enumerate(self._stored_drafts(), start=1):
            label = f"{draft.get('category', 'Feedback')} · {draft.get('saved_at', '')}".strip(" ·")
            self.saved_drafts.addItem(label, str(draft["id"]))
            if draft["id"] == selected_id:
                selected_index = index
        self.saved_drafts.setCurrentIndex(selected_index)
        self.saved_drafts.blockSignals(False)
        self.delete_draft_button.setEnabled(selected_index > 0)

    def _load_saved_draft(self, index: int) -> None:
        draft_id = self.saved_drafts.itemData(index)
        draft = next((item for item in self._stored_drafts() if item["id"] == draft_id), None)
        if draft is None:
            self._active_draft_id = None
            self.delete_draft_button.setEnabled(False)
            return
        category = str(draft.get("category", "General feedback"))
        self.category.setCurrentText(category if category in _CATEGORIES else "General feedback")
        self.description.setPlainText(str(draft.get("description", "")))
        self._active_draft_id = str(draft_id)
        self.delete_draft_button.setEnabled(True)
        self.status.setText("Loaded a local draft. Save changes or open it in your email app.")

    def _save_draft(self) -> None:
        drafts = self._stored_drafts()
        draft_id = self._active_draft_id or uuid4().hex
        draft = {
            "id": draft_id,
            "category": self.category.currentText(),
            "description": self.description.toPlainText().strip(),
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        existing = next((index for index, item in enumerate(drafts) if item["id"] == draft_id), None)
        if existing is not None:
            drafts.pop(existing)
        drafts.append(draft)
        drafts = drafts[-_DRAFT_LIMIT:]
        if not self._persist_drafts(drafts):
            return
        self._active_draft_id = draft_id if any(item["id"] == draft_id for item in drafts) else None
        self._refresh_saved_drafts(self._active_draft_id)
        self.status.setText("Feedback draft saved in FileX on this device.")

    def _persist_drafts(self, drafts: list[dict[str, str]]) -> bool:
        self.settings.setValue(_DRAFTS_KEY, drafts)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            QMessageBox.critical(self, "Couldn't save feedback draft",
                                 "FileX couldn't save the draft to its local settings. Check that you have "
                                 "permission to write to your user settings folder.")
            return False
        return True

    def _delete_saved_draft(self) -> None:
        if self._active_draft_id is None:
            return
        drafts = [draft for draft in self._stored_drafts() if draft["id"] != self._active_draft_id]
        if not self._persist_drafts(drafts):
            return
        self._active_draft_id = None
        self.category.setCurrentText("Bug report")
        self.description.clear()
        self._refresh_saved_drafts()
        self.status.setText("Saved draft deleted from this device.")

    def _open_email_draft(self) -> None:
        url = QUrl(email_draft_url(self.version, self.category.currentText(), self.description.toPlainText()))
        if not QDesktopServices.openUrl(url):
            QMessageBox.warning(self, "Couldn't open email",
                                "FileX couldn't open an email draft. Set a default email app in Windows, "
                                "then try again.")
            return
        self.status.setText("Email draft opened. FileX has not sent it; review it and choose Send in your email app.")
