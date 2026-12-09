"""Audio and video with ffmpeg: converting (to MP4, GIF, MP3, WAV, M4A or OGG) and muting.
The desktop app's wheel and the command line both run these."""

from __future__ import annotations

import re
import subprocess
import threading
from pathlib import Path
from typing import Callable

from ..exceptions import ConvertXError
from ..utils import NO_WINDOW

Progress = Callable[[int, int], None]

MEDIA_ARGS: dict[str, list[str]] = {
    ".mp4": ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"],
    # The first 15 seconds, at 12 frames a second and at most 640 px wide, with its own palette.
    ".gif": ["-t", "15", "-vf", "fps=12,scale='min(640,iw)':-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
             "-loop", "0"],
    ".mp3": ["-vn", "-c:a", "libmp3lame", "-q:a", "2"],
    ".wav": ["-vn", "-c:a", "pcm_s16le"],
    ".m4a": ["-vn", "-c:a", "aac", "-b:a", "192k"],
    ".ogg": ["-vn", "-c:a", "libvorbis", "-q:a", "5"],
}


def run_ffmpeg(source: Path, target: Path, args: list[str], progress: Progress | None = None) -> None:
    """Run ffmpeg on ``source`` into ``target``, reporting progress by time. A failed run
    leaves no half-written file."""
    from .video_tools import _find_ffmpeg, _probe_video_info

    progress = progress or (lambda done, total: None)
    try:
        binary = _find_ffmpeg()
    except FileNotFoundError as exc:
        raise ConvertXError(str(exc)) from exc
    duration_ms = _probe_video_info(source, binary)[0]
    target.parent.mkdir(parents=True, exist_ok=True)
    command = [binary, "-y", "-i", str(source), *args, "-progress", "pipe:1", "-nostats", str(target)]
    errors: list[str] = []
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace", creationflags=NO_WINDOW) as process:
        reader = threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True)
        reader.start()
        for line in process.stdout:
            match = re.match(r"out_time_ms=(\d+)", line)
            if match and duration_ms:
                progress(min(int(match.group(1)) // 1000, duration_ms), duration_ms)
        process.wait()
        reader.join(timeout=2)
    if process.returncode:
        target.unlink(missing_ok=True)
        detail = next((e.strip() for e in reversed(errors) if e.strip()), "ffmpeg failed")
        raise ConvertXError(f"ffmpeg could not convert {source.name}: {detail}")


def convert_media(source: Path, target: Path, progress: Progress | None = None) -> None:
    """A video or audio file to the format ``target``'s extension names."""
    suffix = target.suffix.lower()
    if suffix not in MEDIA_ARGS:
        raise ConvertXError(f"Cannot convert {source.name} to {suffix.lstrip('.').upper() or 'that'}: "
                            f"use one of {', '.join(s.lstrip('.').upper() for s in MEDIA_ARGS)}")
    run_ffmpeg(source, target, MEDIA_ARGS[suffix], progress)


def mute(source: Path, target: Path, progress: Progress | None = None) -> None:
    """The same video without its sound; the picture is copied, not re-encoded."""
    run_ffmpeg(source, target, ["-c:v", "copy", "-an"], progress)
