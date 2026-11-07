"""What the machine can do: GPU encoders that actually start, the GPU's name, CPU threads.

An encoder in ``ffmpeg -encoders`` only means ffmpeg was built with it. NVENC also needs an
NVIDIA GPU and a recent driver, so each one is tried with a one-frame encode.
"""

from __future__ import annotations

import functools
import os
import subprocess

from ...utils import NO_WINDOW

NVENC = ("h264_nvenc", "hevc_nvenc", "av1_nvenc")


def cpu_threads() -> int:
    return max(1, os.cpu_count() or 1)


@functools.lru_cache(maxsize=4)
def working_gpu_encoders(ffmpeg: str, listed: frozenset[str]) -> frozenset[str]:
    """The NVENC encoders that start on this machine (each tried with one small frame)."""
    usable = set()
    for name in NVENC:
        if name not in listed:
            continue
        try:
            result = subprocess.run([ffmpeg, "-hide_banner", "-v", "error", "-f", "lavfi", "-i",
                                     "color=size=320x240:rate=25:duration=0.2", "-frames:v", "2", "-c:v", name,
                                     "-f", "null", "-"], capture_output=True, text=True, timeout=20,
                                    creationflags=NO_WINDOW, check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            usable.add(name)
    return frozenset(usable)


@functools.lru_cache(maxsize=1)
def gpu_name() -> str:
    """The NVIDIA GPU's name, or '' when there is none (or no driver tools)."""
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                                text=True, timeout=10, creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip().splitlines()[0].strip() if result.returncode == 0 and result.stdout.strip() else ""
