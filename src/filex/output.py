"""Output path and banner helpers."""

from __future__ import annotations

import time
from pathlib import Path

from rich.align import Align
from rich.console import Console, Group
from rich.live import Live
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.text import Text

from .utils import ensure_parent, safe_stem

BANNER = """╔══════════════════════════════════╗
║           FileX                  ║
║   Document Conversion Suite      ║
║  PDF, Word, Excel, Images, OCR   ║
╚══════════════════════════════════╝"""

_FILEX_ART = [
    "  ███████╗██╗██╗     ███████╗██╗  ██╗",
    "  ██╔════╝██║██║     ██╔════╝╚██╗██╔╝",
    "  █████╗  ██║██║     █████╗   ╚███╔╝ ",
    "  ██╔══╝  ██║██║     ██╔══╝   ██╔██╗ ",
    "  ██║     ██║███████╗███████╗██╔╝ ██╗",
    "  ╚═╝     ╚═╝╚══════╝╚══════╝╚═╝  ╚═╝",
]
_ART_COLORS = [
    "bold bright_cyan",
    "bold cyan",
    "bold cyan",
    "bold cyan",
    "bold cyan",
    "bold blue",
]
_INIT_STEPS = [
    ("Loading converters …", 35),
    ("Initializing OCR …",   70),
    ("Ready",               100),
]

_console = Console()


def print_banner() -> None:
    _console.print(BANNER)


def startup_animation(keep_art: bool = False) -> None:
    art_rows: list = []
    progress = Progress(
        SpinnerColumn(),
        TextColumn("[cyan]{task.description}"),
        BarColumn(bar_width=40),
    )
    task_id = progress.add_task("", total=100)

    with Live(console=_console, refresh_per_second=30, transient=True) as live:
        # Phase 1: reveal big art line by line
        for line, color in zip(_FILEX_ART, _ART_COLORS):
            art_rows.append(Text(line, style=color))
            live.update(Align.center(Group(*art_rows)))
            time.sleep(0.07)

        # Phase 2: subtitle appears
        art_rows.extend([
            Text(""),
            Text(
                "Document Conversion Suite  ·  PDF · Word · Excel · Images · OCR",
                style="dim white",
                justify="center",
            ),
            Text(""),
        ])
        live.update(Align.center(Group(*art_rows)))
        time.sleep(0.2)

        # Phase 3: progress bar fills through init steps
        for desc, target in _INIT_STEPS:
            progress.update(task_id, description=desc)
            while progress.tasks[0].completed < target:
                progress.advance(task_id, 4)
                live.update(Align.center(Group(*art_rows, progress)))
                time.sleep(0.025)

        time.sleep(0.3)

    # transient=True cleared everything — reprint art permanently for interactive mode
    if keep_art:
        _console.print()
        for line, color in zip(_FILEX_ART, _ART_COLORS):
            _console.print(Text(line, style=color), justify="center")
        _console.print()
        _console.print(
            Text(
                "Document Conversion Suite  ·  PDF · Word · Excel · Images · OCR",
                style="dim white",
                justify="center",
            )
        )
        _console.print()
    else:
        print_banner()


def default_output_path(input_path: Path, suffix: str = ".docx") -> Path:
    return Path.cwd() / f"{safe_stem(input_path)}{suffix}"


def prepare_output_path(output_path: Path) -> Path:
    ensure_parent(output_path)
    return output_path
