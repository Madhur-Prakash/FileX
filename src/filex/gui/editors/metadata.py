"""Metadata: see what a file carries (EXIF, GPS, camera; PDF title and author; DOCX
properties) and edit it or strip it."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QAbstractItemView, QFormLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QWidget)

from ...services import pdf_edit
from ...services.image_edit import (IMAGE_METADATA_FIELDS, SAVE_FORMATS, describe, has_metadata,
                                    read_image_fields, strip_metadata, write_image_fields)
from ...services.image_tools import (DOCX_METADATA_FIELDS, describe_docx, read_docx_metadata,
                                     write_docx_metadata)
from .. import paths
from ..jobs import JobResult
from ..runner import Runner
from .base import EditorDialog, section

_FIELD_LABELS = {
    "title": "Title",
    "author": "Author",
    "subject": "Subject",
    "keywords": "Keywords",
    "creator": "Creator",
    "producer": "Producer",
    "artist": "Artist",
    "copyright": "Copyright",
    "description": "Description",
    "date_taken": "Date taken",
    "category": "Category",
}


class MetadataDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        suffix = source.suffix.lower()
        self.is_pdf = suffix == ".pdf"
        self.is_docx = suffix == ".docx"
        self.is_image = not self.is_pdf and not self.is_docx

        primary = "Save" if (self.is_pdf or self.is_docx) else "Save"
        super().__init__("Metadata", source, runner, primary=primary, parent=parent)
        self.resize(900, 620)
        table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels(["Field", "Value"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(False)
        self.table = table
        self.set_canvas(table)

        self.fields: dict[str, QLineEdit] = {}

        if self.is_pdf:
            self._init_pdf()
        elif self.is_docx:
            self._init_docx()
        else:
            self._init_image()
        self.panel.addStretch()

    def _init_pdf(self) -> None:
        self._fill(self._pdf_facts())
        self.panel.addWidget(section("Document properties"))
        form = QFormLayout()
        for key, value in pdf_edit.read_metadata(self.source).items():
            field = QLineEdit(value)
            field.setPlaceholderText("(empty)")
            self.fields[key] = field
            form.addRow(_FIELD_LABELS.get(key, key.capitalize()), field)
        self.panel.addLayout(form)
        clear = QPushButton("Clear every field")
        clear.clicked.connect(self._clear_fields)
        self.panel.addWidget(clear)

    def _init_docx(self) -> None:
        self._fill(describe_docx(self.source))
        self.panel.addWidget(section("Document properties"))
        form = QFormLayout()
        current = read_docx_metadata(self.source)
        for key in DOCX_METADATA_FIELDS:
            field = QLineEdit(current.get(key, ""))
            field.setPlaceholderText("(empty)")
            self.fields[key] = field
            form.addRow(_FIELD_LABELS.get(key, key.capitalize()), field)
        self.panel.addLayout(form)
        clear = QPushButton("Clear every field")
        clear.clicked.connect(self._clear_fields)
        self.panel.addWidget(clear)

    def _init_image(self) -> None:
        self._fill(describe(self.source))
        self.panel.addWidget(section("Edit fields"))
        form = QFormLayout()
        current = read_image_fields(self.source)
        for key in IMAGE_METADATA_FIELDS:
            field = QLineEdit(current.get(key, ""))
            field.setPlaceholderText("(empty)")
            self.fields[key] = field
            form.addRow(_FIELD_LABELS.get(key, key.capitalize()), field)
        self.panel.addLayout(form)

        self.panel.addWidget(section("Privacy"))
        carries = has_metadata(self.source)
        note = QLabel("This image carries camera, location or editing\ndetails."
                      if carries else "No EXIF, GPS or editing details found.")
        note.setObjectName("Subtle")
        self.panel.addWidget(note)
        if carries:
            strip_button = QPushButton("Remove all metadata")
            strip_button.clicked.connect(self._strip_all)
            self.panel.addWidget(strip_button)

    def _clear_fields(self) -> None:
        for field in self.fields.values():
            field.clear()

    def _pdf_facts(self) -> list[tuple[str, str]]:
        import pymupdf

        with pymupdf.open(self.source) as doc:
            facts = [("Pages", str(len(doc))), ("Encrypted", "yes" if doc.needs_pass else "no"),
                     ("PDF version", (doc.metadata or {}).get("format", "") or "?")]
            if len(doc):
                rect = doc[0].rect
                facts.append(("Page size", f"{rect.width:.0f} × {rect.height:.0f} pt"))
            facts += [(key.capitalize(), value) for key, value in (doc.metadata or {}).items()
                      if value and key not in ("format", "encryption")]
        facts.append(("File size", f"{self.source.stat().st_size / 1024:.1f} KB"))
        return facts

    def _fill(self, rows: list[tuple[str, str]]) -> None:
        self.table.setRowCount(len(rows))
        for index, (name, value) in enumerate(rows):
            self.table.setItem(index, 0, QTableWidgetItem(name))
            self.table.setItem(index, 1, QTableWidgetItem(value))

    def reset(self) -> None:
        if self.is_pdf:
            for key, value in pdf_edit.read_metadata(self.source).items():
                self.fields[key].setText(value)
        elif self.is_docx:
            for key, value in read_docx_metadata(self.source).items():
                if key in self.fields:
                    self.fields[key].setText(value)
        elif self.is_image:
            for key, value in read_image_fields(self.source).items():
                if key in self.fields:
                    self.fields[key].setText(value)

    def save(self) -> None:
        source = self.source
        if self.is_pdf:
            target = paths.output_path(source, ".pdf", "Edited")
            values = {key: field.text().strip() for key, field in self.fields.items()}

            def work(progress) -> JobResult:
                pdf_edit.write_metadata(source, target, values)
                return JobResult([target], f"Saved {target.name}")

            self.submit("Saving properties\u2026", work)
            return

        if self.is_docx:
            target = paths.output_path(source, ".docx", "Edited")
            values = {key: field.text().strip() for key, field in self.fields.items()}

            def work(progress) -> JobResult:
                write_docx_metadata(source, target, values)
                return JobResult([target], f"Saved {target.name}")

            self.submit("Saving properties\u2026", work)
            return

        suffix = source.suffix.lower() if source.suffix.lower() in SAVE_FORMATS else ".png"
        target = paths.output_path(source, suffix, "Edited")
        values = {key: field.text().strip() for key, field in self.fields.items()}

        def work(progress) -> JobResult:
            write_image_fields(source, target, values)
            return JobResult([target], f"Saved {target.name} with updated metadata")

        self.submit("Saving metadata\u2026", work)

    def _strip_all(self) -> None:
        source = self.source
        suffix = source.suffix.lower() if source.suffix.lower() in SAVE_FORMATS else ".png"
        target = paths.output_path(source, suffix, "Clean")

        def work(progress) -> JobResult:
            strip_metadata(source, target)
            return JobResult([target], f"Saved {target.name} without metadata")

        self.submit("Removing metadata\u2026", work)
