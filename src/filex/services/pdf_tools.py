"""PDF utilities for merge, split, compress, lock, unlock, and text extraction."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Sequence

import pymupdf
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


def split_pdf(input_path: Path, output_dir: Path, chunk_size: int = 1) -> list[Path]:
    reader = PdfReader(str(input_path))
    output_dir.mkdir(parents=True, exist_ok=True)
    output_paths: list[Path] = []
    total = len(reader.pages)
    chunk_size = max(1, chunk_size)

    for chunk_num, start in enumerate(range(0, total, chunk_size), start=1):
        end = min(start + chunk_size, total)
        writer = PdfWriter()
        for i in range(start, end):
            writer.add_page(reader.pages[i])

        if chunk_size == 1:
            output_path = output_dir / f"{input_path.stem}_page_{start + 1:03d}.pdf"
        else:
            output_path = output_dir / f"{input_path.stem}_part_{chunk_num:03d}_p{start + 1}-{end}.pdf"

        with output_path.open("wb") as output_stream:
            writer.write(output_stream)
        output_paths.append(output_path)

    return output_paths


def compress_pdf(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    import io
    from PIL import Image

    ensure_parent(output_path)
    doc = pymupdf.open(str(input_path))
    total = max(1, doc.xref_length() - 1)

    if quality < 100:
        for i, xref in enumerate(range(1, doc.xref_length()), 1):
            if on_progress:
                on_progress(i, total)
            if doc.xref_get_key(xref, "Subtype")[1] != "/Image":
                continue
            # Skip images with a transparency mask - lossy re-encode would drop the alpha
            if doc.xref_get_key(xref, "SMask")[1] not in ("null", ""):
                continue
            try:
                img_info = doc.extract_image(xref)
                if not img_info:
                    continue
                pil_img = Image.open(io.BytesIO(img_info["image"]))
                if pil_img.width * pil_img.height < 4096:
                    continue  # skip tiny images, not worth the overhead
                if pil_img.mode not in ("RGB", "L"):
                    pil_img = pil_img.convert("RGB")
                buf = io.BytesIO()
                pil_img.save(buf, format="JPEG", quality=quality, optimize=True)
                # Only replace if re-encoded stream is actually smaller
                if len(buf.getvalue()) >= len(img_info["image"]):
                    continue
                doc.update_stream(xref, buf.getvalue(), compress=False)
                doc.xref_set_key(xref, "Filter", "/DCTDecode")
                colorspace = "/DeviceGray" if pil_img.mode == "L" else "/DeviceRGB"
                doc.xref_set_key(xref, "ColorSpace", colorspace)
                doc.xref_set_key(xref, "BitsPerComponent", "8")
            except Exception:
                pass

    doc.save(
        str(output_path),
        garbage=4,     # remove unused objects, deduplicate, compact xref table
        deflate=True,  # deflate-compress all streams including image data
        clean=True,    # sanitise content streams
    )
    doc.close()
    if on_progress:
        on_progress(total, total)


def lock_pdf(input_path: Path, output_path: Path, password: str) -> None:
    """Save a copy that needs ``password`` to open, encrypted with AES-256 (PyMuPDF does
    this natively; pypdf would fall back to the obsolete RC4)."""
    with pymupdf.open(input_path) as doc:
        if doc.needs_pass:
            raise ValueError("This PDF already has a password")
        ensure_parent(output_path)
        doc.save(output_path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password)


def unlock_pdf(input_path: Path, output_path: Path, password: str) -> None:
    """Save a copy without encryption. Reads every PDF encryption, AES included."""
    with pymupdf.open(input_path) as doc:
        if doc.needs_pass and not doc.authenticate(password):
            raise ValueError("Incorrect PDF password")
        ensure_parent(output_path)
        doc.save(output_path, encryption=pymupdf.PDF_ENCRYPT_NONE)


def extract_pdf_text(input_path: Path) -> str:
    reader = PdfReader(str(input_path))
    parts: list[str] = []
    for page in reader.pages:
        parts.append(page.extract_text() or "")
    return "\n".join(part for part in parts if part).strip()
