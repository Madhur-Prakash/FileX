"""Image metadata: what to carry into the compressed copy, and checking that it arrived.

Orientation: a phone stores a portrait photo sideways with an EXIF flag saying how to turn
it. Formats whose viewers reliably honour that flag (JPEG, WebP, TIFF) keep the flag and
the pixels as they are. Elsewhere the rotation is applied to the pixels and the flag reset,
so the copy shows upright everywhere.
"""

from __future__ import annotations

import io

from PIL import Image, ImageOps

from .models import ImageSettings

ORIENTATION = 0x0112
_FLAG_FORMATS = {"JPEG", "WEBP", "TIFF", "MPO"}


def orientation(image: Image.Image) -> int:
    try:
        return int(image.getexif().get(ORIENTATION, 1) or 1)
    except Exception:  # unreadable EXIF: treat as upright
        return 1


def prepare(image: Image.Image, out_format: str, settings: ImageSettings) -> tuple[Image.Image, dict]:
    """The image to encode and the metadata to save with it, per the settings."""
    exif = None
    if settings.keep_exif:
        try:
            exif = image.getexif()
        except Exception:
            exif = None
    turned = orientation(image)
    if turned != 1:
        if not settings.keep_orientation:
            if exif is not None:
                exif[ORIENTATION] = 1  # the pixels as stored, without the turn
        elif out_format not in _FLAG_FORMATS or exif is None:
            image = ImageOps.exif_transpose(image)
            if exif is not None:
                exif[ORIENTATION] = 1
    kept: dict = {}
    if exif is not None and len(exif):
        kept["exif"] = exif.tobytes()
    if settings.keep_icc and image.info.get("icc_profile"):
        kept["icc_profile"] = image.info["icc_profile"]
    if settings.keep_exif and image.info.get("xmp"):
        kept["xmp"] = image.info["xmp"]
    return image, kept


def check(data: bytes, wanted: dict) -> tuple[bool | None, list[str]]:
    """Whether the encoded file carries the metadata it was given. None: nothing asked for."""
    if not wanted:
        return None, []
    notes = []
    try:
        with Image.open(io.BytesIO(data)) as image:
            if "exif" in wanted and not len(image.getexif()):
                notes.append("EXIF details could not be kept in this format.")
            if "icc_profile" in wanted and not image.info.get("icc_profile"):
                notes.append("The colour profile could not be kept in this format.")
    except Exception:  # formats Pillow cannot read back (JPEG XL without a plugin)
        return None, []
    return not notes, notes
