"""PDF to DOCX converter."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..converter import BaseConverter, register_converter
from ..exceptions import ConversionFailedError
from ..services.pdf_to_word import pdf_to_docx


@register_converter
class PDFToDocxConverter(BaseConverter):
    input_format = "pdf"
    output_format = "docx"

    def convert(
        self,
        input_path: Path,
        output_path: Path,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> None:
        try:
            pdf_to_docx(input_path, output_path, on_progress=on_progress)
        except Exception as exc:  # pragma: no cover - defensive wrapper
            raise ConversionFailedError(f"Failed to convert {input_path.name}: {exc}") from exc
