"""The order files are combined in (merge, images to one PDF or DOCX): as given, or sorted
by name, date modified or size. Explorer never tells an app the order files were clicked
in, so FileX asks, or the command line says."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Sequence

GIVEN, NAME, DATE, SIZE = "given", "name", "date", "size"
SORTS = (GIVEN, NAME, DATE, SIZE)


def natural_key(path: Path) -> list:
    """``page 2`` before ``page 10``, case ignored."""
    return [int(part) if part.isdigit() else part.casefold() for part in re.split(r"(\d+)", path.name)]


def _stat(path: Path, field: str) -> float:
    try:
        return getattr(path.stat(), field)
    except OSError:
        return 0


def order_paths(paths: Sequence[Path], sort: str = GIVEN, reverse: bool = False) -> list[Path]:
    """``paths`` in the order asked for. Name is natural order; date is oldest modified
    first; size is smallest first. ``reverse`` turns any of them round, "given" too."""
    if sort not in SORTS:
        raise ValueError(f"Unknown order {sort!r}: use one of {', '.join(SORTS)}")
    ordered = list(paths)
    if sort == NAME:
        ordered.sort(key=natural_key)
    elif sort == DATE:
        ordered.sort(key=lambda path: (_stat(path, "st_mtime"), natural_key(path)))
    elif sort == SIZE:
        ordered.sort(key=lambda path: (_stat(path, "st_size"), natural_key(path)))
    if reverse:
        ordered.reverse()
    return ordered


def describe_order(paths: Sequence[Path], limit: int = 5) -> str:
    """``a.pdf, b.pdf, c.pdf`` or ``a.pdf, b.pdf … and 7 more``, for messages."""
    names = [path.name for path in paths[:limit]]
    more = len(paths) - limit
    return ", ".join(names) + (f" … and {more} more" if more > 0 else "")


_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))}


def clean_name(name: str, suffix: str) -> str:
    """A file name typed by the user, without the extension it will get, checked for
    what Windows refuses. Raises ValueError with a message meant for the user."""
    name = name.strip()
    if name.lower().endswith(suffix.lower()):
        name = name[: -len(suffix)].rstrip()
    name = name.rstrip(". ")
    if not name:
        raise ValueError("Type a name for the new file")
    bad = sorted(set(_BAD.findall(name)) - {"\x00"})
    if bad:
        shown = " ".join(ch for ch in bad if ch.isprintable())
        raise ValueError(f"A file name can't contain {shown or 'control characters'}")
    if name.split(".")[0].upper() in _RESERVED:
        raise ValueError(f"Windows doesn't allow a file called {name}")
    if len(name) > 200:
        raise ValueError("That name is too long")
    return name
