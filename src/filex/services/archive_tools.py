"""ZIP archive repacking and nested-media compression."""

from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

from ..exceptions import ConvertXError
from ..utils import ensure_parent
from .image_tools import reencode_image_bytes
from .pdf_tools import compress_pdf
from .video_tools import VIDEO_EXTS, compress_video

ARCHIVE_EXTS = {".zip"}

_DEFLATE_LEVEL = 9
_COPY_CHUNK = 1024 * 1024
_MAX_IMAGE_BYTES = 128 * 1024 * 1024  # bigger images are copied, not re-encoded in memory
_MAX_NESTED_DEPTH = 3  # guards against deeply nested archives

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}
# ZIP-based formats that can be repacked by recursing into this module. ODF and EPUB
# are excluded on purpose — they require an uncompressed `mimetype` entry first.
_NESTED_ZIP_EXTS = {".zip", ".docx", ".xlsx", ".pptx"}
# Entries already held in a compressed form — deflating them again only costs time
_PRECOMPRESSED_EXTS = _IMAGE_EXTS | _NESTED_ZIP_EXTS | VIDEO_EXTS | {
    ".gif", ".avif", ".heic", ".pdf",
    ".gz", ".tgz", ".bz2", ".xz", ".zst", ".7z", ".rar",
    ".mp3", ".aac", ".m4a", ".ogg", ".opus", ".flac",
    ".woff", ".woff2",
}


def compress_zip(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
    depth: int = 0,
) -> None:
    """Repack a ZIP at maximum deflate, re-encoding media it contains.

    Every entry is recompressed losslessly; at quality below 100 images, PDFs,
    videos, and nested ZIP-based files are also re-encoded, and each result is
    kept only when it is smaller than the entry it replaces.
    """
    ensure_parent(output_path)

    try:
        source = zipfile.ZipFile(input_path, "r")
    except zipfile.BadZipFile as exc:
        raise ConvertXError(f"{input_path.name} is not a readable ZIP archive: {exc}") from exc

    with source:
        items = source.infolist()
        if any(item.flag_bits & 0x1 for item in items):
            raise ConvertXError(
                f"{input_path.name} is password-protected — FileX cannot repack encrypted archives"
            )

        total = max(1, len(items))
        with tempfile.TemporaryDirectory(prefix="filex_zip_") as tmpdir_name:
            tmpdir = Path(tmpdir_name)
            with zipfile.ZipFile(
                output_path,
                "w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=_DEFLATE_LEVEL,
                allowZip64=True,
            ) as dest:
                dest.comment = source.comment
                for i, item in enumerate(items, 1):
                    _repack_entry(source, dest, item, quality, tmpdir, depth)
                    if on_progress:
                        on_progress(i, total)


def _repack_entry(
    source: zipfile.ZipFile,
    dest: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    quality: int,
    tmpdir: Path,
    depth: int,
) -> None:
    info = _new_info(item)

    if item.is_dir():
        info.compress_type = zipfile.ZIP_STORED
        dest.writestr(info, b"")
        return

    ext = Path(item.filename).suffix.lower()
    replacement = _recompress_entry(source, item, ext, quality, tmpdir, depth) if quality < 100 else None

    if isinstance(replacement, bytes):
        info.compress_type = _compress_type_for(ext, None)
        dest.writestr(info, replacement, compresslevel=_DEFLATE_LEVEL)
        return

    if isinstance(replacement, Path):
        info.file_size = replacement.stat().st_size
        info.compress_type = _compress_type_for(ext, None)
        _set_level(info)
        try:
            with replacement.open("rb") as stream, dest.open(info, "w") as target:
                shutil.copyfileobj(stream, target, _COPY_CHUNK)
        finally:
            replacement.unlink(missing_ok=True)
        return

    info.file_size = item.file_size
    info.compress_type = _compress_type_for(ext, item)
    _set_level(info)
    with source.open(item, "r") as stream, dest.open(info, "w") as target:
        shutil.copyfileobj(stream, target, _COPY_CHUNK)


def _recompress_entry(
    source: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    ext: str,
    quality: int,
    tmpdir: Path,
    depth: int,
) -> bytes | Path | None:
    """Return smaller replacement bytes/file for an entry, or None to copy it as-is."""
    baseline = max(1, item.compress_size or item.file_size)

    if ext in _IMAGE_EXTS:
        if item.file_size > _MAX_IMAGE_BYTES:
            return None
        try:
            data = source.read(item.filename)
        except Exception:
            return None
        encoded = reencode_image_bytes(data, ext, quality)
        return encoded if encoded is not None and len(encoded) < baseline else None

    if depth >= _MAX_NESTED_DEPTH:
        return None

    if ext == ".pdf":
        return _recompress_file(source, item, ext, tmpdir, baseline, lambda i, o: compress_pdf(i, o, quality=quality))

    if ext in _NESTED_ZIP_EXTS:
        return _recompress_file(
            source, item, ext, tmpdir, baseline,
            lambda i, o: compress_zip(i, o, quality=quality, depth=depth + 1),
        )

    if ext in VIDEO_EXTS:
        return _recompress_file(source, item, ext, tmpdir, baseline, lambda i, o: compress_video(i, o, quality=quality))

    return None


def _recompress_file(
    source: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    ext: str,
    tmpdir: Path,
    baseline: int,
    run: Callable[[Path, Path], None],
) -> Path | None:
    """Extract an entry, run a compressor over it, and keep the result when smaller."""
    extracted = _temp_path(tmpdir, ext)
    produced = _temp_path(tmpdir, ext)
    try:
        with source.open(item, "r") as stream, extracted.open("wb") as target:
            shutil.copyfileobj(stream, target, _COPY_CHUNK)
        run(extracted, produced)
        if produced.exists() and produced.stat().st_size < baseline:
            extracted.unlink(missing_ok=True)
            return produced
    except Exception:
        # A missing ffmpeg, an unreadable nested file, or an encrypted inner ZIP —
        # the entry is simply copied across untouched.
        pass
    extracted.unlink(missing_ok=True)
    produced.unlink(missing_ok=True)
    return None


def _temp_path(tmpdir: Path, ext: str) -> Path:
    fd, name = tempfile.mkstemp(dir=tmpdir, suffix=ext or ".bin")
    os.close(fd)
    return Path(name)


def _compress_type_for(ext: str, item: zipfile.ZipInfo | None) -> int:
    # The source archive already proved this entry is worth deflating
    if item is not None and item.compress_type != zipfile.ZIP_STORED and item.file_size:
        if item.compress_size < item.file_size * 0.95:
            return zipfile.ZIP_DEFLATED
    return zipfile.ZIP_STORED if ext in _PRECOMPRESSED_EXTS else zipfile.ZIP_DEFLATED


def _new_info(item: zipfile.ZipInfo) -> zipfile.ZipInfo:
    date_time = item.date_time if item.date_time[0] >= 1980 else (1980, 1, 1, 0, 0, 0)
    info = zipfile.ZipInfo(item.filename, date_time=date_time)
    info.external_attr = item.external_attr
    info.internal_attr = item.internal_attr
    info.create_system = item.create_system
    info.comment = item.comment
    return info


def _set_level(info: zipfile.ZipInfo) -> None:
    # zipfile only applies the archive-level compresslevel to ZipInfo objects it creates itself
    try:
        info._compresslevel = _DEFLATE_LEVEL
    except AttributeError:
        pass
