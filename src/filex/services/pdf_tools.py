"""PDF utilities for merge, split, compress, lock, unlock, and text extraction."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import fitz  # PyMuPDF
from pypdf import PdfReader, PdfWriter

from ..utils import ensure_parent


def merge_pdfs(input_paths: Sequence[Path], output_path: Path) -> None:
    writer = PdfWriter()
    for input_path in input_paths:
        reader = PdfReader(str(input_path))
        for page in reader.pages:
            writer.add_page(page)
    ensure_parent(output_path)
    with output_path.open("wb") as output_stream:
        writer.write(output_stream)


def split_pdf(input_path: Path, output_dir: Path) -> list[Path]:
    reader = PdfReader(str(input_path))
    output_dir.mkdir(parents=True, exist_ok=True)
    output_paths: list[Path] = []

    for index, page in enumerate(reader.pages, start=1):
        writer = PdfWriter()
        writer.add_page(page)
        output_path = output_dir / f"{input_path.stem}_page_{index:03d}.pdf"
        with output_path.open("wb") as output_stream:
            writer.write(output_stream)
        output_paths.append(output_path)

    return output_paths


def compress_pdf(input_path: Path, output_path: Path) -> None:
    ensure_parent(output_path)
    doc = fitz.open(str(input_path))
    doc.save(
        str(output_path),
        garbage=4,     # remove unused objects, deduplicate, compact xref table
        deflate=True,  # deflate-compress all streams including image data
        clean=True,    # sanitise content streams
    )
    doc.close()


def lock_pdf(input_path: Path, output_path: Path, password: str) -> None:
    reader = PdfReader(str(input_path))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(password)
    ensure_parent(output_path)
    with output_path.open("wb") as output_stream:
        writer.write(output_stream)


def unlock_pdf(input_path: Path, output_path: Path, password: str) -> None:
    reader = PdfReader(str(input_path))
    if reader.is_encrypted:
        status = reader.decrypt(password)
        if status == 0:
            raise ValueError("Incorrect PDF password")

    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    ensure_parent(output_path)
    with output_path.open("wb") as output_stream:
        writer.write(output_stream)


def extract_pdf_text(input_path: Path) -> str:
    reader = PdfReader(str(input_path))
    parts: list[str] = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    return "\n".join(part for part in parts if part).strip()
