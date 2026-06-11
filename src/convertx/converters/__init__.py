"""Builtin converters for ConvertX."""

from __future__ import annotations

from .pdf_to_docx import PDFToDocxConverter


def load_builtin_converters() -> None:
    """Import builtin converter modules so they register themselves."""
    _ = PDFToDocxConverter
