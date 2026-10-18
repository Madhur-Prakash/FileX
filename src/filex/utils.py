"""Utility helpers for FileX."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# Keeps console programs (ffmpeg, LibreOffice) from flashing a window when FileX runs
# without a console of its own, as the desktop app does.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def normalize_path(value: str | Path) -> Path:
    return Path(value).expanduser().resolve()


def safe_stem(path: Path) -> str:
    stem = path.stem.strip()
    return stem or "output"


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
