"""OCR helpers for future image-based conversions."""

from __future__ import annotations

import os
from pathlib import Path


TESSERACT_DEFAULT_PATHS = [
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
]


def configure_tesseract() -> None:
    """Point pytesseract at a local Windows installation when available."""
    try:
        import pytesseract
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("OCR requires the 'pytesseract' package") from exc

    env_path = os.environ.get("TESSERACT_CMD") or os.environ.get("TESSERACT_PATH")
    candidate_paths = [Path(env_path)] if env_path else []
    candidate_paths.extend(TESSERACT_DEFAULT_PATHS)

    for candidate in candidate_paths:
        if candidate and candidate.exists():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return


def extract_text_from_image(image_path: Path) -> str:
    try:
        import pytesseract
        from PIL import Image
    except Exception as exc:  # pragma: no cover - optional dependency
        raise RuntimeError("OCR requires the 'pytesseract' and 'Pillow' packages") from exc

    configure_tesseract()
    return pytesseract.image_to_string(Image.open(image_path))
