"""Where the GUI writes its results: next to the original by default, never over a file."""

from __future__ import annotations

from pathlib import Path

# Set from the settings: None keeps results beside the original file.
output_folder: Path | None = None


def output_path(source: Path, suffix: str, tag: str | None = None) -> Path:
    """``Page 001.pdf`` -> ``Page 001 Cropped.jpg``, or ``Page 001 Cropped (2).jpg`` if taken."""
    folder = output_folder or source.parent
    stem = f"{source.stem} {tag}" if tag else source.stem
    return unique(folder / f"{stem}{suffix}")


def output_dir(source: Path, tag: str) -> Path:
    folder = output_folder or source.parent
    return unique(folder / f"{source.stem} {tag}")


def combined_path(sources: list[Path], suffix: str, tag: str) -> Path:
    first = sources[0]
    folder = output_folder or first.parent
    return unique(folder / f"{first.stem} {tag}{suffix}")


def unique(path: Path) -> Path:
    if not path.exists():
        return path
    for number in range(2, 10_000):
        candidate = path.with_name(f"{path.stem} ({number}){path.suffix}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"No free name next to {path}")
