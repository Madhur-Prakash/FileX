"""ZIP archive repacking and nested-media compression."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
import zipfile
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterator, Sequence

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
# are excluded on purpose - they require an uncompressed `mimetype` entry first.
_NESTED_ZIP_EXTS = {".zip", ".docx", ".xlsx", ".pptx"}
# Entries already held in a compressed form - deflating them again only costs time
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


# --- making and unpacking archives -----------------------------------------------------


@dataclass(slots=True)
class ZipSummary:
    files: int           # files packed (folders are not counted)
    original_bytes: int  # their size on disk
    size: int            # the size of the .zip written


def _same(path: Path) -> str:
    """A path as a key for 'is this the same file?' (case folded on Windows)."""
    return os.path.normcase(os.path.abspath(path))


def _free_name(name: str, taken: set[str]) -> str:
    """``name``, or ``name (2)``, ``name (3)``... when two sources share a name."""
    stem, suffix = os.path.splitext(name)
    candidate, number = name, 1
    while candidate.lower() in taken:
        number += 1
        candidate = f"{stem} ({number}){suffix}"
    taken.add(candidate.lower())
    return candidate


def _zip_entries(sources: Sequence[Path], skip: set[str]) -> tuple[list[tuple[Path, str, bool]], int]:
    """``(path, name in the archive, is a folder)`` for everything under ``sources``, and the
    total size of the files. A folder keeps its own name as the top level, and its empty
    sub-folders are kept too, so unpacking gives the same tree back."""
    entries: list[tuple[Path, str, bool]] = []
    total = 0
    taken: set[str] = set()
    for source in sources:
        top = _free_name(source.name or source.drive.rstrip(":\\/") or "files", taken)
        if not source.is_dir():
            entries.append((source, top, False))
            total += source.stat().st_size
            continue
        for folder, folders, files in os.walk(source):
            folders.sort(key=str.lower)
            here = Path(folder)
            inside = PurePosixPath(top, *here.relative_to(source).parts)
            kept = 0
            for name in sorted(files, key=str.lower):
                path = here / name
                if _same(path) in skip or not path.is_file():
                    continue
                entries.append((path, str(inside / name), False))
                total += path.stat().st_size
                kept += 1
            if not kept and not folders:
                entries.append((here, f"{inside}/", True))
    return entries, total


def create_zip(
    sources: Sequence[Path],
    output_path: Path,
    on_progress: Callable[[int, int], None] | None = None,
    check: Callable[[], None] | None = None,
) -> ZipSummary:
    """Pack files and whole folders into one ZIP.

    Formats already held compressed (images, video, audio, archives) are stored as they
    are; everything else is deflated. The archive is written under a temporary name and
    renamed when complete, so a failed or cancelled run leaves nothing behind. ``check``
    is called often and may raise to stop the work.
    """
    sources = [Path(source) for source in sources]
    if not sources:
        raise ConvertXError("Choose at least one file or folder to pack")
    for source in sources:
        if not source.exists():
            raise ConvertXError(f"File not found: {source}")
    if _same(output_path) in {_same(source) for source in sources}:
        raise ConvertXError(f"{output_path.name} can't be both the ZIP and something packed into it - choose another name")

    part = output_path.with_name(output_path.name + ".part")
    try:
        entries, total = _zip_entries(sources, {_same(output_path), _same(part)})
    except OSError as exc:
        raise ConvertXError(f"Couldn't read {exc.filename or 'a file'}: {exc.strerror or exc}") from exc

    ensure_parent(output_path)
    done = files = 0
    try:
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=_DEFLATE_LEVEL) as archive:
            for path, name, is_folder in entries:
                if check:
                    check()
                if is_folder:
                    info = zipfile.ZipInfo(name, date_time=_zip_time(path))
                    info.external_attr = (0o40755 << 16) | 0x10  # a directory, for Unix and Windows readers
                    archive.writestr(info, b"")
                    continue
                try:
                    info = zipfile.ZipInfo.from_file(path, name, strict_timestamps=False)
                    stored = path.suffix.lower() in _PRECOMPRESSED_EXTS
                    info.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
                    with path.open("rb") as stream, archive.open(info, "w") as target:
                        while chunk := stream.read(_COPY_CHUNK):
                            if check:
                                check()
                            target.write(chunk)
                            done += len(chunk)
                            if on_progress and total:
                                on_progress(min(done, total), total)
                except OSError as exc:
                    raise ConvertXError(f"Couldn't pack {path.name}: {exc.strerror or exc}") from exc
                files += 1
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    os.replace(part, output_path)
    if on_progress:
        on_progress(1, 1)
    return ZipSummary(files, total, output_path.stat().st_size)


def _zip_time(path: Path) -> tuple[int, int, int, int, int, int]:
    """A folder's modified time, as ZIP stores it (nothing before 1980)."""
    try:
        stamp = time.localtime(path.stat().st_mtime)[:6]
    except OSError:
        return (1980, 1, 1, 0, 0, 0)
    return stamp if stamp[0] >= 1980 else (1980, 1, 1, 0, 0, 0)


def extract_zip(
    input_path: Path,
    folder: Path,
    on_progress: Callable[[int, int], None] | None = None,
    check: Callable[[], None] | None = None,
) -> int:
    """Unpack a ZIP into ``folder`` and return how many entries it held. An entry that
    would land outside ``folder`` (``../name``) stops the extraction."""
    try:
        with zipfile.ZipFile(input_path) as archive:
            members = archive.infolist()
            root = folder.resolve()
            for member in members:
                destination = (folder / member.filename).resolve()
                if root != destination and root not in destination.parents:
                    raise ConvertXError(f"{input_path.name} tries to write outside its folder ({member.filename})")
            if any(member.flag_bits & 0x1 for member in members):
                raise ConvertXError(f"{input_path.name} is password-protected, which FileX can't unpack")
            folder.mkdir(parents=True, exist_ok=True)
            for index, member in enumerate(members, start=1):
                if check:
                    check()
                archive.extract(member, folder)
                if on_progress:
                    on_progress(index, len(members))
            return len(members)
    except zipfile.BadZipFile as exc:
        raise ConvertXError(f"{input_path.name} is not a ZIP archive FileX can read") from exc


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
                f"{input_path.name} is password-protected - FileX cannot repack encrypted archives"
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
        # A missing ffmpeg, an unreadable nested file, or an encrypted inner ZIP -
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
            # The source archive already measured this entry - trust its verdict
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
