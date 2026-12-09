"""High-level operation dispatcher for FileX subcommands."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from .discovery import discover_input
from .exceptions import ConvertXError, UnsupportedFormatError
from .services.ordering import GIVEN, describe_order, order_paths
from .output import default_output_path, prepare_output_path
from .utils import NO_WINDOW
from .converter import convert
from .services.archive_tools import ARCHIVE_EXTS, compress_zip, create_zip, extract_zip
from .services.background_tools import change_background, remove_background
from .services.favicon_tools import generate_favicon
from .services.image_tools import COMPRESSIBLE_EXTS, compress_docx, convert_image, images_to_docx, images_to_pdf
from .services.video_tools import VIDEO_EXTS
from .services.ocr import extract_text_from_image
from .services.pdf_tools import compress_pdf, extract_pdf_text, lock_pdf, merge_pdfs, split_pdf, unlock_pdf

_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}


def _fmt_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 ** 2:
        return f"{n / 1024:.1f} KB"
    return f"{n / 1024 ** 2:.1f} MB"


@dataclass(slots=True)
class OperationResult:
    output_paths: list[Path]
    message: str


def _resolve_output_path(value: str | None, fallback: Path) -> Path:
    return Path(value).expanduser().resolve() if value else fallback


def _resolve_source(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.exists():
        raise ConvertXError(f"File not found: {path}")
    return path


def _expand_folders(values: list[str], suffixes: set[str], noun: str) -> tuple[list[Path], Path]:
    """The files named by ``values``, where a folder stands for the files with one of
    ``suffixes`` directly inside it, in natural name order (``page 2`` before ``page 10``).
    Also returns the first path as it was given, which names the default output."""
    from .services.magick_tools import _natural

    files: list[Path] = []
    first: Path | None = None
    for value in values:
        path = _resolve_source(str(value).rstrip("/\\") or str(value))
        first = first or path
        if not path.is_dir():
            files.append(path)
            continue
        try:
            inside = [entry for entry in path.iterdir() if entry.suffix.lower() in suffixes and entry.is_file()]
        except OSError as exc:
            raise ConvertXError(f"Couldn't read the folder {path.name}: {exc.strerror or exc}") from exc
        if not inside:
            raise ConvertXError(f"There are no {noun} directly inside {path.name}")
        files += sorted(inside, key=_natural)
    return files, first


_EDIT_COMMANDS = {"mute", "watermark", "pages", "metadata", "redact", "crop", "edit", "annotate", "add-bg",
                  "image-to-docx"}

# What a file converts to when neither -o nor --to says
_DEFAULT_TARGET = {"pdf": ".docx", "image": ".pdf", "word": ".pdf", "excel": ".pdf", "presentation": ".pdf",
                   "video": ".mp4", "audio": ".mp3", "text": ".pdf"}


def _convert_any(args: SimpleNamespace, on_progress) -> OperationResult:
    """``filex convert``: the conversions of the desktop app's Convert ring (services.convert_any)."""
    from .services.convert_any import convert_to
    from .services.kinds import file_kind, targets_for

    source = _resolve_source(args.input)
    kind = file_kind(source)
    offered = targets_for(source)
    if not offered:
        raise UnsupportedFormatError(f"Unsupported convert source: {source.suffix or source.name}")
    to = getattr(args, "to", None)
    to = "." + to.lower().lstrip(".") if to else None
    from_output = Path(args.output).suffix.lower() if getattr(args, "output", None) else ""
    if to and from_output and {".jpeg": ".jpg", ".tif": ".tiff"}.get(from_output, from_output) !=             {".jpeg": ".jpg", ".tif": ".tiff"}.get(to, to):
        raise UnsupportedFormatError(f"--to {to.lstrip('.')} and -o {Path(args.output).name} disagree")
    suffix = to or from_output or _DEFAULT_TARGET.get(kind, "")
    if suffix and suffix == source.suffix.lower() and not to and not from_output:
        suffix = ""  # an MP4 doesn't convert to MP4: ask which format
    if not suffix:
        what = ", ".join(t.lstrip(".") for t in offered)
        raise UnsupportedFormatError(f"Say which format {source.name} should become: --to {what.split(', ')[0]} "
                                     f"(it converts to {what}), or -o with that extension")
    if kind in ("pdf", "presentation") and suffix in (".jpg", ".jpeg", ".png"):
        command = "pdf-to-image" if kind == "pdf" else "ppt-to-image"
        raise UnsupportedFormatError(f"Pages become one image each, which needs a folder - use: filex {command} "
                                     f"{source.name} --format {suffix.lstrip('.').replace('jpeg', 'jpg')}")
    output_path = _resolve_output_path(getattr(args, "output", None), default_output_path(source, suffix))
    prepare_output_path(output_path)
    outputs = convert_to(source, output_path, None, on_progress)
    return OperationResult(outputs, f"Converted {source.name} to {suffix.lstrip('.').upper()}")


