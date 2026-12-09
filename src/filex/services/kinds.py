"""What kind of file something is, by extension: the one answer the desktop app's wheel
and the command line both use, so they offer the same conversions."""

from __future__ import annotations

from pathlib import Path

from .archive_tools import ARCHIVE_EXTS
from .image_edit import READ_SUFFIXES
from .presentation_tools import PRESENTATION_EXTS
from .video_tools import VIDEO_EXTS

AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".wma"}
WORD_EXTS = {".docx", ".doc", ".rtf", ".odt"}
EXCEL_EXTS = {".xlsx", ".xls", ".xlsm", ".ods"}
TEXT_EXTS = {".txt", ".md", ".log", ".csv"}

KIND_NAMES = {
    "pdf": "PDF", "image": "Image", "svg": "SVG", "word": "Document", "excel": "Spreadsheet",
    "presentation": "Presentation",
    "video": "Video", "audio": "Audio", "archive": "ZIP archive", "text": "Text", "folder": "Folder",
    "other": "File",
}

# What each kind converts to. Pages of a PDF and slides of a deck become several images,
# so to JPG or PNG they make a folder when there is more than one.
IMAGE_TARGETS = (".png", ".jpg", ".webp", ".heic", ".avif", ".tiff", ".bmp", ".ico", ".pdf", ".docx", ".txt")
TARGETS: dict[str, tuple[str, ...]] = {
    "pdf": (".docx", ".jpg", ".png", ".txt"),
    "image": IMAGE_TARGETS,
    "svg": (".png", ".jpg", ".webp", ".pdf", ".ico"),
    "word": (".pdf", ".txt"),  # TXT from DOCX only
    "excel": (".pdf",),
    "presentation": (".pdf", ".jpg", ".png"),
    "video": (".mp4", ".gif", ".mp3"),
    "audio": (".mp3", ".wav", ".m4a", ".ogg"),
    "text": (".pdf", ".docx"),
}


def file_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if path.is_dir():
        return "folder"
    if suffix == ".pdf":
        return "pdf"
    if suffix in READ_SUFFIXES:
        return "image"
    if suffix == ".svg":
        return "svg"
    if suffix in WORD_EXTS:
        return "word"
    if suffix in EXCEL_EXTS:
        return "excel"
    if suffix in PRESENTATION_EXTS:
        return "presentation"
    if suffix in VIDEO_EXTS:
        return "video"
    if suffix in AUDIO_EXTS:
        return "audio"
    if suffix in ARCHIVE_EXTS:
        return "archive"
    if suffix in TEXT_EXTS:
        return "text"
    return "other"


def targets_for(path: Path) -> tuple[str, ...]:
    """The formats ``path`` converts to, without its own."""
    kind = file_kind(path)
    found = TARGETS.get(kind, ())
    if kind == "word" and path.suffix.lower() != ".docx":
        found = tuple(t for t in found if t != ".txt")
    own = path.suffix.lower()
    same = {own} | ({".jpg", ".jpeg"} if own in (".jpg", ".jpeg") else set()) | (
        {".tif", ".tiff"} if own in (".tif", ".tiff") else set())
    return tuple(t for t in found if t not in same)
