"""Which options the wheel offers for a given set of files.

Two rings, as in the wheel itself: ``convert`` (other formats) and ``tools`` (things to
do to the file). Options that need an external program that is not installed stay on
the wheel, greyed out, with the reason as their hint.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from ..services.archive_tools import ARCHIVE_EXTS
from ..services.image_edit import READ_SUFFIXES, avif_supported, heif_supported
from ..services.image_tools import COMPRESSIBLE_EXTS
from ..services.presentation_tools import PRESENTATION_EXTS
from ..services.video_tools import VIDEO_EXTS

CONVERT, TOOLS = "convert", "tools"
JOB, EDITOR, PROMPT = "job", "editor", "prompt"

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


@dataclass(frozen=True, slots=True)
class Action:
    id: str
    label: str
    hint: str
    ring: str = CONVERT
    kind: str = JOB
    glyph: str = ""
    multi: bool = True          # can run on several files at once
    available: bool = True
    reason: str = ""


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


# --- external programs ------------------------------------------------------------


@functools.cache
def has_ffmpeg() -> bool:
    from ..services.video_tools import resolve_ffmpeg_path

    return resolve_ffmpeg_path() is not None


@functools.cache
def has_tesseract() -> bool:
    from ..services.ocr import resolve_tesseract_path

    return resolve_tesseract_path() is not None


@functools.cache
def has_rembg() -> bool:
    return importlib.util.find_spec("rembg") is not None


@functools.cache
def has_office(app: str) -> bool:
    """Microsoft Word, Excel or PowerPoint through COM automation, or LibreOffice."""
    if sys.platform == "win32" and importlib.util.find_spec("win32com") is not None:
        import winreg

        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f"{app}.Application"))
            return True
        except OSError:
            pass
    from ..services.libreoffice_tools import resolve_libreoffice_path

    return resolve_libreoffice_path() is not None


@functools.cache
def has_magick() -> bool:
    from ..services.favicon_tools import resolve_imagemagick_path

    return resolve_imagemagick_path() is not None


def _needs(action: Action, ok: bool, reason: str) -> Action:
    return action if ok else replace(action, available=False, reason=reason)


# --- the catalogue --------------------------------------------------------------------

_IMAGE_TARGETS = [
    (".png", "PNG"), (".jpg", "JPG"), (".webp", "WEBP"), (".heic", "HEIC"), (".avif", "AVIF"),
    (".tiff", "TIFF"), (".bmp", "BMP"), (".pdf", "PDF"), (".docx", "DOCX"), (".ico", "ICO"),
]
_SAME_FORMAT = {".jpeg": ".jpg", ".tif": ".tiff", ".heif": ".heic"}


def _to(suffix: str, label: str, hint: str | None = None) -> Action:
    return Action(f"to:{suffix.lstrip('.')}", label, hint or f"Save a {label} copy next to the original")


def _tool(id: str, label: str, glyph: str, hint: str, kind: str = JOB, multi: bool = True) -> Action:
    return Action(id, label, hint, ring=TOOLS, kind=kind, glyph=glyph, multi=multi)


COMPRESS = _tool("compress", "COMPRESS", "\ue73f", "Make the file smaller: pick a level or a size", PROMPT)
ZIP = _tool("zip", "ZIP", "\uf012", "Pack everything into one .zip")
_NEEDS_MAGICK = "Needs ImageMagick"
_GLYPH_MAGICK, _GLYPH_SHEET, _GLYPH_ZIP, _GLYPH_MERGE = chr(0xE771), chr(0xF0E2), chr(0xF012), chr(0xEA3C)


def _magick() -> Action:
    """Effects from the ImageMagick wrapper: blur, sepia, sketch, border and the rest."""
    return _needs(_tool("magick", "MAGICK", _GLYPH_MAGICK, "Effects: blur, sepia, sketch, border and more", PROMPT),
                  has_magick(), _NEEDS_MAGICK)


UPSCALE_HINT = "Bigger and sharper, up to 4K: AI or standard"


def _upscale() -> Action:
    """Upscale: AI (Real-ESRGAN) or standard; the dialog greys AI out when it isn't installed."""
    return _tool("upscale", "UPSCALE", chr(0xE8A3), UPSCALE_HINT, PROMPT)


