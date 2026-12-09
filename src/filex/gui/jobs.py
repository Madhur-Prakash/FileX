"""The work behind each wheel option, free of any UI toolkit.

``run(action_id, paths, options, progress)`` writes its results next to the original
files (see ``paths``) and returns them with a one-line summary.
"""

from __future__ import annotations

import re
import subprocess
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Callable

from ..exceptions import ConvertXError
from ..utils import NO_WINDOW, human_size
from . import paths as out
from .catalog import file_kind

Progress = Callable[[int, int], None]

# pdf2docx swaps the root logger while it runs, so conversions must not overlap.
_PDF_TO_DOCX = threading.Lock()


@dataclass(slots=True)
class JobResult:
    outputs: list[Path]
    message: str
    details: list | None = None  # per-file CompressionResult, for the results window


@dataclass
class JobControls:
    """How the UI steers a running job without the job knowing about the UI: Cancel and
    Skip (the compression engine's CancelToken), and a line of status text going back."""
    cancel: object  # services.compression.models.CancelToken
    status: Callable[[str], None] = field(default=lambda text: None)
    batch: bool = False  # several files: Skip file is offered too


class JobError(ConvertXError):
    """A job failed with a message meant for the user."""


def run(action_id: str, sources: list[Path], options: dict | None = None, progress: Progress | None = None) -> JobResult:
    options = options or {}
    progress = progress or (lambda done, total: None)
    if action_id.startswith("to:"):
        return _convert_each(sources, "." + action_id[3:], progress)
    handler = _HANDLERS.get(action_id)
    if handler is None:
        raise JobError(f"Unknown action: {action_id}")
    return handler(sources, options, progress)


