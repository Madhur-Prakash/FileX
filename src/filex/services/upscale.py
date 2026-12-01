"""Upscale photos and videos: make them bigger, and sharper where possible.

Two methods, for photos and videos alike:

* **Standard**: Lanczos resampling with a light sharpen (Pillow for photos, ffmpeg's
  ``scale`` and ``unsharp`` for video). Fast and needs nothing extra, but it adds no detail:
  a soft picture becomes a bigger soft picture.
* **AI**: Real-ESRGAN (``realesrgan-ncnn-vulkan``, BSD-3), a neural network that rebuilds
  edges and texture. It runs on the graphics card through Vulkan, so it needs one that
  supports Vulkan (almost any from the last decade, integrated ones included). Two models:
  *photo* (``realesrgan-x4plus``) and *anime* for drawings, cartoons and screenshots
  (``realesrgan-x4plus-anime``; for video, the much faster ``realesr-animevideov3``).

The size is a target (720p, **1080p by default**, 1440p or 4K, measured on the short side)
or a scale (2x, 3x, 4x). **4K is the ceiling**: a scale that would go past it stops at 4K. A
target is reached when the method allows it; when it would take more than the method can do
(4x for AI, 8x for Standard), the picture is made as large as the method allows. FileX says
so whenever a result is smaller than asked. Real-ESRGAN works at 2x, 3x or 4x: FileX runs it at the smallest of those that
reaches the size, and resizes precisely afterwards when the size is in between.

A video is upscaled frame by frame for AI: ffmpeg decodes it, a few frames at a time are
written out, upscaled and fed straight into an encoding ffmpeg with the original audio, so
the disk only ever holds one small batch of frames. Results are written under a temporary
name and moved into place when complete: a cancelled or failed run leaves nothing behind.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

from ..exceptions import ConvertXError
from ..utils import NO_WINDOW, ensure_parent

STANDARD, AI = "standard", "ai"
PHOTO, ANIME = "photo", "anime"
METHODS, MODELS = (AI, STANDARD), (PHOTO, ANIME)
SCALES = (2, 3, 4)
TARGETS = {"720p": 720, "1080p": 1080, "1440p": 1440, "4k": 2160, "2160p": 2160}
MAX_SHORT_SIDE = 2160  # 4K: nothing is upscaled past it

MAX_AI_FACTOR = 4.0          # Real-ESRGAN goes up to 4x
MAX_STANDARD_FACTOR = 8.0

EXE_NAME = "realesrgan-ncnn-vulkan"
DEFAULT_DIRS = [Path(r"C:\Tools\realesrgan")] if sys.platform == "win32" else [Path("/usr/local/bin"), Path("/opt/homebrew/bin")]

Progress = Callable[[int, int], None]
Status = Callable[[str], None]


class Cancelled(ConvertXError):
    """The user stopped the job."""


# --- settings ----------------------------------------------------------------------------


DEFAULT_TARGET = 1080  # 1080p; 4K at most


@dataclass
class UpscaleSettings:
    method: str = AI
    model: str = PHOTO
    scale: float | None = None            # 2, 3 or 4; or None when ``target`` is set
    target: int | None = DEFAULT_TARGET   # the short side to reach, in pixels (1080 for 1080p, 2160 for 4K)

    def to_dict(self) -> dict:
        return {"method": self.method, "model": self.model, "scale": self.scale, "target": self.target}

    @classmethod
    def from_dict(cls, data: dict | None) -> "UpscaleSettings":
        data = data or {}
        method = data.get("method") if data.get("method") in METHODS else AI
        model = data.get("model") if data.get("model") in MODELS else PHOTO
        target = data.get("target")
        scale = data.get("scale")
        if scale and not target:
            return cls(method, model, float(scale), None)
        return cls(method, model, None, int(target or DEFAULT_TARGET))

    def describe(self) -> str:
        how = f"AI, {self.model}" if self.method == AI else "standard"
        size = f"{self.scale:g}×" if self.target is None else size_name(self.target)
        return f"{size}, {how}"


def size_name(short_side: int) -> str:
    return {2160: "4K", 4320: "8K"}.get(short_side, f"{short_side}p")


def parse_size(text: str) -> tuple[float | None, int | None]:
    """``2``, ``2x``, ``3×`` -> a scale; ``1080p``, ``4k`` -> a target short side.
    A bare number above 8 is a short side in pixels: ``1200``."""
    value = str(text).strip().lower().replace("×", "x")
    if value in TARGETS:
        return None, TARGETS[value]
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*x?", value)
    if match:
        number = float(match.group(1))
        if value.endswith("x") or number <= MAX_STANDARD_FACTOR:
            return number, None
        return None, int(number)
    match = re.fullmatch(r"(\d{3,4})p", value)
    if match:
        return None, int(match.group(1))
    match = re.fullmatch(r"(\d{3,4})", value)
    if match:
        return None, int(match.group(1))
    raise ConvertXError(f"{text!r} isn't a size: use 720p, 1080p, 1440p or 4k, or 2x, 3x or 4x")


def plan_size(width: int, height: int, settings: UpscaleSettings, video: bool = False) -> tuple[int, int, float, str]:
    """The size an upscale makes, the factor, and a note when it is smaller than asked (4K is
    the ceiling, and each method has a limit). Raises ConvertXError with the reason when
    nothing can be done: already that big, or a scale past the method's limit."""
    if width <= 0 or height <= 0:
        raise ConvertXError("The picture's size couldn't be read")
    short = min(width, height)
    limit = MAX_AI_FACTOR if settings.method == AI else MAX_STANDARD_FACTOR
    method = "AI upscaling" if settings.method == AI else "Upscaling"
    if settings.target:
        target = min(int(settings.target), MAX_SHORT_SIDE)
        if short >= target:
            raise ConvertXError(f"It's already {width}×{height}, at least {size_name(target)} ({target} px on the "
                                f"short side): there's nothing to upscale to")
        factor, asked = target / short, f"{size_name(target)}"
    else:
        factor = float(settings.scale or 2.0)
        if factor <= 1.0:
            raise ConvertXError("The scale must be more than 1×")
        if factor > limit + 1e-6:
            raise ConvertXError(f"{method} goes up to {limit:g}×. Choose a smaller scale"
                                + (" or the Standard method" if settings.method == AI else ""))
        if short >= MAX_SHORT_SIDE:
            raise ConvertXError(f"It's already {width}×{height}, 4K or more on the short side: FileX upscales up to 4K")
        asked = f"{factor:g}×"
    note = ""
    if short * factor > MAX_SHORT_SIDE + 0.5:  # 4K is the ceiling
        factor = MAX_SHORT_SIDE / short
        note = f"{asked} would go past 4K, so it was made 4K ({MAX_SHORT_SIDE} px on the short side)"
    if factor > limit + 1e-6:  # a target past the method's limit: as large as it goes
        how = "AI upscaling" if settings.method == AI else "upscaling"
        note = f"{asked} would take {factor:.1f}×; {how} goes up to {limit:g}×, so it was made {limit:g}× larger"
        factor = limit
    new_w, new_h = round(width * factor), round(height * factor)
    if video:
        new_w, new_h = new_w - new_w % 2, new_h - new_h % 2  # video encoders need even sizes
    return new_w, new_h, factor, note


