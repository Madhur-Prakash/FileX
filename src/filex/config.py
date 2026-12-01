"""Persistent user configuration stored in ~/.filex/config.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_CONFIG_DIR = Path.home() / ".filex"
_CONFIG_FILE = _CONFIG_DIR / "config.json"


def _load() -> dict[str, Any]:
    if _CONFIG_FILE.exists():
        try:
            return json.loads(_CONFIG_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save(data: dict[str, Any]) -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get(key: str) -> str | None:
    return _load().get(key)


def set_value(key: str, value: str) -> None:
    data = _load()
    data[key] = value
    _save(data)


def unset(key: str) -> bool:
    """Remove a key. Returns True if it existed."""
    data = _load()
    if key not in data:
        return False
    del data[key]
    _save(data)
    return True


def all_values() -> dict[str, Any]:
    return _load()


TESSERACT_PATH_KEY = "tesseract_path"
FFMPEG_PATH_KEY = "ffmpeg_path"
LIBREOFFICE_PATH_KEY = "libreoffice_path"
IMAGEMAGICK_PATH_KEY = "imagemagick_path"
REALESRGAN_PATH_KEY = "realesrgan_path"
