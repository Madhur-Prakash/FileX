"""FileX's wrapper around ImageMagick.

Two things, both run through the ``magick`` program FileX already finds for favicons:

* **Effects** for one image: a catalogue (``EFFECTS``) of what ImageMagick can do to a
  picture, each with named, range-checked settings, applied in the order given.
  ``apply_effects`` runs them; the CLI (``filex magick``), the interactive menu and the
  desktop app's Magick dialog are all built from the same catalogue.
* **Combining** several images: a contact sheet, a row, a column or an animated GIF
  (``combine_images``).

ImageMagick reads meaning into file names (``name[0]``, ``%d``, ``@list``, ``png:``), so it
is never handed the user's paths: the inputs are linked (or copied) into a scratch folder
under plain names, ImageMagick works there, and the result is moved into place only when
it is complete.
"""

from __future__ import annotations

import math
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Sequence

from ..exceptions import ConvertXError
from ..utils import NO_WINDOW, ensure_parent
from .favicon_tools import find_magick

# What ImageMagick is asked to read. Folders given to ``collect_images`` are searched for these.
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".ico", ".avif", ".heic", ".heif"}
# Formats that can hold several frames or pages; only the first is used when the result can't.
MULTI_FRAME_EXTS = {".gif", ".webp", ".tif", ".tiff", ".ico", ".apng"}
# Formats with no transparency: an effect that makes transparent areas is saved as PNG instead.
NO_ALPHA_EXTS = {".jpg", ".jpeg", ".bmp"}
ANIMATION_EXTS = {".gif", ".webp", ".apng"}

LAYOUTS = ("grid", "row", "column", "gif")

Step = tuple[str, dict]  # (effect id, its settings by name)

_COLOR = re.compile(r"^(#[0-9a-fA-F]{3,8}|[A-Za-z][A-Za-z0-9]{0,30}|rgba?\([0-9., %]{1,40}\))$")
_RATIO = re.compile(r"^\d{1,4}(\.\d+)?:\d{1,4}(\.\d+)?$")


@dataclass(frozen=True, slots=True)
class Param:
    """One setting of an effect."""
    name: str
    label: str
    default: float | str
    low: float = 0.0
    high: float = 100.0
    unit: str = ""
    kind: str = "number"   # number | color | ratio
    step: float = 1.0
    pixels: bool = False   # measured in pixels: scaled down with the picture for previews
    soft: float | None = None  # where a slider ends: the useful range, when the allowed one is far wider

    def parse(self, raw: object) -> float | str:
        """``raw`` (text from the command line, or a value from the dialog) checked and typed."""
        if self.kind == "color":
            text = str(raw).strip()
            if not _COLOR.match(text):
                raise ConvertXError(f"{text!r} isn't a colour - use a name like 'white' or a hex code like '#ff5733'")
            return text
        if self.kind == "ratio":
            text = str(raw).strip()
            if not _RATIO.match(text):
                raise ConvertXError(f"{text!r} isn't an aspect ratio - use one like 16:9 or 1:1")
            return text
        if isinstance(raw, str):  # "50%", "20px" and "90°" are what people type
            raw = raw.strip().removesuffix("px").rstrip("%° ")
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise ConvertXError(f"{raw!r} isn't a number ({self.label.lower()}: {self.low:g} to {self.high:g})") from None
        if not math.isfinite(value) or not self.low <= value <= self.high:
            raise ConvertXError(f"{self.label} {raw} is out of range: use {self.low:g} to {self.high:g}")
        return value

    def show(self, value: float | str) -> str:
        """A value as people read it: ``4 px``, ``80%``, ``white``."""
        if self.kind != "number":
            return str(value)
        gap = "" if self.unit in ("%", "°", "") else " "
        return f"{value:g}{gap}{self.unit}"