def output_size(width: int, height: int, settings: UpscaleSettings, video: bool = False) -> tuple[int, int, float]:
    new_w, new_h, factor, _note = plan_size(width, height, settings, video)
    return new_w, new_h, factor


def ai_scale_for(factor: float, model: str = "realesr-animevideov3") -> int:
    """The Real-ESRGAN step to run. The video model has real 2x, 3x and 4x networks: the
    smallest that reaches ``factor``. The photo and anime image models are 4x networks; asked
    for 2x or 3x they run dozens of times slower (986 s against 16 s for the same 48 frames
    on an RTX 4060), so they always run at 4x and FileX resizes down to the size chosen."""
    if model.startswith("realesrgan-x4plus"):
        return 4
    return next(step for step in SCALES if step >= factor - 1e-6)


# --- finding Real-ESRGAN -----------------------------------------------------------------


def _candidates() -> list[tuple[Path, str]]:
    from .. import config

    exe = EXE_NAME + (".exe" if sys.platform == "win32" else "")
    found: list[tuple[Path, str]] = []
    saved = config.get(config.REALESRGAN_PATH_KEY)
    if saved:
        found.append((Path(saved), "config"))
    if os.environ.get("REALESRGAN_PATH"):
        found.append((Path(os.environ["REALESRGAN_PATH"]), "env"))
    if getattr(sys, "frozen", False):  # the installed app's own copy
        found += [(path, "bundled") for path in (Path(sys.executable).parent / "tools").glob(f"**/{exe}")]
    which = shutil.which(EXE_NAME)
    if which:
        found.append((Path(which), "PATH"))
    found += [(folder / exe, "default") for folder in DEFAULT_DIRS]
    return found


