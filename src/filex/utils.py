"""Utility helpers for FileX."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# Keeps console programs (ffmpeg, LibreOffice) from flashing a window when FileX runs
# without a console of its own, as the desktop app does.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def human_size(size: float) -> str:
    """A byte count for people: ``148070`` -> ``"144.6 KB"``."""
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def normalize_path(value: str | Path) -> Path:
    return Path(value).expanduser().resolve()


def safe_stem(path: Path) -> str:
    stem = path.stem.strip()
    return stem or "output"


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
