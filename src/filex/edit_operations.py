"""The command-line side of the desktop app's tools and editors: mute, watermark, pages,
metadata, redact, crop, edit, annotate, add-bg and image-to-docx. Each runs the same
service the app runs, so a file made either way comes out the same.

Positions and sizes are in pixels for images and in points (1/72 inch) for PDF pages,
and any number can be a percentage of the picture or page instead: ``10%,10%,50%,20%``."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from .exceptions import ConvertXError, UnsupportedFormatError
from .output import prepare_output_path
from .utils import safe_stem

Progress = Callable[[int, int], None]


def _source(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.exists():
        raise ConvertXError(f"File not found: {path}")
    return path


def _output(args: SimpleNamespace, source: Path, tag: str, suffix: str | None = None) -> Path:
    """``-o``, or ``<name>_<tag><ext>`` in the current folder."""
    value = getattr(args, "output", None)
    if value:
        return prepare_output_path(Path(value).expanduser().resolve())
    return prepare_output_path(Path.cwd() / f"{safe_stem(source)}_{tag}{suffix or source.suffix.lower()}")


def _image_suffix(source: Path) -> str:
    """Like the editors: keep the format when Pillow can write it, PNG otherwise."""
    from .services.image_edit import SAVE_FORMATS

    return source.suffix.lower() if source.suffix.lower() in SAVE_FORMATS else ".png"


def _need(source: Path, kind: str, command: str) -> None:
    from .services.kinds import file_kind

    found = file_kind(source)
    if found != kind:
        noun = {"image": "an image", "pdf": "a PDF", "video": "a video"}.get(kind, kind)
        raise UnsupportedFormatError(f"filex {command} needs {noun}; {source.name} is not one")


# --- numbers, boxes and page lists ----------------------------------------------------------


def _number(text: str, whole: float) -> float:
    """``120`` or ``12.5%`` (of ``whole``)."""
    text = text.strip()
    try:
        return float(text[:-1]) / 100 * whole if text.endswith("%") else float(text)
    except ValueError as exc:
        raise ConvertXError(f"Not a number: {text!r}") from exc


def _numbers(text: str, wholes: tuple[float, ...], what: str) -> list[float]:
    parts = [part for part in re.split(r"[,\s]+", text.strip()) if part]
    if len(parts) != len(wholes):
        raise ConvertXError(f"{what} needs {len(wholes)} numbers separated by commas, got {text!r}")
    return [_number(part, whole) for part, whole in zip(parts, wholes)]


def parse_box(text: str, size: tuple[float, float]) -> tuple[float, float, float, float]:
    """``x,y,width,height`` -> (left, top, right, bottom), kept inside ``size``."""
    width, height = size
    x, y, w, h = _numbers(text, (width, height, width, height), "A box")
    if w <= 0 or h <= 0:
        raise ConvertXError(f"A box needs a width and height above 0: {text!r}")
    return max(0.0, x), max(0.0, y), min(width, x + w), min(height, y + h)


def parse_pages(text: str, count: int) -> list[int]:
    """``1,3-5,8`` -> 0-based page indexes, in the order written. ``last`` is the last page."""
    pages: list[int] = []
    for part in [p.strip().lower() for p in text.split(",") if p.strip()]:
        part = part.replace("last", str(count))
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not match:
            raise ConvertXError(f"Not a page number or range: {part!r} (use e.g. 1,3-5,last)")
        first, last = int(match.group(1)), int(match.group(2) or match.group(1))
        for number in (first, last):
            if not 1 <= number <= count:
                raise ConvertXError(f"There is no page {number}: the PDF has {count} page{'s' if count != 1 else ''}")
        step = 1 if last >= first else -1
        pages += [n - 1 for n in range(first, last + step, step)]
    return pages


# --- video and PDFs --------------------------------------------------------------------------


def mute(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .services.media_tools import mute as mute_video

    source = _source(args.input)
    _need(source, "video", "mute")
    target = _output(args, source, "muted")
    mute_video(source, target, progress)
    return [target], f"Removed the sound from {source.name}"


def watermark(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .services.pdf_edit import watermark as stamp

    source = _source(args.input)
    _need(source, "pdf", "watermark")
    text = (args.text or "").strip()
    if not text:
        raise ConvertXError("The watermark text can't be empty")
    opacity = args.opacity
    if not 5 <= opacity <= 60:
        raise ConvertXError("--opacity goes from 5 to 60 (per cent)")
    target = _output(args, source, "watermarked", ".pdf")
    stamp(source, target, text, opacity / 100)
    return [target], f"Stamped {text!r} across every page of {source.name}"


def pages(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    """Reorder, rotate, delete or extract pages, as in Organize Pages."""
    import pymupdf

    from .services.pdf_edit import PageEdit, organize

    source = _source(args.input)
    _need(source, "pdf", "pages")
    with pymupdf.open(source) as doc:
        count = len(doc)
        sizes = [(page.rect.width, page.rect.height, page.rotation) for page in doc]
    if args.list:
        lines = [f"{source.name}: {count} page{'s' if count != 1 else ''}"]
        for number, (w, h, rotation) in enumerate(sizes, 1):
            turn = f", turned {rotation}°" if rotation else ""
            lines.append(f"  {number:>3}. {w:.0f} × {h:.0f} pt ({w / 72 * 25.4:.0f} × {h / 72 * 25.4:.0f} mm){turn}")
        return [], "\n".join(lines)
    if not (args.order or args.rotate or args.delete or args.extract):
        raise ConvertXError("Say what to do: --order, --rotate, --delete or --extract (or --list to see the pages)")
    if args.extract and (args.order or args.delete):
        raise ConvertXError("--extract picks the pages and their order itself: use it without --order or --delete")

    if args.extract:
        order = parse_pages(args.extract, count)
    else:
        order = parse_pages(args.order, count) if args.order else []
        if len(set(order)) != len(order):
            raise ConvertXError("--order lists a page twice")
        order += [index for index in range(count) if index not in order]  # the rest follow, as they were
        if args.delete:
            gone = set(parse_pages(args.delete, count))
            order = [index for index in order if index not in gone]
    if not order:
        raise ConvertXError("That would leave no pages: a PDF needs at least one")
    turns: dict[int, int] = {}
    for spec in args.rotate or []:
        where, _, degrees = spec.rpartition(":")
        try:
            angle = int(degrees)
        except ValueError as exc:
            raise ConvertXError(f"--rotate takes PAGES:DEGREES, such as 2:90 or 1-3:-90, not {spec!r}") from exc
        if angle % 90:
            raise ConvertXError(f"Pages turn in steps of 90 degrees, not {angle}")
        for index in parse_pages(where, count) if where else range(count):
            turns[index] = (turns.get(index, 0) + angle) % 360
    edits = [PageEdit(index, turns.get(index, 0)) for index in order]
    target = _output(args, source, "extract" if args.extract else "organized", ".pdf")
    organize(source, target, edits)
    numbers = ", ".join(str(index + 1) for index in order[:12]) + (" …" if len(order) > 12 else "")
    return [target], f"Saved {len(order)} of {count} pages, in this order: {numbers}"


# --- metadata and redaction -------------------------------------------------------------------


def metadata(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .services import pdf_edit
    from .services.image_edit import (IMAGE_METADATA_FIELDS, describe, read_image_fields, strip_metadata,
                                      write_image_fields)
    from .services.image_tools import DOCX_METADATA_FIELDS, describe_docx, read_docx_metadata, write_docx_metadata
    from .services.kinds import file_kind

    source = _source(args.input)
    kind = file_kind(source)
    pdf_fields = {key: getattr(args, key, None) for key in pdf_edit.METADATA_FIELDS}
    pdf_changes = {key: value for key, value in pdf_fields.items() if value is not None}

    if kind == "pdf":
        if args.strip:
            raise ConvertXError("--strip is for images; for a PDF use --clear, or set fields such as --title")
        current = pdf_edit.read_metadata(source)
        if not pdf_changes and not args.clear:
            width = max(len(key) for key in current)
            rows = [f"  {key.capitalize():<{width}}  {value or '-'}" for key, value in current.items()]
            return [], f"{source.name}\n" + "\n".join(rows)
        values = {key: "" for key in current} if args.clear else dict(current)
        values.update({key: value.strip() for key, value in pdf_changes.items()})
        target = _output(args, source, "edited", ".pdf")
        pdf_edit.write_metadata(source, target, values)
        return [target], "Saved the PDF with " + ("its properties cleared" if args.clear and not pdf_changes
                                                   else f"{', '.join(pdf_changes) or 'every field'} updated")

    if kind == "word" and source.suffix.lower() == ".docx":
        if args.strip:
            raise ConvertXError("--strip is for images; for a DOCX use --clear, or set fields such as --title")
        docx_fields = {key: getattr(args, key, None) for key in DOCX_METADATA_FIELDS}
        docx_changes = {key: value for key, value in docx_fields.items() if value is not None}
        if not docx_changes and not args.clear:
            rows = describe_docx(source)
            width = max(len(name) for name, _ in rows)
            return [], f"{source.name}\n" + "\n".join(f"  {name:<{width}}  {value}" for name, value in rows)
        current = read_docx_metadata(source)
        values = {key: "" for key in current} if args.clear else dict(current)
        values.update({key: value.strip() for key, value in docx_changes.items()})
        target = _output(args, source, "edited", ".docx")
        write_docx_metadata(source, target, values)
        return [target], "Saved the document with " + ("its properties cleared" if args.clear and not docx_changes
                                                        else f"{', '.join(docx_changes) or 'every field'} updated")

    if kind != "image":
        raise UnsupportedFormatError(f"filex metadata reads images, PDFs and DOCX; {source.name} is none of those")

    img_fields = {key: getattr(args, key, None) for key in IMAGE_METADATA_FIELDS}
    img_changes = {key: value for key, value in img_fields.items() if value is not None}
    if args.strip and img_changes:
        raise ConvertXError("--strip removes all metadata: don't combine it with individual field edits")
    if img_changes:
        current = read_image_fields(source)
        current.update({key: value.strip() for key, value in img_changes.items()})
        target = _output(args, source, "edited", _image_suffix(source))
        write_image_fields(source, target, current)
        return [target], f"Saved {source.name} with {', '.join(img_changes)} updated"
    if not args.strip:
        rows = describe(source)
        width = max(len(name) for name, _ in rows)
        return [], f"{source.name}\n" + "\n".join(f"  {name:<{width}}  {value}" for name, value in rows)
    target = _output(args, source, "clean", _image_suffix(source))
    strip_metadata(source, target)
    return [target], f"Saved {source.name} without its metadata"


def redact(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .services.kinds import file_kind

    source = _source(args.input)
    kind = file_kind(source)
    if kind == "pdf":
        import pymupdf

        from .services import pdf_edit

        if args.style != "black":
            raise ConvertXError("PDFs are always redacted in black: what's under the box is removed for good")
        boxes: dict[int, list[tuple[float, float, float, float]]] = {}
        found = 0
        with pymupdf.open(source) as doc:
            count = len(doc)
            for spec in args.box or []:
                where, sep, box = spec.partition(":")
                if not sep:
                    raise ConvertXError(f"For a PDF a box is PAGES:x,y,width,height, such as 1:72,72,200,40, not {spec!r}")
                for index in parse_pages(where, count):
                    rect = doc[index].rect
                    boxes.setdefault(index, []).append(parse_box(box, (rect.width, rect.height)))
            for words in args.text or []:
                for index, page in enumerate(doc):
                    hits = page.search_for(words)
                    found += len(hits)
                    boxes.setdefault(index, []).extend((r.x0, r.y0, r.x1, r.y1) for r in hits)
        if not any(boxes.values()):
            if args.text and not args.box:
                raise ConvertXError(f"None of {', '.join(map(repr, args.text))} is in {source.name}: nothing to redact")
            raise ConvertXError("Say what to hide: --box PAGES:x,y,width,height, or --text \"words\"")
        target = _output(args, source, "redacted", ".pdf")
        pdf_edit.redact(source, target, boxes)
        areas = sum(len(rects) for rects in boxes.values())
        return [target], f"Removed {areas} area{'s' if areas != 1 else ''} from {source.name} for good" + (
            f" ({found} match{'es' if found != 1 else ''} of the text)" if args.text else "")
    if kind != "image":
        raise UnsupportedFormatError(f"filex redact works on images and PDFs; {source.name} is neither")
    if args.text:
        raise ConvertXError("--text finds words in PDFs; on an image, mark the areas with --box x,y,width,height")
    if not args.box:
        raise ConvertXError("Say what to hide: --box x,y,width,height (pixels, or percentages)")
    from .services.image_edit import open_image, redact as hide, save_image

    image = open_image(source)
    boxes_px = [parse_box(box, image.size) for box in args.box]
    target = _output(args, source, "redacted", _image_suffix(source))
    save_image(hide(image, boxes_px, args.style), target)
    return [target], f"Covered {len(boxes_px)} area{'s' if len(boxes_px) != 1 else ''} of {source.name} ({args.style})"


# --- image editors ------------------------------------------------------------------------------

_CROP_RATIOS = {"1:1": 1.0, "16:9": 16 / 9, "9:16": 9 / 16, "4:3": 4 / 3, "3:4": 3 / 4}


def crop(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .services.image_edit import open_image, save_image

    source = _source(args.input)
    _need(source, "image", "crop")
    image = open_image(source)
    width, height = image.size
    if bool(args.box) == bool(args.ratio):
        raise ConvertXError("Give either --box x,y,width,height or --ratio (1:1, 16:9, 9:16, 4:3, 3:4)")
    if args.box:
        left, top, right, bottom = parse_box(args.box, image.size)
    else:
        ratio = _CROP_RATIOS[args.ratio]
        w, h = (width, round(width / ratio)) if width / height < ratio else (round(height * ratio), height)
        left, top = (width - w) // 2, (height - h) // 2
        right, bottom = left + w, top + h
    area = tuple(int(round(v)) for v in (left, top, right, bottom))
    if area[2] - area[0] < 1 or area[3] - area[1] < 1:
        raise ConvertXError("That box is outside the picture")
    target = _output(args, source, "cropped", _image_suffix(source))
    save_image(image.crop(area), target)
    return [target], f"Cropped {source.name} to {area[2] - area[0]} × {area[3] - area[1]}"


def edit(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .services.image_edit import Adjustments, adjust, open_image, save_image

    source = _source(args.input)
    _need(source, "image", "edit")
    image = open_image(source)
    for name in ("brightness", "contrast", "saturation", "sharpness"):
        value = getattr(args, name)
        if value is not None and not -100 <= value <= 100:
            raise ConvertXError(f"--{name} goes from -100 to 100")
    flips = set(args.flip or [])
    settings = Adjustments(quarter_turns=(args.rotate or 0) // 90 % 4, flip_h="horizontal" in flips,
                           flip_v="vertical" in flips, brightness=args.brightness or 0, contrast=args.contrast or 0,
                           saturation=args.saturation or 0, sharpness=args.sharpness or 0, grayscale=args.grayscale)
    turned = image.size if settings.quarter_turns % 2 == 0 else image.size[::-1]
    if args.resize:
        match = re.fullmatch(r"\s*(\d+)\s*[x×]\s*(\d+)\s*", args.resize)
        if not match:
            raise ConvertXError("--resize takes WIDTHxHEIGHT, such as 1920x1080 (or use --width or --height)")
        settings.size = (int(match.group(1)), int(match.group(2)))
    elif args.width or args.height:  # the other side follows, keeping the shape
        w, h = turned
        settings.size = (args.width, round(h * args.width / w)) if args.width else (round(w * args.height / h), args.height)
    if settings.size and min(settings.size) < 1:
        raise ConvertXError("The new size must be at least 1 pixel each way")
    if settings.is_identity():
        raise ConvertXError("Nothing to change: use --rotate, --flip, --grayscale, --brightness, --contrast, "
                            "--saturation, --sharpness or --resize")
    target = _output(args, source, "edited", _image_suffix(source))
    result = adjust(image, settings)
    save_image(result, target)
    return [target], f"Saved {target.name} ({result.width} × {result.height})"


def annotate(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .services.annotate_tools import Mark, default_width, draw_marks, resolve_color
    from .services.image_edit import open_image, save_image

    source = _source(args.input)
    _need(source, "image", "annotate")
    image = open_image(source)
    try:
        color = resolve_color(args.color)
    except ValueError as exc:
        raise ConvertXError(str(exc)) from exc
    width = args.width or default_width(image.size)
    size2 = (image.width, image.height, image.width, image.height)
    marks: list[Mark] = []
    for tool, values in (("arrow", args.arrow), ("line", args.line), ("highlight", args.highlight)):
        for spec in values or []:
            x1, y1, x2, y2 = _numbers(spec, size2, f"--{tool}")
            marks.append(Mark(tool, color, width, [(x1, y1), (x2, y2)]))
    for tool, values in (("rect", args.rect), ("ellipse", args.ellipse)):
        for spec in values or []:
            left, top, right, bottom = parse_box(spec, image.size)
            marks.append(Mark(tool, color, width, [(left, top), (right, bottom)]))
    for spec in args.text or []:
        parts = spec.split(",", 2)
        if len(parts) != 3 or not parts[2].strip():
            raise ConvertXError(f"--text takes X,Y,TEXT, such as \"40,80,Look here\", not {spec!r}")
        x, y = _number(parts[0], image.width), _number(parts[1], image.height)
        marks.append(Mark("text", color, width, [(x, y)], parts[2].strip()))
    if not marks:
        raise ConvertXError("Nothing to draw: use --arrow, --rect, --ellipse, --highlight, --line or --text")
    target = _output(args, source, "annotated", _image_suffix(source))
    save_image(draw_marks(image, marks), target)
    return [target], f"Drew {len(marks)} mark{'s' if len(marks) != 1 else ''} on {source.name}"


def add_bg(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from PIL import ImageColor

    from .services.image_edit import GRADIENTS, RATIOS, Background, add_background, open_image, save_image

    source = _source(args.input)
    _need(source, "image", "add-bg")
    image = open_image(source)
    chosen = [name for name in ("gradient", "colors", "solid", "picture") if getattr(args, name)]
    if len(chosen) > 1:
        raise ConvertXError("Choose one background: --gradient, --colors, --solid or --picture")
    if args.solid:
        background = Background("solid", (args.solid,))
    elif args.picture:
        picture = _source(args.picture)
        background = Background("image", image_path=picture)
    elif args.colors:
        background = Background("gradient", tuple(c.strip() for c in args.colors.split(",") if c.strip()), args.angle)
    else:
        number = args.gradient or 1
        if not 1 <= number <= len(GRADIENTS):
            raise ConvertXError(f"--gradient goes from 1 to {len(GRADIENTS)}")
        background = Background("gradient", GRADIENTS[number - 1], args.angle)
    for color in background.colors if background.kind != "image" else ():
        try:
            ImageColor.getrgb(color)
        except ValueError as exc:
            raise ConvertXError(f"Unknown colour {color!r}: use a name or #rrggbb") from exc
    longest, shortest = max(image.size), min(image.size)
    padding = longest // 10 if args.padding is None else args.padding
    radius = shortest // 25 if args.radius is None else args.radius
    shadow = longest // 60 if args.shadow is None else args.shadow
    if min(padding, radius, shadow) < 0:
        raise ConvertXError("--padding, --radius and --shadow can't be negative")
    ratio_name = {"auto": "Auto"}.get(args.ratio, args.ratio)
    target = _output(args, source, "with_background", ".png")
    result = add_background(image, background, padding, radius, shadow, RATIOS[ratio_name])
    save_image(result, target)
    return [target], f"Framed {source.name} ({result.width} × {result.height})"


def image_to_docx(args: SimpleNamespace, progress: Progress | None) -> tuple[list[Path], str]:
    from .operations import _expand_folders
    from .services.image_edit import READ_SUFFIXES, heif_supported
    from .services.image_tools import images_to_docx
    from .services.ordering import GIVEN, describe_order, order_paths
    from .output import default_output_path

    images, first = _expand_folders(list(args.inputs), READ_SUFFIXES, "images")
    if any(path.suffix.lower() in (".heic", ".heif") for path in images):
        heif_supported()
    images = order_paths(images, getattr(args, "sort", None) or GIVEN, getattr(args, "reverse", False))
    default = Path.cwd() / f"{first.name}.docx" if first.is_dir() else default_output_path(images[0], ".docx")
    target = prepare_output_path(Path(args.output).expanduser().resolve() if args.output else default)
    images_to_docx(images, target)
    return [target], f"Put {len(images)} image(s) into {target.name}, in this order: {describe_order(images)}"


HANDLERS: dict[str, Callable[[SimpleNamespace, Progress | None], tuple[list[Path], str]]] = {
    "mute": mute,
    "watermark": watermark,
    "pages": pages,
    "metadata": metadata,
    "redact": redact,
    "crop": crop,
    "edit": edit,
    "annotate": annotate,
    "add-bg": add_bg,
    "image-to-docx": image_to_docx,
}
