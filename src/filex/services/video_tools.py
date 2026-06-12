"""Video compression via ffmpeg."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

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


def compress_video(input_path: Path, output_path: Path, quality: int = 85) -> None:
    # Map quality 1–100 → CRF 40–18 (lower CRF = better quality for H.264)
    crf = round(40 - (quality - 1) * 22 / 99)
    ffmpeg = _find_ffmpeg()
    cmd = [
        ffmpeg,
        "-i", str(input_path),
        "-vcodec", "libx264",
        "-crf", str(crf),
        "-preset", "medium",
        "-acodec", "aac",
        "-b:a", "128k",
        "-y",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg error:\n{result.stderr[-800:]}")
