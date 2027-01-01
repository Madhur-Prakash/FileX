"""Image editing helpers behind the GUI editors: open/save any format, crop, framed
backgrounds, adjustments, redaction and metadata.

Everything here works on Pillow images and stays free of any UI toolkit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PIL import ExifTags, Image, ImageColor, ImageDraw, ImageEnhance, ImageFilter, ImageOps

from ..exceptions import UnsupportedFormatError
from ..utils import ensure_parent

# Suffix -> (Pillow format, keeps transparency)
SAVE_FORMATS: dict[str, tuple[str, bool]] = {
    ".jpg": ("JPEG", False),
    ".jpeg": ("JPEG", False),
    ".png": ("PNG", True),
    ".webp": ("WEBP", True),
    ".bmp": ("BMP", False),
    ".tif": ("TIFF", True),
    ".tiff": ("TIFF", True),
    ".gif": ("GIF", True),
    ".ico": ("ICO", True),
    ".avif": ("AVIF", True),
    ".heic": ("HEIF", True),
    ".heif": ("HEIF", True),
    ".pdf": ("PDF", False),
}
READ_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".ico", ".avif", ".heic", ".heif"}
_ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def heif_supported() -> bool:
    """Whether HEIC/HEIF can be read and written (needs the pillow-heif plugin)."""
    try:
        import pillow_heif
    except ImportError:
        return False
    pillow_heif.register_heif_opener()
    return True


def avif_supported() -> bool:
    from PIL import features

    return bool(features.check("avif"))


def open_image(path: Path) -> Image.Image:
    """Open an image upright (EXIF orientation applied), fully loaded."""
    if path.suffix.lower() in (".heic", ".heif"):
        heif_supported()
    with Image.open(path) as image:
        image.load()
        upright = ImageOps.exif_transpose(image)
    return upright


def save_image(image: Image.Image, path: Path, quality: int = 92) -> None:
    """Save in the format named by the suffix, flattening transparency where needed."""
    suffix = path.suffix.lower()
    if suffix not in SAVE_FORMATS:
        raise UnsupportedFormatError(f"Cannot save images as {suffix or '<none>'}")
    if suffix in (".heic", ".heif") and not heif_supported():
        raise UnsupportedFormatError("Saving HEIC needs the 'pillow-heif' package")
    pil_format, keeps_alpha = SAVE_FORMATS[suffix]
    ensure_parent(path)

    if image.mode not in ("RGB", "RGBA", "L", "LA"):
        image = image.convert("RGBA" if "A" in image.getbands() or image.mode == "P" else "RGB")
    if not keeps_alpha and image.mode in ("RGBA", "LA"):
        image = flatten(image)

    options: dict = {}
    if pil_format == "JPEG":
        image = image.convert("RGB") if image.mode not in ("RGB", "L") else image
        options = {"quality": quality, "optimize": True}
    elif pil_format in ("WEBP", "AVIF", "HEIF"):
        options = {"quality": quality}
    elif pil_format == "PNG":
        options = {"optimize": True}
    elif pil_format == "ICO":
        image = _square(image)
        options = {"sizes": [s for s in _ICO_SIZES if s[0] <= image.width] or [(image.width, image.height)]}
    elif pil_format == "PDF":
        options = {"resolution": 150.0}
    image.save(path, format=pil_format, **options)


def convert_file(source: Path, target: Path, quality: int = 92) -> None:
    save_image(open_image(source), target, quality)


def flatten(image: Image.Image, color: str = "white") -> Image.Image:
    rgba = image.convert("RGBA")
    background = Image.new("RGB", rgba.size, ImageColor.getrgb(color)[:3])
    background.paste(rgba, mask=rgba.getchannel("A"))
    return background


def _square(image: Image.Image) -> Image.Image:
    side = max(image.size)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(image.convert("RGBA"), ((side - image.width) // 2, (side - image.height) // 2))
    return canvas


# --- framed background ("Add BG") -----------------------------------------------------


@dataclass(frozen=True, slots=True)
class Background:
    """What goes behind the image: a gradient, a solid colour or a picture."""

    kind: str = "gradient"  # gradient | solid | image
    colors: tuple[str, ...] = ("#ff9a3c", "#ff4d6d", "#7b5cff")
    angle: float = 135.0
    image_path: Path | None = None


GRADIENTS: list[tuple[str, ...]] = [
    ("#ff9a3c", "#ff4d6d", "#7b5cff"),
    ("#f6d365", "#fda085"),
    ("#a1c4fd", "#c2e9fb"),
    ("#fbc2eb", "#a6c1ee"),
    ("#84fab0", "#8fd3f4"),
    ("#30cfd0", "#330867"),
    ("#fa709a", "#fee140"),
    ("#0f2027", "#2c5364"),
]
SOLIDS: list[str] = [
    "#ffffff", "#f2f2f2", "#ffd166", "#06d6a0", "#118ab2", "#26547c",
    "#ef476f", "#8338ec", "#1b1b1f", "#000000",
]
RATIOS: dict[str, tuple[int, int] | None] = {"Auto": None, "1:1": (1, 1), "16:9": (16, 9), "4:5": (4, 5), "9:16": (9, 16)}


def render_background(background: Background, size: tuple[int, int]) -> Image.Image:
    width, height = size
    if background.kind == "solid":
        return Image.new("RGB", size, ImageColor.getrgb(background.colors[0])[:3])
    if background.kind == "image" and background.image_path:
        picture = open_image(background.image_path).convert("RGB")
        return ImageOps.fit(picture, size, Image.Resampling.LANCZOS)
    return linear_gradient(size, background.colors, background.angle)


def linear_gradient(size: tuple[int, int], colors: tuple[str, ...], angle: float) -> Image.Image:
    """A multi-stop linear gradient, drawn small and scaled up (smooth and fast)."""
    width, height = size
    small = (max(2, min(256, width // 4)), max(2, min(256, height // 4)))
    stops = [ImageColor.getrgb(c)[:3] for c in colors] or [(255, 255, 255)]
    if len(stops) == 1:
        stops *= 2
    radians = math.radians(angle)
    dx, dy = math.cos(radians), math.sin(radians)
    gradient = Image.new("RGB", small)
    pixels = gradient.load()
    extent = abs(dx) * (small[0] - 1) + abs(dy) * (small[1] - 1) or 1
    origin = (0 if dx >= 0 else small[0] - 1, 0 if dy >= 0 else small[1] - 1)
    for y in range(small[1]):
        for x in range(small[0]):
            t = ((x - origin[0]) * dx + (y - origin[1]) * dy) / extent
            t = min(1.0, max(0.0, t)) * (len(stops) - 1)
            i = min(int(t), len(stops) - 2)
            f = t - i
            a, b = stops[i], stops[i + 1]
            pixels[x, y] = tuple(round(a[c] + (b[c] - a[c]) * f) for c in range(3))
    return gradient.resize(size, Image.Resampling.BICUBIC)


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    """An antialiased rounded-rectangle mask (drawn at 3x, then scaled down)."""
    scale = 3
    big = Image.new("L", (size[0] * scale, size[1] * scale), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius=radius * scale, fill=255)
    return big.resize(size, Image.Resampling.LANCZOS)


def add_background(
    image: Image.Image,
    background: Background,
    padding: int,
    radius: int,
    shadow: int,
    ratio: tuple[int, int] | None = None,
) -> Image.Image:
    """Place the image on a background with padding, rounded corners and a soft shadow."""
    foreground = image.convert("RGBA")
    radius = max(0, min(radius, min(foreground.size) // 2))
    if radius:
        alpha = Image.composite(foreground.getchannel("A"), Image.new("L", foreground.size, 0),
                                rounded_mask(foreground.size, radius))
        foreground.putalpha(alpha)

    width, height = foreground.width + 2 * padding, foreground.height + 2 * padding
    if ratio:
        rw, rh = ratio
        if width * rh < height * rw:
            width = math.ceil(height * rw / rh)
        else:
            height = math.ceil(width * rh / rw)
    canvas = render_background(background, (width, height)).convert("RGBA")
    x, y = (width - foreground.width) // 2, (height - foreground.height) // 2

    if shadow:
        offset = max(1, shadow // 3)
        shade = Image.new("L", (width, height), 0)
        shade.paste(foreground.getchannel("A"), (x, y + offset))
        shade = shade.filter(ImageFilter.GaussianBlur(shadow / 2))
        canvas.paste((0, 0, 0, 255), mask=shade.point(lambda v: int(v * 0.45)))
    canvas.alpha_composite(foreground, (x, y))
    return canvas


# --- adjustments -------------------------------------------------------------------


@dataclass(slots=True)
class Adjustments:
    quarter_turns: int = 0      # clockwise 90-degree turns
    flip_h: bool = False
    flip_v: bool = False
    brightness: int = 0         # -100..100
    contrast: int = 0
    saturation: int = 0
    sharpness: int = 0
    size: tuple[int, int] | None = None
    grayscale: bool = False

    def is_identity(self) -> bool:
        return self == Adjustments()


def adjust(image: Image.Image, settings: Adjustments) -> Image.Image:
    result = image
    turns = settings.quarter_turns % 4
    if turns:
        result = result.rotate(-90 * turns, expand=True)
    if settings.flip_h:
        result = ImageOps.mirror(result)
    if settings.flip_v:
        result = ImageOps.flip(result)
    alpha = result.getchannel("A") if result.mode == "RGBA" else None
    rgb = result.convert("RGB")
    for enhancer, amount in ((ImageEnhance.Brightness, settings.brightness), (ImageEnhance.Contrast, settings.contrast),
                             (ImageEnhance.Color, settings.saturation), (ImageEnhance.Sharpness, settings.sharpness)):
        if amount:
            rgb = enhancer(rgb).enhance(1 + amount / 100 * (2 if enhancer is ImageEnhance.Sharpness else 1))
    if settings.grayscale:
        rgb = ImageOps.grayscale(rgb).convert("RGB")
    result = rgb
    if alpha is not None:
        result = rgb.convert("RGBA")
        result.putalpha(alpha)
    if settings.size and settings.size != result.size:
        result = result.resize(settings.size, Image.Resampling.LANCZOS)
    return result


# --- redaction -----------------------------------------------------------------------


def redact(image: Image.Image, boxes: list[tuple[int, int, int, int]], mode: str = "black") -> Image.Image:
    """Hide regions: solid black, pixelated or blurred beyond recognition."""
    result = image.copy()
    for box in boxes:
        left, top, right, bottom = (int(v) for v in box)
        left, right = sorted((max(0, left), min(result.width, right)))
        top, bottom = sorted((max(0, top), min(result.height, bottom)))
        if right - left < 1 or bottom - top < 1:
            continue
        region = result.crop((left, top, right, bottom))
        if mode == "pixelate":
            block = max(8, min(region.size) // 8)
            small = region.resize((max(1, region.width // block), max(1, region.height // block)), Image.Resampling.BILINEAR)
            region = small.resize(region.size, Image.Resampling.NEAREST)
        elif mode == "blur":
            region = region.filter(ImageFilter.GaussianBlur(max(12, min(region.size) // 4)))
        else:
            region = Image.new(result.mode, region.size, "black")
        result.paste(region, (left, top))
    return result


# --- metadata ------------------------------------------------------------------------


def describe(path: Path) -> list[tuple[str, str]]:
    """Human-readable facts and EXIF tags of an image."""
    if path.suffix.lower() in (".heic", ".heif"):
        heif_supported()
    rows: list[tuple[str, str]] = []
    with Image.open(path) as image:
        rows += [("Format", image.format or "?"), ("Dimensions", f"{image.width} × {image.height} px"),
                 ("Colour mode", image.mode)]
        if "dpi" in image.info:
            rows.append(("Resolution", " × ".join(f"{round(float(v))}" for v in image.info["dpi"]) + " dpi"))
        rows.append(("File size", _human_size(path.stat().st_size)))
        exif = image.getexif()
        for tag_id, value in exif.items():
            rows.append((ExifTags.TAGS.get(tag_id, f"Tag {tag_id}"), _short(value)))
        for ifd_id in (ExifTags.IFD.Exif, ExifTags.IFD.GPSInfo):
            try:
                ifd = exif.get_ifd(ifd_id)
            except Exception:
                continue
            names = ExifTags.GPSTAGS if ifd_id == ExifTags.IFD.GPSInfo else ExifTags.TAGS
            for tag_id, value in ifd.items():
                rows.append((names.get(tag_id, f"Tag {tag_id}"), _short(value)))
    return rows


def has_metadata(path: Path) -> bool:
    with Image.open(path) as image:
        return bool(image.getexif()) or any(key in image.info for key in ("exif", "xmp", "icc_profile", "comment"))


def strip_metadata(source: Path, target: Path) -> None:
    """Re-save only the pixels: no EXIF, GPS, XMP or comments."""
    image = open_image(source)
    clean = Image.frombytes(image.mode, image.size, image.tobytes())
    if image.mode == "P" and image.getpalette():
        clean.putpalette(image.getpalette())
    save_image(clean, target)


IMAGE_METADATA_FIELDS = ("title", "artist", "copyright", "description", "date_taken")
_TAG_IDS = {"title": 270, "artist": 315, "copyright": 33432}
_EXIF_IFD_TAGS = {"description": 37510, "date_taken": 36867}


def read_image_fields(path: Path) -> dict[str, str]:
    if path.suffix.lower() in (".heic", ".heif"):
        heif_supported()
    with Image.open(path) as image:
        exif = image.getexif()
        result: dict[str, str] = {}
        for name, tag_id in _TAG_IDS.items():
            value = exif.get(tag_id)
            result[name] = str(value) if value else ""
        try:
            ifd = exif.get_ifd(ExifTags.IFD.Exif)
        except Exception:
            ifd = {}
        for name, tag_id in _EXIF_IFD_TAGS.items():
            value = ifd.get(tag_id)
            if isinstance(value, bytes):
                try:
                    value = value.decode("utf-8", errors="replace").strip("\x00 ")
                except Exception:
                    value = ""
            result[name] = str(value) if value else ""
    return result


def write_image_fields(source: Path, target: Path, values: dict[str, str]) -> None:
    if source.suffix.lower() in (".heic", ".heif"):
        heif_supported()
    with Image.open(source) as image:
        image.load()
        upright = ImageOps.exif_transpose(image)
    exif = upright.getexif()
    for name, tag_id in _TAG_IDS.items():
        text = values.get(name, "").strip()
        if text:
            exif[tag_id] = text
        elif tag_id in exif:
            del exif[tag_id]
    ifd = exif.get_ifd(ExifTags.IFD.Exif)
    for name, tag_id in _EXIF_IFD_TAGS.items():
        text = values.get(name, "").strip()
        if text:
            ifd[tag_id] = text
        elif tag_id in ifd:
            del ifd[tag_id]
    ensure_parent(target)
    suffix = target.suffix.lower()
    if suffix not in SAVE_FORMATS:
        suffix = ".jpg" if source.suffix.lower() in (".jpg", ".jpeg") else ".png"
    pil_format, keeps_alpha = SAVE_FORMATS[suffix]
    img = upright
    if img.mode not in ("RGB", "RGBA", "L", "LA"):
        img = img.convert("RGBA" if "A" in img.getbands() or img.mode == "P" else "RGB")
    if not keeps_alpha and img.mode in ("RGBA", "LA"):
        img = flatten(img)
    options: dict = {}
    if pil_format == "JPEG":
        img = img.convert("RGB") if img.mode not in ("RGB", "L") else img
        options = {"quality": 95, "optimize": True}
    elif pil_format in ("WEBP", "AVIF", "HEIF"):
        options = {"quality": 95}
    elif pil_format == "PNG":
        options = {"optimize": True}
    img.save(target, format=pil_format, exif=exif.tobytes(), **options)


def _short(value) -> str:
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    text = str(value)
    return text if len(text) <= 120 else text[:117] + "…"


def _human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
