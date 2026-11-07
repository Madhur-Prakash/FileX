"""Image conversion helpers."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Callable, Sequence

import numpy as np
from docx import Document
from docx.shared import Inches
from PIL import Image, ImageFilter

from ..exceptions import UnsupportedFormatError
from ..utils import ensure_parent

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}
# What compress re-encodes in place. GIF and ICO are left out: there is nothing worth
# gaining by re-encoding them in their own format.
COMPRESSIBLE_EXTS = _IMAGE_EXTS | {".heic", ".heif", ".avif"}
_PNG_LOSSLESS_FROM = 80  # High quality (85) keeps every colour of a PNG
_NO_ALPHA_EXTS = {".jpg", ".jpeg", ".bmp"}
_SAVE_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".bmp": "BMP",
    ".tiff": "TIFF",
    ".tif": "TIFF",
}


def _rasterize_svg(input_path: Path, scale: float) -> Image.Image:
    import pymupdf

    doc = pymupdf.open(str(input_path))
    try:
        page = doc[0]
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=True)
        mode = "RGBA" if pixmap.alpha else "RGB"
        return Image.frombytes(mode, [pixmap.width, pixmap.height], pixmap.samples)
    finally:
        doc.close()


def convert_image(
    input_path: Path,
    output_path: Path,
    svg_scale: float = 2.0,
) -> None:
    dst_suffix = output_path.suffix.lower()
    if dst_suffix not in _IMAGE_EXTS:
        raise UnsupportedFormatError(
            f"Unsupported image conversion target: {output_path.suffix or '<none>'}"
        )

    ensure_parent(output_path)

    if input_path.suffix.lower() == ".svg":
        image = _rasterize_svg(input_path, svg_scale)
    else:
        image = Image.open(input_path)

    if image.mode not in ("RGB", "RGBA", "L"):
        image = image.convert("RGBA")

    if dst_suffix in _NO_ALPHA_EXTS and image.mode == "RGBA":
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.split()[3])
        image = background

    save_kwargs: dict = {}
    if dst_suffix in (".jpg", ".jpeg"):
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        save_kwargs = {"quality": 95, "optimize": True}
    elif dst_suffix == ".webp":
        save_kwargs = {"quality": 95, "method": 6}
    elif dst_suffix == ".png":
        save_kwargs = {"optimize": True}

    image.save(output_path, format=_SAVE_FORMAT[dst_suffix], **save_kwargs)


def _kept_metadata(img: Image.Image) -> dict:
    """EXIF (with the rotation flag phone photos rely on), colour profile and XMP: carried
    over to the smaller copy, so it looks and reads like the original."""
    return {key: img.info[key] for key in ("exif", "icc_profile", "xmp") if img.info.get(key)}


def _blurred_psnr(a: Image.Image, b: Image.Image) -> float:
    """How alike two images look, compared after a slight blur: dithering's fine grain
    averages out, while banding and colour shifts do not."""
    blur = ImageFilter.GaussianBlur(1.2)
    x = np.asarray(a.convert("RGB").filter(blur), np.float32)
    y = np.asarray(b.convert("RGB").filter(blur), np.float32)
    mse = float(((x - y) ** 2).mean())
    return 99.0 if mse == 0 else 10 * float(np.log10(255 ** 2 / mse))


def _png_palette(img: Image.Image, quality: int) -> Image.Image | None:
    """Below High quality a PNG gets what pngquant and TinyPNG do: at most 256 colours (128
    or 64 at the lower levels), dithered so gradients stay smooth, with the image's own most
    used colours kept exact so flat areas stay clean. None when that would show: soft
    transparency (Pillow's palettes cannot hold it well), or a result that looks different."""
    if quality >= _PNG_LOSSLESS_FROM or img.mode not in ("RGB", "RGBA") or getattr(img, "n_frames", 1) > 1:
        return None
    alpha = None
    if img.mode == "RGBA":
        alpha = np.asarray(img.getchannel("A"))
        if ((alpha > 0) & (alpha < 255)).any():
            return None
        if alpha.min() == 255:
            alpha = None
    rgb = img.convert("RGB")
    colours = (256 if quality >= 50 else 128 if quality >= 30 else 64) - (1 if alpha is not None else 0)

    pixels = np.asarray(rgb, np.uint32)
    packed = (pixels[..., 0] << 16) | (pixels[..., 1] << 8) | pixels[..., 2]
    values, counts = np.unique(packed, return_counts=True)
    if len(values) <= colours:  # few enough colours already: the palette is exact, nothing is lost
        palette = [int(v) for v in values]
    else:
        top = np.argsort(counts)[::-1][: colours // 4]  # backgrounds, text, the main flat colours
        common = [int(values[i]) for i in top if counts[i] >= packed.size * 0.002]
        octree = rgb.quantize(colors=colours - len(common), method=Image.Quantize.FASTOCTREE).getpalette() or []
        rest = [(octree[i] << 16) | (octree[i + 1] << 8) | octree[i + 2] for i in range(0, len(octree), 3)]
        palette = list(dict.fromkeys(common + rest))[:colours]
    flat = [channel for value in palette for channel in ((value >> 16) & 255, (value >> 8) & 255, value & 255)]
    holder = Image.new("P", (1, 1))
    holder.putpalette(flat + flat[:3] * (256 - len(palette)))  # pad with a real colour, not black
    reduced = rgb.quantize(palette=holder, dither=Image.Dither.FLOYDSTEINBERG)

    floor = 40.0 if quality >= 50 else 35.0
    if _blurred_psnr(rgb, reduced) < floor:
        return None
    if alpha is not None:  # one palette entry for the transparent pixels
        indices = np.asarray(reduced).copy()
        indices[alpha == 0] = len(palette)
        reduced = Image.fromarray(indices, "P")
        reduced.putpalette(flat + [0, 0, 0] + flat[:3] * (255 - len(palette)))
        reduced.info["transparency"] = len(palette)
    return reduced


def _encode(img: Image.Image, ext: str, quality: int) -> bytes:
    """img re-encoded in its own format at quality, keeping its metadata and frames."""
    buf = io.BytesIO()
    kept = _kept_metadata(img)
    frames = {"save_all": True} if getattr(img, "n_frames", 1) > 1 else {}
    if ext in (".jpg", ".jpeg"):
        out = img if img.mode in ("RGB", "L", "CMYK") else img.convert("RGB")
        out.save(buf, format="JPEG", quality=quality, optimize=True, **kept)
    elif ext == ".webp":
        img.save(buf, format="WEBP", quality=quality, method=6, **kept, **frames)
    elif ext == ".png":
        img.save(buf, format="PNG", optimize=True, **kept, **frames)
        palette = None if frames else _png_palette(img, quality)
        if palette is not None:  # dithering can cost more than it saves on simple images: keep the smaller
            reduced = io.BytesIO()
            palette.save(reduced, format="PNG", optimize=True, **kept)
            if reduced.tell() < buf.tell():
                buf = reduced
    elif ext in (".heic", ".heif"):
        img.save(buf, format="HEIF", quality=quality, **kept)
    elif ext == ".avif":
        img.save(buf, format="AVIF", quality=quality, **kept, **frames)
    else:  # BMP and TIFF
        img.save(buf, format=img.format, optimize=True)
    return buf.getvalue()


def _open_compressible(ext: str) -> None:
    """Make sure Pillow can read and write ext, or say what is missing."""
    from .image_edit import avif_supported, heif_supported

    if ext in (".heic", ".heif") and not heif_supported():
        raise UnsupportedFormatError("Compressing HEIC needs the 'pillow-heif' package")
    if ext == ".avif" and not avif_supported():
        raise UnsupportedFormatError("This Pillow build cannot write AVIF")


def compress_image(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    ensure_parent(output_path)
    suffix = output_path.suffix.lower()
    _open_compressible(suffix)
    orig_bytes = input_path.read_bytes()
    with Image.open(io.BytesIO(orig_bytes)) as img:
        compressed = _encode(img, suffix, quality)
    output_path.write_bytes(compressed if len(compressed) < len(orig_bytes) else orig_bytes)
    if on_progress:
        on_progress(1, 1)


def reencode_image_bytes(data: bytes, ext: str, quality: int) -> bytes | None:
    """Re-encode in-memory image bytes at `quality`.

    Returns the new bytes only when they are smaller than the originals, else None.
    """
    if quality >= 100 or ext not in _IMAGE_EXTS:
        return None
    try:
        with Image.open(io.BytesIO(data)) as img:
            encoded = _encode(img, ext, quality)
    except Exception:
        return None
    return encoded if len(encoded) < len(data) else None


def compress_docx(
    input_path: Path,
    output_path: Path,
    quality: int = 85,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    ensure_parent(output_path)
    with zipfile.ZipFile(input_path, "r") as src:
        items = src.infolist()
        total = max(1, len(items))
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as dst:
            for i, item in enumerate(items, 1):
                data = src.read(item.filename)
                if item.filename.startswith("word/media/"):
                    # Only replace if re-encoded bytes are actually smaller
                    encoded = reencode_image_bytes(data, Path(item.filename).suffix.lower(), quality)
                    if encoded is not None:
                        data = encoded
                dst.writestr(item, data)
                if on_progress:
                    on_progress(i, total)


def images_to_pdf(image_paths: Sequence[Path], output_path: Path) -> None:
    if not image_paths:
        raise ValueError("At least one image is required")

    converted_images: list[Image.Image] = []
    for image_path in image_paths:
        with Image.open(image_path) as source_image:
            converted_images.append(source_image.convert("RGB"))

    ensure_parent(output_path)
    first_image, remaining_images = converted_images[0], converted_images[1:]
    first_image.save(
        output_path,
        format="PDF",
        save_all=True,
        append_images=remaining_images,
    )

    for image in converted_images:
        image.close()


def images_to_docx(image_paths: Sequence[Path], output_path: Path) -> None:
    if not image_paths:
        raise ValueError("At least one image is required")

    document = Document()
    for index, image_path in enumerate(image_paths):
        if index:
            document.add_page_break()
        document.add_picture(str(image_path), width=Inches(6.5))

    ensure_parent(output_path)
    document.save(str(output_path))