@dataclass(frozen=True, slots=True)
class Effect:
    id: str
    label: str
    group: str
    hint: str
    build: Callable[[dict], list[str]]
    params: tuple[Param, ...] = ()
    alpha: bool = False  # leaves transparent areas, so the result needs a format that has them

    def defaults(self) -> dict:
        return {param.name: param.default for param in self.params}

    def usage(self) -> str:
        """The value a command-line flag takes: ``SIGMA``, ``SIZE,COLOUR``, or '' for none."""
        return ",".join(param.name.upper() for param in self.params)


def _n(value: float) -> str:
    return f"{value:g}"


def _num(name: str, label: str, default: float, low: float, high: float, unit: str = "",
         step: float = 1.0, pixels: bool = False, soft: float | None = None) -> Param:
    return Param(name, label, default, low, high, unit, "number", step, pixels, soft)


def _color(name: str, label: str, default: str) -> Param:
    return Param(name, label, default, kind="color")


SHAPE, COLOUR, FOCUS, ART, DISTORT, FINISH = (
    "Size and shape", "Colour", "Blur and sharpen", "Artistic", "Distort", "Finish")

EFFECTS: tuple[Effect, ...] = (
    # --- size and shape ---------------------------------------------------------------
    Effect("resize", "Resize", SHAPE, "Scale the picture to a percentage of its size",
           lambda v: ["-resize", f"{_n(v['percent'])}%"],
           (_num("percent", "Size", 50, 1, 1000, "%", soft=200),)),
    Effect("fit", "Fit inside", SHAPE, "Shrink to fit inside a box, keeping the shape; never enlarges",
           lambda v: ["-resize", f"{_n(v['width'])}x{_n(v['height'])}>"],
           (_num("width", "Width", 1920, 1, 30000, "px", 10, pixels=True, soft=4000),
            _num("height", "Height", 1080, 1, 30000, "px", 10, pixels=True, soft=4000))),
    Effect("rotate", "Rotate", SHAPE, "Turn by any angle; the corners get the colour you choose",
           lambda v: ["-background", v["background"], "-rotate", _n(v["degrees"]), "+repage"],
           (_num("degrees", "Angle", 90, -360, 360, "°"), _color("background", "Corners", "white"))),
    Effect("flip", "Flip", SHAPE, "Upside down (top to bottom)", lambda v: ["-flip"]),
    Effect("mirror", "Mirror", SHAPE, "Left to right, as in a mirror", lambda v: ["-flop"]),
    Effect("crop-ratio", "Crop to ratio", SHAPE, "Cut to an aspect ratio around the centre, such as 16:9 or 1:1",
           lambda v: ["-gravity", "center", "-crop", v["ratio"], "+repage"],
           (Param("ratio", "Ratio", "1:1", kind="ratio"),)),
    Effect("trim", "Trim edges", SHAPE, "Cut away plain borders around the picture",
           lambda v: ["-fuzz", f"{_n(v['fuzz'])}%", "-trim", "+repage"],
           (_num("fuzz", "Tolerance", 10, 0, 100, "%"),)),
    Effect("deskew", "Straighten", SHAPE, "Straighten a scan that is slightly rotated",
           lambda v: ["-deskew", "40%", "+repage"]),
    # --- colour -----------------------------------------------------------------------
    Effect("grayscale", "Black and white", COLOUR, "Shades of grey", lambda v: ["-colorspace", "Gray"]),
    Effect("sepia", "Sepia", COLOUR, "The brown tone of an old photograph",
           lambda v: ["-sepia-tone", f"{_n(v['amount'])}%"],
           (_num("amount", "Amount", 80, 0, 100, "%"),)),
    Effect("negate", "Negative", COLOUR, "Invert every colour", lambda v: ["-channel", "RGB", "-negate", "+channel"]),
    Effect("brightness-contrast", "Brightness and contrast", COLOUR, "Lighter or darker, flatter or punchier",
           lambda v: ["-brightness-contrast", f"{_n(v['brightness'])}x{_n(v['contrast'])}"],
           (_num("brightness", "Brightness", 10, -100, 100), _num("contrast", "Contrast", 10, -100, 100))),
    Effect("saturation", "Saturation", COLOUR, "More or less colour; 100 leaves it as it is",
           lambda v: ["-modulate", f"100,{_n(v['amount'])},100"],
           (_num("amount", "Amount", 140, 0, 300, "%"),)),
    Effect("hue", "Hue shift", COLOUR, "Rotate every colour around the colour wheel; 100 leaves it as it is",
           lambda v: ["-modulate", f"100,100,{_n(v['amount'])}"],
           (_num("amount", "Amount", 120, 0, 200),)),
    Effect("gamma", "Gamma", COLOUR, "Lift or deepen the mid-tones; 1 leaves it as it is",
           lambda v: ["-gamma", _n(v["value"])],
           (_num("value", "Gamma", 1.2, 0.1, 5, step=0.1),)),
    Effect("auto-level", "Auto levels", COLOUR, "Stretch the tones to use the full range", lambda v: ["-auto-level"]),
    Effect("normalize", "Normalise", COLOUR, "Stronger contrast, from the picture's own darkest and lightest",
           lambda v: ["-normalize"]),
    Effect("equalize", "Equalise", COLOUR, "Spread the tones evenly (strong)", lambda v: ["-equalize"]),
    Effect("tint", "Tint", COLOUR, "Wash the picture with a colour",
           lambda v: ["-fill", v["color"], "-colorize", f"{_n(v['amount'])}%"],
           (_color("color", "Colour", "#e11d48"), _num("amount", "Amount", 30, 0, 100, "%"))),
    Effect("monochrome", "Pure black and white", COLOUR, "Only black and white dots, like a newspaper",
           lambda v: ["-monochrome"]),
    Effect("threshold", "Threshold", COLOUR, "Black below a brightness, white above it",
           lambda v: ["-threshold", f"{_n(v['level'])}%"],
           (_num("level", "Level", 50, 0, 100, "%"),)),
    Effect("posterize", "Posterise", COLOUR, "Only a few levels of each colour, like a poster",
           lambda v: ["-posterize", _n(round(v["levels"]))],
           (_num("levels", "Levels", 4, 2, 64),)),
    Effect("solarize", "Solarise", COLOUR, "Invert the tones above a brightness",
           lambda v: ["-solarize", f"{_n(v['level'])}%"],
           (_num("level", "Level", 50, 0, 100, "%"),)),
    Effect("transparent", "Colour to transparent", COLOUR, "Make one colour see-through (saved as PNG if needed)",
           lambda v: ["-fuzz", f"{_n(v['fuzz'])}%", "-transparent", v["color"]],
           (_color("color", "Colour", "white"), _num("fuzz", "Tolerance", 10, 0, 100, "%")), alpha=True),
    # --- blur and sharpen -------------------------------------------------------------
    Effect("blur", "Blur", FOCUS, "Soften the whole picture",
           lambda v: ["-blur", f"0x{_n(v['radius'])}"],
           (_num("radius", "Strength", 4, 0.1, 100, "px", 0.5, pixels=True, soft=30),)),
    Effect("sharpen", "Sharpen", FOCUS, "Crisper edges",
           lambda v: ["-sharpen", f"0x{_n(v['radius'])}"],
           (_num("radius", "Strength", 1.5, 0.1, 20, "px", 0.1, pixels=True, soft=8),)),
    Effect("denoise", "Reduce noise", FOCUS, "Smooth away grain", lambda v: ["-enhance"]),
    Effect("despeckle", "Despeckle", FOCUS, "Remove specks, as on a scan", lambda v: ["-despeckle"]),
    Effect("noise", "Add grain", FOCUS, "Film-like grain",
           lambda v: ["-attenuate", _n(v["amount"]), "+noise", "Gaussian"],
           (_num("amount", "Amount", 0.5, 0.05, 5, step=0.05),)),
    # --- artistic ---------------------------------------------------------------------
    Effect("charcoal", "Charcoal", ART, "A charcoal drawing",
           lambda v: ["-charcoal", _n(v["strength"])],
           (_num("strength", "Strength", 2, 0.5, 10, step=0.5, pixels=True),)),
    Effect("sketch", "Pencil sketch", ART, "A pencil sketch, in grey",
           lambda v: ["-colorspace", "Gray", "-sketch", f"0x{_n(v['strength'])}+135"],
           (_num("strength", "Strength", 10, 1, 50, pixels=True),)),
    Effect("oil-paint", "Oil painting", ART, "Brush strokes, like an oil painting",
           lambda v: ["-paint", _n(v["radius"])],
           (_num("radius", "Brush", 4, 1, 20, "px", pixels=True),)),
    Effect("emboss", "Emboss", ART, "Raised, as if pressed into metal",
           lambda v: ["-emboss", f"0x{_n(v['strength'])}"],
           (_num("strength", "Strength", 2, 0.5, 10, step=0.5, pixels=True),)),
    Effect("edge", "Edges", ART, "Only the outlines, light on dark",
           lambda v: ["-edge", _n(v["radius"])],
           (_num("radius", "Width", 1, 1, 10, "px", pixels=True),)),
    Effect("vignette", "Vignette", ART, "Fade the corners to black",
           lambda v: ["-background", "black", "-vignette", f"0x{_n(v['softness'])}"],
           (_num("softness", "Softness", 40, 1, 200, "px", pixels=True, soft=120),)),
    # --- distort ----------------------------------------------------------------------
    Effect("swirl", "Swirl", DISTORT, "Twist the picture around its centre",
           lambda v: ["-swirl", _n(v["degrees"])],
           (_num("degrees", "Twist", 90, -720, 720, "°", 5, soft=360),)),
    Effect("implode", "Pinch", DISTORT, "Pull the centre in; below zero pushes it out",
           lambda v: ["-implode", _n(v["amount"])],
           (_num("amount", "Amount", 0.5, -2, 2, step=0.1),)),
    Effect("wave", "Wave", DISTORT, "Ripple the picture up and down",
           lambda v: ["-background", "white", "-wave", f"{_n(v['height'])}x{_n(v['length'])}"],
           (_num("height", "Height", 10, 1, 200, "px", pixels=True, soft=60),
            _num("length", "Length", 100, 4, 2000, "px", 4, pixels=True, soft=400))),
    # --- finish -----------------------------------------------------------------------
    Effect("border", "Border", FINISH, "A plain border all the way round",
           lambda v: ["-bordercolor", v["color"], "-border", _n(round(v["size"]))],
           (_num("size", "Width", 20, 1, 2000, "px", pixels=True, soft=200), _color("color", "Colour", "white"))),
    Effect("shadow", "Drop shadow", FINISH, "A soft shadow under the picture (saved as PNG if needed)",
           lambda v: ["(", "+clone", "-background", "black", "-shadow",
                      f"60x{_n(v['blur'])}+0+{_n(round(v['offset']))}", ")",
                      "+swap", "-background", "none", "-layers", "merge", "+repage"],
           (_num("blur", "Softness", 10, 1, 100, "px", pixels=True, soft=40), _num("offset", "Drop", 8, 0, 200, "px", pixels=True, soft=60)),
           alpha=True),
    Effect("strip", "Remove metadata", FINISH, "Remove camera, date and location details", lambda v: ["-strip"]),
    Effect("quality", "Save quality", FINISH, "How hard a JPEG or WebP result is compressed; higher is better",
           lambda v: ["-quality", _n(round(v["value"]))],
           (_num("value", "Quality", 85, 1, 100),)),
)

