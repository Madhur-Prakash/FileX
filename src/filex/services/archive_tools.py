"""ZIP archive repacking and nested-media compression."""

from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
import zlib
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

from ..exceptions import ConvertXError
from ..utils import ensure_parent
from .image_tools import reencode_image_bytes
from .pdf_tools import compress_pdf
from .video_tools import VIDEO_EXTS, compress_video

ARCHIVE_EXTS = {".zip"}

# Level 6 is zlib's default. Level 9 costs several times the CPU on a multi-GB
# archive for roughly 1% more on the mixed payload a real archive holds.
_DEFLATE_LEVEL = 6
_COPY_CHUNK = 1024 * 1024
_MAX_IMAGE_BYTES = 128 * 1024 * 1024  # bigger images are copied, not re-encoded in memory
_MAX_NESTED_DEPTH = 3  # guards against deeply nested archives
_SAMPLE_BYTES = 256 * 1024  # probe size for "does this entry deflate at all?"
_SAMPLE_MIN_SIZE = 4 * 1024 * 1024  # only probe entries big enough for the answer to matter
_SAMPLE_RATIO = 0.95  # a sample must shrink past this for the entry to be worth deflating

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

# Share of one entry's progress given to extracting it, to running the nested
# compressor over it, and to writing the result back into the archive.
_EXTRACT_SHARE = 0.35
_COMPRESS_SHARE = 0.85


def compress_zip(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
    depth: int = 0,
) -> None:
    """Repack a ZIP, re-encoding the media it contains.

    Entries worth deflating are deflated; entries already held in a compressed
    form are stored. At quality below 100 images, PDFs, videos, and nested
    ZIP-based files are re-encoded too, and each result is kept only when it is
    smaller than the entry it replaces. Progress is reported in bytes, so the
    caller's bar keeps moving through a single multi-gigabyte entry.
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

        total_bytes = max(1, sum(item.file_size for item in items))
        done_bytes = 0

        with _scratch_dir(output_path) as tmpdir:
            with zipfile.ZipFile(
                output_path,
                "w",
                compression=zipfile.ZIP_DEFLATED,
                compresslevel=_DEFLATE_LEVEL,
                allowZip64=True,
            ) as dest:
                dest.comment = source.comment
                for item in items:
                    report = _entry_reporter(on_progress, done_bytes, item.file_size, total_bytes)
                    _repack_entry(source, dest, item, quality, tmpdir, depth, report)
                    done_bytes += item.file_size
                    if on_progress:
                        on_progress(min(done_bytes, total_bytes), total_bytes)


def _repack_entry(
    source: zipfile.ZipFile,
    dest: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    quality: int,
    tmpdir: Path,
    depth: int,
    report: Callable[[float], None] | None,
) -> None:
    info = _new_info(item)

    if item.is_dir():
        info.compress_type = zipfile.ZIP_STORED
        dest.writestr(info, b"")
        return

    ext = Path(item.filename).suffix.lower()
    replacement = (
        _recompress_entry(source, item, ext, quality, tmpdir, depth, report) if quality < 100 else None
    )

    if isinstance(replacement, bytes):
        info.compress_type = _compress_type_for(ext, None, None)
        dest.writestr(info, replacement, compresslevel=_DEFLATE_LEVEL)
        return

    if isinstance(replacement, Path):
        info.file_size = replacement.stat().st_size
        info.compress_type = _compress_type_for(ext, None, None)
        _set_level(info)
        try:
            with replacement.open("rb") as stream, dest.open(info, "w") as target:
                _copy_stream(stream, target, info.file_size, report, _COMPRESS_SHARE, 1.0)
        finally:
            replacement.unlink(missing_ok=True)
        return

    info.file_size = item.file_size
    info.compress_type = _compress_type_for(ext, item, source)
    _set_level(info)
    with source.open(item, "r") as stream, dest.open(info, "w") as target:
        _copy_stream(stream, target, item.file_size, report, 0.0, 1.0)


def _recompress_entry(
    source: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    ext: str,
    quality: int,
    tmpdir: Path,
    depth: int,
    report: Callable[[float], None] | None,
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
        run = lambda i, o, cb: compress_pdf(i, o, quality=quality, on_progress=cb)  # noqa: E731
    elif ext in _NESTED_ZIP_EXTS:
        run = lambda i, o, cb: compress_zip(i, o, quality=quality, on_progress=cb, depth=depth + 1)  # noqa: E731
    elif ext in VIDEO_EXTS:
        run = lambda i, o, cb: compress_video(i, o, quality=quality, on_progress=cb)  # noqa: E731
    else:
        return None

    return _recompress_file(source, item, ext, tmpdir, baseline, run, report)


def _recompress_file(
    source: zipfile.ZipFile,
    item: zipfile.ZipInfo,
    ext: str,
    tmpdir: Path,
    baseline: int,
    run: Callable[[Path, Path, Callable[[int, int], None] | None], None],
    report: Callable[[float], None] | None,
) -> Path | None:
    """Extract an entry, run a compressor over it, and keep the result when smaller."""
    extracted = _temp_path(tmpdir, ext)
    produced = _temp_path(tmpdir, ext)
    try:
        with source.open(item, "r") as stream, extracted.open("wb") as target:
            _copy_stream(stream, target, item.file_size, report, 0.0, _EXTRACT_SHARE)
        run(extracted, produced, _nested_reporter(report, _EXTRACT_SHARE, _COMPRESS_SHARE))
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


def _copy_stream(
    stream,
    target,
    size: int,
    report: Callable[[float], None] | None,
    low: float,
    high: float,
) -> None:
    """Copy in chunks, reporting progress across the [low, high] slice of an entry."""
    if report is None or not size:
        shutil.copyfileobj(stream, target, _COPY_CHUNK)
        return

    moved = 0
    while True:
        chunk = stream.read(_COPY_CHUNK)
        if not chunk:
            break
        target.write(chunk)
        moved += len(chunk)
        report(low + (high - low) * min(1.0, moved / size))


def _entry_reporter(
    on_progress: Callable[[int, int], None] | None,
    done_bytes: int,
    entry_size: int,
    total_bytes: int,
) -> Callable[[float], None] | None:
    """Map a 0–1 fraction of one entry onto archive-wide byte progress."""
    if on_progress is None:
        return None

    def report(fraction: float) -> None:
        offset = entry_size * max(0.0, min(1.0, fraction))
        on_progress(min(total_bytes, int(done_bytes + offset)), total_bytes)

    return report


def _nested_reporter(
    report: Callable[[float], None] | None,
    low: float,
    high: float,
) -> Callable[[int, int], None] | None:
    """Adapt a nested compressor's own progress to the [low, high] slice of an entry."""
    if report is None:
        return None

    def nested(completed: int, total: int) -> None:
        if total:
            report(low + (high - low) * min(1.0, completed / total))

    return nested


