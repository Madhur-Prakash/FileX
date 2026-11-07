"""Images: one encoder per output format behind one interface, the choice of format, and the
search that settles the quality (or fits a size). Nothing here touches the UI.

Every encoder takes the same ``Job`` (the decoded source, prepared for that format) and a
quality on the 10-100 scale, and returns the encoded bytes or raises ``NotPossible`` with
a reason meant for the user.
"""

from __future__ import annotations

import io
import struct
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageSequence

from ...utils import NO_WINDOW
from . import metadata, quality_analyzer, size_optimizer
from .encoder_registry import Capabilities
from .models import CancelToken, CompressionSettings, Effort, ImageFormat, Kind, Mode, NotPossible


# --- the source ---------------------------------------------------------------------------


@dataclass
class Source:
    name: str
    data: bytes
    format: str  # Pillow's name for it: JPEG, PNG, WEBP, AVIF, HEIF, GIF, TIFF, ICO, BMP, MPO
    image: Image.Image  # the first frame, loaded, with the file's info (EXIF, colour profile)
    frames: list[Image.Image]
    durations: list[int]
    loop: int | None
    has_alpha: bool
    bit_depth: int = 8

    @property
    def animated(self) -> bool:
        return len(self.frames) > 1 and self.format != "TIFF"


def load(data: bytes, name: str) -> Source:
    from ..image_edit import heif_supported

    if name.lower().endswith((".heic", ".heif")):
        heif_supported()  # registers the HEIC reader
    image = Image.open(io.BytesIO(data))
    fmt = image.format or ""
    info = dict(image.info)
    frames, durations = [], []
    if getattr(image, "n_frames", 1) > 1 and fmt in ("GIF", "PNG", "WEBP", "AVIF", "TIFF"):
        for frame in ImageSequence.Iterator(image):
            frames.append(frame.copy())
            durations.append(int(frame.info.get("duration", info.get("duration", 100)) or 100))
    else:
        image.load()
        frames = [image.copy()]
        durations = [int(info.get("duration", 0) or 0)]
    first = frames[0]
    first.info.update({k: v for k, v in info.items() if k not in first.info})
    alpha = any(_uses_alpha(frame) for frame in frames[:8])
    depth = data[24] if fmt == "PNG" and len(data) > 25 else (16 if first.mode.startswith("I;16") else 8)
    return Source(name, data, fmt, first, frames, durations, info.get("loop"), alpha, int(depth))


def _uses_alpha(image: Image.Image) -> bool:
    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        return image.convert("RGBA").getchannel("A").getextrema()[0] < 255
    return False


# --- a job: the source prepared for one output format -----------------------------------------


@dataclass
class Job:
    source: Source
    settings: CompressionSettings
    caps: Capabilities
    effort: Effort
    scale: float = 1.0
    frames: list[Image.Image] = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    pixels_changed: bool = False

    def prepare(self, out_format: str) -> None:
        image, self.meta = metadata.prepare(self.source.image, out_format, self.settings.image)
        if out_format in ("GIF", "ICO", "BMP"):
            self.meta = {}  # these formats can't carry EXIF or a colour profile
        frames = [image] + self.source.frames[1:]
        self.pixels_changed = image is not self.source.image
        if self.scale < 1:
            frames = [_scaled(frame, self.scale) for frame in frames]
            self.pixels_changed = True
        if not self.settings.image.keep_transparency and self.source.has_alpha:
            frames = [_flatten(frame) for frame in frames]
            self.pixels_changed = True
        self.frames = frames

    @property
    def image(self) -> Image.Image:
        return self.frames[0]


def _scaled(image: Image.Image, scale: float) -> Image.Image:
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS)


def _flatten(image: Image.Image) -> Image.Image:
    rgba = image.convert("RGBA")
    flat = Image.new("RGB", rgba.size, (255, 255, 255))
    flat.paste(rgba, mask=rgba.getchannel("A"))
    flat.info = dict(image.info)
    return flat


