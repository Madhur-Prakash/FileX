"""Video compression via ffmpeg."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Callable

from ..utils import NO_WINDOW

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv", ".wmv"}

_FFMPEG_DEFAULT_PATHS = [
    # Windows
    Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
    Path(r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"),
    Path(r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe"),
    # macOS (Homebrew)
    Path("/opt/homebrew/bin/ffmpeg"),
    Path("/usr/local/bin/ffmpeg"),
]


def _candidate_paths(explicit_path: str | None = None) -> list[tuple[Path, str]]:
    import shutil
    from .. import config as _cfg

    candidates: list[tuple[Path, str]] = []
    if explicit_path:
        candidates.append((Path(explicit_path), "flag"))
    saved = _cfg.get(_cfg.FFMPEG_PATH_KEY)
    if saved:
        candidates.append((Path(saved), "config"))
    env_path = os.environ.get("FFMPEG_PATH") or os.environ.get("FFMPEG_CMD")
    if env_path:
        candidates.append((Path(env_path), "env"))
    which = shutil.which("ffmpeg")
    if which:
        candidates.append((Path(which), "PATH"))
    for p in _FFMPEG_DEFAULT_PATHS:
        candidates.append((p, "default"))
    return candidates


def resolve_ffmpeg_path(explicit_path: str | None = None) -> tuple[Path, str] | None:
    for candidate, source in _candidate_paths(explicit_path):
        if candidate.exists():
            return candidate, source
    return None


def _find_ffmpeg(explicit_path: str | None = None) -> str:
    result = resolve_ffmpeg_path(explicit_path)
    if result:
        return str(result[0])
    raise FileNotFoundError(
        "ffmpeg not found. Install ffmpeg and add it to your PATH, "
        "or run: filex ffmpeg set-path <path>"
    )


def _probe_video_info(input_path: Path, ffmpeg: str) -> tuple[int, int, int]:
    """Return (duration_ms, video_bps, audio_bps). Unknown values are 0."""
    result = subprocess.run([ffmpeg, "-i", str(input_path)], capture_output=True, text=True, creationflags=NO_WINDOW)
    stderr = result.stderr

    duration_ms = 0
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", stderr)
    if m:
        h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
        duration_ms = int((h * 3600 + mn * 60 + s) * 1000)

    video_bps = 0
    m = re.search(r"Video:.*?(\d+) kb/s", stderr)
    if m:
        video_bps = int(m.group(1)) * 1000

    audio_bps = 0
    m = re.search(r"Audio:.*?(\d+) kb/s", stderr)
    if m:
        audio_bps = int(m.group(1)) * 1000

    # Fallback: overall container bitrate minus audio estimate
    if not video_bps:
        m = re.search(r"bitrate:\s*(\d+) kb/s", stderr)
        if m:
            total_bps = int(m.group(1)) * 1000
            audio_bps = audio_bps or 128_000
            video_bps = max(0, total_bps - audio_bps)

    return duration_ms, video_bps, audio_bps


def _probe_video_codec(input_path: Path, ffmpeg: str) -> str:
    """The codec of the first video stream ('h264', 'hevc', ...), or '' if unknown."""
    result = subprocess.run([ffmpeg, "-hide_banner", "-i", str(input_path)], capture_output=True, text=True,
                            creationflags=NO_WINDOW)
    m = re.search(r"Stream #\S+.*?: Video: (\w+)", result.stderr)
    return m.group(1) if m else ""


_ENCODERS: dict[str, set[str]] = {}


def _has_encoder(ffmpeg: str, name: str) -> bool:
    if ffmpeg not in _ENCODERS:
        result = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True,
                                creationflags=NO_WINDOW)
        _ENCODERS[ffmpeg] = {parts[1] for parts in (line.split() for line in result.stdout.splitlines())
                             if len(parts) > 1 and parts[0].startswith("V")}
    return name in _ENCODERS[ffmpeg]


def compress_video(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
    video_bps: int | None = None,
) -> None:
    """Re-encode a video at ``quality`` on the shared 10-100 scale, or to an average of
    ``video_bps`` (see ``services.compression``). Always leaves a file at ``output_path``: the
    original's bytes when no smaller copy could be made in the same container."""
    import shutil

    from .compression import engine
    from .compression.models import CompressionSettings, Mode

    settings = CompressionSettings.from_quality(quality)
    settings.check.enabled = False
    if video_bps:
        duration_ms, _, audio_bps = _probe_video_info(input_path, _find_ffmpeg())
        seconds = max(duration_ms / 1000, 0.1)
        settings.mode = Mode.TARGET
        settings.target_bytes = int((video_bps + (audio_bps or 128_000)) * seconds / 8 / 0.97)
    final = output_path

    def output_for(suffix: str) -> Path:
        return final if suffix == final.suffix.lower() else final.with_suffix(suffix)

    progress = (lambda done, total: on_progress(done, total)) if on_progress else None
    result = engine.compress_file(input_path, settings, output_for, progress)
    if result.status == "failed":
        raise RuntimeError(result.message)
    if result.output is None or result.output != final:
        if result.output is not None:  # another container: not what the caller asked for
            result.output.unlink(missing_ok=True)
        shutil.copyfile(input_path, final)