@contextmanager
def _scratch_dir(output_path: Path) -> Iterator[Path]:
    """Scratch space for extracted entries, next to the output so it shares its volume."""
    try:
        tmp = tempfile.TemporaryDirectory(prefix=".filex_zip_", dir=str(output_path.parent))
    except OSError:
        tmp = tempfile.TemporaryDirectory(prefix="filex_zip_")
    with tmp as name:
        yield Path(name)


def _temp_path(tmpdir: Path, ext: str) -> Path:
    fd, name = tempfile.mkstemp(dir=tmpdir, suffix=ext or ".bin")
    os.close(fd)
    return Path(name)


def _compress_type_for(
    ext: str,
    item: zipfile.ZipInfo | None,
    source: zipfile.ZipFile | None,
) -> int:
    if ext in _PRECOMPRESSED_EXTS:
        return zipfile.ZIP_STORED

    if item is not None and source is not None:
        if item.compress_type != zipfile.ZIP_STORED and item.file_size:
            # The source archive already measured this entry — trust its verdict
            return zipfile.ZIP_DEFLATED if item.compress_size < item.file_size * 0.95 else zipfile.ZIP_STORED
        if item.file_size >= _SAMPLE_MIN_SIZE and not _sample_deflates(source, item):
            return zipfile.ZIP_STORED

    return zipfile.ZIP_DEFLATED


def _sample_deflates(source: zipfile.ZipFile, item: zipfile.ZipInfo) -> bool:
    """Cheap probe so GB-sized incompressible entries aren't deflated pointlessly."""
    try:
        with source.open(item, "r") as stream:
            sample = stream.read(_SAMPLE_BYTES)
    except Exception:
        return True
    if not sample:
        return True
    return len(zlib.compress(sample, 1)) < len(sample) * _SAMPLE_RATIO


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
