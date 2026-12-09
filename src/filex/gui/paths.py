"""Where the GUI writes its results: next to the original by default, never over a file."""

from __future__ import annotations

from pathlib import Path

# Set from the settings: None keeps results beside the original file.
output_folder: Path | None = None


def base_name(source: Path) -> str:
    """What results are named after: a file's name without its extension, a folder's whole
    name (``Photos v1.2`` is not a file called ``Photos v1`` with a ``.2`` extension)."""
    return source.name if source.is_dir() else source.stem


def output_path(source: Path, suffix: str, tag: str | None = None) -> Path:
    """``Page 001.pdf`` -> ``Page 001 Cropped.jpg``, or ``Page 001 Cropped (2).jpg`` if taken."""
    folder = output_folder or source.parent
    stem = f"{base_name(source)} {tag}" if tag else base_name(source)
    return unique(folder / f"{stem}{suffix}")


def output_dir(source: Path, tag: str) -> Path:
    folder = output_folder or source.parent
    return unique(folder / f"{base_name(source)} {tag}")


def named_path(source: Path, name: str, suffix: str) -> Path:
    """A name the user typed, beside ``source`` (or in the chosen folder), never over a file."""
    folder = output_folder or source.parent
    return unique(folder / f"{name}{suffix}")


def combined_path(sources: list[Path], suffix: str, tag: str) -> Path:
    first = sources[0]
    folder = output_folder or first.parent
    return unique(folder / f"{base_name(first)} {tag}{suffix}")


def unique(path: Path) -> Path:
    if not path.exists():
        return path
    # Count up on the whole name: a folder called "Photos v1.2" has no extension to keep.
    stem, suffix = (path.name, "") if path.is_dir() else (path.stem, path.suffix)
    for number in range(2, 10_000):
        candidate = path.with_name(f"{stem} ({number}){suffix}")
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"No free name next to {path}")