def resolve_realesrgan() -> tuple[Path, str] | None:
    """Real-ESRGAN's program and where it was found, or None."""
    for path, source in _candidates():
        if path.is_file():
            return path, source
    return None


def find_realesrgan() -> Path:
    found = resolve_realesrgan()
    if found is None:
        raise ConvertXError("AI upscaling needs Real-ESRGAN, which wasn't found. Install it (see docs/DEPENDENCIES.md: "
                            "Installing Real-ESRGAN), or use the Standard method")
    return found[0]


def ai_available() -> bool:
    return resolve_realesrgan() is not None


def _model_name(model: str, video: bool, step: int) -> str:
    if model == ANIME:
        return "realesr-animevideov3" if video else "realesrgan-x4plus-anime"
    return "realesrgan-x4plus"


_DEDICATED = re.compile(r"nvidia|geforce|rtx|gtx|quadro|radeon\s*(rx|pro)|\barc\b", re.I)
_gpu_cache: dict[str, str | None] = {}


def best_gpu(exe: Path) -> str | None:
    """The graphics card Real-ESRGAN should use, as its device number. Left to itself it
    takes device 0, which on a laptop is usually the integrated graphics: several times
    slower than the dedicated card beside it. Asking for a device that doesn't exist makes
    it list them all and stop; a dedicated one is preferred. None to let it choose."""
    key = str(exe)
    if key not in _gpu_cache:
        try:
            result = subprocess.run([str(exe), "-i", "none.png", "-o", "none.png", "-g", "99"], capture_output=True,
                                    text=True, errors="replace", timeout=60, creationflags=NO_WINDOW)
            devices = dict(re.findall(r"^\[(\d+) ([^\]]+)\]", result.stdout + result.stderr, re.M))
        except (OSError, subprocess.SubprocessError):
            devices = {}
        dedicated = [number for number, name in devices.items() if _DEDICATED.search(name)]
        _gpu_cache[key] = dedicated[0] if dedicated else None
    return _gpu_cache[key]


def _ai_command(exe: Path, src: Path, dst: Path, model: str, step: int) -> list[str]:
    gpu = best_gpu(exe)
    return [str(exe), "-i", str(src), "-o", str(dst), "-n", model, "-s", str(step), "-f", "png",
            "-m", str(exe.parent / "models"), *(["-g", gpu] if gpu is not None else [])]


def _run_ai(command: list[str], check: Callable[[], None] | None, progress: Callable[[float], None] | None) -> None:
    """Run Real-ESRGAN. When it fails, run it once more with small tiles, which need far less
    graphics memory: the usual cause is a card that other programs are using heavily."""
    try:
        _run_ai_once(command, check, progress)
    except _AIFailed:
        _run_ai_once(command + ["-t", "96"], check, progress, last_try=True)