EFFECTS_BY_ID = {effect.id: effect for effect in EFFECTS}
GROUPS = tuple(dict.fromkeys(effect.group for effect in EFFECTS))
RAW = "raw"  # a step holding ImageMagick's own arguments, for anything the catalogue lacks


# --- steps ----------------------------------------------------------------------------


def get_effect(effect_id: str) -> Effect:
    try:
        return EFFECTS_BY_ID[effect_id]
    except KeyError:
        raise ConvertXError(f"Unknown effect: {effect_id!r} (filex magick --list shows them all)") from None


def make_step(effect_id: str, values: dict | None = None) -> Step:
    """A step with every setting present and checked; missing settings take their defaults."""
    if effect_id == RAW:
        text = str((values or {}).get("args", "")).strip()
        if not text:
            raise ConvertXError("--raw needs ImageMagick arguments, for example --raw \"-sepia-tone 80%\"")
        return (RAW, {"args": text})
    effect = get_effect(effect_id)
    values = values or {}
    unknown = set(values) - {param.name for param in effect.params}
    if unknown:
        raise ConvertXError(f"{effect.label} has no setting called {sorted(unknown)[0]!r}")
    return (effect.id, {param.name: param.parse(values.get(param.name, param.default)) for param in effect.params})


def parse_step(effect_id: str, text: str | None) -> Step:
    """A step from the command line: ``--blur 6``, ``--border 20,black``, or ``--blur`` alone
    for the defaults. Values come in the order ``filex magick --list`` shows; an empty one
    (``--border ,black``) keeps its default."""
    if effect_id == RAW:
        return make_step(RAW, {"args": text or ""})
    effect = get_effect(effect_id)
    if text is None or not text.strip():
        return make_step(effect.id)
    if not effect.params:
        raise ConvertXError(f"--{effect.id} takes no value")
    # A colour written rgb(1,2,3) has commas of its own: only split outside brackets.
    parts = [part.strip() for part in re.split(r",(?![^(]*\))", text)]
    if len(parts) > len(effect.params):
        raise ConvertXError(f"--{effect.id} takes {len(effect.params)} value(s): {effect.usage()}")
    return make_step(effect.id, {param.name: part for param, part in zip(effect.params, parts) if part})


