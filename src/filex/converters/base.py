"""Shared converter base types."""

from __future__ import annotations

from pathlib import Path

from ..converter import BaseConverter


class DocumentConverter(BaseConverter):
    """Base class for document format converters."""

    def convert(self, input_path: Path, output_path: Path) -> None:  # pragma: no cover - abstract bridge
        raise NotImplementedError
