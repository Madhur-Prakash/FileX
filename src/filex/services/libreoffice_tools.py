"""LibreOffice soffice binary resolution."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

_SOFFICE_DEFAULT_PATHS = [
    # Windows
    Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
    Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
    # macOS (.app bundle)
    Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
    # macOS (Homebrew)
    Path("/opt/homebrew/bin/soffice"),
    Path("/usr/local/bin/soffice"),
]


def _candidate_paths(explicit_path: str | None = None) -> list[tuple[Path, str]]:
    from .. import config as _cfg

    candidates: list[tuple[Path, str]] = []
    if explicit_path:
        candidates.append((Path(explicit_path), "flag"))
    saved = _cfg.get(_cfg.LIBREOFFICE_PATH_KEY)
    if saved:
        candidates.append((Path(saved), "config"))
    env_path = os.environ.get("LIBREOFFICE_PATH") or os.environ.get("SOFFICE_PATH")
    if env_path:
        candidates.append((Path(env_path), "env"))
    which = shutil.which("soffice")
    if which:
        candidates.append((Path(which), "PATH"))
    for p in _SOFFICE_DEFAULT_PATHS:
        candidates.append((p, "default"))
    return candidates


def resolve_libreoffice_path(explicit_path: str | None = None) -> tuple[Path, str] | None:
    for candidate, source in _candidate_paths(explicit_path):
        if candidate.exists():
            return candidate, source
    return None


def find_soffice(explicit_path: str | None = None) -> str:
    result = resolve_libreoffice_path(explicit_path)
    if result:
        return str(result[0])
    raise FileNotFoundError(
        "LibreOffice not found. Install LibreOffice and add it to your PATH, "
        "or run: filex libreoffice set-path <path>"
    )