def steps_from(items: Sequence) -> list[Step]:
    """Steps as stored in a job's options (lists from JSON or the dialog), checked again."""
    return [make_step(effect_id, dict(values or {})) for effect_id, values in items]


def build_args(steps: Sequence[Step], scale: float = 1.0) -> list[str]:
    """ImageMagick's arguments for ``steps``, in order. ``scale`` below 1 is for a preview
    made from a smaller copy: settings measured in pixels shrink with it."""
    args: list[str] = []
    for effect_id, values in steps:
        if effect_id == RAW:
            try:
                args += shlex.split(values["args"])
            except ValueError as exc:
                raise ConvertXError(f"--raw: {exc}") from exc
            continue
        effect = get_effect(effect_id)
        if scale != 1.0:
            values = {param.name: (max(param.low, values[param.name] * scale) if param.pixels else values[param.name])
                      for param in effect.params}
        args += effect.build(values)
    return args


def needs_alpha(steps: Sequence[Step]) -> bool:
    return any(effect_id != RAW and get_effect(effect_id).alpha for effect_id, _ in steps)


def output_suffix(source: Path, steps: Sequence[Step]) -> str:
    """The suffix a result gets by default: the source's, or .png when an effect needs
    transparency the source's format doesn't have."""
    suffix = source.suffix.lower()
    return ".png" if needs_alpha(steps) and suffix in NO_ALPHA_EXTS else suffix


