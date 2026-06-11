"""PDF to DOCX converter."""

from __future__ import annotations

from pathlib import Path

from ..converter import BaseConverter, register_converter
from ..exceptions import ConversionFailedError
from ..services.pdf_parser import extract_pages_text
from ..services.word_writer import write_docx


@register_converter
class PDFToDocxConverter(BaseConverter):
    input_format = "pdf"
    output_format = "docx"

    def convert(self, input_path: Path, output_path: Path) -> None:
        try:
            pages = extract_pages_text(input_path)
            write_docx(pages, output_path)
        except Exception as exc:  # pragma: no cover - defensive wrapper
            raise ConversionFailedError(f"Failed to convert {input_path.name}: {exc}") from exc