def _sheet(hint: str) -> Action:
    """Several images into one: a contact sheet, a row, a column or a GIF."""
    return _needs(_tool("montage", "SHEET", _GLYPH_SHEET, hint, PROMPT), has_magick(), _NEEDS_MAGICK)


# --- folders --------------------------------------------------------------------------

_FOLDER_SCAN_LIMIT = 4000  # entries looked at when a folder is dragged: the wheel must open at once


def folder_contents(folder: Path) -> tuple[int, int]:
    """How many images and PDFs sit directly inside ``folder`` (not in its sub-folders)."""
    images = pdfs = 0
    try:
        with os.scandir(folder) as entries:
            for number, entry in enumerate(entries):
                if number >= _FOLDER_SCAN_LIMIT:
                    break
                suffix = os.path.splitext(entry.name)[1].lower()
                if suffix in READ_SUFFIXES:
                    images += 1
                elif suffix == ".pdf":
                    pdfs += 1
    except OSError:
        return 0, 0
    return images, pdfs


def _folder_actions(paths: list[Path]) -> list[Action]:
    """What a dragged folder (or several) gets: always ZIP, and more when it holds images
    or PDFs."""
    several = len(paths) > 1
    contents = [folder_contents(path) for path in paths]
    images = max(count for count, _ in contents)
    pdfs = max(count for _, count in contents)
    actions = []
    if images:
        actions.append(Action("folder:pdf", "PDF", "One PDF per folder, from the images inside" if several
                              else "Every image in the folder, as one PDF"))
    actions.append(replace(ZIP, hint="Pack these folders into one .zip" if several
                           else "Pack the whole folder into one .zip"))
    if several:
        actions.append(_tool("zip:each", "ZIP EACH", _GLYPH_ZIP, "One .zip for each folder"))
    if pdfs >= 2:
        actions.append(_tool("folder:merge", "MERGE", _GLYPH_MERGE, "One PDF from the PDFs inside"))
    if images >= 2:
        actions.append(_sheet("Contact sheet, strip or GIF of the images inside"))
    return actions


def _pdf_actions(path: Path | None) -> list[Action]:
    locked = False
    if path is not None:
        try:
            from ..services.pdf_edit import is_encrypted

            locked = is_encrypted(path)
        except Exception:
            locked = False
    actions = [
        _to(".docx", "DOCX", "Editable Word document, formatting kept"),
        _to(".jpg", "JPG", "Every page as a JPG image"),
        _to(".png", "PNG", "Every page as a PNG image"),
        _to(".txt", "TXT", "All the text, as a .txt file"),
        COMPRESS,
        _needs(_tool("edittext", "EDIT TEXT", chr(0xE8D2), "Click a line, type the fix: same font, same place",
                     EDITOR, multi=False), not locked, "Unlock it first"),
        _tool("pages", "PAGES", "\ue8a9", "Reorder, rotate, delete or extract pages", EDITOR, multi=False),
        _tool("split", "SPLIT", "\ue8c6", "One PDF per page (or per few pages)", PROMPT),
        _tool("watermark", "WATERMARK", "\ue81e", "Stamp text across every page", PROMPT),
        _tool("redact", "REDACT", "\ued1a", "Black out text for good", EDITOR, multi=False),
        _tool("metadata", "METADATA", "\ue8ec", "View or edit title, author and more", EDITOR, multi=False),
    ]
    actions.append(_tool("unlock", "UNLOCK", "\ue785", "Remove the password", PROMPT) if locked
                   else _tool("lock", "LOCK", "\ue72e", "Protect with a password", PROMPT))
    return actions