def _zip_each(args: SimpleNamespace, sources: list[Path], on_progress: Callable[[int, int], None] | None) -> OperationResult:
    """``filex zip --each``: one ZIP per file or folder given, in the current folder or in -o."""
    output = getattr(args, "output", None)
    folder = Path(output).expanduser().resolve() if output else Path.cwd()
    if folder.suffix.lower() == ".zip":
        raise ConvertXError("With --each, -o is the folder the ZIP files go in, not a .zip name")
    outputs: list[Path] = []
    files = 0
    taken: set[str] = set()
    for number, source in enumerate(sources):
        base = (source.name if source.is_dir() else source.stem) or "archive"
        name, count = base, 1
        while name.lower() in taken:  # two folders with the same name, from different places
            count += 1
            name = f"{base} ({count})"
        taken.add(name.lower())

        def step(done: int, total: int, number: int = number) -> None:
            if on_progress:
                on_progress(number * 1000 + (done * 1000 // total if total else 0), len(sources) * 1000)

        target = folder / f"{name}.zip"
        files += create_zip([source], target, on_progress=step).files
        outputs.append(target)
    return OperationResult(
        outputs, f"Packed {files} file{'s' if files != 1 else ''} into {len(outputs)} ZIP file{'s' if len(outputs) != 1 else ''}")


_QUALITY_STEPS = [85, 70, 55, 40, 25, 10]


def _quality_steps(suffix: str, orig_size: int, target_bytes: int) -> list[int]:
    """Quality levels to try, in order, when compressing towards a target size."""
    if suffix not in ARCHIVE_EXTS:
        return _QUALITY_STEPS
    # Repacking a large archive is expensive, so start near the reduction actually
    # needed instead of walking the whole ladder down from 85.
    ratio = target_bytes / orig_size if orig_size else 1.0
    start = max(10, min(85, int(ratio * 100)))
    steps = [quality for quality in _QUALITY_STEPS if quality <= start]
    return steps[:3] or [10]


def _compress_to_target_size(
    source: Path,
    output_path: Path,
    suffix: str,
    target_bytes: int,
    on_progress: Callable[[int, int], None] | None,
) -> int:
    """Compress a PDF, DOCX or ZIP towards target_bytes (images and videos go through the
    compression engine). Returns achieved output size in bytes."""
    for quality in _quality_steps(suffix, source.stat().st_size, target_bytes):
        if suffix == ".pdf":
            compress_pdf(source, output_path, quality=quality, on_progress=on_progress)
        elif suffix == ".docx":
            compress_docx(source, output_path, quality=quality, on_progress=on_progress)
        elif suffix in ARCHIVE_EXTS:
            compress_zip(source, output_path, quality=quality, on_progress=on_progress)

        if output_path.stat().st_size <= target_bytes:
            break

    return output_path.stat().st_size


def compression_settings(args: SimpleNamespace):
    """The engine's settings from the CLI's flags: one for each choice in the desktop app's
    Compress dialog, so the CLI and the app compress alike. Flags left out (or missing, as
    from the interactive menu) mean the dialog's defaults."""
    from .services.compression.models import (
        Audio, CompressionSettings, Container, Effort, Hardware, ImageFormat, Kind, Mode, VideoCodec)

    def given(name: str):
        return getattr(args, name, None)

    target_mb = given("target_size_mb")
    if target_mb is not None:
        settings = CompressionSettings(mode=Mode.TARGET, target_bytes=int(target_mb * 1024 * 1024))
    elif given("mode"):
        settings = CompressionSettings(mode=Mode(args.mode))
    else:
        settings = CompressionSettings.from_quality(getattr(args, "quality", 85))
    image, video, check = settings.image, settings.video, settings.check

    if given("image_format"):
        image.output_format = ImageFormat(args.image_format)
    if given("image_kind"):
        image.kind = Kind(args.image_kind)
    if given("image_quality") is not None:
        image.quality = int(args.image_quality)
    if given("image_effort"):
        image.effort = Effort(args.image_effort)
    image.keep_exif = getattr(args, "keep_exif", True)
    image.keep_icc = getattr(args, "keep_icc", True)
    image.keep_transparency = getattr(args, "keep_transparency", True)
    image.keep_orientation = getattr(args, "keep_orientation", True)
    allow_resize = bool(getattr(args, "allow_resize", False))
    image.keep_resolution = not allow_resize
    video.allow_resize = allow_resize

    if given("video_codec"):
        video.codec = VideoCodec(args.video_codec)
    if given("video_container"):
        video.container = Container(args.video_container)
    if given("video_crf") is not None:
        video.quality = int(args.video_crf)
    if given("video_speed"):
        video.preset = {"auto": Effort.AUTO, "faster": Effort.FAST, "balanced": Effort.BALANCED,
                        "slower": Effort.MAXIMUM}[args.video_speed]
    if given("video_height") is not None:
        video.height = int(args.video_height)
    if given("video_fps") is not None:
        video.fps = float(args.video_fps)
    if given("video_audio"):
        video.audio = Audio(args.video_audio)
    if given("audio_kbps") is not None:
        video.audio_kbps = int(args.audio_kbps)
    if given("video_hardware"):
        video.hardware = Hardware(args.video_hardware)

    check.enabled = getattr(args, "quality_check", True)
    if given("min_ssim") is not None:
        check.min_ssim = float(args.min_ssim)
    if given("min_vmaf") is not None:
        check.min_vmaf = float(args.min_vmaf)
    return settings


def _quality_line(quality: dict) -> str:
    """'VMAF 94.1, SSIM 0.981, PSNR 41.2 dB', from what the engine measured."""
    parts = []
    if "vmaf" in quality:
        parts.append(f"VMAF {quality['vmaf']:.1f}")
    if "ssim" in quality:
        parts.append(f"SSIM {quality['ssim']:.3f}")
    if "psnr" in quality:
        parts.append(f"PSNR {quality['psnr']:.1f} dB")
    return ", ".join(parts)


def _compress_media(source: Path, output_path: Path, args: SimpleNamespace,
                    on_progress: Callable[[int, int], None] | None) -> OperationResult:
    from .services.compression import engine
    from .services.compression.models import Container, ImageFormat

    settings = compression_settings(args)
    # On the command line, -o's extension says what to make, unless --format or --container did.
    wanted = output_path.suffix.lower()
    if wanted != source.suffix.lower():
        if engine.kind_of(source) == "image" and settings.image.output_format is ImageFormat.AUTO:
            settings.image.output_format = {".jpg": ImageFormat.JPEG, ".jpeg": ImageFormat.JPEG,
                                            ".webp": ImageFormat.WEBP, ".avif": ImageFormat.AVIF,
                                            ".jxl": ImageFormat.JXL, ".png": ImageFormat.PNG}.get(wanted, ImageFormat.AUTO)
        if engine.kind_of(source) == "video" and settings.video.container is Container.ORIGINAL:
            settings.video.container = {".mp4": Container.MP4, ".mkv": Container.MKV, ".webm": Container.WEBM,
                                        ".mov": Container.MOV}.get(wanted, Container.ORIGINAL)

    def output_for(suffix: str) -> Path:
        return output_path if suffix == output_path.suffix.lower() else output_path.with_suffix(suffix)

    result = engine.compress_file(source, settings, output_for, on_progress)
    orig = _fmt_size(result.original_size)
    notes = "".join(f"\n  - {note}" for note in result.notes)
    if result.status == "compressed":
        target = getattr(args, "target_size_mb", None)
        fits = f", fits within {target} MB" if target is not None else ""
        verb = "smaller" if result.saved >= 0 else "larger"
        measured = _quality_line(result.quality or {})
        quality = f"\n  Quality: {measured}" if measured else ""
        return OperationResult(
            [result.output],
            f"Compressed {source.name}: {orig} → {_fmt_size(result.output_size)} ({abs(result.percent)}% {verb}{fits}; "
            f"{result.output_format}, {result.codec}){quality}{notes}")
    if result.status == "kept":
        shutil.copy2(source, output_path)
        return OperationResult([output_path], f"Compressed {source.name}: {orig} (already optimal - original copied "
                                              f"as-is). {result.message}{notes}".rstrip())
    raise ConvertXError(result.message or f"Couldn't compress {source.name}.")


def run_operation(
    args: SimpleNamespace,
    on_progress: Callable[[int, int], None] | None = None,
    on_status: Callable[[str], None] | None = None,
) -> OperationResult:
    command = getattr(args, "command", None)

    if command == "convert":
        return _convert_any(args, on_progress)

    if command in _EDIT_COMMANDS:
        from .edit_operations import HANDLERS

        outputs, message = HANDLERS[command](args, on_progress)
        return OperationResult(outputs, message)

    if command == "merge":
        # A folder stands for the PDFs directly inside it, in name order.
        input_paths, first = _expand_folders(list(args.inputs), {".pdf"}, "PDFs")
        input_paths = order_paths(input_paths, getattr(args, "sort", None) or GIVEN, getattr(args, "reverse", False))
        for path in input_paths:
            discover_input(path)  # the same checks a file given by name gets
        default = Path.cwd() / f"{first.name}_merged.pdf" if first.is_dir() else default_output_path(input_paths[0], ".pdf")
        output_path = _resolve_output_path(args.output, default)
        prepare_output_path(output_path)
        merge_pdfs(input_paths, output_path)
        return OperationResult([output_path], f"Merged {len(input_paths)} PDFs, in this order: "
                                              f"{describe_order(input_paths)}")

    if command == "split":
        discovered = discover_input(args.input)
        output_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else Path.cwd() / f"{discovered.path.stem}_split"
        chunk_size = max(1, getattr(args, "chunk", 1) or 1)
        output_paths = split_pdf(discovered.path, output_dir, chunk_size=chunk_size)
        label = "page" if chunk_size == 1 else f"{chunk_size}-page chunk"
        return OperationResult(output_paths, f"Split into {len(output_paths)} files ({label} per file)")

    if command == "compress":
        source = _resolve_source(args.input)
        suffix = source.suffix.lower()
        target_size_mb = getattr(args, "target_size_mb", None)

        if suffix == ".pdf":
            output_path = _resolve_output_path(args.output, default_output_path(source, ".pdf"))
        elif suffix in COMPRESSIBLE_EXTS:
            output_path = _resolve_output_path(args.output, default_output_path(source, suffix))
        elif suffix == ".docx":
            output_path = _resolve_output_path(args.output, default_output_path(source, ".docx"))
        elif suffix in VIDEO_EXTS:
            output_path = _resolve_output_path(args.output, default_output_path(source, suffix))
        elif suffix in ARCHIVE_EXTS:
            output_path = _resolve_output_path(args.output, default_output_path(source, suffix))
        else:
            raise UnsupportedFormatError(
                f"Compress does not support {suffix!r} files - use PDF, DOCX, an image (JPG, PNG, WEBP, HEIC, AVIF, "
                f"GIF, TIFF, BMP, ICO), video, or ZIP"
            )

        prepare_output_path(output_path)
        orig_size = source.stat().st_size

        from .services.compression.engine import kind_of

        if kind_of(source) is not None:  # images and videos: the compression engine
            if target_size_mb is not None and orig_size <= int(target_size_mb * 1024 * 1024):
                shutil.copy2(source, output_path)
                return OperationResult(
                    [output_path],
                    f"{source.name} is already within {target_size_mb} MB ({_fmt_size(orig_size)}) - copied as-is",
                )
            return _compress_media(source, output_path, args, on_progress)

        if target_size_mb is not None:
            target_bytes = int(target_size_mb * 1024 * 1024)
            if orig_size <= target_bytes:
                shutil.copy2(source, output_path)
                return OperationResult(
                    [output_path],
                    f"{source.name} is already within {target_size_mb} MB ({_fmt_size(orig_size)}) - copied as-is",
                )
            new_size = _compress_to_target_size(source, output_path, suffix, target_bytes, on_progress)
            if new_size >= orig_size:
                shutil.copy2(source, output_path)
                return OperationResult(
                    [output_path],
                    f"Compressed {source.name}: {_fmt_size(orig_size)} (compression produced no reduction - original copied as-is)",
                )
            pct = max(0, 100 - round(new_size * 100 / orig_size)) if orig_size else 0
            fits_msg = f"fits within {target_size_mb} MB" if new_size <= target_bytes else f"target {target_size_mb} MB not reached"
            return OperationResult(
                [output_path],
                f"Compressed {source.name}: {_fmt_size(orig_size)} → {_fmt_size(new_size)} ({pct}% smaller, {fits_msg})",
            )

        quality = max(1, min(100, getattr(args, "quality", 85)))
        mode_quality = {"balanced": 70, "maximum": 45, "high": 85, "lossless": 100}
        if getattr(args, "mode", None):
            quality = mode_quality[args.mode]

        if suffix == ".pdf":
            compress_pdf(source, output_path, quality=quality, on_progress=on_progress)
        elif suffix == ".docx":
            compress_docx(source, output_path, quality=quality, on_progress=on_progress)
        elif suffix in ARCHIVE_EXTS:
            compress_zip(source, output_path, quality=quality, on_progress=on_progress)

        new_size = output_path.stat().st_size
        if new_size >= orig_size:
            shutil.copy2(source, output_path)
            return OperationResult(
                [output_path],
                f"Compressed {source.name}: {_fmt_size(orig_size)} (already optimal - original copied as-is)",
            )
        pct = max(0, 100 - round(new_size * 100 / orig_size)) if orig_size else 0
        return OperationResult([output_path], f"Compressed {source.name}: {_fmt_size(orig_size)} → {_fmt_size(new_size)} ({pct}% smaller)")

    if command == "excel-to-pdf":
        source = _resolve_source(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(source, ".pdf"))
        prepare_output_path(output_path)
        _convert_with_libreoffice(source, output_path)
        return OperationResult([output_path], f"Converted {source.name} to PDF")

    if command == "word-to-pdf":
        source = _resolve_source(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(source, ".pdf"))
        prepare_output_path(output_path)
        _convert_with_libreoffice(source, output_path)
        return OperationResult([output_path], f"Converted {source.name} to PDF")

    if command == "upscale":
        return _upscale(args, on_progress, on_status)

    if command == "pdf-edit":
        return _pdf_edit(args)

    if command == "ppt-to-pdf":
        from .services.presentation_tools import presentation_to_pdf

        source = _resolve_source(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(source, ".pdf"))
        presentation_to_pdf(source, output_path)
        return OperationResult([output_path], f"Converted {source.name} to PDF")

    if command == "ppt-to-image":
        from .services.presentation_tools import DEFAULT_DPI, presentation_to_images

        source = _resolve_source(args.input)
        suffix = "." + (getattr(args, "format", None) or "png").lower().lstrip(".")
        output_dir = (Path(args.output_dir).expanduser().resolve() if getattr(args, "output_dir", None)
                      else Path.cwd() / f"{source.stem}_slides")
        output_paths = presentation_to_images(source, output_dir, suffix, dpi=getattr(args, "dpi", None) or DEFAULT_DPI,
                                              on_progress=on_progress)
        return OperationResult(output_paths, f"Saved {len(output_paths)} slide(s) as {suffix.lstrip('.').upper()}")

    if command == "image-to-pdf":
        # A folder stands for the images directly inside it, in name order.
        from .services.image_edit import READ_SUFFIXES, heif_supported

        image_paths, first = _expand_folders(list(args.inputs), READ_SUFFIXES, "images")
        image_paths = order_paths(image_paths, getattr(args, "sort", None) or GIVEN, getattr(args, "reverse", False))
        if any(path.suffix.lower() in (".heic", ".heif") for path in image_paths):
            heif_supported()  # lets Pillow open HEIC, when the plugin is installed
        default = Path.cwd() / f"{first.name}.pdf" if first.is_dir() else default_output_path(image_paths[0], ".pdf")
        output_path = _resolve_output_path(args.output, default)
        prepare_output_path(output_path)
        images_to_pdf(image_paths, output_path)
        return OperationResult([output_path], f"Created PDF from {len(image_paths)} image(s), in this order: "
                                              f"{describe_order(image_paths)}")

    if command == "img-convert":
        source = _resolve_source(args.input)
        output_path = Path(args.output).expanduser().resolve()
        prepare_output_path(output_path)
        convert_image(source, output_path, svg_scale=getattr(args, "scale", 2.0))
        return OperationResult([output_path], f"Converted {source.name} to {output_path.suffix.lstrip('.').upper()}")

    if command == "remove-bg":
        source = _resolve_source(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(source, ".png"))
        prepare_output_path(output_path)
        remove_background(source, output_path)
        return OperationResult([output_path], f"Removed background from {source.name}")

    if command == "change-bg":
        source = _resolve_source(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(source, ".png"))
        prepare_output_path(output_path)
        change_background(source, output_path, args.color)
        return OperationResult([output_path], f"Changed background of {source.name} to {args.color}")

    if command == "favicon":
        source = _resolve_source(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(source, ".ico"))
        prepare_output_path(output_path)
        sizes = getattr(args, "sizes", None)
        generate_favicon(source, output_path, sizes=sizes, on_progress=on_progress)
        return OperationResult([output_path], f"Generated favicon from {source.name} (sizes: {sizes or '16,32,48,64,256'})")

    if command == "pdf-to-image":
        discovered = discover_input(args.input)
        output_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else Path.cwd() / f"{discovered.path.stem}_images"
        output_paths = _pdf_to_images(discovered.path, output_dir, getattr(args, "format", None) or "png")
        return OperationResult(output_paths, f"Rendered {len(output_paths)} image(s)")

    if command == "lock":
        discovered = discover_input(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(discovered.path, ".pdf"))
        prepare_output_path(output_path)
        lock_pdf(discovered.path, output_path, args.password)
        return OperationResult([output_path], "PDF locked")

    if command == "unlock":
        discovered = discover_input(args.input)
        output_path = _resolve_output_path(args.output, default_output_path(discovered.path, ".pdf"))
        prepare_output_path(output_path)
        unlock_pdf(discovered.path, output_path, args.password)
        return OperationResult([output_path], "PDF unlocked")

    if command == "ocr":
        return _run_ocr(args)

    if command == "zip":
        sources = [_resolve_source(value) for value in args.inputs]
        if getattr(args, "each", False):
            return _zip_each(args, sources, on_progress)
        first = sources[0]
        base = first.name if first.is_dir() else first.stem
        output_path = _resolve_output_path(getattr(args, "output", None), Path.cwd() / f"{base or 'archive'}.zip")
        if output_path.suffix.lower() != ".zip":
            raise UnsupportedFormatError(f"The output must be a .zip file, not {output_path.suffix or 'a name without an extension'}")
        summary = create_zip(sources, output_path, on_progress=on_progress)
        files = f"{summary.files} file{'s' if summary.files != 1 else ''}"
        return OperationResult(
            [output_path],
            f"Packed {files} into {output_path.name}: {_fmt_size(summary.original_bytes)} → {_fmt_size(summary.size)}")

    if command == "unzip":
        source = _resolve_source(args.input)
        if source.suffix.lower() not in ARCHIVE_EXTS:
            raise UnsupportedFormatError(f"Unzip takes a .zip file, not {source.suffix or 'a file without an extension'}")
        output_dir = (Path(args.output_dir).expanduser().resolve() if getattr(args, "output_dir", None)
                      else Path.cwd() / (source.stem or "extracted"))
        count = extract_zip(source, output_dir, on_progress=on_progress)
        return OperationResult([output_dir], f"Extracted {count} item{'s' if count != 1 else ''} from {source.name}")

    if command == "magick":
        from .services import magick_tools

        source = _resolve_source(args.input)
        steps = [magick_tools.parse_step(name, value) for name, value in (getattr(args, "steps", None) or [])]
        suffix = magick_tools.output_suffix(source, steps)
        output_path = _resolve_output_path(getattr(args, "output", None), Path.cwd() / f"{source.stem}_magick{suffix}")
        magick_tools.apply_effects(source, output_path, steps, on_progress=on_progress)
        return OperationResult([output_path], f"{source.name}: {magick_tools.describe(steps)}")

    if command == "montage":
        from .services import magick_tools

        sources = [_resolve_source(value) for value in args.inputs]
        layout = getattr(args, "layout", None) or "grid"
        first = sources[0]
        base = first.name if first.is_dir() else first.stem
        default = Path.cwd() / f"{base}_{layout}{'.gif' if layout == 'gif' else '.jpg'}"
        output_path = _resolve_output_path(getattr(args, "output", None), default)
        count = magick_tools.combine_images(
            sources, output_path, layout=layout, columns=getattr(args, "columns", None),
            size=getattr(args, "size", None), gap=getattr(args, "gap", 8),
            background=getattr(args, "background", None) or "white", labels=bool(getattr(args, "labels", False)),
            delay_ms=getattr(args, "delay", None) or 500, on_progress=on_progress)
        what = {"grid": "a contact sheet", "row": "a row", "column": "a column", "gif": "an animation"}[layout]
        return OperationResult([output_path], f"Combined {count} images into {what}")

    raise ConvertXError(f"Unsupported command: {command}")


def _pdf_edit(args: SimpleNamespace) -> OperationResult:
    """Find and replace text in a PDF, written back in its own font where it stood."""
    from .services import pdf_text_edit as pte

    source = _resolve_source(args.input)
    pairs = [(str(find), str(new)) for find, new in (getattr(args, "replace", None) or [])]
    if not pairs:
        raise ConvertXError('Say what to change: --replace "old text" "new text" (or --list to see the text)')
    if any(not find for find, _ in pairs):
        raise ConvertXError("The text to find can't be empty")
    page = getattr(args, "page", None)
    align = getattr(args, "align", None)
    align = {"centre": pte.CENTRE, "center": pte.CENTRE}.get(align, align)
    in_place = bool(getattr(args, "in_place", False))
    if in_place and getattr(args, "output", None):
        raise ConvertXError("Choose one: --in-place replaces the original, -o saves the edited PDF elsewhere")
    output_path = source if in_place else _resolve_output_path(getattr(args, "output", None),
                                                               Path.cwd() / f"{source.stem}_edited.pdf")
    if not in_place and pte.same_file(output_path, source):
        raise ConvertXError(f"-o {output_path.name} is the PDF being edited. To replace it, use --in-place instead "
                            "(the original can't be recovered afterwards)")
    doc = pte.open_for_editing(source)
    try:
        edits, reports = pte.plan_replacements(doc, pairs, None if page is None else page - 1, align)
    finally:
        doc.close()
    missing = [report.find for report in reports if not report.count]
    if missing:
        where = f" on page {page}" if page else ""
        raise ConvertXError(
            f"Not found{where}: " + ", ".join(f'"{text}"' for text in missing) + ". The text must be one piece "
            "in a single style: filex pdf-edit --list shows how the PDF holds it")
    notes = pte.save_edited(source, output_path, edits, replace_original=in_place)
    lines = [f'"{r.find}" -> "{r.replace}": {r.count} time{"s" if r.count != 1 else ""} '
             f'(page{"s" if len(r.pages) > 1 else ""} {", ".join(map(str, sorted(r.pages)))})' for r in reports]
    message = f"Edited {source.name}:\n  " + "\n  ".join(lines)
    if notes:
        message += "\n  " + "\n  ".join(notes)
    return OperationResult([output_path], message)


def _upscale(args: SimpleNamespace, on_progress, on_status) -> OperationResult:
    """Upscale a photo or a video, with AI (Real-ESRGAN) or the standard method."""
    from .services import upscale as up

    source = _resolve_source(args.input)
    if up.kind_of(source) is None:
        raise UnsupportedFormatError(f"{source.name} can't be upscaled: use a photo (JPG, PNG, WEBP, HEIC...) or a video")
    method = getattr(args, "method", None) or (up.AI if up.ai_available() else up.STANDARD)
    scale, target = None, up.DEFAULT_TARGET
    if getattr(args, "to", None):
        scale, target = up.parse_size(args.to)
        if scale is not None:  # "--to 2x" reads as a scale
            target = None
    elif getattr(args, "scale", None):
        scale, target = float(args.scale), None
    # What it is: photo or video (the same model) must match the file; anime suits both.
    choice = getattr(args, "model", None)
    kind = "photo" if up.kind_of(source) == "image" else "video"
    if choice in ("photo", "video") and choice != kind:
        raise ConvertXError(f"{source.name} is a {kind}, not a {choice}: use --model {kind} or --model anime")
    settings = up.UpscaleSettings(method=method, model=up.ANIME if choice == "anime" else up.PHOTO, scale=scale,
                                  target=target)
    suffix = up.output_suffix(source)
    output_path = _resolve_output_path(getattr(args, "output", None), Path.cwd() / f"{source.stem}_upscaled{suffix}")
    if getattr(args, "output", None) and output_path.suffix.lower() != suffix:
        output_path = output_path.with_suffix(suffix) if up.kind_of(source) == "video" else output_path
    result = up.upscale(source, output_path, settings, progress=on_progress, status=on_status)
    return OperationResult([result.output], f"Upscaled {source.name} -> {result.message}")


def _run_ocr(args: SimpleNamespace) -> OperationResult:
    source = _resolve_source(args.input)
    suffix = source.suffix.lower()

    tesseract_path = getattr(args, "tesseract_path", None)

    if args.mode == "pdf" or (args.mode == "auto" and suffix == ".pdf"):
        text = extract_pdf_text(source)
        if not text.strip():  # a scan has no text layer: read the page images, as the app does
            from .services.ocr import ocr_pdf

            text = ocr_pdf(source, tesseract_path=tesseract_path)
    elif args.mode == "image" or args.mode == "auto":
        text = extract_text_from_image(source, tesseract_path=tesseract_path)
    else:
        raise UnsupportedFormatError(f"Unsupported OCR source: {source.suffix}")

    output_path = _resolve_output_path(args.output, default_output_path(source, ".txt"))
    prepare_output_path(output_path)
    output_path.write_text(text + ("\n" if text and not text.endswith("\n") else ""), encoding="utf-8")
    return OperationResult([output_path], f"Extracted text to {output_path.name}")


def _convert_with_libreoffice(source: Path, output_path: Path) -> None:
    import subprocess
    from .services.libreoffice_tools import find_soffice

    if _convert_with_windows_office(source, output_path):
        return

    try:
        soffice = find_soffice()
    except FileNotFoundError as exc:
        raise ConvertXError(str(exc)) from exc

    subprocess.run(
        [
            soffice,
            "--headless",
            "--convert-to",
            output_path.suffix.lstrip("."),
            "--outdir",
            str(output_path.parent),
            str(source),
        ],
        check=True,
        capture_output=True,
        text=True,
        creationflags=NO_WINDOW,
    )
    converted_path = output_path.parent / f"{source.stem}{output_path.suffix}"
    if converted_path.exists() and converted_path != output_path:
        converted_path.replace(output_path)


def _convert_with_windows_office(source: Path, output_path: Path) -> bool:
    try:
        import win32com.client  # type: ignore[import-not-found]
    except Exception:
        return False

    suffix = source.suffix.lower()

    if suffix == ".docx":
        try:
            app = win32com.client.GetActiveObject("Word.Application")
            owned = False
        except Exception:
            app = win32com.client.Dispatch("Word.Application")
            app.Visible = False
            owned = True
        document = app.Documents.Open(str(source.resolve()))
        try:
            document.SaveAs(str(output_path.resolve()), FileFormat=17)
        finally:
            document.Close(False)
            if owned:
                app.Quit()
        return True

    if suffix in {".xlsx", ".xlsm", ".xls"}:
        try:
            app = win32com.client.GetActiveObject("Excel.Application")
            owned = False
        except Exception:
            app = win32com.client.Dispatch("Excel.Application")
            app.Visible = False
            owned = True
        workbook = app.Workbooks.Open(str(source.resolve()))
        try:
            workbook.ExportAsFixedFormat(0, str(output_path.resolve()))
        finally:
            workbook.Close(False)
            if owned:
                app.Quit()
        return True

    return False


def _pdf_to_images(source: Path, output_dir: Path, image_format: str = "png") -> list[Path]:
    try:
        import pymupdf
    except Exception as exc:  # pragma: no cover - optional dependency
        raise ConvertXError("PDF to image conversion requires the 'PyMuPDF' package") from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(str(source))
    output_paths: list[Path] = []
    for index, page in enumerate(doc, start=1):
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
        output_path = output_dir / f"{source.stem}_page_{index:03d}.{image_format}"
        if image_format == "jpg":
            pixmap.save(str(output_path), jpg_quality=92)
        else:
            pixmap.save(str(output_path))
        output_paths.append(output_path)
    doc.close()
    return output_paths
