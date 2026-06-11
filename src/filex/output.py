"""Output path and banner helpers."""

from __future__ import annotations

from pathlib import Path

from .utils import ensure_parent, safe_stem

BANNER = """╔══════════════════════════════════╗
║           FileX                  ║
║   Document Conversion Suite      ║
║  PDF, Word, Excel, Images, OCR   ║
╚══════════════════════════════════╝"""


def print_banner() -> None:
    print(BANNER)


def default_output_path(input_path: Path, suffix: str = ".docx") -> Path:
    return Path.cwd() / f"{safe_stem(input_path)}{suffix}"


def prepare_output_path(output_path: Path) -> Path:
    ensure_parent(output_path)
    return output_path