class _AIFailed(ConvertXError):
    """Real-ESRGAN stopped with an error that a second try with small tiles may avoid."""


def _run_ai_once(command: list[str], check: Callable[[], None] | None, progress: Callable[[float], None] | None,
                 last_try: bool = False) -> None:
    """Run Real-ESRGAN once, passing on its percentages and stopping it when ``check`` raises."""
    try:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   errors="replace", creationflags=NO_WINDOW)
    except OSError as exc:
        raise ConvertXError(f"Real-ESRGAN couldn't be started: {exc}") from exc
    lines: list[str] = []
    stop = threading.Event()

    def watch() -> None:
        while not stop.wait(0.3):
            try:
                if check:
                    check()
            except Exception:
                process.kill()
                return

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        for line in process.stdout:
            lines.append(line.strip())
            match = re.match(r"([\d.]+)%", line.strip())
            if match and progress:
                progress(float(match.group(1)) / 100)
        process.wait()
    finally:
        stop.set()
        watcher.join(timeout=2)
    if check:
        check()  # a kill above was a cancel: say so, not "Real-ESRGAN failed"
    if process.returncode != 0:
        text = "\n".join(lines)
        if re.search(r"vkCreateInstance|vulkan|invalid gpu|no gpu", text, re.I):
            raise ConvertXError("AI upscaling needs a graphics card with Vulkan support, and none was usable here. "
                                "Use the Standard method, or update the graphics driver")
        if not last_try:
            raise _AIFailed("Real-ESRGAN stopped with an error")
        detail = "\n".join(line for line in lines if line and not re.fullmatch(r"[\d.]+%", line))[-400:]
        raise ConvertXError("AI upscaling stopped: the graphics card may be busy or out of memory, often because other "
                            "programs are using it. Close them and try again, or use the Standard method."
                            + (f"\n{detail}" if detail.strip() else ""))


# --- photos --------------------------------------------------------------------------------


@dataclass
class UpscaleResult:
    output: Path
    before: tuple[int, int]
    after: tuple[int, int]
    method: str
    model: str
    notes: list[str] = field(default_factory=list)

    @property
    def message(self) -> str:
        # Named as the user chose it: "photo" read wrongly on a video.
        what = "anime / art" if self.model == ANIME else ("video" if kind_of(self.output) == "video" else "photo")
        how = f"AI, {what}" if self.method == AI else "standard"
        text = (f"{self.output.name}: {self.before[0]}×{self.before[1]} → {self.after[0]}×{self.after[1]} "
                f"({how})")
        return text + "".join(f"\n  - {note}" for note in self.notes)


_IMAGE_KEEP = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".avif", ".heic", ".heif"}


def image_suffix(source: Path) -> str:
    """The format an upscaled photo is saved in: its own, except those that can't hold a big
    still picture well (GIF, ICO), which become PNG, as does HEIC without its plugin."""
    from .image_edit import avif_supported, heif_supported

    suffix = source.suffix.lower()
    if suffix not in _IMAGE_KEEP:
        return ".png"
    if suffix in (".heic", ".heif") and not heif_supported():
        return ".png"
    if suffix == ".avif" and not avif_supported():
        return ".png"
    return suffix


@contextmanager
def _scratch(prefix: str = "filex-upscale-") -> Iterator[Path]:
    folder = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _deliver(produced: Path, target: Path) -> None:
    ensure_parent(target)
    try:
        os.replace(produced, target)
    except OSError:
        shutil.move(str(produced), str(target))


