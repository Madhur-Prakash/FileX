"""Output path and banner helpers."""

from __future__ import annotations

import time
from pathlib import Path

from rich.console import Console
from rich.live import Live
from rich.spinner import Spinner
from rich.text import Text

from .utils import ensure_parent, safe_stem

BANNER = """╔══════════════════════════════════╗
║           FileX                  ║
║   Document Conversion Suite      ║
║  PDF, Word, Excel, Images, OCR   ║
╚══════════════════════════════════╝"""

_console = Console()


def print_banner() -> None:
    _console.print(BANNER)


def startup_animation() -> None:
    spinner = Spinner("dots2", text=Text("  Starting FileX...", style="bold cyan"))
    with Live(spinner, console=_console, refresh_per_second=20, transient=True):
        time.sleep(0.6)
    print_banner()


def default_output_path(input_path: Path, suffix: str = ".docx") -> Path:
    return Path.cwd() / f"{safe_stem(input_path)}{suffix}"


def prepare_output_path(output_path: Path) -> Path:
    ensure_parent(output_path)
    return output_path
