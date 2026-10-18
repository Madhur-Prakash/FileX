"""Metadata: see what a file carries (EXIF, GPS, camera; PDF title and author) and
edit it or strip it."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QAbstractItemView, QFormLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QWidget)

from ...services import pdf_edit
from ...services.image_edit import SAVE_FORMATS, describe, has_metadata, strip_metadata
from .. import paths
from ..jobs import JobResult
from ..runner import Runner
from .base import EditorDialog, section


class MetadataDialog(EditorDialog):
    def __init__(self, source: Path, runner: Runner, parent: QWidget | None = None) -> None:
        is_pdf = source.suffix.lower() == ".pdf"
        super().__init__("Metadata", source, runner, primary="Save" if is_pdf else "Remove all metadata", parent=parent)
        self.is_pdf = is_pdf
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

        if self.is_pdf:
            self._fill(self._pdf_facts())
            self.panel.addWidget(section("Document properties"))
            form = QFormLayout()
            self.fields: dict[str, QLineEdit] = {}
            for key, value in pdf_edit.read_metadata(source).items():
                field = QLineEdit(value)
                field.setPlaceholderText("(empty)")
                self.fields[key] = field
                form.addRow(key.capitalize(), field)
            self.panel.addLayout(form)
            clear = QPushButton("Clear every field")
            clear.clicked.connect(self._clear_fields)
            self.panel.addWidget(clear)
        else:
            self._fill(describe(source))
            carries = has_metadata(source)
            note = QLabel("This image carries camera, location or editing\ndetails. Removing them saves a clean copy."
                          if carries else "No EXIF, GPS or editing details found.")
            note.setObjectName("Subtle")
            self.panel.addWidget(section("Privacy"))
            self.panel.addWidget(note)
            self.primary_button.setEnabled(carries)
        self.panel.addStretch()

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

    def save(self) -> None:
        source = self.source
        if self.is_pdf:
            target = paths.output_path(source, ".pdf", "Edited")
            values = {key: field.text().strip() for key, field in self.fields.items()}

            def work(progress) -> JobResult:
                pdf_edit.write_metadata(source, target, values)
                return JobResult([target], f"Saved {target.name}")

            self.submit("Saving properties…", work)
            return
        suffix = source.suffix.lower() if source.suffix.lower() in SAVE_FORMATS else ".png"
        target = paths.output_path(source, suffix, "Clean")

        def work(progress) -> JobResult:
            strip_metadata(source, target)
            return JobResult([target], f"Saved {target.name} without metadata")

        self.submit("Removing metadata…", work)