def _save_image(image, path: Path, suffix: str, icc: bytes | None) -> None:
    """Save as ``suffix`` (a file named ``path`` may have another), keeping the colour profile."""
    from .image_edit import SAVE_FORMATS, flatten

    pil_format, keeps_alpha = SAVE_FORMATS[suffix]
    if not keeps_alpha and image.mode in ("RGBA", "LA"):
        image = flatten(image)
    options: dict = {"icc_profile": icc} if icc else {}
    if pil_format == "JPEG":
        options.update(quality=95, subsampling=0, optimize=True)
        image = image.convert("RGB") if image.mode not in ("RGB", "L") else image
    elif pil_format in ("WEBP", "AVIF", "HEIF"):
        options.update(quality=95 if pil_format == "WEBP" else 90)
    elif pil_format == "PNG":
        options.update(compress_level=6)
    elif pil_format == "TIFF":
        options.update(compression="tiff_deflate")
    image.save(path, format=pil_format, **options)


def upscale_image(source: Path, target: Path, settings: UpscaleSettings, progress: Progress | None = None,
                  check: Callable[[], None] | None = None) -> UpscaleResult:
    """Upscale a photo into ``target`` (whose suffix picks the format)."""
    from PIL import Image, ImageFilter

    from .image_edit import open_image

    try:
        image = open_image(source)  # upright, as it shows
    except Exception as exc:
        raise ConvertXError(f"{source.name} couldn't be opened as an image: {exc}") from exc
    icc = image.info.get("icc_profile")
    width, height = image.size
    new_w, new_h, factor, note = plan_size(width, height, settings)
    notes = [note] if note else []
    if getattr(image, "n_frames", 1) > 1:
        notes.append("only the first frame of the animation was upscaled")
    alpha = image.getchannel("A") if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info else None
    rgb = image.convert("RGB")
    progress and progress(1, 10)
    if settings.method == AI:
        exe = find_realesrgan()
        model = _model_name(settings.model, False, 4)
        step = ai_scale_for(factor, model)
        with _scratch() as folder:
            rgb.save(folder / "in.png", compress_level=1)
            _run_ai(_ai_command(exe, folder / "in.png", folder / "out.png", model, step),
                    check, (lambda part: progress(1 + round(part * 8), 10)) if progress else None)
            if not (folder / "out.png").exists():
                raise ConvertXError("Real-ESRGAN finished without writing the picture")
            with Image.open(folder / "out.png") as made:
                up = made.convert("RGB")
        if up.size != (new_w, new_h):  # a target between the 2x/3x/4x steps
            up = up.resize((new_w, new_h), Image.Resampling.LANCZOS)
    else:
        up = rgb.resize((new_w, new_h), Image.Resampling.LANCZOS)
        up = up.filter(ImageFilter.UnsharpMask(radius=max(1.0, factor * 0.5), percent=60, threshold=2))
    if alpha is not None:  # transparency is enlarged smoothly and put back
        up = up.convert("RGBA")
        up.putalpha(alpha.resize((new_w, new_h), Image.Resampling.LANCZOS))
    progress and progress(9, 10)
    check and check()
    suffix = target.suffix.lower()
    part = target.with_name(target.stem + ".part" + suffix)
    try:
        ensure_parent(target)
        _save_image(up, part, suffix, icc)
        _deliver(part, target)
    except Exception:
        part.unlink(missing_ok=True)
        raise
    progress and progress(10, 10)
    return UpscaleResult(target, (width, height), (new_w, new_h), settings.method, settings.model, notes)


# --- videos --------------------------------------------------------------------------------


_MP4_AUDIO = {"aac", "mp3", "ac3", "eac3", "alac", "opus", "flac"}


def video_suffix(source: Path) -> str:
    """MP4, except MKV and MOV, which stay as they are (H.264 or HEVC fit in both)."""
    return source.suffix.lower() if source.suffix.lower() in (".mkv", ".mov") else ".mp4"


def _video_codec(width: int, height: int, suffix: str) -> list[str]:
    """H.264 up to 4K, which plays everywhere; HEVC above, where H.264 runs out of levels."""
    tag = ["-tag:v", "hvc1"] if suffix in (".mp4", ".mov") else []
    if width * height <= 4096 * 2304:
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx265", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", *tag]


