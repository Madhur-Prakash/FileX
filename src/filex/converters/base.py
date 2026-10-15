"""Shared converter base types."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..converter import BaseConverter


class DocumentConverter(BaseConverter):
    """Base class for document format converters."""

    def convert(
        self,
        input_path: Path,
        output_path: Path,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> None:  # pragma: no cover - abstract bridge
        raise NotImplementedError
