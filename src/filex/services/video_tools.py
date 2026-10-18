"""Video compression via ffmpeg."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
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


def compress_video(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    ffmpeg = _find_ffmpeg()
    suffix = output_path.suffix.lower()
    is_webm = suffix == ".webm"
    vcodec = "libvpx-vp9" if is_webm else "libx264"
    acodec = "libopus" if is_webm else "aac"

    duration_ms, orig_video_bps, orig_audio_bps = _probe_video_info(input_path, ffmpeg)

    cmd = [
        ffmpeg,
        "-i", str(input_path),
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-c:v", vcodec,
    ]

    if orig_video_bps > 0:
        # Bitrate-based: target quality% of original → output is always smaller
        target_video_bps = max(50_000, int(orig_video_bps * quality / 100))
        target_audio_bps = max(32_000, min(128_000, int((orig_audio_bps or 128_000) * quality / 100)))
        cmd += ["-b:v", str(target_video_bps)]
        if not is_webm:
            cmd += ["-preset", "slow"]
    else:
        # Probe failed - fall back to CRF (no size guarantee)
        crf = round(40 - (quality - 1) * 22 / 99)
        target_audio_bps = 96_000 if quality < 70 else 128_000
        if is_webm:
            cmd += ["-b:v", "0", "-crf", str(crf)]
        else:
            cmd += ["-crf", str(crf), "-preset", "slow"]

    cmd += ["-c:a", acodec, "-b:a", str(target_audio_bps)]

    if quality < 50:
        cmd += ["-vf", "scale=-2:'min(720,ih)'"]

    if suffix in (".mp4", ".m4v"):
        cmd += ["-movflags", "+faststart"]

    cmd += ["-y", str(output_path)]

    if on_progress:
        total_ms = duration_ms or 1
        progress_cmd = [ffmpeg, "-progress", "pipe:1", "-nostats"] + cmd[1:]
        with tempfile.TemporaryFile(mode="w+", suffix=".log") as stderr_tmp:
            proc = subprocess.Popen(progress_cmd, stdout=subprocess.PIPE, stderr=stderr_tmp, text=True,
                                    creationflags=NO_WINDOW)
            for line in proc.stdout:  # type: ignore[union-attr]
                if line.startswith("out_time_ms="):
                    try:
                        # ffmpeg names this field "ms" but the value is in microseconds
                        current_ms = max(0, int(line.split("=")[1].strip())) // 1000
                        on_progress(current_ms, total_ms)
                    except ValueError:
                        pass
            proc.stdout.close()  # type: ignore[union-attr]
            proc.wait()
            if proc.returncode != 0:
                stderr_tmp.seek(0)
                raise RuntimeError(f"ffmpeg error:\n{stderr_tmp.read()[-800:]}")
        on_progress(total_ms, total_ms)
    else:
        result = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg error:\n{result.stderr[-800:]}")