def _audio_args(info, suffix: str) -> list[str]:
    if not info.audio:
        return []
    if suffix == ".mkv" or all(stream.codec in _MP4_AUDIO for stream in info.audio):
        return ["-c:a", "copy"]
    return ["-c:a", "aac", "-b:a", "192k"]


def _colour_out() -> list[str]:
    return ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def _finish_args(suffix: str) -> list[str]:
    return ["-movflags", "+faststart"] if suffix in (".mp4", ".mov") else []


def upscale_video(source: Path, target: Path, settings: UpscaleSettings, progress: Progress | None = None,
                  status: Status | None = None, check: Callable[[], None] | None = None) -> UpscaleResult:
    """Upscale a video into ``target``. Audio is kept; the picture is re-encoded."""
    from .compression.encoder_registry import capabilities
    from .compression.models import NotPossible
    from .compression.video_engine import probe

    caps = capabilities()
    if not caps.ffmpeg:
        raise ConvertXError("Upscaling a video needs ffmpeg (see docs/DEPENDENCIES.md: Installing ffmpeg)")
    try:
        info = probe(source, caps)
    except NotPossible as exc:
        raise ConvertXError(str(exc)) from exc
    width, height = (info.height, info.width) if info.rotation in (90, 270) else (info.width, info.height)
    new_w, new_h, factor, note = plan_size(width, height, settings, video=True)
    notes = [note] if note else []
    if info.hdr:
        notes.append("the video was HDR; the upscaled copy is standard range (SDR)")
    fps = info.fps if info.fps and info.fps < 500 else 30.0
    total = max(1, round(info.duration * fps)) if info.duration else 0
    suffix = target.suffix.lower()
    part = target.with_name(target.stem + ".part" + suffix)
    say = status or (lambda text: None)
    try:
        if settings.method == AI:
            _ai_video(source, part, info, (width, height), (new_w, new_h), factor, fps, total, settings, caps,
                      progress, say, check)
        else:
            _standard_video(source, part, info, (new_w, new_h), factor, suffix, caps, progress, say, check)
        _deliver(part, target)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return UpscaleResult(target, (width, height), (new_w, new_h), settings.method, settings.model, notes)


def _ffmpeg_progress(process: subprocess.Popen, duration: float, progress: Progress | None,
                     check: Callable[[], None] | None) -> list[str]:
    """Follow ``-progress pipe:1`` output until the end; returns ffmpeg's error lines."""
    errors: list[str] = []
    reader = threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True)
    reader.start()
    try:
        for line in process.stdout:
            if check:
                check()
            match = re.match(r"out_time_us=(\d+)", line) or re.match(r"out_time_ms=(\d+)", line)
            if match and duration and progress:
                done = int(match.group(1)) / 1_000_000
                progress(min(int(done * 1000), int(duration * 1000)), int(duration * 1000))
        process.wait()
    except BaseException:
        process.kill()
        process.wait()
        raise
    finally:
        reader.join(timeout=2)
    return errors


def _standard_video(source, part, info, size, factor, suffix, caps, progress, say, check) -> None:
    new_w, new_h = size
    amount = min(1.0, 0.4 + 0.15 * factor)
    filters = (f"scale={new_w}:{new_h}:flags=lanczos:out_color_matrix=bt709,"
               f"unsharp=5:5:{amount:.2f}:5:5:0.0,format=yuv420p")
    command = [caps.ffmpeg, "-y", "-hide_banner", "-i", str(source), "-map", "0:v:0", "-map", "0:a?",
               "-vf", filters, *_video_codec(new_w, new_h, suffix), *_colour_out(), *_audio_args(info, suffix),
               *_finish_args(suffix), "-progress", "pipe:1", "-nostats", str(part)]
    say("upscaling (standard)")
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                          creationflags=NO_WINDOW) as process:
        errors = _ffmpeg_progress(process, info.duration, progress, check)
    if process.returncode != 0:
        raise ConvertXError("ffmpeg couldn't upscale the video: "
                            + next((e.strip() for e in reversed(errors) if e.strip()), "unknown error"))


