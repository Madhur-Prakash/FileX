"""Utility helpers for ConvertX."""

from __future__ import annotations

from pathlib import Path


def normalize_path(value: str | Path) -> Path:
    return Path(value).expanduser().resolve()


def safe_stem(path: Path) -> str:
    stem = path.stem.strip()
    return stem or "output"


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
