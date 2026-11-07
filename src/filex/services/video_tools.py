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


# HEVC, AV1 and VP9 need far less bitrate than H.264 for the same picture. Phones (iPhones
# above all) record HEVC, so re-encoding one as H.264 at a share of its bitrate looks much
# worse than the share suggests.
_EFFICIENT_CODECS = {"hevc", "av1", "vp9"}
_HEVC_CONTAINERS = {".mp4", ".m4v", ".mov", ".mkv"}
_H264_EXTRA = 1.5  # H.264 needs about half as much bitrate again to match them


def _video_encoder(ffmpeg: str, source_codec: str, suffix: str) -> tuple[list[str], float]:
    """Encoder arguments for the smaller copy, and how much of the source's bitrate it needs
    for the same share of quality."""
    if suffix == ".webm":
        return ["-c:v", "libvpx-vp9"], 1.0
    efficient = source_codec in _EFFICIENT_CODECS
    if efficient and suffix in _HEVC_CONTAINERS and _has_encoder(ffmpeg, "libx265"):
        args = ["-c:v", "libx265", "-preset", "medium", "-x265-params", "log-level=error"]
        if suffix != ".mkv":
            args += ["-tag:v", "hvc1"]  # how Apple's players recognise HEVC
        return args, 1.0
    # 8-bit: 10-bit H.264 (what a 10-bit HDR phone video would otherwise become) plays almost nowhere
    return ["-c:v", "libx264", "-preset", "slow", "-pix_fmt", "yuv420p"], _H264_EXTRA if efficient else 1.0


def compress_video(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
    video_bps: int | None = None,
) -> None:
    """Re-encode at quality% of the original bitrate, or at exactly ``video_bps`` (to fit a
    size). HEVC stays HEVC where the container allows; see ``_video_encoder``."""
    ffmpeg = _find_ffmpeg()
    suffix = output_path.suffix.lower()
    is_webm = suffix == ".webm"
    acodec = "libopus" if is_webm else "aac"

    duration_ms, orig_video_bps, orig_audio_bps = _probe_video_info(input_path, ffmpeg)
    encoder, bitrate_factor = _video_encoder(ffmpeg, _probe_video_codec(input_path, ffmpeg), suffix)

    cmd = [
        ffmpeg,
        "-i", str(input_path),
        "-map", "0:v:0",
        "-map", "0:a:0?",
        *encoder,
    ]

    if video_bps or orig_video_bps > 0:
        # Bitrate-based: target quality% of original → output is always smaller
        target_video_bps = video_bps or max(50_000, int(orig_video_bps * quality / 100 * bitrate_factor))
        target_audio_bps = max(32_000, min(128_000, int((orig_audio_bps or 128_000) * quality / 100)))
        cmd += ["-b:v", str(target_video_bps)]
    else:
        # Probe failed - fall back to CRF (no size guarantee)
        crf = round(40 - (quality - 1) * 22 / 99)
        target_audio_bps = 96_000 if quality < 70 else 128_000
        if is_webm:
            cmd += ["-b:v", "0", "-crf", str(crf)]
        elif "libx265" in encoder:
            cmd += ["-crf", str(min(51, crf + 5))]  # x265's scale sits about 5 above x264's for the same look
        else:
            cmd += ["-crf", str(crf)]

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
