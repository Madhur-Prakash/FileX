"""Which encoders this machine has, found once and cached.

Image encoders come from Pillow (JPEG, WebP, AVIF, PNG, TIFF, GIF, ICO), pillow-heif (HEIC),
pyoxipng (PNG optimisation), and optional programs FileX uses when it finds them:

* ``cjxl`` / ``djxl`` (libjxl, BSD): JPEG XL, including lossless JPEG recompression;
* ``jpegtran`` (libjpeg-turbo, IJG/BSD): lossless JPEG optimisation;
* ``pngquant`` (GPL): lossy PNG palettes. Only ever used if the user installed it; FileX
  does not bundle it.

Video encoders come from ffmpeg's own list; GPU encoders are tried before being offered.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ...utils import NO_WINDOW
from . import hardware


def find_tool(name: str, env: str | None = None) -> str | None:
    """An optional program: in the installed app's tools folder, from an environment
    variable, or on PATH."""
    if getattr(sys, "frozen", False):
        tools = Path(sys.executable).parent / "tools"
        for candidate in tools.glob(f"**/{name}.exe"):
            return str(candidate)
    if env and os.environ.get(env) and Path(os.environ[env]).exists():
        return os.environ[env]
    return shutil.which(name)


def find_ffprobe(ffmpeg: str) -> str | None:
    """ffprobe next to ffmpeg (where every ffmpeg build puts it), or on PATH."""
    beside = Path(ffmpeg).with_name("ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe")
    return str(beside) if beside.exists() else shutil.which("ffprobe")


@dataclass(frozen=True)
class Capabilities:
    # images
    avif: bool = False
    heif: bool = False
    oxipng: bool = False
    cjxl: str | None = None
    djxl: str | None = None
    jpegtran: str | None = None
    pngquant: str | None = None
    # video
    ffmpeg: str | None = None
    ffprobe: str | None = None
    video_encoders: frozenset[str] = field(default_factory=frozenset)
    gpu_encoders: frozenset[str] = field(default_factory=frozenset)  # NVENC encoders that start
    gpu: str = ""
    vmaf: bool = False
    tonemap: bool = False  # zscale + tonemap, for HDR to SDR
    notes: tuple[str, ...] = ()

    @property
    def jxl(self) -> bool:
        return self.cjxl is not None

    def has(self, encoder: str) -> bool:
        return encoder in self.video_encoders and (not encoder.endswith("_nvenc") or encoder in self.gpu_encoders)


def _ffmpeg_lists(ffmpeg: str) -> tuple[frozenset[str], frozenset[str]]:
    def names(flag: str, kind: str) -> set[str]:
        try:
            out = subprocess.run([ffmpeg, "-hide_banner", flag], capture_output=True, text=True, timeout=20,
                                 creationflags=NO_WINDOW, check=False).stdout
        except (OSError, subprocess.TimeoutExpired):
            return set()
        found = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) < 3 or parts[1] == "=":
                continue
            if (kind == "V" and parts[0].startswith("V")) or (kind == "filter" and "->" in parts[2]):
                found.add(parts[1])
        return found

    return frozenset(names("-encoders", "V")), frozenset(names("-filters", "filter"))


@functools.lru_cache(maxsize=1)
def capabilities() -> Capabilities:
    from PIL import features

    from ..image_edit import heif_supported
    from ..video_tools import resolve_ffmpeg_path

    notes = []
    found = resolve_ffmpeg_path()
    ffmpeg = str(found[0]) if found else None
    encoders: frozenset[str] = frozenset()
    filters: frozenset[str] = frozenset()
    gpu_encoders: frozenset[str] = frozenset()
    if ffmpeg:
        encoders, filters = _ffmpeg_lists(ffmpeg)
        gpu_encoders = hardware.working_gpu_encoders(ffmpeg, encoders)
        if any(name in encoders for name in hardware.NVENC) and not gpu_encoders:
            notes.append("This ffmpeg has NVIDIA encoders, but none started: no NVIDIA GPU or driver.")
    else:
        notes.append("ffmpeg was not found: videos and GIF re-encoding are unavailable.")
    oxipng = importlib.util.find_spec("oxipng") is not None
    if not oxipng:
        notes.append("pyoxipng is not installed: PNGs are optimised by Pillow alone.")
    return Capabilities(
        avif=bool(features.check("avif")),
        heif=heif_supported(),
        oxipng=oxipng,
        cjxl=find_tool("cjxl", "CJXL_PATH"),
        djxl=find_tool("djxl", "DJXL_PATH"),
        jpegtran=find_tool("jpegtran", "JPEGTRAN_PATH"),
        pngquant=find_tool("pngquant", "PNGQUANT_PATH"),
        ffmpeg=ffmpeg,
        ffprobe=find_ffprobe(ffmpeg) if ffmpeg else None,
        video_encoders=encoders,
        gpu_encoders=gpu_encoders,
        gpu=hardware.gpu_name() if gpu_encoders else "",
        vmaf="libvmaf" in filters,
        tonemap={"zscale", "tonemap"} <= filters,
        notes=tuple(notes),
    )


def refresh() -> Capabilities:
    """Look again (after the user installs something or points FileX at a program)."""
    capabilities.cache_clear()
    hardware.working_gpu_encoders.cache_clear()
    return capabilities()
