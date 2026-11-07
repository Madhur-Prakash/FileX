"""The one entry point for compressing images and videos.

``compress_file`` writes the compressed copy through a hidden temporary file beside the
final one and renames it into place only when it is complete, so an interrupted job never
leaves a half-written file, and the original is never touched. Every size reported is the
size of the file on disk.
"""

from __future__ import annotations

import logging
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Callable

from ...exceptions import ConvertXError
from ...utils import human_size
from ..video_tools import VIDEO_EXTS
from . import encoder_registry, image_engine, video_engine
from .encoder_registry import Capabilities
from .models import (Cancelled, CancelToken, CompressionResult, CompressionSettings, Mode, NotPossible, Progress,
                     Skipped, Status)

_log = logging.getLogger(__name__)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".ico", ".avif", ".heic", ".heif"}
MIN_SAVING = 0.01  # a copy less than 1% smaller is not worth keeping


def kind_of(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix in IMAGE_EXTS:
        return "image"
    if suffix in VIDEO_EXTS:
        return "video"
    return None


def _ensure_space(folder: Path, needed: int) -> None:
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        return
    if free < needed:
        raise NotPossible(f"There isn't enough free space in {folder} (about {human_size(needed)} is needed, "
                          f"{human_size(free)} is free).")


def _temp_beside(final_dir: Path, suffix: str) -> Path:
    return final_dir / f".filex-{uuid.uuid4().hex[:10]}{suffix}"


def compress_file(source: Path, settings: CompressionSettings, output_for: Callable[[str], Path],
                  progress: Progress | None = None, status: Status | None = None, cancel: CancelToken | None = None,
                  caps: Capabilities | None = None) -> CompressionResult:
    """Compress ``source``; ``output_for(suffix)`` names the copy (it may get a new suffix,
    when the format changes). Never raises for a problem with the file: the result says
    what happened. Cancelled is raised when the whole batch is cancelled."""
    progress = progress or (lambda done, total: None)
    status = status or (lambda text: None)
    cancel = cancel or CancelToken()
    caps = caps or encoder_registry.capabilities()
    started = time.monotonic()
    size = source.stat().st_size if source.exists() else 0
    result = CompressionResult(source, size)
    temps: list[Path] = []
    try:
        cancel.check()
        if settings.mode is Mode.TARGET and settings.target_bytes and size <= settings.target_bytes:
            result.status, result.target_met = "kept", True
            result.message = (f"{source.name} is already under {human_size(settings.target_bytes)} "
                              f"({human_size(size)}), so nothing was changed.")
            return result
        kind = kind_of(source)
        if kind is None:
            raise NotPossible(f"FileX's compressor doesn't handle {source.suffix or 'these'} files.")
        folder = output_for(source.suffix).parent
        needed = settings.target_bytes if settings.mode is Mode.TARGET and settings.target_bytes else size
        _ensure_space(folder, int(needed * 1.1) + 1_000_000)
        if kind == "image":
            _image(source, settings, caps, output_for, result, temps, cancel, status)
        else:
            _video(source, settings, caps, output_for, result, temps, cancel, status, progress)
    except Skipped:
        result.status, result.message = "skipped", "Skipped."
    except Cancelled:
        result.status, result.message = "cancelled", "Cancelled."
        raise
    except NotPossible as exc:
        result.status = "kept" if exc.kept else "failed"
        result.message = str(exc)
    except (ConvertXError, FileNotFoundError, PermissionError, OSError) as exc:
        result.status, result.message = "failed", str(exc) or exc.__class__.__name__
    except Exception as exc:  # reported to the user, never raised into the UI
        _log.debug("compression failed", exc_info=True)
        result.status, result.message = "failed", (str(exc).strip() or exc.__class__.__name__)[:400]
    finally:
        for temp in temps:
            if temp.exists() and (result.output is None or temp != result.output):
                temp.unlink(missing_ok=True)
        result.seconds = round(time.monotonic() - started, 2)
        progress(1000, 1000)
    return result


def _finish(result: CompressionResult, written: int, temp: Path, suffix: str, converted: bool,
            output_for: Callable[[str], Path]) -> None:
    """Rename the finished temporary file into place, or drop it if it isn't worth keeping."""
    original = result.original_size
    if not converted and written > original * (1 - MIN_SAVING):
        temp.unlink(missing_ok=True)
        result.status = "kept"
        result.output_size = None
        result.message = (f"{result.source.name} is already as small as it gets ({human_size(original)}); "
                          "the compressed copy wasn't smaller, so it was not kept.")
        return
    final = output_for(suffix)
    video_engine.wait_free(temp)
    os.replace(temp, final)
    result.status = "compressed"
    result.output = final
    result.output_size = final.stat().st_size
    change = (f"{result.percent}% smaller" if result.saved >= 0
              else f"{-result.percent}% larger, kept because you asked for {result.output_format}")
    result.message = (f"{result.source.name}: {human_size(original)} → {human_size(result.output_size)} "
                      f"({change})")


def _image(source, settings, caps, output_for, result, temps, cancel, status) -> None:
    status("Reading the image")
    outcome = image_engine.run_image(source.read_bytes(), source.name, settings, caps, cancel, status)
    cancel.check()
    result.output_format = image_engine._name(outcome.format)
    result.codec = outcome.codec
    result.quality = outcome.quality
    result.metadata_kept = outcome.metadata_kept
    result.notes = outcome.notes
    result.target_met = outcome.target_met
    temp = _temp_beside(output_for(outcome.suffix).parent, outcome.suffix)
    temps.append(temp)
    temp.write_bytes(outcome.data)
    _finish(result, len(outcome.data), temp, outcome.suffix, outcome.converted, output_for)


def _video(source, settings, caps, output_for, result, temps, cancel, status, progress) -> None:
    temp = _temp_beside(output_for(source.suffix).parent, source.suffix)
    temps += [temp] + [temp.with_suffix(s) for s in (".mp4", ".mkv", ".webm", ".mov", ".m4v")]
    outcome = video_engine.run_video(source, temp, settings, caps, progress, status, cancel)
    result.output_format = outcome.container
    result.codec = outcome.codec
    result.quality = outcome.quality
    result.notes = outcome.notes
    result.target_met = outcome.target_met
    result.metadata_kept = True  # global metadata and chapters are copied by ffmpeg (-map_metadata)
    # a codec or container the user picked is kept even if it isn't smaller
    converted = (settings.video.codec.value not in ("auto", "copy")
                 or (settings.video.container.value != "original" and outcome.suffix != source.suffix.lower()))
    _finish(result, outcome.path.stat().st_size, outcome.path, outcome.suffix, converted, output_for)


def compress_files(sources: list[Path], settings: CompressionSettings, output_for: Callable[[Path, str], Path],
                   progress: Progress | None = None, status: Status | None = None,
                   cancel: CancelToken | None = None) -> list[CompressionResult]:
    """Several files, one after another, with one overall progress bar. Cancel stops the
    batch (the files not started are reported as cancelled); Skip only skips the current one."""
    progress = progress or (lambda done, total: None)
    status = status or (lambda text: None)
    cancel = cancel or CancelToken()
    caps = encoder_registry.capabilities()
    results: list[CompressionResult] = []
    total = len(sources)
    for number, source in enumerate(sources):
        cancel.next_file()
        prefix = f"{number + 1} of {total} · {source.name}" if total > 1 else source.name

        def step(done: int, of: int, number: int = number) -> None:
            progress(number * 1000 + (done * 1000 // of if of else 0), total * 1000)

        def say(text: str, prefix: str = prefix) -> None:
            status(f"{prefix} · {text}")

        say("starting")
        try:
            results.append(compress_file(source, settings, lambda suffix, s=source: output_for(s, suffix), step, say,
                                         cancel, caps))
        except Cancelled:
            done = {r.source for r in results}
            results.append(CompressionResult(source, source.stat().st_size, "cancelled", message="Cancelled."))
            results += [CompressionResult(s, s.stat().st_size, "cancelled", message="Cancelled before it started.")
                        for s in sources[number + 1:] if s not in done]
            break
        progress((number + 1) * 1000, total * 1000)
    return results


def summary(results: list[CompressionResult]) -> str:
    """One line for a whole batch, from measured sizes."""
    done = [r for r in results if r.status == "compressed"]
    before = sum(r.original_size for r in done)
    after = sum(r.output_size or 0 for r in done)
    parts = []
    if done:
        saved = before - after
        parts.append(f"Compressed {len(done)} file{'s' if len(done) != 1 else ''}: {human_size(before)} → "
                     f"{human_size(after)} (saved {human_size(max(0, saved))}, "
                     f"{round(saved * 100 / before) if before else 0}%)")
    for status, words in (("kept", "already as small as they get"), ("failed", "failed"),
                          ("skipped", "skipped"), ("cancelled", "cancelled")):
        count = sum(1 for r in results if r.status == status)
        if count:
            parts.append(f"{count} {words}")
    return "; ".join(parts) or "Nothing to compress."