def _save(image: Image.Image, fmt: str, **options) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format=fmt, **options)
    return buf.getvalue()


def _tool(args: list[str], data: bytes | None = None, ok: tuple[int, ...] = (0,)) -> bytes | None:
    """Run an optional program with data on stdin; its stdout, or None if it declined."""
    try:
        result = subprocess.run(args, input=data, capture_output=True, timeout=600, creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise NotPossible(f"{Path(args[0]).stem} could not run: {exc}") from exc
    if result.returncode not in ok:
        return None
    return result.stdout


# --- encoders -----------------------------------------------------------------------------------


class Encoder:
    format = ""  # Pillow name of the output format
    label = ""  # what the results show as the codec
    suffix = ""
    lossy = True
    lossless = False
    animation = False
    alpha = True
    # quality steps tried to fit a size, for encoders whose "lossy" is a palette (PNG, GIF,
    # ICO); None: any quality works, so the size is found by binary search
    steps: tuple[int, ...] | None = None

    def unavailable(self, caps: Capabilities) -> str | None:
        """Why this encoder cannot run here, or None."""
        return None

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        raise NotImplementedError


_EFFORT = {Effort.FAST: 0, Effort.BALANCED: 1, Effort.MAXIMUM: 2}


class JpegEncoder(Encoder):
    format, label, suffix = "JPEG", "libjpeg-turbo (Pillow)", ".jpg"
    lossless = True  # only by jpegtran, from a JPEG
    alpha = False

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        if lossless:
            src = job.source
            if src.format not in ("JPEG", "MPO") or job.pixels_changed:
                raise NotPossible("A JPEG can only be made smaller without any loss from a JPEG, untouched.",
                                  kept=True)
            if not job.caps.jpegtran:
                raise NotPossible("Making a JPEG smaller without any loss needs jpegtran (libjpeg-turbo), which "
                                  "isn't installed; the original was kept.", kept=True)
            copy = "all" if job.settings.image.keep_exif else ("icc" if job.settings.image.keep_icc else "none")
            out = _tool([job.caps.jpegtran, "-copy", copy, "-optimize", "-progressive"], src.data)
            if not out:
                raise NotPossible("jpegtran could not read this JPEG.")
            self.label = "jpegtran (lossless)"
            return out
        image = job.image
        if image.mode not in ("RGB", "L", "CMYK"):
            image = _flatten(image) if "A" in image.getbands() or image.mode == "P" else image.convert("RGB")
        effort = _EFFORT[job.effort]
        return _save(image, "JPEG", quality=quality, optimize=effort > 0, progressive=effort > 0,
                     subsampling=0 if quality >= 90 else 2, **job.meta)


class WebpEncoder(Encoder):
    format, label, suffix = "WEBP", "libwebp", ".webp"
    lossless = animation = True

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        method = (2, 4, 6)[_EFFORT[job.effort]]
        options = dict(quality=100 if lossless else quality, method=method, lossless=lossless, exact=lossless,
                       **job.meta)
        if len(job.frames) > 1:
            options.update(save_all=True, append_images=job.frames[1:], duration=job.source.durations,
                           loop=job.source.loop or 0)
        return _save(job.image, "WEBP", **options)


class AvifEncoder(Encoder):
    format, label, suffix = "AVIF", "libavif", ".avif"
    animation = True

    def unavailable(self, caps: Capabilities) -> str | None:
        return None if caps.avif else "This Pillow build cannot write AVIF."

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        if lossless:
            raise NotPossible("AVIF can't be saved losslessly by FileX's AVIF encoder; use PNG, WebP or JPEG XL.")
        speed = (8, 6, 3)[_EFFORT[job.effort]]
        options = dict(quality=quality, speed=speed, subsampling="4:4:4" if quality >= 90 else "4:2:0", **job.meta)
        if len(job.frames) > 1:
            options.update(save_all=True, append_images=job.frames[1:], duration=job.source.durations)
        return _save(job.image, "AVIF", **options)


class HeifEncoder(Encoder):
    format, label, suffix = "HEIF", "libheif (pillow-heif)", ".heic"
    lossless = True

    def unavailable(self, caps: Capabilities) -> str | None:
        return None if caps.heif else "HEIC needs the pillow-heif package."

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        if len(job.frames) > 1:
            raise NotPossible("HEIC can't hold an animation here.")
        return _save(job.image, "HEIF", quality=-1 if lossless else quality, **job.meta)


class JxlEncoder(Encoder):
    format, label, suffix = "JXL", "libjxl (cjxl)", ".jxl"
    lossless = animation = True

    def unavailable(self, caps: Capabilities) -> str | None:
        return None if caps.cjxl else "JPEG XL needs cjxl (libjxl), which isn't installed."

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        src = job.source
        effort = ("3", "7", "9")[_EFFORT[job.effort]]
        with tempfile.TemporaryDirectory(prefix="filex-jxl-") as tmp:
            out = Path(tmp) / "out.jxl"
            args = [job.caps.cjxl]
            if lossless and src.format in ("JPEG", "MPO") and not job.pixels_changed:
                # JPEG reconstruction: the exact JPEG can be rebuilt from the .jxl
                inp = Path(tmp) / "in.jpg"
                inp.write_bytes(src.data)
                args += [str(inp), str(out), "--lossless_jpeg=1", "-e", effort]
                self.label = "libjxl (cjxl, JPEG reconstruction)"
            else:
                inp = Path(tmp) / ("in.gif" if src.format == "GIF" else "in.png")
                if src.animated and not job.pixels_changed and src.format in ("GIF", "PNG"):
                    inp.write_bytes(src.data)
                else:
                    inp.write_bytes(_save(job.image, "PNG", compress_level=1, **job.meta))
                args += [str(inp), str(out), "-e", effort, "--lossless_jpeg=0"]
                args += ["-d", "0"] if lossless else ["-q", str(quality)]
                self.label = "libjxl (cjxl)"
            result = subprocess.run(args, capture_output=True, text=True, timeout=1800, creationflags=NO_WINDOW,
                                    check=False)
            if result.returncode != 0 or not out.exists():
                raise NotPossible(f"cjxl failed: {(result.stderr or result.stdout).strip()[-300:]}")
            return out.read_bytes()


class PngEncoder(Encoder):
    format, label, suffix = "PNG", "OxiPNG", ".png"
    lossless = animation = True
    steps = (90, 60, 40, 20)

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        base = self._lossless(job)
        if lossless or quality >= 80 or len(job.frames) > 1:  # High quality keeps every colour
            return base
        reduced = self._palette(job, quality)
        if reduced is not None and len(reduced) < len(base):
            return reduced
        return base

    def _lossless(self, job: Job) -> bytes:
        src, caps = job.source, job.caps
        if len(job.frames) > 1:  # APNG: Pillow keeps the frames; OxiPNG is not trusted with them
            self.label = "Pillow (APNG)"
            return _save(job.image, "PNG", save_all=True, append_images=job.frames[1:], duration=src.durations,
                         loop=src.loop or 0, optimize=True, **job.meta)
        if src.format == "PNG" and not job.pixels_changed:
            data = src.data  # the original, untouched (keeps 16-bit colour and every chunk)
            strip = self._strip(job)
        else:
            data = _save(job.image, "PNG", compress_level=1, **job.meta)
            strip = None
        if not caps.oxipng:
            self.label = "Pillow"
            with Image.open(io.BytesIO(data)) as image:
                image.load()
                return _save(image, "PNG", optimize=True, **job.meta)
        import oxipng

        effort = _EFFORT[job.effort]
        pixels = job.image.width * job.image.height
        deflate = (oxipng.Deflaters.zopfli(15) if effort == 2 and pixels <= 1_000_000  # zopfli is slow
                   else oxipng.Deflaters.libdeflater(12 if effort else 8))
        options = {"level": (2, 4, 6)[effort], "optimize_alpha": False, "deflate": deflate}
        if strip is not None:
            options["strip"] = strip
        self.label = "OxiPNG"
        return oxipng.optimize_from_memory(data, **options)

    @staticmethod
    def _strip(job: Job):
        import oxipng

        chunks = []
        if not job.settings.image.keep_exif:
            chunks += [b"eXIf", b"tEXt", b"iTXt", b"zTXt", b"tIME"]
        if not job.settings.image.keep_icc:
            chunks += [b"iCCP"]
        return oxipng.StripChunks.strip(chunks) if chunks else oxipng.StripChunks.none()

    def _palette(self, job: Job, quality: int) -> bytes | None:
        """At most 256 colours (fewer at lower quality), as pngquant does: by pngquant when
        installed, else FileX's own dithered palette. None when it would show."""
        if job.image.mode not in ("RGB", "RGBA", "P", "L"):
            return None
        caps = job.caps
        if caps.pngquant:
            speed = ("8", "4", "1")[_EFFORT[job.effort]]
            raw = _save(job.image, "PNG", compress_level=1)
            out = _tool([caps.pngquant, f"--quality={max(0, quality - 20)}-{quality}", "--speed", speed, "-"], raw,
                        ok=(0,))
            if not out:
                return None  # pngquant could not reach that quality
            with Image.open(io.BytesIO(out)) as reduced:
                reduced.load()
                data = _save(reduced, "PNG", compress_level=1, **job.meta)
            label = "pngquant + OxiPNG"
        else:
            reduced = palette_image(job.image, quality)
            if reduced is None:
                return None
            data = _save(reduced, "PNG", compress_level=1, **job.meta)
            label = "Palette + OxiPNG"
        if caps.oxipng:
            import oxipng

            data = oxipng.optimize_from_memory(data, level=(2, 4, 6)[_EFFORT[job.effort]], optimize_alpha=True)
        self.label = label if caps.oxipng else label.replace(" + OxiPNG", "")
        return data


class GifEncoder(Encoder):
    format, label, suffix = "GIF", "Pillow", ".gif"
    lossless = animation = True
    steps = (90, 70, 50, 30, 10)

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        src = job.source
        if lossless or not job.caps.ffmpeg:
            self.label = "Pillow"
            return _save(job.image, "GIF", save_all=len(job.frames) > 1, append_images=job.frames[1:],
                         duration=src.durations if len(job.frames) > 1 else src.durations[0] or None,
                         loop=src.loop if src.loop is not None else 0, optimize=True)
        colours = max(16, min(256, round(16 + (quality - 10) * 240 / 90)))
        scale = f"scale=iw*{job.scale:.4f}:-1:flags=lanczos," if job.scale < 1 else ""
        graph = (f"{scale}split[a][b];[a]palettegen=max_colors={colours}:stats_mode=diff:reserve_transparent=1[p];"
                 f"[b][p]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle:alpha_threshold=128")
        with tempfile.TemporaryDirectory(prefix="filex-gif-") as tmp:
            inp, out = Path(tmp) / "in.gif", Path(tmp) / "out.gif"
            inp.write_bytes(src.data if src.format == "GIF" else
                            _save(job.image, "GIF", save_all=len(job.frames) > 1, append_images=job.frames[1:]))
            # Pillow: no "loop" means play once; ffmpeg: -1 plays once, 0 forever, N repeats N times
            loop = "-1" if src.loop is None else str(src.loop)
            result = subprocess.run([job.caps.ffmpeg, "-hide_banner", "-v", "error", "-y", "-i", str(inp), "-lavfi",
                                     graph, "-loop", loop, str(out)], capture_output=True, text=True, timeout=1800,
                                    creationflags=NO_WINDOW, check=False)
            if result.returncode != 0 or not out.exists():
                raise NotPossible(f"FFmpeg could not re-encode the GIF: {result.stderr.strip()[-300:]}")
            self.label = f"FFmpeg GIF ({colours} colours)"
            return out.read_bytes()


class TiffEncoder(Encoder):
    format, label, suffix = "TIFF", "Pillow TIFF", ".tif"
    lossless = animation = True  # pages

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        image = job.image
        lossy = not lossless and image.mode in ("RGB", "L") and not job.source.has_alpha
        options = {"compression": "jpeg", "quality": quality} if lossy else {"compression": "tiff_adobe_deflate"}
        self.label = "Pillow TIFF (JPEG)" if lossy else "Pillow TIFF (Deflate)"
        if len(job.frames) > 1:
            options.update(save_all=True, append_images=job.frames[1:])
        return _save(image, "TIFF", **options, **job.meta)


class IcoEncoder(Encoder):
    format, label, suffix = "ICO", "PNG entries (OxiPNG)", ".ico"
    lossless = True
    steps = (90, 60, 40)

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        """Every size the icon holds, each stored as an optimised PNG (Windows reads PNG icon
        entries since Vista)."""
        src = job.source
        if src.format != "ICO":
            raise NotPossible("Only an icon can be saved as an icon here.")
        with Image.open(io.BytesIO(src.data)) as icon:
            sizes = sorted(icon.ico.sizes(), reverse=True)
            images = {size: icon.ico.getimage(size).convert("RGBA") for size in sizes}
        png = PngEncoder()
        entries = []
        for size in sizes:
            frame = images[size]
            sub = Job(src, job.settings, job.caps, job.effort, frames=[frame], pixels_changed=True)
            data = png.encode(sub, quality, lossless)
            entries.append((size, data))
        header = struct.pack("<HHH", 0, 1, len(entries))
        offset = 6 + 16 * len(entries)
        directory, blobs = b"", b""
        for (w, h), data in entries:
            directory += struct.pack("<BBBBHHII", w % 256, h % 256, 0, 0, 1, 32, len(data), offset)
            blobs += data
            offset += len(data)
        self.label = "PNG entries (OxiPNG)" if job.caps.oxipng else "PNG entries (Pillow)"
        return header + directory + blobs


class BmpEncoder(Encoder):
    format, label, suffix = "BMP", "Pillow BMP", ".bmp"
    lossy = False
    lossless = True

    def encode(self, job: Job, quality: int, lossless: bool) -> bytes:
        raise NotPossible("BMP has no compression of its own; choose Automatic or PNG to store it compressed.",
                          kept=True)


ENCODERS: dict[str, type[Encoder]] = {
    "JPEG": JpegEncoder, "MPO": JpegEncoder, "WEBP": WebpEncoder, "AVIF": AvifEncoder, "HEIF": HeifEncoder,
    "JXL": JxlEncoder, "PNG": PngEncoder, "GIF": GifEncoder, "TIFF": TiffEncoder, "ICO": IcoEncoder,
    "BMP": BmpEncoder,
}
_CHOICE = {ImageFormat.JPEG: "JPEG", ImageFormat.WEBP: "WEBP", ImageFormat.AVIF: "AVIF", ImageFormat.JXL: "JXL",
           ImageFormat.PNG: "PNG"}


# --- the palette reduction FileX does itself (when pngquant is not installed) ----------------


def _blurred_psnr(a: Image.Image, b: Image.Image) -> float:
    """How alike two images look after a slight blur: dithering's grain averages out,
    banding and colour shifts do not."""
    blur = ImageFilter.GaussianBlur(1.2)
    x = np.asarray(a.convert("RGB").filter(blur), np.float32)
    y = np.asarray(b.convert("RGB").filter(blur), np.float32)
    mse = float(((x - y) ** 2).mean())
    return 99.0 if mse == 0 else 10 * float(np.log10(255 ** 2 / mse))


def palette_image(img: Image.Image, quality: int) -> Image.Image | None:
    """At most 256 colours (128 below quality 50, 64 below 30), dithered so gradients stay
    smooth, the image's own main colours kept exact. None when that would show: soft
    transparency (Pillow's palettes can't hold it well), or a result that looks different."""
    if img.mode == "P":
        img = img.convert("RGBA" if "transparency" in img.info else "RGB")
    if img.mode == "L":
        return None  # 256 greys already: nothing to gain
    if img.mode not in ("RGB", "RGBA"):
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
    if len(values) <= colours:  # few enough colours already: an exact palette, nothing lost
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
    if _blurred_psnr(rgb, reduced) < (40.0 if quality >= 50 else 35.0):
        return None
    if alpha is not None:  # one palette entry for the transparent pixels
        indices = np.asarray(reduced).copy()
        indices[alpha == 0] = len(palette)
        reduced = Image.fromarray(indices, "P")
        reduced.putpalette(flat + [0, 0, 0] + flat[:3] * (255 - len(palette)))
        reduced.info["transparency"] = len(palette)
    return reduced


# --- choosing the output -------------------------------------------------------------------------


@dataclass
class Choice:
    encoder: Encoder
    lossless: bool
    notes: list[str]

    @property
    def format(self) -> str:
        return self.encoder.format


def _wants_lossless(settings: CompressionSettings) -> bool:
    kind = settings.image.kind
    return kind is Kind.LOSSLESS or (kind is Kind.AUTO and settings.mode is Mode.LOSSLESS)


def choose(src: Source, settings: CompressionSettings, caps: Capabilities) -> Choice:
    """The encoder for this image, per the settings; NotPossible with the reason if the
    asked-for format can't hold this image."""
    lossless = _wants_lossless(settings)
    wanted = settings.image.output_format
    notes: list[str] = []
    if wanted is ImageFormat.AUTO:
        fmt = src.format
        if fmt == "BMP":  # no compression of its own: a format that has it
            photo = not lossless and not src.has_alpha and _many_colours(src.image)
            fmt = "JPEG" if photo else "PNG"
            notes.append(f"BMP has no compression of its own, so it was saved as {'JPEG' if photo else 'PNG'}.")
    elif wanted is ImageFormat.ORIGINAL:
        fmt = src.format
    else:
        fmt = _CHOICE[wanted]
    if fmt not in ENCODERS:
        raise NotPossible(f"FileX can't compress {src.format or 'this kind of'} images.")
    encoder = ENCODERS[fmt]()
    reason = encoder.unavailable(caps)
    if reason:
        raise NotPossible(reason)
    if src.animated and not encoder.animation:
        raise NotPossible(f"{_name(fmt)} can't hold an animation; choose WebP, AVIF, PNG or GIF.")
    if src.has_alpha and not encoder.alpha and settings.image.keep_transparency:
        raise NotPossible(f"{_name(fmt)} can't keep transparency; choose WebP, AVIF or PNG, "
                          "or turn off Keep transparency.")
    if lossless and not encoder.lossless:
        kept = fmt == src.format  # its own format can't do better: the original is the best there is
        raise NotPossible(f"{_name(fmt)} can't be saved losslessly" + ("; the original was kept." if kept else
                          "; choose PNG, WebP or JPEG XL."), kept=kept)
    if not lossless and not encoder.lossy:
        lossless = True
    if src.bit_depth > 8 and fmt not in ("PNG", "TIFF", "JXL", "AVIF", "HEIF"):
        notes.append(f"{_name(fmt)} holds 8-bit colour, so the {src.bit_depth}-bit colour was reduced.")
    if fmt != src.format and not (fmt == "JPEG" and src.format == "MPO") and wanted is not ImageFormat.AUTO:
        notes.append(f"Converted from {_name(src.format)} to {_name(fmt)}, as chosen.")
    return Choice(encoder, lossless, notes)


def _name(fmt: str) -> str:
    return {"JPEG": "JPEG", "MPO": "JPEG", "WEBP": "WebP", "AVIF": "AVIF", "HEIF": "HEIC", "JXL": "JPEG XL",
            "PNG": "PNG", "GIF": "GIF", "TIFF": "TIFF", "ICO": "ICO", "BMP": "BMP"}.get(fmt, fmt or "this format")


def _many_colours(image: Image.Image) -> bool:
    sample = image.convert("RGB").reduce(max(1, max(image.size) // 256))
    return (sample.getcolors(4096) is None)


def output_suffix(src_name: str, src_format: str, choice: Choice) -> str:
    """Keep the original's own spelling (.jpeg, .tiff, .heif) when the format stays."""
    original = Path(src_name).suffix.lower()
    if original and (choice.format == src_format or (choice.format == "JPEG" and src_format == "MPO")):
        return original
    return choice.encoder.suffix


# --- the work: quality modes, and fitting a size --------------------------------------------------


@dataclass
class Outcome:
    data: bytes
    suffix: str
    format: str
    codec: str
    lossless: bool
    quality: dict[str, float] = field(default_factory=dict)
    metadata_kept: bool | None = None
    notes: list[str] = field(default_factory=list)
    target_met: bool | None = None
    converted: bool = False  # the user asked for another format


def _effort(settings: CompressionSettings) -> Effort:
    if settings.image.effort is not Effort.AUTO:
        return settings.image.effort
    return Effort.MAXIMUM if settings.mode is Mode.MAXIMUM else Effort.BALANCED


def _quality_for(fmt: str, q: int) -> int:
    """The 10-100 scale on each encoder's own quality: AVIF and HEIC look better than JPEG at
    the same number, so they get a lower one for the same look."""
    return max(10, min(100, q + {"AVIF": -8, "HEIF": -5}.get(fmt, 0)))


def _measure(job: Job, data: bytes) -> dict[str, float]:
    """SSIM and PSNR of the encoded image against the prepared original (raises if the
    output can't be decoded)."""
    decoded = _decode(data, job)
    if decoded is None:
        return {}
    return quality_analyzer.image_similarity(job.image, decoded, smooth=decoded.mode == "P")


def _decode(data: bytes, job: Job) -> Image.Image | None:
    if data[:2] == b"\xff\x0a" or data[4:12] == b"JXL \r\n\x87\n":  # JPEG XL codestream or container
        if not job.caps.djxl:
            return None  # JPEG XL can't be read back without djxl
        with tempfile.TemporaryDirectory(prefix="filex-jxl-") as tmp:
            src, out = Path(tmp) / "in.jxl", Path(tmp) / "out.png"
            src.write_bytes(data)
            subprocess.run([job.caps.djxl, str(src), str(out)], capture_output=True, timeout=600,
                           creationflags=NO_WINDOW, check=False)
            if not out.exists():
                raise NotPossible("The JPEG XL file could not be decoded again.")
            with Image.open(out) as image:
                image.load()
                return image.copy()
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        return image.copy()


def run_image(data: bytes, name: str, settings: CompressionSettings, caps: Capabilities,
              cancel: CancelToken | None = None, status=None) -> Outcome:
    """Compress one image (its bytes, and its file name for the format) per the settings."""
    cancel = cancel or CancelToken()
    status = status or (lambda text: None)
    src = load(data, name)
    choice = choose(src, settings, caps)
    job = Job(src, settings, caps, _effort(settings))
    job.prepare(choice.format)
    if settings.mode is Mode.TARGET and settings.target_bytes:
        outcome = _fit(job, choice, settings.target_bytes, cancel, status)
    else:
        outcome = _at_quality(job, choice, cancel, status)
    outcome.suffix = output_suffix(name, src.format, choice)
    # a format change the user asked for (or Automatic's BMP fix): kept even if not smaller
    outcome.converted = choice.format not in (src.format, "MPO") and not (choice.format == "JPEG" and src.format == "MPO")
    outcome.notes = choice.notes + outcome.notes
    if choice.format != "JXL":
        outcome.metadata_kept, notes = metadata.check(outcome.data, job.meta)
        outcome.notes += notes
    return outcome


_EXACT = {"PNG", "WEBP", "TIFF", "GIF", "ICO"}  # lossless here means pixel for pixel


def _at_quality(job: Job, choice: Choice, cancel: CancelToken, status) -> Outcome:
    settings = job.settings
    encoder = choice.encoder
    if choice.lossless:
        status("Encoding losslessly")
        data = encoder.encode(job, 100, True)
        cancel.check()
        measured = _measure(job, data) if settings.check.enabled else {}
        if measured and choice.format in _EXACT and measured.get("psnr", 99.0) < 99.0:
            raise NotPossible("The lossless copy didn't match the original pixel for pixel, so it wasn't kept.")
        return Outcome(data, "", choice.format, encoder.label, True, measured)
    asked = _quality_for(choice.format, settings.image.quality or settings.quality_scale())
    q = asked
    best: tuple[float, bytes, dict, int] | None = None
    notes: list[str] = []
    for attempt in range(3):
        status(f"Encoding at quality {q}" + (" (raised to pass the quality check)" if attempt else ""))
        data = encoder.encode(job, q, False)
        cancel.check()
        measured = _measure(job, data) if settings.check.enabled else {}
        score = measured.get("ssim", 1.0)
        if best is None or score > best[0]:
            best = (score, data, measured, q)
        if not settings.check.enabled or quality_analyzer.passes(measured, settings.min_ssim(), 0) or q >= 100:
            break
        q = min(100, q + 8)
    score, data, measured, used = best
    if settings.check.enabled and measured and not quality_analyzer.passes(measured, settings.min_ssim(), 0):
        notes.append(f"Similarity {measured['ssim']:.3f} stayed under the {settings.min_ssim():.3f} quality "
                     "limit even at higher quality; the closest result was kept.")
    elif used != asked:
        notes.append(f"Quality raised from {asked} to {used} to pass the quality check.")
    return Outcome(data, "", choice.format, encoder.label, False, measured, notes=notes)


def _candidates(job: Job, choice: Choice, target: int, cancel: CancelToken, status) -> list[tuple[int, bytes]]:
    """(quality, bytes) tried on the way to ``target``; enough to find the best that fits."""
    encoder = choice.encoder
    where = f" at {round(job.scale * 100)}% size" if job.scale < 1 else ""
    if choice.lossless or not encoder.lossy:
        status("Encoding losslessly" + where)
        return [(100, encoder.encode(job, 100, True))]
    def encode(q: int) -> bytes:
        return encoder.encode(job, q, False)

    if encoder.steps:  # palette encoders: a short ladder, stopping at the first that fits
        return size_optimizer.first_fitting(encode, encoder.steps, target, cancel.check, status, where)
    return size_optimizer.highest_fitting(encode, target, cancel.check, status, where)


def _fit(job: Job, choice: Choice, target: int, cancel: CancelToken, status) -> Outcome:
    """The best-looking copy under ``target`` bytes: the highest quality that fits and keeps
    the quality limit; then, only if allowed, a smaller picture."""
    settings = job.settings
    floor = settings.min_ssim()
    smallest: int | None = None
    for round_ in range(4):
        tried = _candidates(job, choice, target, cancel, status)
        for q, data in sorted((c for c in tried if len(c[1]) <= target), key=lambda c: -c[0]):
            measured = _measure(job, data) if settings.check.enabled else {}
            if not settings.check.enabled or quality_analyzer.passes(measured, floor, 0):
                notes = [f"Scaled to {round(job.scale * 100)}% of the original size to fit."] if job.scale < 1 else []
                return Outcome(data, "", choice.format, choice.encoder.label, choice.lossless, measured,
                               notes=notes, target_met=True)
        size = min(len(d) for _, d in tried)
        smallest = size if smallest is None else min(smallest, size)
        if settings.image.keep_resolution or round_ == 3:
            break
        job.scale = max(0.1, job.scale * min(0.9, (target / size) ** 0.5))
        job.prepare(choice.format)
    hint = " Turn off Keep original resolution to let FileX scale it down." if settings.image.keep_resolution else ""
    raise NotPossible(f"Couldn't get under {_human(target)} and stay above the quality limit (similarity "
                      f"{floor:.2f}). The smallest copy tried was {_human(smallest or 0)}.{hint}")


def _human(n: int) -> str:
    from ...utils import human_size

    return human_size(n)