def _time_left(started: float, done: int, total: int) -> str:
    """`` · about 4 min left``, from the speed so far; nothing until a first batch is done."""
    if not done or not total or done >= total:
        return ""
    seconds = (time.monotonic() - started) / done * (total - done)
    if seconds < 60:
        return " · under a minute left"
    if seconds < 3600:
        return f" · about {round(seconds / 60)} min left"
    return f" · about {seconds / 3600:.1f} h left"


def _batch_size(width: int, height: int) -> int:
    """Frames per batch: about 600 MB of upscaled PNGs at most, between 4 and 48."""
    per_frame = width * height * 2  # a PNG of a photo-like frame, roughly
    return max(4, min(48, 600_000_000 // max(per_frame, 1)))


def _ai_video(source, part, info, size, out_size, factor, fps, total, settings, caps, progress, say, check) -> None:
    from PIL import Image

    exe = find_realesrgan()
    width, height = size
    new_w, new_h = out_size
    model = _model_name(settings.model, True, 4)
    step = ai_scale_for(factor, model)
    shrink = []
    if step > factor + 1e-6 and model.startswith("realesrgan-x4plus"):
        # The photo model only works at 4x. Run on full-size frames for a 2x target, it would
        # make 8K frames from 1080p and throw three quarters of them away: 18 s a frame on a
        # laptop RTX 4060. Frames are shrunk to a quarter of the target first, so the model
        # makes the target itself, about four times faster.
        width, height = max(16, round(new_w / step)), max(16, round(new_h / step))
        shrink = ["-vf", f"scale={width}:{height}:flags=lanczos"]
    ai_w, ai_h = width * step, height * step
    suffix = part.suffix.lower()
    frame_bytes = width * height * 3
    decoder = subprocess.Popen(
        [caps.ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(source), "-map", "0:v:0", *shrink, "-fps_mode",
         "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    scale = "" if (ai_w, ai_h) == (new_w, new_h) else f"scale={new_w}:{new_h}:flags=lanczos:out_color_matrix=bt709,"
    if not scale:
        scale = "scale=out_color_matrix=bt709,"
    # The sound is cut at the video's own length, not with -shortest: a soundtrack that ends a
    # few milliseconds before the picture would cost the last frame.
    length = ["-t", f"{max(info.duration, (total or 0) / fps):.3f}"] if info.duration else []
    encoder = subprocess.Popen(
        [caps.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{ai_w}x{ai_h}", "-framerate", f"{fps:.6f}", "-i", "-", "-i", str(source), "-map", "0:v:0",
         "-map", "1:a?", "-vf", scale + "format=yuv420p", *_video_codec(new_w, new_h, suffix), *_colour_out(),
         *_audio_args(info, suffix), *_finish_args(suffix), *length, str(part)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    encoder_errors: list[bytes] = []
    reader = threading.Thread(target=lambda: encoder_errors.extend(encoder.stderr), daemon=True)
    reader.start()
    batch = _batch_size(ai_w, ai_h)
    done = 0
    started = time.monotonic()
    try:
        with _scratch("filex-upscale-frames-") as folder:
            frames_in, frames_out = folder / "in", folder / "out"
            frames_in.mkdir()
            frames_out.mkdir()
            ended = False
            while not ended:
                if check:
                    check()
                count = 0
                while count < batch:
                    raw = decoder.stdout.read(frame_bytes)
                    if not raw or len(raw) < frame_bytes:
                        ended = True
                        break
                    Image.frombytes("RGB", (width, height), raw).save(frames_in / f"{count:05d}.png", compress_level=1)
                    count += 1
                if not count:
                    break
                say(f"AI, frame {done + 1:,}–{done + count:,}" + (f" of {total:,}" if total else "") + _time_left(
                    started, done, total))
                base = done

                def step_progress(part_done: float, base: int = base, count: int = count) -> None:
                    if progress and total:
                        progress(min(total, base + round(part_done * count)), total)

                _run_ai(_ai_command(exe, frames_in, frames_out, model, step), check, None)
                for index in range(count):
                    made = frames_out / f"{index:05d}.png"
                    if not made.exists():
                        raise ConvertXError("Real-ESRGAN skipped a frame; the video was not finished")
                    with Image.open(made) as frame:
                        data = frame.convert("RGB").tobytes()
                    if len(data) != ai_w * ai_h * 3:
                        raise ConvertXError("Real-ESRGAN gave a frame of an unexpected size")
                    try:
                        encoder.stdin.write(data)
                    except (BrokenPipeError, OSError) as exc:
                        raise ConvertXError("ffmpeg stopped while encoding the upscaled video: "
                                            + b"".join(encoder_errors).decode(errors="replace").strip()[-300:]) from exc
                    made.unlink()
                    (frames_in / f"{index:05d}.png").unlink(missing_ok=True)
                    step_progress((index + 1) / count)
                done += count
        encoder.stdin.close()
        encoder.wait()
        reader.join(timeout=2)
        if encoder.returncode != 0:
            raise ConvertXError("ffmpeg couldn't encode the upscaled video: "
                                + b"".join(encoder_errors).decode(errors="replace").strip()[-300:])
        if not done:
            raise ConvertXError("No frames could be read from the video")
    except BaseException:
        for process in (decoder, encoder):
            if process.poll() is None:
                process.kill()
        raise
    finally:
        if decoder.poll() is None:
            decoder.kill()
        decoder.wait()


# --- one entry point -------------------------------------------------------------------------


def kind_of(path: Path) -> str | None:
    """``image``, ``video``, or None when FileX can't upscale it."""
    from .image_edit import READ_SUFFIXES
    from .video_tools import VIDEO_EXTS

    suffix = path.suffix.lower()
    if suffix in READ_SUFFIXES:
        return "image"
    if suffix in VIDEO_EXTS:
        return "video"
    return None


def output_suffix(source: Path) -> str:
    return video_suffix(source) if kind_of(source) == "video" else image_suffix(source)


def upscale(source: Path, target: Path, settings: UpscaleSettings, progress: Progress | None = None,
            status: Status | None = None, check: Callable[[], None] | None = None) -> UpscaleResult:
    kind = kind_of(source)
    if kind is None:
        raise ConvertXError(f"{source.name} can't be upscaled: use a photo (JPG, PNG, WEBP, HEIC...) or a video")
    if not source.is_file():
        raise ConvertXError(f"File not found: {source}")
    if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(target)):
        raise ConvertXError("The upscaled copy can't replace the original: choose another name")
    if settings.method == AI:
        find_realesrgan()  # say so before any work
    if kind == "image":
        return upscale_image(source, target, settings, progress, check)
    return upscale_video(source, target, settings, progress, status, check)


def frame_count(source: Path) -> tuple[int, int, int, float] | None:
    """``(width, height, frames, seconds)`` of a video, upright, for the dialog; None if unreadable."""
    try:
        from .compression.encoder_registry import capabilities
        from .compression.video_engine import probe

        caps = capabilities()
        if not caps.ffmpeg:
            return None
        info = probe(source, caps)
    except Exception:
        return None
    width, height = (info.height, info.width) if info.rotation in (90, 270) else (info.width, info.height)
    fps = info.fps if info.fps and info.fps < 500 else 30.0
    return width, height, max(1, round(info.duration * fps)), info.duration


def image_size(source: Path) -> tuple[int, int] | None:
    """A photo's upright size without decoding it all; None if unreadable."""
    try:
        from PIL import Image, ImageOps

        from .image_edit import heif_supported

        if source.suffix.lower() in (".heic", ".heif"):
            heif_supported()
        with Image.open(source) as image:
            orientation = image.getexif().get(0x0112, 1)
            width, height = image.size
        return (height, width) if orientation in (5, 6, 7, 8) else (width, height)
    except Exception:
        return None