def _image_compress(suffixes: set[str]) -> Action | None:
    """Compress for images with these suffixes, or None if the compressor doesn't take one of
    them; greyed out when HEIC or AVIF support is missing."""
    if not suffixes or not suffixes <= COMPRESSIBLE_EXTS:
        return None
    if suffixes & {".heic", ".heif"} and not heif_supported():
        return _needs(COMPRESS, False, "Needs the pillow-heif package")
    if ".avif" in suffixes and not avif_supported():
        return _needs(COMPRESS, False, "This Pillow build cannot write AVIF")
    return COMPRESS


def _image_actions(suffix: str) -> list[Action]:
    own = _SAME_FORMAT.get(suffix, suffix)
    convert = []
    for target, label in _IMAGE_TARGETS:
        if target == own:
            continue
        action = _to(target, label, "Combine into a PDF" if target == ".pdf" else None)
        if target == ".heic":
            action = _needs(action, heif_supported(), "Needs the pillow-heif package")
        elif target == ".avif":
            action = _needs(action, avif_supported(), "This Pillow build cannot write AVIF")
        elif target == ".ico":
            action = replace(action, hint="Windows icon with every size from 16 to 256 px")
        convert.append(action)
    convert.append(_needs(_to(".txt", "TXT", "Read the text in the image (OCR)"), has_tesseract(), "Needs Tesseract OCR"))
    compress = _image_compress({suffix}) if suffix else None
    return convert + ([compress] if compress else []) + [
        _tool("crop", "CROP", "\ue7a8", "Crop with handles and aspect ratios", EDITOR, multi=False),
        _tool("edit", "EDIT", "\ue70f", "Rotate, flip, resize, colours", EDITOR, multi=False),
        _tool("annotate", "ANNOTATE", "\uee56", "Draw, arrows, boxes and text", EDITOR, multi=False),
        _tool("addbg", "ADD BG", "\ue91b", "Frame on a gradient with shadow", EDITOR, multi=False),
        _needs(_tool("removebg", "REMOVE BG", "\ue75c", "Cut out the subject (transparent PNG)"),
               has_rembg(), "Needs the rembg package"),
        _needs(_tool("newbg", "NEW BG", "\ue790", "Cut out the subject, put it on a colour", PROMPT),
               has_rembg(), "Needs the rembg package"),
        _tool("redact", "REDACT", "\ued1a", "Black out, blur or pixelate areas", EDITOR, multi=False),
        _tool("metadata", "METADATA", "\ue8ec", "See EXIF and GPS, strip it all", EDITOR, multi=False),
        _magick(),
        _upscale(),
    ]


def _single_kind_actions(kind: str, path: Path | None) -> list[Action]:
    suffix = path.suffix.lower() if path else ""

    def ffmpeg(action: Action) -> Action:
        return _needs(action, has_ffmpeg(), "Needs ffmpeg")

    if kind == "pdf":
        return _pdf_actions(path)
    if kind == "image":
        return _image_actions(suffix)
    if kind == "svg":
        return [_to(".png", "PNG"), _to(".jpg", "JPG"), _to(".webp", "WEBP"), _to(".pdf", "PDF"), _to(".ico", "ICO")]
    if kind == "word":
        actions = [_needs(_to(".pdf", "PDF"), has_office("Word"), "Needs Microsoft Word or LibreOffice")]
        if suffix == ".docx":
            actions += [_to(".txt", "TXT", "All the text, as a .txt file"), COMPRESS]
        return actions
    if kind == "excel":
        return [_needs(_to(".pdf", "PDF"), has_office("Excel"), "Needs Microsoft Excel or LibreOffice")]
    if kind == "presentation":
        slides = [_to(".pdf", "PDF", "One page per slide"),
                  _to(".jpg", "JPG", "Every slide as a JPG image"),
                  _to(".png", "PNG", "Every slide as a PNG image")]
        return [_needs(action, has_office("PowerPoint"), "Needs Microsoft PowerPoint or LibreOffice") for action in slides]
    if kind == "video":
        convert = [] if suffix == ".mp4" else [_to(".mp4", "MP4", "Plays everywhere (H.264)")]
        convert += [_to(".gif", "GIF", "Animated GIF (first 15 seconds)"), _to(".mp3", "MP3", "Just the sound")]
        tools = [COMPRESS, _upscale(), _tool("mute", "MUTE", "\ue74f", "Same video without sound")]
        return [ffmpeg(a) for a in convert + tools]
    if kind == "audio":
        targets = [(".mp3", "MP3"), (".wav", "WAV"), (".m4a", "M4A"), (".ogg", "OGG")]
        return [ffmpeg(_to(t, label)) for t, label in targets if t != suffix]
    if kind == "archive":
        return [COMPRESS, _tool("extract", "EXTRACT", "\ue838", "Unpack into a folder beside it")]
    if kind == "text":
        return [_to(".pdf", "PDF"), _to(".docx", "DOCX")]
    return []


