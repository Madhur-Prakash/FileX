"""Input discovery and format detection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .exceptions import InputNotFoundError, UnsupportedFormatError

SUPPORTED_FORMATS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".xls": "xlsx",
    ".xlsm": "xlsx",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".tif": "image",
    ".tiff": "image",
    ".bmp": "image",
    ".webp": "image",
    ".svg": "svg",
    ".pptx": "pptx",
    ".ppt": "pptx",
    ".pptm": "pptx",
    ".ppsx": "pptx",
    ".pps": "pptx",
    ".ppsm": "pptx",
    ".potx": "pptx",
    ".pot": "pptx",
    ".odp": "pptx",
    ".mp4": "video",
    ".mov": "video",
    ".avi": "video",
    ".mkv": "video",
    ".webm": "video",
    ".m4v": "video",
    ".flv": "video",
    ".wmv": "video",
}


@dataclass(frozen=True, slots=True)
class DiscoveredInput:
    path: Path
    input_format: str


def discover_input(input_value: str | Path) -> DiscoveredInput:
    path = Path(input_value).expanduser().resolve()
    if not path.exists():
        raise InputNotFoundError(f"Input file not found: {path}")

    input_format = SUPPORTED_FORMATS.get(path.suffix.lower())
    if input_format is None:
        raise UnsupportedFormatError(f"Unsupported input format: {path.suffix or '<none>'}")

    return DiscoveredInput(path=path, input_format=input_format)