def describe(steps: Sequence[Step]) -> str:
    """``Blur 4 px, Sepia 80%``: what was done, for messages."""
    parts = []
    for effect_id, values in steps:
        if effect_id == RAW:
            parts.append(f"ImageMagick {values['args']}")
            continue
        effect = get_effect(effect_id)
        shown = ", ".join(param.show(values[param.name]) for param in effect.params)
        parts.append(f"{effect.label} {shown}".strip())
    return ", ".join(parts)


# --- running ImageMagick --------------------------------------------------------------


def available() -> bool:
    try:
        find_magick()
    except FileNotFoundError:
        return False
    return True


def _magick() -> str:
    try:
        return find_magick()
    except FileNotFoundError as exc:
        raise ConvertXError(str(exc)) from exc


def _run(command: list[str], folder: Path) -> None:
    try:
        result = subprocess.run(command, cwd=folder, capture_output=True, text=True, errors="replace",
                                creationflags=NO_WINDOW)
    except OSError as exc:
        raise ConvertXError(f"ImageMagick couldn't be started: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-800:]
        raise ConvertXError(f"ImageMagick error:\n{detail or 'it stopped without saying why'}")


@contextmanager
def _scratch() -> Iterator[Path]:
    folder = Path(tempfile.mkdtemp(prefix="filex-magick-"))
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _stage(source: Path, folder: Path, name: str) -> str:
    """Put ``source`` in the scratch folder under a plain name: a hard link when the drive
    allows (instant, no copy), otherwise a copy."""
    target = folder / name
    try:
        os.link(source, target)
    except OSError:
        try:
            shutil.copyfile(source, target)
        except OSError as exc:
            raise ConvertXError(f"Couldn't read {source.name}: {exc.strerror or exc}") from exc
    return name


def _deliver(produced: Path, output_path: Path) -> None:
    """Move a finished result into place, never leaving a half-written file under its name."""
    if not produced.exists():
        raise ConvertXError("ImageMagick finished without writing the result. The format may not hold this picture.")
    ensure_parent(output_path)
    part = output_path.with_name(output_path.name + ".part")
    try:
        shutil.move(str(produced), str(part))
        os.replace(part, output_path)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise ConvertXError(f"Couldn't save {output_path.name}: {exc.strerror or exc}") from exc


def _first_frame(suffix: str, output_suffix: str) -> str:
    """``[0]`` when the source may hold several frames and the result can only hold one."""
    return "[0]" if suffix in MULTI_FRAME_EXTS and output_suffix not in MULTI_FRAME_EXTS else ""


def apply_effects(
    input_path: Path,
    output_path: Path,
    steps: Sequence[Step],
    on_progress: Callable[[int, int], None] | None = None,
    scale: float = 1.0,
) -> None:
    """Run ``steps`` over one image and save the result as ``output_path`` (its suffix
    chooses the format). The original is never changed."""
    if not steps:
        raise ConvertXError("Choose at least one effect (filex magick --list shows them all)")
    if not input_path.is_file():
        raise ConvertXError(f"File not found: {input_path}")
    if os.path.normcase(os.path.abspath(input_path)) == os.path.normcase(os.path.abspath(output_path)):
        raise ConvertXError("The result can't replace the original - choose another output name")
    magick = _magick()
    arguments = build_args(steps, scale)
    suffix, out_suffix = input_path.suffix.lower(), output_path.suffix.lower()
    if not out_suffix:
        raise ConvertXError("The output needs a file extension, such as .jpg or .png")
    with _scratch() as folder:
        source = _stage(input_path, folder, f"in{suffix}")
        if on_progress:
            on_progress(1, 3)
        result = f"out{out_suffix}"
        # An animation stores only what changed between frames: make each frame whole first.
        whole = ["-coalesce"] if suffix in ANIMATION_EXTS and out_suffix in ANIMATION_EXTS else []
        # A phone photo is stored sideways with a note saying which way is up. Turned upright
        # first, "mirror", "crop to 16:9" and the rest mean what they do on screen.
        _run([magick, source + _first_frame(suffix, out_suffix), *whole, "-auto-orient", *arguments, result], folder)
        if on_progress:
            on_progress(2, 3)
        _deliver(folder / result, output_path)
    if on_progress:
        on_progress(3, 3)


# --- several images into one -----------------------------------------------------------


def _natural(path: Path) -> list:
    """Sort key that puts ``page 2`` before ``page 10``."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


def collect_images(paths: Sequence[Path]) -> list[Path]:
    """The images in ``paths``: files as given, and for a folder the images directly inside
    it, in natural name order."""
    images: list[Path] = []
    for path in paths:
        if path.is_dir():
            try:
                inside = [entry for entry in path.iterdir() if entry.suffix.lower() in IMAGE_EXTS and entry.is_file()]
            except OSError as exc:
                raise ConvertXError(f"Couldn't read the folder {path.name}: {exc.strerror or exc}") from exc
            images += sorted(inside, key=_natural)
        elif path.suffix.lower() in IMAGE_EXTS:
            images.append(path)
        else:
            raise ConvertXError(f"{path.name} is not an image FileX can combine")
    return images


def _label(path: Path) -> str:
    """A file's name as a label ImageMagick prints as it is (it expands % and reads @files)."""
    text = path.stem.replace("%", "%%")
    return f" {text}" if text[:1] in "@-" else text


def combine_images(
    inputs: Sequence[Path],
    output_path: Path,
    layout: str = "grid",
    columns: int | None = None,
    size: int | None = None,
    gap: int = 8,
    background: str = "white",
    labels: bool = False,
    delay_ms: int = 500,
    on_progress: Callable[[int, int], None] | None = None,
) -> int:
    """Several images into one picture, and how many went in.

    * ``grid``: a contact sheet of thumbnails ``size`` px square (320), ``columns`` across
      (as square as possible), ``gap`` px apart, each named below when ``labels``.
    * ``row`` / ``column``: joined side by side or stacked; ``size`` makes every picture
      that many pixels tall (row) or wide (column).
    * ``gif``: an animation, one picture per frame for ``delay_ms``, ``size`` px square (480).
    """
    if layout not in LAYOUTS:
        raise ConvertXError(f"Unknown layout {layout!r}: use {', '.join(LAYOUTS)}")
    images = collect_images(list(inputs))
    if len(images) < 2:
        raise ConvertXError("Combining needs at least two images")
    out_suffix = output_path.suffix.lower()
    if not out_suffix:
        raise ConvertXError("The output needs a file extension, such as .jpg or .png")
    if layout == "gif" and out_suffix not in ANIMATION_EXTS:
        raise ConvertXError("An animation is saved as .gif (or .webp)")
    background = Param("background", "Background", "white", kind="color").parse(background)
    if size is not None and not 16 <= size <= 8000:
        raise ConvertXError("The size is out of range: use 16 to 8000 pixels")
    gap = max(0, min(int(gap), 400))
    magick = _magick()

    with _scratch() as folder:
        names = []
        for number, image in enumerate(images, start=1):
            suffix = image.suffix.lower()
            staged = _stage(image, folder, f"{number:05d}{suffix}")
            names.append(staged + ("[0]" if suffix in MULTI_FRAME_EXTS else ""))
            if on_progress:
                on_progress(number, len(images) * 2)
        result = f"out{out_suffix}"
        if layout == "grid":
            across = columns or math.ceil(math.sqrt(len(images)))
            tile = size or 320
            command = [magick, "montage"]
            for image, name in zip(images, names):
                command += (["-label", _label(image)] if labels else []) + [name]
            command += ["-auto-orient", "-tile", f"{max(1, across)}x", "-geometry", f"{tile}x{tile}+{gap}+{gap}",
                        "-background", background, result]
        elif layout == "gif":
            frame = size or 480
            command = [magick, "-delay", str(max(1, round(delay_ms / 10))), "-loop", "0", *names, "-auto-orient",
                       "-resize", f"{frame}x{frame}", "-background", background, "-gravity", "center",
                       "-extent", f"{frame}x{frame}", "-layers", "Optimize", result]
        else:
            resize = [] if not size else ["-resize", f"x{size}" if layout == "row" else f"{size}x"]
            command = [magick, *names, "-auto-orient", *resize, "-background", background, "-gravity", "center",
                       "+append" if layout == "row" else "-append", result]
        _run(command, folder)
        _deliver(folder / result, output_path)
    if on_progress:
        on_progress(1, 1)
    return len(images)