def actions_for(paths: list[Path]) -> list[Action]:
    """Everything the wheel shows for ``paths``, convert ring first."""
    if not paths:
        return []
    kinds = {file_kind(path) for path in paths}
    if kinds == {"folder"}:
        return _ordered(_folder_actions(paths))
    if len(paths) == 1:
        actions = _single_kind_actions(kinds.pop(), paths[0])
        return _ordered(actions)

    if len(kinds) == 1:
        kind = kinds.pop()
        suffixes = {path.suffix.lower() for path in paths}
        actions = [a for a in _single_kind_actions(kind, paths[0] if len(suffixes) == 1 else None) if a.multi]
        if kind == "image":
            own = next(iter(suffixes)) if len(suffixes) == 1 else ""
            actions = [Action("combine:pdf", "PDF", "All images in one PDF, in the order you choose"),
                       Action("combine:docx", "DOCX", "All images in one Word document")]
            actions += [a for a in _image_actions(own) if a.multi and a.id not in ("to:pdf", "to:docx", "compress")]
            compress = _image_compress(suffixes)
            if compress:
                actions.append(compress)
            actions.append(_sheet("Contact sheet, strip or GIF from all of them"))
        if kind == "pdf":
            actions = [a for a in actions if a.id not in ("lock", "unlock")]
            actions.insert(0, Action("merge", "MERGE", "One PDF from all of them", ring=TOOLS, glyph="\uea3c"))
        return _ordered(_dedupe(actions + [ZIP]))

    images = {p.suffix.lower() for p in paths if file_kind(p) == "image"}
    compress = _image_compress(images) if images else COMPRESS
    compressible = compress is not None and all(
        file_kind(p) in ("pdf", "image", "video", "archive") or p.suffix.lower() == ".docx" for p in paths)
    return _ordered([compress, ZIP] if compressible else [ZIP])


def _dedupe(actions: list[Action]) -> list[Action]:
    seen, unique = set(), []
    for action in actions:
        if action.id not in seen:
            seen.add(action.id)
            unique.append(action)
    return unique


def _ordered(actions: list[Action]) -> list[Action]:
    return [a for a in actions if a.ring == CONVERT] + [a for a in actions if a.ring == TOOLS]


def rings(actions: list[Action]) -> list[list[Action]]:
    """The non-empty rings, convert first."""
    return [ring for ring in ([a for a in actions if a.ring == CONVERT], [a for a in actions if a.ring == TOOLS]) if ring]


_PLURALS = {
    "pdf": "PDFs", "image": "images", "svg": "SVGs", "word": "documents", "excel": "spreadsheets",
    "presentation": "presentations", "video": "videos", "audio": "audio files", "archive": "ZIP archives", "text": "text files",
    "folder": "folders", "other": "files",
}


def describe_selection(paths: list[Path]) -> str:
    if len(paths) == 1:
        return paths[0].name
    kinds = {file_kind(p) for p in paths}
    if len(kinds) == 1:
        return f"{len(paths)} {_PLURALS[kinds.pop()]}"
    return f"{len(paths)} {'items' if 'folder' in kinds else 'files'}"