def _each(sources: list[Path], progress: Progress, work: Callable[[Path, Progress], list[Path]]) -> list[Path]:
    """Run ``work`` per file, folding each file's progress into one overall bar."""
    outputs: list[Path] = []
    total = len(sources)
    for number, source in enumerate(sources):
        def step(done: int, of: int, number: int = number) -> None:
            progress(number * 1000 + (done * 1000 // of if of else 0), total * 1000)

        outputs += work(source, step)
        progress((number + 1) * 1000, total * 1000)
    return outputs


def _summary(verb: str, outputs: list[Path]) -> str:
    if len(outputs) == 1:
        return f"{verb} {outputs[0].name}"
    return f"{verb} {len(outputs)} files"


# --- conversions --------------------------------------------------------------------


def _convert_each(sources: list[Path], suffix: str, progress: Progress) -> JobResult:
    outputs = _each(sources, progress, lambda source, step: _convert(source, suffix, step))
    return JobResult(outputs, _summary("Saved", outputs))


def _convert(source: Path, suffix: str, progress: Progress) -> list[Path]:
    kind = file_kind(source)
    if kind == "pdf":
        return _from_pdf(source, suffix, progress)
    if kind == "image":
        return [_from_image(source, suffix)]
    if kind == "svg":
        return [_from_svg(source, suffix)]
    if kind in ("word", "excel"):
        return [_from_office(source, suffix)]
    if kind == "presentation":
        return _from_presentation(source, suffix, progress)
    if kind in ("video", "audio"):
        return [_from_media(source, suffix, progress)]
    if kind == "text":
        return [_from_text(source, suffix)]
    raise JobError(f"Cannot convert {source.name} to {suffix.lstrip('.').upper()}")


def _from_pdf(source: Path, suffix: str, progress: Progress) -> list[Path]:
    from ..services import pdf_edit

    if suffix == ".docx":
        from ..services.pdf_to_word import pdf_to_docx

        target = out.output_path(source, ".docx")
        with _PDF_TO_DOCX:
            pdf_to_docx(source, target, on_progress=progress)
        return [target]
    if suffix in (".jpg", ".png"):
        if pdf_edit.page_count(source) == 1:
            target = out.output_path(source, suffix)
            return pdf_edit.pages_to_images(source, target.parent, suffix, on_progress=progress,
                                            name=lambda index: target.stem)
        folder = out.output_dir(source, "Pages")
        return pdf_edit.pages_to_images(source, folder, suffix, on_progress=progress,
                                        name=lambda index: f"{source.stem} {index + 1:03d}")
    if suffix == ".txt":
        text = pdf_edit.extract_text(source)
        if not text:
            text = _ocr_pdf(source, progress)
        target = out.output_path(source, ".txt")
        target.write_text(text + "\n", encoding="utf-8")
        return [target]
    raise JobError(f"Cannot convert a PDF to {suffix}")


def _ocr_pdf(source: Path, progress: Progress) -> str:
    """Scanned PDFs have no text layer: read the page images instead, if Tesseract is there."""
    from .catalog import has_tesseract

    if not has_tesseract():
        raise JobError("This PDF has no text layer, and reading scans needs Tesseract OCR")
    import pymupdf
    from PIL import Image

    from ..services.ocr import configure_tesseract

    import pytesseract

    configure_tesseract()
    pages = []
    with pymupdf.open(source) as doc:
        for index, page in enumerate(doc):
            pixmap = page.get_pixmap(dpi=300, alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            pages.append(pytesseract.image_to_string(image).strip())
            progress(index + 1, len(doc))
    return "\n\n".join(pages).strip()


def _from_image(source: Path, suffix: str) -> Path:
    from ..services.image_edit import convert_file

    target = out.output_path(source, suffix)
    if suffix == ".pdf":
        from ..services.image_tools import images_to_pdf

        images_to_pdf([source], target)
    elif suffix == ".docx":
        from ..services.image_tools import images_to_docx

        images_to_docx([source], target)
    elif suffix == ".txt":
        from ..services.ocr import extract_text_from_image

        target.write_text(extract_text_from_image(source).strip() + "\n", encoding="utf-8")
    else:
        convert_file(source, target)
    return target


def _from_svg(source: Path, suffix: str) -> Path:
    target = out.output_path(source, suffix)
    if suffix == ".pdf":
        import pymupdf

        with pymupdf.open(source) as svg:
            pdf = pymupdf.open("pdf", svg.convert_to_pdf())
            pdf.save(target)
            pdf.close()
        return target
    from ..services.image_edit import save_image
    from ..services.image_tools import _rasterize_svg

    save_image(_rasterize_svg(source, 4.0 if suffix == ".ico" else 2.0), target)
    return target


def _from_office(source: Path, suffix: str) -> Path:
    target = out.output_path(source, suffix)
    if suffix == ".txt":
        from docx import Document

        text = "\n".join(paragraph.text for paragraph in Document(str(source)).paragraphs)
        target.write_text(text + "\n", encoding="utf-8")
        return target
    from ..operations import _convert_with_libreoffice

    with _com_apartment():
        _convert_with_libreoffice(source, target)
    return target


def _from_presentation(source: Path, suffix: str, progress: Progress) -> list[Path]:
    """A deck to PDF, or every slide to an image. Like a PDF's pages, a one-slide deck gives
    one image beside it, and a longer one a folder of them."""
    import tempfile

    from ..services import pdf_edit
    from ..services.presentation_tools import presentation_to_pdf

    if suffix == ".pdf":
        target = out.output_path(source, ".pdf")
        with _com_apartment():
            presentation_to_pdf(source, target)
        return [target]
    if suffix not in (".jpg", ".png"):
        raise JobError(f"Cannot convert a presentation to {suffix.lstrip('.').upper()}")
    with tempfile.TemporaryDirectory(prefix="filex-slides-") as scratch:
        pdf = Path(scratch) / "slides.pdf"
        progress(0, 1)
        with _com_apartment():
            presentation_to_pdf(source, pdf)
        if pdf_edit.page_count(pdf) == 1:
            target = out.output_path(source, suffix)
            return pdf_edit.pages_to_images(pdf, target.parent, suffix, dpi=150, on_progress=progress,
                                            name=lambda index: target.stem)
        folder = out.output_dir(source, "Slides")
        folder.mkdir(parents=True)
        return pdf_edit.pages_to_images(pdf, folder, suffix, dpi=150, on_progress=progress,
                                        name=lambda index: f"{source.stem} {index + 1:03d}")


@contextmanager
def _com_apartment():
    """Word/Excel automation runs on a worker thread, which needs COM set up first."""
    try:
        import pythoncom
    except ImportError:
        yield
        return
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def _from_text(source: Path, suffix: str) -> Path:
    target = out.output_path(source, suffix)
    if suffix == ".pdf":
        from ..services.pdf_edit import text_to_pdf

        text_to_pdf(source, target)
    else:
        from docx import Document

        document = Document()
        for line in source.read_text(encoding="utf-8", errors="replace").splitlines():
            document.add_paragraph(line)
        document.save(str(target))
    return target


# --- audio and video (ffmpeg) -------------------------------------------------------

_MEDIA_ARGS = {
    ".mp4": ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"],
    ".gif": ["-t", "15", "-vf", "fps=12,scale='min(640,iw)':-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
             "-loop", "0"],
    ".mp3": ["-vn", "-c:a", "libmp3lame", "-q:a", "2"],
    ".wav": ["-vn", "-c:a", "pcm_s16le"],
    ".m4a": ["-vn", "-c:a", "aac", "-b:a", "192k"],
    ".ogg": ["-vn", "-c:a", "libvorbis", "-q:a", "5"],
}


def _from_media(source: Path, suffix: str, progress: Progress) -> Path:
    if suffix not in _MEDIA_ARGS:
        raise JobError(f"Cannot convert {source.name} to {suffix.lstrip('.').upper()}")
    target = out.output_path(source, suffix)
    ffmpeg(source, target, _MEDIA_ARGS[suffix], progress)
    return target


def ffmpeg(source: Path, target: Path, args: list[str], progress: Progress) -> None:
    from ..services.video_tools import _find_ffmpeg, _probe_video_info

    try:
        binary = _find_ffmpeg()
    except FileNotFoundError as exc:
        raise JobError(str(exc)) from exc
    duration_ms = _probe_video_info(source, binary)[0]
    command = [binary, "-y", "-i", str(source), *args, "-progress", "pipe:1", "-nostats", str(target)]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               creationflags=NO_WINDOW)
    errors: list[str] = []
    reader = threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True)
    reader.start()
    for line in process.stdout:
        match = re.match(r"out_time_ms=(\d+)", line)
        if match and duration_ms:
            progress(min(int(match.group(1)) // 1000, duration_ms), duration_ms)
    process.wait()
    reader.join(timeout=2)
    if process.returncode:
        target.unlink(missing_ok=True)
        detail = next((e.strip() for e in reversed(errors) if e.strip()), "ffmpeg failed")
        raise JobError(f"ffmpeg could not convert {source.name}: {detail}")


# --- tools -----------------------------------------------------------------------


# A compressed copy is only kept when it is at least this much smaller than the original.
_MIN_SAVING = 0.01


def compress_settings(options: dict):
    """The compression settings in a job's options: ``settings`` (from the Compress dialog),
    or the older ``quality`` (1-100) / ``target_mb``."""
    from ..services.compression.models import CompressionSettings, Mode

    if "settings" in options:
        return CompressionSettings.from_dict(options["settings"])
    if options.get("target_mb"):
        return CompressionSettings(mode=Mode.TARGET, target_bytes=int(float(options["target_mb"]) * 1024 * 1024))
    if "quality" in options:
        return CompressionSettings.from_quality(int(options["quality"]))
    return CompressionSettings()


def _compress(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """Images and videos through the compression engine; PDFs, DOCX and ZIP files through
    their own compressors. Every file gets a measured result for the results window."""
    from ..services.compression import engine
    from ..services.compression.models import Cancelled, CancelToken

    settings = compress_settings(options)
    controls: JobControls | None = options.get("controls")
    cancel = controls.cancel if controls else CancelToken()
    status = controls.status if controls else (lambda text: None)
    results = []
    total = len(sources)
    for number, source in enumerate(sources):
        cancel.next_file()
        prefix = f"{number + 1} of {total} · {source.name}" if total > 1 else source.name

        def step(done: int, of: int, number: int = number) -> None:
            progress(number * 1000 + (done * 1000 // of if of else 0), total * 1000)

        def say(text: str, prefix: str = prefix) -> None:
            status(f"{prefix} · {text}")

        try:
            if engine.kind_of(source):
                result = engine.compress_file(source, settings, lambda suffix, s=source: out.output_path(
                    s, suffix, "Compressed"), step, say, cancel)
            else:
                cancel.check()
                say("compressing")
                result = _compress_document(source, settings, step)
        except Cancelled:
            from ..services.compression.models import CompressionResult

            results += [CompressionResult(s, s.stat().st_size, "cancelled", message="Cancelled.")
                        for s in sources[number:]]
            break
        results.append(result)
        progress((number + 1) * 1000, total * 1000)
    outputs = [r.output for r in results if r.output]
    if len(results) == 1:
        message = results[0].message
    else:
        message = engine.summary(results)
    return JobResult(outputs, message, results)


def _compress_document(source: Path, settings, step: Progress):
    """A PDF, DOCX or ZIP, by the compressors that existed before the engine, measured the
    same way."""
    import time

    from ..operations import run_operation
    from ..services.compression.models import CompressionResult, Mode

    started = time.monotonic()
    size = source.stat().st_size
    result = CompressionResult(source, size, output_format=source.suffix.lstrip(".").upper(),
                               codec={".pdf": "FileX PDF", ".docx": "FileX DOCX"}.get(source.suffix.lower(),
                                                                                       "FileX ZIP"))
    target_bytes = settings.target_bytes if settings.mode is Mode.TARGET else None
    if target_bytes and size <= target_bytes:
        result.status = "kept"
        result.message = (f"{source.name} is already under {human_size(target_bytes)} ({human_size(size)}), "
                          "so nothing was changed.")
        return result
    quality = {Mode.BALANCED: 70, Mode.MAXIMUM: 45, Mode.HIGH: 85, Mode.LOSSLESS: 100,
               Mode.CUSTOM: settings.custom_quality}.get(settings.mode, 70)
    target = out.output_path(source, source.suffix, "Compressed")
    args = SimpleNamespace(command="compress", input=str(source), output=str(target), quality=quality,
                           target_size_mb=target_bytes / 1024 / 1024 if target_bytes else None)
    try:
        run_operation(args, on_progress=step)
    except Exception as exc:  # reported in the results, like any other file
        target.unlink(missing_ok=True)
        result.status, result.message = "failed", str(exc)[:400] or exc.__class__.__name__
        return result
    result.seconds = round(time.monotonic() - started, 2)
    written = target.stat().st_size if target.exists() else size
    if written > size * (1 - _MIN_SAVING):
        # Already compressed, or nothing in it compresses: a copy would only be clutter.
        target.unlink(missing_ok=True)
        result.status = "kept"
        result.message = f"{source.name} is already as small as it gets ({human_size(size)}), so no copy was made."
        return result
    result.output, result.output_size = target, written
    result.target_met = written <= target_bytes if target_bytes else None
    result.message = f"{source.name}: {human_size(size)} → {human_size(written)} ({result.percent}% smaller)"
    return result


def _ordered(sources: list[Path], options: dict) -> list[Path]:
    """The order chosen in the Order and name window, or the order the files came in."""
    order = options.get("order")
    return [Path(path) for path in order] if order else list(sources)


def _target(sources: list[Path], options: dict, suffix: str, tag: str) -> Path:
    """The name typed in the Order and name window, or the automatic one."""
    name = options.get("name")
    return out.named_path(sources[0], name, suffix) if name else out.combined_path(sources, suffix, tag)


def _combine(suffix: str):
    def combine(sources: list[Path], options: dict, progress: Progress) -> JobResult:
        from ..services.image_tools import images_to_docx, images_to_pdf

        target = _target(sources, options, suffix, "Combined")
        images = _ordered(sources, options)
        (images_to_pdf if suffix == ".pdf" else images_to_docx)(images, target)
        return JobResult([target], f"Combined {len(images)} images into {target.name}")

    return combine


def _merge(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    from ..services.pdf_tools import merge_pdfs

    target = _target(sources, options, ".pdf", "Merged")
    pdfs = _ordered(sources, options)
    merge_pdfs(pdfs, target)
    return JobResult([target], f"Merged {len(pdfs)} PDFs into {target.name}")


def _split(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    from ..services.pdf_tools import split_pdf

    chunk = max(1, int(options.get("chunk", 1)))
    outputs = _each(sources, progress, lambda source, step: split_pdf(source, out.output_dir(source, "Split"), chunk))
    return JobResult(outputs, f"Split into {len(outputs)} files")


def _lock(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    from ..services.pdf_tools import lock_pdf

    def work(source: Path, step: Progress) -> list[Path]:
        target = out.output_path(source, ".pdf", "Locked")
        lock_pdf(source, target, options["password"])
        return [target]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, _summary("Locked", outputs))


def _unlock(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    from ..services.pdf_tools import unlock_pdf

    def work(source: Path, step: Progress) -> list[Path]:
        target = out.output_path(source, ".pdf", "Unlocked")
        try:
            unlock_pdf(source, target, options["password"])
        except ValueError as exc:
            target.unlink(missing_ok=True)
            raise JobError("That password is not right") from exc
        return [target]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, _summary("Unlocked", outputs))


def _watermark(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    from ..services.pdf_edit import watermark

    def work(source: Path, step: Progress) -> list[Path]:
        target = out.output_path(source, ".pdf", "Watermarked")
        watermark(source, target, options["text"], float(options.get("opacity", 0.15)))
        return [target]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, _summary("Saved", outputs))


def _remove_bg(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    from ..services.background_tools import remove_background

    def work(source: Path, step: Progress) -> list[Path]:
        target = out.output_path(source, ".png", "No Background")
        remove_background(_readable_image(source), target)
        return [target]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, _summary("Saved", outputs))


def _new_bg(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """Cut out the subject and put it on a solid colour (the CLI's change-bg)."""
    from ..services.background_tools import change_background

    def work(source: Path, step: Progress) -> list[Path]:
        suffix = source.suffix.lower() if source.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp"} else ".png"
        target = out.output_path(source, suffix, "New Background")
        change_background(_readable_image(source), target, options["color"])
        return [target]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, _summary("Saved", outputs))


def _readable_image(source: Path) -> Path:
    """rembg reads the common formats only; hand it a PNG copy of anything else."""
    if source.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}:
        return source
    import tempfile

    from ..services.image_edit import convert_file

    temp = Path(tempfile.mkdtemp(prefix="filex-")) / f"{source.stem}.png"
    convert_file(source, temp)
    return temp


def _mute(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    def work(source: Path, step: Progress) -> list[Path]:
        target = out.output_path(source, source.suffix, "Muted")
        ffmpeg(source, target, ["-c:v", "copy", "-an"], step)
        return [target]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, _summary("Saved", outputs))


def _extract(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    from ..services.archive_tools import extract_zip

    def work(source: Path, step: Progress) -> list[Path]:
        folder = out.unique((out.output_folder or source.parent) / source.stem)
        try:
            extract_zip(source, folder, on_progress=step)
        except JobError:
            raise
        except ConvertXError as exc:
            raise JobError(str(exc)) from exc
        return [folder]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, f"Extracted into {outputs[0].name}" if len(outputs) == 1 else f"Extracted {len(outputs)} archives")


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _stopper(options: dict):
    """The job's Cancel button as a function to call often: it raises once Cancel is pressed."""
    controls: JobControls | None = options.get("controls")
    return controls.cancel.check if controls else None


def _zip(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """Files and whole folders into one ZIP. A folder keeps its name and its tree."""
    from ..services.archive_tools import create_zip
    from ..services.compression.models import Cancelled, Skipped

    tag = f"+ {len(sources) - 1} more" if len(sources) > 1 else ""
    if options.get("name"):
        target = out.named_path(sources[0], options["name"], ".zip")
    else:
        target = out.combined_path(sources, ".zip", tag) if tag else out.output_path(sources[0], ".zip")
    try:
        summary = create_zip(sources, target, on_progress=progress, check=_stopper(options))
    except (Cancelled, Skipped):
        return JobResult([], "Cancelled: no ZIP was made.")
    return JobResult([target], f"Packed {_plural(summary.files, 'file')} into {target.name} "
                               f"({human_size(summary.original_bytes)} → {human_size(summary.size)})")


def _zip_each(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """One ZIP per folder (or file), each beside what it packs."""
    from ..services.archive_tools import create_zip
    from ..services.compression.models import Cancelled, Skipped

    check = _stopper(options)
    outputs: list[Path] = []
    packed = 0
    try:
        for number, source in enumerate(sources):
            def step(done: int, of: int, number: int = number) -> None:
                progress(number * 1000 + (done * 1000 // of if of else 0), len(sources) * 1000)

            target = out.output_path(source, ".zip")
            packed += create_zip([source], target, on_progress=step, check=check).files
            outputs.append(target)
    except (Cancelled, Skipped):
        made = f"{_plural(len(outputs), 'ZIP')} made before that." if outputs else "No ZIP was made."
        return JobResult(outputs, f"Cancelled. {made}")
    return JobResult(outputs, f"Packed {_plural(packed, 'file')} into {_plural(len(outputs), 'ZIP')}")


def _inside(folder: Path, suffixes: set[str]) -> list[Path]:
    """The files directly inside ``folder`` with one of ``suffixes``, in natural name order."""
    from ..services.magick_tools import _natural

    try:
        found = [path for path in folder.iterdir() if path.suffix.lower() in suffixes and path.is_file()]
    except OSError as exc:
        raise JobError(f"Couldn't read the folder {folder.name}: {exc.strerror or exc}") from exc
    return sorted(found, key=_natural)


def _folder_pdf(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """Every image directly inside a folder as one PDF, named after the folder."""
    from ..services.image_edit import READ_SUFFIXES, heif_supported
    from ..services.image_tools import images_to_pdf

    heif_supported()  # lets Pillow open HEIC, when the plugin is there
    outputs: list[Path] = []
    pages = 0
    chosen = len(sources) == 1 and options.get("order") is not None  # one folder, ordered and named
    for number, source in enumerate(sources):
        images = _ordered([], options) if chosen else _inside(source, READ_SUFFIXES)
        if images:
            target = out.named_path(source, options["name"], ".pdf") if chosen and options.get("name")                 else out.output_path(source, ".pdf")
            images_to_pdf(images, target)
            outputs.append(target)
            pages += len(images)
        progress(number + 1, len(sources))
    if not outputs:
        raise JobError("There are no images directly inside " + ("these folders" if len(sources) > 1 else "this folder"))
    where = outputs[0].name if len(outputs) == 1 else _plural(len(outputs), "PDF")
    return JobResult(outputs, f"Put {_plural(pages, 'image')} into {where}")


def _folder_merge(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """The PDFs directly inside a folder merged into one, in name order."""
    from ..services.pdf_tools import merge_pdfs

    outputs: list[Path] = []
    merged = 0
    chosen = len(sources) == 1 and options.get("order") is not None  # one folder, ordered and named
    for number, source in enumerate(sources):
        pdfs = _ordered([], options) if chosen else _inside(source, {".pdf"})
        if len(pdfs) >= 2:
            target = out.named_path(source, options["name"], ".pdf") if chosen and options.get("name")                 else out.output_path(source, ".pdf", "Merged")
            merge_pdfs(pdfs, target)
            outputs.append(target)
            merged += len(pdfs)
        progress(number + 1, len(sources))
    if not outputs:
        raise JobError("Merging needs at least two PDFs directly inside the folder")
    where = outputs[0].name if len(outputs) == 1 else _plural(len(outputs), "PDF")
    return JobResult(outputs, f"Merged {_plural(merged, 'PDF')} into {where}")


# --- ImageMagick ----------------------------------------------------------------------


def _magick(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """The effects chosen in the Magick dialog, applied to each image."""
    from ..services import magick_tools

    steps = magick_tools.steps_from(options.get("steps") or [])

    def work(source: Path, step: Progress) -> list[Path]:
        target = out.output_path(source, magick_tools.output_suffix(source, steps), "Magick")
        magick_tools.apply_effects(source, target, steps, on_progress=step)
        return [target]

    outputs = _each(sources, progress, work)
    return JobResult(outputs, _summary("Saved", outputs))


def _montage(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """Several images, or the images inside a folder, into a contact sheet, a row, a column
    or an animated GIF."""
    from ..services import magick_tools

    layout = options.get("layout", "grid")
    tag = {"grid": "Sheet", "row": "Row", "column": "Column", "gif": "Animation"}.get(layout, "Sheet")
    suffix = ".gif" if layout == "gif" else options.get("suffix", ".jpg")
    settings = dict(layout=layout, columns=options.get("columns"), size=options.get("size"),
                    gap=int(options.get("gap", 8)), background=options.get("background", "white"),
                    labels=bool(options.get("labels")), delay_ms=int(options.get("delay_ms", 500)))
    if all(source.is_dir() for source in sources):  # one result per folder, beside it
        outputs: list[Path] = []
        count = 0
        for number, source in enumerate(sources):
            def step(done: int, of: int, number: int = number) -> None:
                progress(number * 1000 + (done * 1000 // of if of else 0), len(sources) * 1000)

            if len(magick_tools.collect_images([source])) < 2:
                continue
            target = out.output_path(source, suffix, tag)
            count += magick_tools.combine_images([source], target, on_progress=step, **settings)
            outputs.append(target)
        if not outputs:
            raise JobError("Combining needs at least two images directly inside the folder")
    else:
        target = out.combined_path(sources, suffix, tag)
        count = magick_tools.combine_images(sources, target, on_progress=progress, **settings)
        outputs = [target]
    where = outputs[0].name if len(outputs) == 1 else _plural(len(outputs), "file")
    return JobResult(outputs, f"Combined {_plural(count, 'image')} into {where}")


# --- upscaling -------------------------------------------------------------------------


def _upscale(sources: list[Path], options: dict, progress: Progress) -> JobResult:
    """Photos and videos made bigger and sharper, each saved beside it as ``<name> Upscaled``."""
    from ..services import upscale as up
    from ..services.compression.models import Cancelled, Skipped

    settings = up.UpscaleSettings.from_dict(options.get("settings"))
    controls: JobControls | None = options.get("controls")
    check = controls.cancel.check if controls else None
    status = controls.status if controls else (lambda text: None)
    outputs: list[Path] = []
    lines: list[str] = []
    total = len(sources)
    for number, source in enumerate(sources):
        if controls:
            controls.cancel.next_file()
        prefix = f"{number + 1} of {total} · {source.name}" if total > 1 else source.name

        def step(done: int, of: int, number: int = number) -> None:
            progress(number * 1000 + (done * 1000 // of if of else 0), total * 1000)

        target = out.output_path(source, up.output_suffix(source), "Upscaled")
        try:
            result = up.upscale(source, target, settings, step, lambda text, p=prefix: status(f"{p} · {text}"), check)
        except Skipped:
            lines.append(f"{source.name}: skipped")
            continue
        except Cancelled:
            done = f" {len(outputs)} finished before that." if outputs else ""
            return JobResult(outputs, f"Cancelled.{done}")
        except ConvertXError as exc:
            if total == 1:
                raise JobError(str(exc)) from exc
            lines.append(f"{source.name}: {exc}")
            continue
        outputs.append(result.output)
        lines.append(result.message)
        progress((number + 1) * 1000, total * 1000)
    if total == 1:
        return JobResult(outputs, lines[0] if lines else "Nothing was upscaled")
    return JobResult(outputs, f"Upscaled {len(outputs)} of {total} files" + "".join(
        "\n" + line for line in lines))


_HANDLERS: dict[str, Callable[[list[Path], dict, Progress], JobResult]] = {
    "compress": _compress,
    "combine:pdf": _combine(".pdf"),
    "combine:docx": _combine(".docx"),
    "merge": _merge,
    "split": _split,
    "lock": _lock,
    "unlock": _unlock,
    "watermark": _watermark,
    "removebg": _remove_bg,
    "newbg": _new_bg,
    "mute": _mute,
    "extract": _extract,
    "zip": _zip,
    "zip:each": _zip_each,
    "folder:pdf": _folder_pdf,
    "folder:merge": _folder_merge,
    "magick": _magick,
    "montage": _montage,
    "upscale": _upscale,
}

# Jobs that can run long and stop cleanly: the card gets a Cancel button for these.
CANCELLABLE = {"compress", "zip", "zip:each", "upscale"}
