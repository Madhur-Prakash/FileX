"""Isolated PyMuPDF tasks for the PDF text editor."""

from __future__ import annotations

import base64
import json
import shutil
import sys
from dataclasses import asdict
from pathlib import Path

import pymupdf

from ...exceptions import ConvertXError
from ...services import ocr as ocr_service, pdf_text_edit as pte
from ..runner import friendly_error

_PAGE_PIXELS = 1200


def _render(doc: pymupdf.Document, page_number: int, edits: list[pte.Edit]) -> tuple[str, float, float, list[str]]:
    notes = pte.apply_to_document(doc, edits) if edits else []
    page = doc[page_number]
    zoom = _PAGE_PIXELS / page.rect.width
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    image = base64.b64encode(pixmap.tobytes("png")).decode("ascii")
    return image, zoom, page.rect.height / page.rect.width, notes


def _open(snapshot: Path) -> pymupdf.Document:
    doc = pymupdf.open(snapshot)
    if doc.needs_pass:
        doc.close()
        raise ConvertXError(f"{snapshot.name} is password-protected: unlock it first")
    return doc


def _run(request: dict) -> dict:
    operation = request["operation"]
    if operation == "languages":
        return {"languages": ocr_service.available_tesseract_languages()}
    if operation == "save":
        edits = [pte.Edit.from_dict(item) for item in request["edits"]]
        notes = pte.save_edited(
            Path(request["source"]),
            Path(request["target"]),
            edits,
            replace_original=bool(request.get("replace_original")),
        )
        return {"notes": notes}
    snapshot = Path(request["snapshot"])
    if operation == "preview":
        source = Path(request["source"])
        if not snapshot.exists():
            shutil.copyfile(source, snapshot)
        with _open(snapshot) as doc:
            page_number = int(request["page"])
            edits = [pte.Edit.from_dict(item) for item in request.get("edits", [])]
            image, zoom, aspect, notes = _render(doc, page_number, edits)
            return {
                "page_count": len(doc),
                "page": page_number,
                "image": image,
                "zoom": zoom,
                "aspect": aspect,
                "notes": notes,
            }

    with _open(snapshot) as doc:
        page_number = int(request["page"])
        if operation == "page-info":
            runs = pte.read_runs(doc, page_number)
            has_images = bool(doc[page_number].get_image_info())
            return {
                "page": page_number,
                "runs": [asdict(run) for run in runs],
                "has_images": has_images,
            }
        if operation == "render":
            edits = [pte.Edit.from_dict(item) for item in request.get("edits", [])]
            image, zoom, aspect, notes = _render(doc, page_number, edits)
            return {"page": page_number, "image": image, "zoom": zoom, "aspect": aspect, "notes": notes}
        if operation == "font":
            run = next(run for run in pte.read_runs(doc, page_number) if run.index == int(request["index"]))
            choice = pte.choose_font(doc, run, str(request["text"]), request.get("bold"), request.get("italic"))
            return {"label": choice.label, "note": choice.note}
        if operation == "ocr":
            text = ocr_service.ocr_page_text(doc[page_number], language=str(request.get("language") or "eng"))
            return {"text": text}
    raise ConvertXError(f"Unknown PDF editor task: {operation}")


def run_worker(request_path: Path, response_path: Path) -> int:
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        response = _run(request)
        exit_code = 0
    except Exception as exc:
        response = {"error": friendly_error(exc)}
        exit_code = 1
    try:
        response_path.write_text(json.dumps(response), encoding="utf-8")
    except OSError:
        return 1
    return exit_code


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        return 2
    return run_worker(Path(args[0]), Path(args[1]))
