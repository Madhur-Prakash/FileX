"""Video compression via ffmpeg."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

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


def _probe_duration_ms(input_path: Path, ffmpeg: str) -> int:
    result = subprocess.run([ffmpeg, "-i", str(input_path)], capture_output=True, text=True)
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", result.stderr)
    if match:
        h, m, s = int(match.group(1)), int(match.group(2)), float(match.group(3))
        return int((h * 3600 + m * 60 + s) * 1000)
    return 0


def compress_video(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    # Map quality 1–100 → CRF 40–18 (lower CRF = better quality)
    crf = round(40 - (quality - 1) * 22 / 99)
    ffmpeg = _find_ffmpeg()
    suffix = output_path.suffix.lower()

    # WebM must use VP9 + Opus; everything else uses H.264 + AAC
    is_webm = suffix == ".webm"
    vcodec = "libvpx-vp9" if is_webm else "libx264"
    acodec = "libopus" if is_webm else "aac"
    audio_bitrate = "96k" if quality < 70 else "128k"

    cmd = [
        ffmpeg,
        "-i", str(input_path),
        "-map", "0:v:0",    # first video stream
        "-map", "0:a:0?",   # first audio stream — ? makes it optional (handles no-audio files)
        "-c:v", vcodec,
        "-crf", str(crf),
    ]

    if is_webm:
        cmd += ["-b:v", "0"]           # required for CRF mode in VP9
    else:
        cmd += ["-preset", "slow"]     # slow = 20–30% better compression than medium at same CRF

    cmd += ["-c:a", acodec, "-b:a", audio_bitrate]

    # Scale down resolution for aggressive quality settings (biggest size lever)
    if quality < 50:
        cmd += ["-vf", "scale=-2:'min(720,ih)'"]

    if suffix in (".mp4", ".m4v"):
        cmd += ["-movflags", "+faststart"]  # enables progressive download / web playback

    cmd += ["-y", str(output_path)]

    if on_progress:
        duration_ms = _probe_duration_ms(input_path, ffmpeg)
        total_ms = duration_ms or 1
        # Rebuild cmd with -progress inserted as a global option (before -i)
        progress_cmd = (
            [ffmpeg, "-progress", "pipe:1", "-nostats"]
            + cmd[1:]  # everything after ffmpeg: -i input -map ... -y output
        )
        with tempfile.TemporaryFile(mode="w+", suffix=".log") as stderr_tmp:
            proc = subprocess.Popen(progress_cmd, stdout=subprocess.PIPE, stderr=stderr_tmp, text=True)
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
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg error:\n{result.stderr[-800:]}")
