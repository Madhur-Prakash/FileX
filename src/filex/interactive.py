"""Interactive CLI for FileX with rich output."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from InquirerPy.base.control import Choice
from InquirerPy.inquirer import checkbox, select, secret, filepath, text
from rich.console import Console
from rich.panel import Panel
from tqdm import tqdm

from .discovery import discover_input
from .exceptions import ConvertXError
from .operations import _fmt_size, run_operation
from .services.background_tools import parse_color
from .services.favicon_tools import DEFAULT_SIZES

console = Console()

# Reduce prompt_toolkit's ESC latency.
# In pt 3.0.x, timeoutlen (default 1.0 s) and ttimeoutlen (default 0.5 s)
# are plain instance attributes set inside Application.__init__, so we wrap
# __init__ and overwrite them immediately after the original runs.
try:
    import functools
    from prompt_toolkit.application import Application as _PTApp

    _orig_app_init = _PTApp.__init__

    @functools.wraps(_orig_app_init)
    def _fast_esc_init(self, *args, **kwargs):
        _orig_app_init(self, *args, **kwargs)
        self.timeoutlen = 0.025
        self.ttimeoutlen = 0.025

    _PTApp.__init__ = _fast_esc_init
except Exception:
    pass


def _filepath_input(message: str, default: str = "", only_directories: bool = False) -> str:
    """filepath() wrapper: re-prompts when a directory is selected instead of submitting it.

    The default is set WITHOUT a trailing separator so InquirerPy's autocomplete
    fires as soon as the user types '\\' - no backspace required.
    """
    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    current = default
    nav = False
    while True:
        if nav:
            display_msg = f"Inside '{Path(current).name}' - type \\ to browse files:"
        else:
            display_msg = message
        try:
            result = filepath(
                message=display_msg,
                default=current,
                only_directories=only_directories,
                keybindings=_ESC,
            ).execute()
        except KeyboardInterrupt:
            raise _GoBack
        if not result:
            return ""
        stripped = result.rstrip("/\\")
        if not only_directories and Path(result).is_dir() and stripped != current.rstrip("/\\"):
            current = stripped
            nav = True
            continue
        return result


class _GoBack(Exception):
    """Raised by any handler to abort and return to the main menu."""


def _collect_filepaths(noun: str) -> list[str]:
    """Prompt for multiple file paths one at a time. Empty input finishes collection; ESC goes back."""
    files: list[str] = []
    while True:
        count = len(files)
        if count == 0:
            msg = f"Enter {noun} #1:"
        else:
            msg = f"Enter {noun} #{count + 1} (or leave blank to finish):"
        f = _filepath_input(msg)
        if not f:
            break
        files.append(f)
    return files


def _optional_int_input(message: str, default: int = 1) -> int:
    """Prompt for a positive integer, falling back to default when left blank."""
    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    while True:
        try:
            value = text(message=message, keybindings=_ESC).execute().strip()
        except KeyboardInterrupt:
            raise _GoBack

        if not value:
            return default

        try:
            number = int(value)
        except ValueError:
            console.print("[red]Please enter a whole number or leave it blank.[/red]")
            continue

        if number < 1:
            console.print("[red]Pages per file must be at least 1.[/red]")
            continue

        return number


def _run(args: SimpleNamespace, status: str):
    bar = tqdm(
        total=100,
        desc=status,
        unit="%",
        bar_format="{desc} {percentage:3.0f}%|{bar:30}| [{elapsed}]",
        colour="cyan",
        leave=False,
    )
    last: list[int] = [0]

    def on_progress(completed: int, total: int) -> None:
        if total > 0:
            pct = min(100, round(completed * 100 / total))
            if pct < last[0]:  # new compression attempt started - reset bar
                bar.reset()
                last[0] = 0
            bar.update(pct - last[0])
            last[0] = pct

    try:
        result = run_operation(args, on_progress=on_progress)
        bar.update(100 - last[0])
        return result
    finally:
        bar.close()


def interactive_mode() -> int:
    """Launch an interactive CLI with main menu."""
    operations = [
        ("[*] Convert Format",   "convert",      "Convert between file formats"),
        ("[*] Merge PDFs",       "merge",         "Combine multiple PDF files into one"),
        ("[*] Split PDF",        "split",         "Split a PDF into pages or chunks"),
        ("[*] Compress File",    "compress",      "Reduce size of PDF, image, DOCX, video, or ZIP"),
        ("[*] Image to PDF",     "image-to-pdf",  "Put images, or a folder's, into one PDF"),
        ("[*] PDF to Image",     "pdf-to-image",  "Every PDF page as a PNG or JPG"),
        ("[*] Convert Image Format", "img-convert", "JPG, PNG, WEBP, HEIC, AVIF, ICO and more, or rasterize SVG"),
        ("[*] Remove Background", "remove-bg",    "Remove the background from a photo"),
        ("[*] Change Background Color", "change-bg", "Replace a photo's background with a solid color"),
        ("[*] Generate Favicon", "favicon", "Create a multi-resolution .ico from any image"),
        ("[*] Upscale Photo or Video", "upscale", "Bigger and sharper, up to 4K: AI (Real-ESRGAN) or standard"),
        ("[*] Image Effects",    "magick",        "Blur, sepia, sketch, border and more (ImageMagick)"),
        ("[*] Combine Images",   "montage",       "Contact sheet, row, column or GIF (ImageMagick)"),
        ("[*] Zip Files or Folders", "zip",       "Pack files and whole folders into one .zip"),
        ("[*] Unzip Archive",    "unzip",         "Unpack a .zip into a folder"),
        ("[*] Excel to PDF",     "excel-to-pdf",  "Convert Excel workbooks to PDF"),
        ("[*] Edit PDF Text",    "pdf-edit",      "Fix text inside a PDF, in its own font and place"),
        ("[*] Word to PDF",      "word-to-pdf",   "Convert Word documents to PDF"),
        ("[*] PowerPoint to PDF", "ppt-to-pdf",   "Convert PPTX, PPT or ODP presentations to PDF"),
        ("[*] PowerPoint to Images", "ppt-to-image", "Save every slide as a PNG or JPG"),
        ("[*] Lock PDF",         "lock",          "Encrypt PDF with password"),
        ("[*] Unlock PDF",       "unlock",        "Decrypt password-protected PDF"),
        ("[*] OCR/Extract Text", "ocr",           "Extract text from images or PDFs"),
        ("[*] Images to Word",   "image-to-docx", "Put images into one Word document"),
        ("[*] Organize PDF Pages", "pages",       "Reorder, rotate, delete or extract pages"),
        ("[*] Watermark PDF",    "watermark",     "Stamp text diagonally across every page"),
        ("[*] Redact",           "redact",        "Hide areas of an image, or remove them from a PDF"),
        ("[*] Metadata",         "metadata",      "See or remove EXIF, or edit a PDF's properties"),
        ("[*] Crop Image",       "crop",          "To a box or an aspect ratio"),
        ("[*] Edit Image",       "edit",          "Rotate, flip, black and white, brightness, resize..."),
        ("[*] Annotate Image",   "annotate",      "Arrows, boxes, highlights and text"),
        ("[*] Frame on a Background", "add-bg",   "Gradient, colour or picture, with corners and a shadow"),
        ("[*] Mute Video",       "mute",          "Remove the sound from a video"),
        ("[x] Exit",             "exit",          "Quit FileX"),
    ]
    choices = [f"{op[0]:30} {op[2]}" for op in operations]

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}

    while True:
        console.print()
        console.print("[bold yellow]  Esc to exit[/bold yellow]")
        try:
            selected = select(
                message="Select an operation:",
                choices=choices,
                border=True,
                keybindings=_ESC,
            ).execute()
        except KeyboardInterrupt:
            console.print("[bold cyan]Goodbye![/bold cyan]")
            return 0

        selected_op = next((op[1] for op in operations if op[0] in selected), None)

        if selected_op == "exit" or selected_op is None:
            console.print("[bold cyan]Goodbye![/bold cyan]")
            return 0

        console.print()
        try:
            return _handle_operation(selected_op)  # task done → exit
        except _GoBack:
            console.print("[yellow]↩  Back to menu[/yellow]")
            continue  # ESC pressed → show menu again


def _handle_operation(operation: str) -> int:
    """Route to the appropriate operation handler."""
    handlers = {
        "convert": _convert_interactive,
        "merge": _merge_interactive,
        "split": _split_interactive,
        "compress": _compress_interactive,
        "image-to-pdf": _image_to_pdf_interactive,
        "pdf-to-image": _pdf_to_image_interactive,
        "img-convert": _img_convert_interactive,
        "remove-bg": _remove_bg_interactive,
        "change-bg": _change_bg_interactive,
        "favicon": _favicon_interactive,
        "upscale": _upscale_interactive,
        "magick": _magick_interactive,
        "montage": _montage_interactive,
        "zip": _zip_interactive,
        "unzip": _unzip_interactive,
        "excel-to-pdf": _excel_to_pdf_interactive,
        "word-to-pdf": _word_to_pdf_interactive,
        "pdf-edit": _pdf_edit_interactive,
        "ppt-to-pdf": _ppt_to_pdf_interactive,
        "ppt-to-image": _ppt_to_image_interactive,
        "lock": _lock_interactive,
        "unlock": _unlock_interactive,
        "ocr": _ocr_interactive,
        "image-to-docx": _image_to_docx_interactive,
        "pages": _pages_interactive,
        "watermark": _watermark_interactive,
        "redact": _redact_interactive,
        "metadata": _metadata_interactive,
        "crop": _crop_interactive,
        "edit": _edit_interactive,
        "annotate": _annotate_interactive,
        "add-bg": _add_bg_interactive,
        "mute": _mute_interactive,
    }

    handler = handlers.get(operation)
    if handler:
        console.print("[bold yellow]  Press Esc at any prompt to go back to the menu[/bold yellow]")
        try:
            return handler()
        except _GoBack:
            raise  # propagate up to interactive_mode to loop back
        except Exception as exc:
            console.print(f"[red]Error: {exc}[/red]")
            return 1
    else:
        console.print(f"[red]Unknown operation: {operation}[/red]")
        return 1


_CONVERT_SUMMARY = """\
  [bold green]PDF[/bold green]          →  [bold #eb8034]DOCX, TXT, JPG or PNG (one per page)[/bold #eb8034]
  [bold green]Image[/bold green]        →  [bold #eb8034]PNG · JPG · WEBP · HEIC · AVIF · TIFF · BMP · ICO, PDF, DOCX, TXT (OCR)[/bold #eb8034]
  [bold green]SVG[/bold green]          →  [bold #eb8034]PNG · JPG · WEBP · ICO, PDF[/bold #eb8034]
  [bold green]Word[/bold green]         →  [bold #eb8034]PDF, TXT (DOCX)[/bold #eb8034]     [bold green]Excel[/bold green] →  [bold #eb8034]PDF[/bold #eb8034]
  [bold green]PowerPoint[/bold green]   →  [bold #eb8034]PDF, JPG or PNG (one per slide)[/bold #eb8034]
  [bold green]Video[/bold green]        →  [bold #eb8034]MP4 · GIF · MP3[/bold #eb8034]      [bold green]Audio[/bold green] →  [bold #eb8034]MP3 · WAV · M4A · OGG[/bold #eb8034]
  [bold green]Text[/bold green]         →  [bold #eb8034]PDF · DOCX[/bold #eb8034]  (TXT, MD, CSV, LOG)"""


def _convert_interactive() -> int:
    """Convert a file to another format: the formats the desktop app offers for it."""
    from .services.kinds import KIND_NAMES, file_kind, targets_for

    console.print(Panel(f"[bold]Convert Format[/bold]\n\n{_CONVERT_SUMMARY}"))
    file_path = _filepath_input("Enter file path to convert:")
    if not file_path:
        return 1
    source = Path(file_path).expanduser().resolve()
    if not source.is_file():
        console.print(f"[red]File not found: {source}[/red]")
        return 1
    kind = file_kind(source)
    targets = targets_for(source)
    if not targets:
        console.print(f"[red]FileX can't convert {source.suffix or source.name} files[/red]")
        return 1
    console.print(f"[green][OK][/green] Detected: [cyan]{source.name}[/cyan] ([yellow]{KIND_NAMES.get(kind, kind)}[/yellow])")

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    try:
        suffix = select(message="Convert to:", choices=[t.lstrip(".").upper() for t in targets],
                        keybindings=_ESC).execute()
    except KeyboardInterrupt:
        raise _GoBack
    suffix = "." + suffix.lower()

    if kind in ("pdf", "presentation") and suffix in (".jpg", ".png"):
        slides = kind == "presentation"
        default_dir = str(Path.cwd() / f"{source.stem}_{'slides' if slides else 'images'}")
        output_dir = _filepath_input("Output directory:", default=default_dir, only_directories=True)
        command = "ppt-to-image" if slides else "pdf-to-image"
        args = SimpleNamespace(command=command, input=str(source), output_dir=output_dir or default_dir,
                               format=suffix.lstrip("."), dpi=None, verbose=False)
        result = _run(args, "Rendering slides to images…" if slides else "Rendering pages to images…")
        console.print()
        console.print(Panel(f"[bold green]Rendering Complete: {len(result.output_paths)} images[/bold green]"))
        for path in result.output_paths:
            console.print(f"  [cyan]>[/cyan] {path}")
        return 0

    output_default = source.parent / f"{source.stem}{suffix}"
    output_path = _filepath_input("Output file path:", default=str(output_default))
    args = SimpleNamespace(command="convert", input=str(source), output=output_path or str(output_default),
                           to=suffix, verbose=False)
    result = _run(args, f"Converting to {suffix.lstrip('.').upper()}…")
    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    for path in result.output_paths:
        console.print(f"  [cyan]>[/cyan] {path}")
    return 0


def _ask_order(files: list[str], suffixes: set[str], noun: str) -> tuple[str, bool]:
    """How to order the files before combining them, with the resulting order shown."""
    from .operations import _expand_folders
    from .services.ordering import order_paths

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    orders = [("As entered (a folder's files in name order)", ("given", False)),
              ("By name (2 before 10)", ("name", False)),
              ("By date modified, oldest first", ("date", False)),
              ("By date modified, newest first", ("date", True)),
              ("By size, smallest first", ("size", False))]
    try:
        sort, reverse = dict(orders)[select(message="Order:", choices=[name for name, _ in orders],
                                            keybindings=_ESC).execute()]
    except KeyboardInterrupt:
        raise _GoBack
    try:
        paths, _first = _expand_folders(files, suffixes, noun)
    except ConvertXError:
        return sort, reverse  # the run reports it
    ordered = order_paths(paths, sort, reverse)
    console.print("  [bold]They go in this order:[/bold]")
    for number, path in enumerate(ordered[:12], 1):
        console.print(f"   {number:>2}. {path.name}")
    if len(ordered) > 12:
        console.print(f"   … and {len(ordered) - 12} more")
    return sort, reverse


def _merge_interactive() -> int:
    """Merge multiple PDF files."""
    console.print(Panel(
        "[bold]Merge PDFs[/bold]\n\n"
        "  Enter PDF files one at a time, or a folder to merge every PDF inside it.\n"
        "  To choose a folder, select it and press Enter again."
    ))

    files = _collect_filepaths("PDF file or folder")
    if len(files) < 2 and not (files and Path(files[0]).is_dir()):
        console.print("[red]At least 2 PDF files, or a folder of PDFs, are required to merge[/red]")
        return 1

    sort, reverse = _ask_order(files, {".pdf"}, "PDFs")
    output_path = _filepath_input("Output PDF path (this names the new file):", default=str(Path.cwd() / "merged.pdf"))
    args = SimpleNamespace(command="merge", inputs=files, output=output_path or str(Path.cwd() / "merged.pdf"),
                           sort=sort, reverse=reverse, verbose=False)
    result = _run(args, f"Merging {len(files)} PDFs…")

    console.print()
    console.print(Panel("[bold green]Merge Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _split_interactive() -> int:
    """Split a PDF into pages or page chunks."""
    console.print(Panel("[bold]Split PDF[/bold]"))

    file_path = _filepath_input("Enter PDF file path:")
    if not file_path:
        return 1

    default_dir = str(Path.cwd() / f"{Path(file_path).stem}_split")
    pages_per_file = _optional_int_input("Pages per file (leave blank for per page splits):", default=1)
    output_dir = _filepath_input("Output directory:", default=default_dir, only_directories=True)

    args = SimpleNamespace(
        command="split",
        input=file_path,
        output_dir=output_dir or default_dir,
        chunk=pages_per_file,
        verbose=False,
    )
    result = _run(args, "Splitting PDF into pages…")

    console.print()
    if pages_per_file == 1:
        summary = f"Split Complete: {len(result.output_paths)} pages"
    else:
        summary = f"Split Complete: {len(result.output_paths)} files ({pages_per_file} pages each)"
    console.print(Panel(f"[bold green]{summary}[/bold green]"))
    return 0


# The desktop app's Compress modes, in the same order (keep the three in sync: the app's
# dialog, `filex compress` and this menu).
_COMPRESS_MODES = [
    ("Balanced (recommended) - much smaller, with no loss you'd notice", "balanced"),
    ("Maximum compression    - the smallest files; some fine detail may go", "maximum"),
    ("High quality           - nearly every detail kept; saves less", "high"),
    ("Lossless               - nothing is lost", "lossless"),
    ("Custom quality         - your own number, 10 to 100", "custom"),
    ("Fit under a size       - the best quality that fits, in MB", "target"),
]
_IMAGE_FORMATS = [
    ("Automatic (recommended) - keeps the format, except BMP", None),
    ("Same as the original", "original"), ("JPEG", "jpeg"), ("WebP", "webp"), ("AVIF", "avif"),
    ("JPEG XL", "jxl"), ("PNG", "png"),
]
_VIDEO_CODECS = [
    ("Automatic (recommended) - keeps the source's codec", None),
    ("Keep original (no re-encoding)", "copy"), ("H.264", "h264"), ("H.265 / HEVC", "hevc"), ("AV1", "av1"),
    ("VP9", "vp9"),
]


def _ask_number(message: str, kind: type, low: float, high: float, esc: dict):
    """A number from ``low`` to ``high``; None when Esc is pressed."""
    while True:
        try:
            raw = text(message=message, keybindings=esc).execute()
        except KeyboardInterrupt:
            return None
        try:
            value = kind(raw.strip())
        except ValueError:
            console.print(f"[red]Please enter a number from {low:g} to {high:g}.[/red]")
            continue
        if low <= value <= high:
            return value
        console.print(f"[red]Please enter a number from {low:g} to {high:g}.[/red]")


def _compress_interactive() -> int:
    """Compress a PDF, image, DOCX, video, or ZIP archive, with the desktop app's modes."""
    from .services.compression.engine import kind_of

    console.print(Panel("[bold]Compress File[/bold]"))

    file_path = _filepath_input("Enter PDF, image, DOCX, video, or ZIP path:")
    if not file_path:
        return 1

    file_size = Path(file_path).stat().st_size
    console.print(f"  [bold cyan]Original size: [bold]{_fmt_size(file_size)}[/bold][/bold cyan]")

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    kind = kind_of(Path(file_path))

    while True:
        mode, quality, target_size_mb = None, 85, None
        try:
            label = select(
                message="How should it be compressed?",
                choices=[label for label, _ in _COMPRESS_MODES],
                keybindings=_ESC,
            ).execute()
        except KeyboardInterrupt:
            raise _GoBack
        chosen = dict(_COMPRESS_MODES)[label]

        if chosen == "custom":
            quality = _ask_number("Quality, 10 (smallest) to 100 (best):", int, 10, 100, _ESC)
            if quality is None:
                continue  # Esc → re-show the modes
        elif chosen == "target":
            target_size_mb = _ask_number("Fit under how many MB (e.g. 20 or 4.5)?", float, 0.001, 1_000_000, _ESC)
            if target_size_mb is None:
                continue
        else:
            mode = chosen

        # The one Advanced choice per kind that changes what you get; `filex compress`
        # has the rest (see `filex compress --help`).
        image_format = video_codec = None
        try:
            if kind == "image":
                picked = select(message="Output format:", choices=[name for name, _ in _IMAGE_FORMATS],
                                keybindings=_ESC).execute()
                image_format = dict(_IMAGE_FORMATS)[picked]
            elif kind == "video":
                picked = select(message="Video codec:", choices=[name for name, _ in _VIDEO_CODECS],
                                keybindings=_ESC).execute()
                video_codec = dict(_VIDEO_CODECS)[picked]
        except KeyboardInterrupt:
            continue
        break

    stem = Path(file_path).stem
    suffix = Path(file_path).suffix
    default_out = str(Path(file_path).parent / f"{stem}_compressed{suffix}")
    output_path = _filepath_input("Output path:", default=default_out)

    args = SimpleNamespace(
        command="compress",
        input=file_path,
        output=output_path or default_out,
        quality=quality,
        mode=mode,
        target_size_mb=target_size_mb,
        image_format=image_format,
        video_codec=video_codec,
        verbose=False,
    )
    status = f"Compressing to {target_size_mb} MB…" if target_size_mb else "Compressing…"
    result = _run(args, status)

    console.print()
    console.print(Panel(f"[bold green]Compression Complete[/bold green]\n{result.message}"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _image_to_pdf_interactive() -> int:
    """Convert images to PDF."""
    console.print(Panel(
        "[bold]Images to PDF[/bold]\n\n"
        "  Enter image files one at a time, or a folder to use every image inside it.\n"
        "  To choose a folder, select it and press Enter again."
    ))

    files = _collect_filepaths("image file or folder")
    if not files:
        console.print("[red]At least one image file or folder is required[/red]")
        return 1

    from .services.image_edit import READ_SUFFIXES

    sort, reverse = _ask_order(files, READ_SUFFIXES, "images") if len(files) > 1 or Path(files[0]).is_dir()         else ("given", False)
    output_path = _filepath_input("Output PDF path (this names the new file):", default=str(Path.cwd() / "images.pdf"))
    args = SimpleNamespace(command="image-to-pdf", inputs=files, output=output_path or str(Path.cwd() / "images.pdf"),
                           sort=sort, reverse=reverse, verbose=False)
    result = _run(args, f"Converting {len(files)} image(s) to PDF…")

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _pdf_to_image_interactive() -> int:
    """Convert PDF to images."""
    console.print(Panel("[bold]PDF to Images[/bold]"))

    file_path = _filepath_input("Enter PDF file path:")
    if not file_path:
        return 1

    try:
        image_format = select(message="Image format:", choices=["png", "jpg"],
                              keybindings={"interrupt": [{"key": "c-c"}, {"key": "escape"}]}).execute()
    except KeyboardInterrupt:
        raise _GoBack
    default_dir = str(Path.cwd() / f"{Path(file_path).stem}_images")
    output_dir = _filepath_input("Output directory:", default=default_dir, only_directories=True)

    args = SimpleNamespace(command="pdf-to-image", input=file_path, output_dir=output_dir or default_dir,
                           format=image_format, verbose=False)
    result = _run(args, "Rendering PDF pages to images…")

    console.print()
    console.print(Panel(f"[bold green]Rendering Complete: {len(result.output_paths)} images[/bold green]"))
    return 0


def _img_convert_interactive() -> int:
    """Convert between image formats, or rasterize an SVG."""
    console.print(Panel(
        "[bold]Convert Image Format[/bold]\n\n"
        "  Accepts either:\n"
        "  • An image (JPG, PNG, WEBP, HEIC, AVIF, BMP, TIFF, GIF, ICO)  →  any other of those formats\n"
        "  • An SVG file  →  rasterized into any of them"
    ))

    file_path = _filepath_input("Enter image or SVG path:")
    if not file_path:
        return 1

    source_ext = Path(file_path).suffix.lower().lstrip(".")
    is_svg = source_ext == "svg"

    target_choices = [ext for ext in ("jpg", "png", "webp", "heic", "avif", "bmp", "tiff", "gif", "ico")
                      if ext != source_ext and not (ext == "jpg" and source_ext == "jpeg")]
    try:
        target_ext = select(message="Convert to format:", choices=target_choices).execute()
    except KeyboardInterrupt:
        raise _GoBack

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_converted.{target_ext}")
    output_path = _filepath_input("Output image path:", default=default_out)
    out = output_path or default_out

    scale = 2.0
    if is_svg:
        _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
        try:
            raw_scale = text(message="SVG render scale (blank for default 2.0):", keybindings=_ESC).execute().strip()
        except KeyboardInterrupt:
            raise _GoBack
        if raw_scale:
            try:
                scale = float(raw_scale)
            except ValueError:
                console.print("[yellow]Invalid scale, using default 2.0[/yellow]")

    args = SimpleNamespace(command="img-convert", input=file_path, output=out, scale=scale, verbose=False)
    result = _run(args, "Converting image…")

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _remove_bg_interactive() -> int:
    """Remove the background from a photo."""
    console.print(Panel(
        "[bold]Remove Background[/bold]\n\n"
        "  Accepts a JPG, PNG, WEBP, BMP, or TIFF photo.\n"
        "  Output must be a transparent format: PNG, WEBP, or TIFF."
    ))

    file_path = _filepath_input("Enter photo path:")
    if not file_path:
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_nobg.png")
    output_path = _filepath_input("Output image path:", default=default_out)
    out = output_path or default_out

    args = SimpleNamespace(command="remove-bg", input=file_path, output=out, verbose=False)
    result = _run(args, "Removing background…")

    console.print()
    console.print(Panel("[bold green]Background Removed[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


_SOLID_COLORS = [
    ("White", "white"), ("Black", "black"), ("Red", "red"), ("Green", "green"),
    ("Blue", "blue"), ("Yellow", "yellow"), ("Cyan", "cyan"), ("Magenta", "magenta"),
    ("Gray", "gray"), ("Orange", "orange"), ("Purple", "purple"), ("Pink", "pink"),
    ("Brown", "brown"),
]


def _change_bg_interactive() -> int:
    """Replace a photo's background with a solid color."""
    console.print(Panel(
        "[bold]Change Background Color[/bold]\n\n"
        "  Accepts a JPG, PNG, WEBP, BMP, or TIFF photo.\n"
        "  Pick a solid color, or enter your own hex code."
    ))

    file_path = _filepath_input("Enter photo path:")
    if not file_path:
        return 1

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    color_choices = [label for label, _ in _SOLID_COLORS] + ["Custom (hex code or name)"]
    try:
        color_label = select(message="Background color:", choices=color_choices, keybindings=_ESC).execute()
    except KeyboardInterrupt:
        raise _GoBack

    if color_label == "Custom (hex code or name)":
        while True:
            try:
                raw_color = text(message="Enter color name or hex code (e.g. #ff5733):", keybindings=_ESC).execute()
            except KeyboardInterrupt:
                raise _GoBack
            raw_color = raw_color.strip()
            try:
                parse_color(raw_color)
            except ConvertXError:
                console.print("[red]Unrecognized color - try a name like 'red' or a hex code like #ff5733[/red]")
                continue
            color = raw_color
            break
    else:
        color = next(value for label, value in _SOLID_COLORS if label == color_label)

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_bg.png")
    output_path = _filepath_input("Output image path:", default=default_out)
    out = output_path or default_out

    args = SimpleNamespace(command="change-bg", input=file_path, output=out, color=color, verbose=False)
    result = _run(args, f"Changing background to {color}…")

    console.print()
    console.print(Panel("[bold green]Background Changed[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _favicon_interactive() -> int:
    """Generate a multi-resolution .ico favicon from any image via ImageMagick."""
    console.print(Panel(
        "[bold]Generate Favicon[/bold]\n\n"
        "  Accepts a JPG, PNG, WEBP, BMP, TIFF, or SVG image.\n"
        "  Produces a multi-resolution Windows .ico file via ImageMagick."
    ))

    file_path = _filepath_input("Enter image or SVG file path:")
    if not file_path:
        return 1

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    size_choices = [
        Choice(value=size, name=f"{size}×{size}", enabled=size in DEFAULT_SIZES)
        for size in (16, 32, 48, 64, 128, 256, 512)
    ]
    try:
        selected_sizes = checkbox(
            message="Favicon sizes (space to toggle, enter to confirm):",
            choices=size_choices,
            keybindings=_ESC,
        ).execute()
    except KeyboardInterrupt:
        raise _GoBack

    try:
        raw_extra = text(message="Add custom sizes (comma-separated, blank to skip):", keybindings=_ESC).execute().strip()
    except KeyboardInterrupt:
        raise _GoBack

    extra_sizes: list[int] = []
    if raw_extra:
        for part in raw_extra.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                extra_sizes.append(int(part))
            except ValueError:
                console.print(f"[yellow]Ignoring invalid size {part!r}[/yellow]")

    sizes = sorted(set(selected_sizes) | set(extra_sizes)) or list(DEFAULT_SIZES)
    if not selected_sizes and not extra_sizes:
        console.print(f"[yellow]No sizes selected - using default ({', '.join(str(s) for s in DEFAULT_SIZES)})[/yellow]")

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}.ico")
    output_path = _filepath_input("Output .ico path:", default=default_out)
    out = output_path or default_out

    args = SimpleNamespace(command="favicon", input=file_path, output=out, sizes=sizes, verbose=False)
    result = _run(args, "Generating favicon…")

    console.print()
    console.print(Panel(f"[bold green]Favicon Generated[/bold green]\n{result.message}"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _upscale_interactive() -> int:
    """Upscale a photo or video: AI (Real-ESRGAN) or standard, to 1080p by default, 4K at most."""
    from .services import upscale as up

    console.print(Panel(
        "[bold]Upscale Photo or Video[/bold]\n\n"
        "  AI (Real-ESRGAN) rebuilds sharp edges and detail on the graphics card.\n"
        "  Standard is fast, but only makes the picture bigger: it adds no new detail.\n"
        "  Sizes go up to 4K; a size the method can't reach is made as large as it allows."
    ))

    file_path = _filepath_input("Enter photo or video path:")
    if not file_path:
        return 1
    source = Path(file_path)
    kind = up.kind_of(source)
    if kind is None:
        console.print("[red]That isn't a photo or video FileX can upscale[/red]")
        return 1

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    try:
        methods = [("AI (Real-ESRGAN) - sharper, rebuilds detail" if up.ai_available()
                    else "AI (Real-ESRGAN) - not installed", "ai"),
                   ("Standard - fast, no new detail", "standard")]
        if not up.ai_available():
            methods = methods[1:]
        method = dict(methods)[select(message="Method:", choices=[name for name, _ in methods],
                                      keybindings=_ESC).execute()]
        # Only the real choice that matches the file is offered: a photo can't be called a video.
        model = "video" if kind == "video" else "photo"
        if method == "ai":
            if kind == "video":
                models = [("Video - real camera footage; the sharpest, but slow", "video"),
                          ("Anime / art - cartoons, anime, screen recordings; many times faster", "anime")]
            else:
                models = [("Photo - a real photo", "photo"),
                          ("Anime / art - drawings, cartoons, screenshots", "anime")]
            model = dict(models)[select(message="What is it?", choices=[name for name, _ in models],
                                        keybindings=_ESC).execute()]
        sizes = [("1080p (recommended)", "1080p"), ("720p", "720p"), ("1440p", "1440p"), ("4K", "4k"),
                 ("2x", "2x"), ("3x", "3x"), ("4x", "4x")]
        size = dict(sizes)[select(message="Size:", choices=[name for name, _ in sizes], keybindings=_ESC).execute()]
    except KeyboardInterrupt:
        raise _GoBack

    scale, target = up.parse_size(size)
    current = up.image_size(source) if kind == "image" else (up.frame_count(source) or (None, None))[:2]
    if current and current[0]:
        try:
            width, height, _factor, note = up.plan_size(current[0], current[1], up.UpscaleSettings(
                method=method, model=up.ANIME if model == "anime" else up.PHOTO, scale=scale, target=target),
                video=kind == "video")
        except ConvertXError as exc:
            console.print(f"[red]{exc}[/red]")
            return 1
        console.print(f"  [bold cyan]{current[0]} × {current[1]}  →  {width} × {height}[/bold cyan]")
        if note:
            console.print(f"  [yellow]{note}[/yellow]")

    suffix = up.output_suffix(source)
    default_out = str(source.parent / f"{source.stem}_upscaled{suffix}")
    output_path = _filepath_input("Output path:", default=default_out)

    args = SimpleNamespace(command="upscale", input=file_path, output=output_path or default_out, method=method,
                           model=model, to=size if target else None, scale=int(scale) if scale else None, verbose=False)
    result = _run(args, "Upscaling…")

    console.print()
    console.print(Panel(f"[bold green]Upscaled[/bold green]\n{result.message}"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _magick_interactive() -> int:
    """Apply ImageMagick effects to an image: the same catalogue as `filex magick`."""
    from .services import magick_tools

    console.print(Panel(
        "[bold]Image Effects[/bold]\n\n"
        "  Accepts a JPG, PNG, WEBP, BMP, TIFF, GIF, HEIC or AVIF image.\n"
        "  Pick one or more effects; they are applied in the order listed, via ImageMagick."
    ))

    file_path = _filepath_input("Enter image path:")
    if not file_path:
        return 1

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    choices = [
        Choice(value=effect.id, name=f"{effect.label:<26} {effect.hint}")
        for effect in magick_tools.EFFECTS
    ]
    try:
        picked = checkbox(
            message="Effects (space to toggle, enter to confirm):",
            choices=choices,
            keybindings=_ESC,
        ).execute()
    except KeyboardInterrupt:
        raise _GoBack
    if not picked:
        console.print("[red]Pick at least one effect[/red]")
        return 1

    steps: list[tuple[str, str | None]] = []
    for effect_id in picked:
        effect = magick_tools.get_effect(effect_id)
        if not effect.params:
            steps.append((effect_id, None))
            continue
        defaults = ", ".join(f"{param.label.lower()} {param.show(param.default)}" for param in effect.params)
        while True:
            try:
                raw = text(message=f"{effect.label} - {effect.usage().lower()} (blank for {defaults}):",
                           keybindings=_ESC).execute().strip()
            except KeyboardInterrupt:
                raise _GoBack
            try:
                magick_tools.parse_step(effect_id, raw or None)
            except ConvertXError as exc:
                console.print(f"[red]{exc}[/red]")
                continue
            steps.append((effect_id, raw or None))
            break

    parsed = [magick_tools.parse_step(effect_id, value) for effect_id, value in steps]
    suffix = magick_tools.output_suffix(Path(file_path), parsed)
    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_magick{suffix}")
    output_path = _filepath_input("Output image path:", default=default_out)

    args = SimpleNamespace(command="magick", input=file_path, output=output_path or default_out, steps=steps, verbose=False)
    result = _run(args, "Applying effects…")

    console.print()
    console.print(Panel(f"[bold green]Effects Applied[/bold green]\n{result.message}"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


_MONTAGE_LAYOUTS = [
    ("Contact sheet - a grid of thumbnails", "grid"),
    ("Row           - side by side", "row"),
    ("Column        - stacked", "column"),
    ("Animated GIF  - one image per frame", "gif"),
]


def _montage_interactive() -> int:
    """Combine images into a contact sheet, a row, a column or an animated GIF."""
    console.print(Panel(
        "[bold]Combine Images[/bold]\n\n"
        "  Enter image files one at a time, or a folder to use every image inside it.\n"
        "  To choose a folder, select it and press Enter again."
    ))

    files = _collect_filepaths("image file or folder")
    if not files:
        console.print("[red]At least one folder, or two image files, are required[/red]")
        return 1

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    try:
        label = select(message="Combine into:", choices=[name for name, _ in _MONTAGE_LAYOUTS], keybindings=_ESC).execute()
    except KeyboardInterrupt:
        raise _GoBack
    layout = dict(_MONTAGE_LAYOUTS)[label]

    labels, delay = False, 500
    try:
        if layout == "grid":
            labels = select(message="Print each file's name under its thumbnail?", choices=["No", "Yes"],
                            keybindings=_ESC).execute() == "Yes"
        elif layout == "gif":
            seconds = _ask_number("Seconds per frame (e.g. 0.5):", float, 0.01, 60, _ESC)
            if seconds is None:
                raise _GoBack
            delay = round(seconds * 1000)
    except KeyboardInterrupt:
        raise _GoBack

    first = Path(files[0])
    base = first.name if first.is_dir() else first.stem
    default_out = str(first.parent / f"{base}_{layout}{'.gif' if layout == 'gif' else '.jpg'}")
    output_path = _filepath_input("Output path:", default=default_out)

    args = SimpleNamespace(command="montage", inputs=files, output=output_path or default_out, layout=layout,
                           labels=labels, delay=delay, verbose=False)
    result = _run(args, "Combining images…")

    console.print()
    console.print(Panel(f"[bold green]Images Combined[/bold green]\n{result.message}"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _zip_interactive() -> int:
    """Pack files and whole folders into one ZIP."""
    console.print(Panel(
        "[bold]Zip Files or Folders[/bold]\n\n"
        "  Enter files or folders one at a time. A folder is packed with everything inside it.\n"
        "  To choose a folder, select it and press Enter again."
    ))

    items = _collect_filepaths("file or folder")
    if not items:
        console.print("[red]At least one file or folder is required[/red]")
        return 1

    items = [item.rstrip("/\\") for item in items]
    first = Path(items[0])
    each = False
    if len(items) > 1:
        _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
        try:
            each = select(message="How should they be packed?",
                          choices=["One ZIP with everything", "One ZIP for each"], keybindings=_ESC).execute() == "One ZIP for each"
        except KeyboardInterrupt:
            raise _GoBack

    if each:
        default_dir = str(first.parent)
        output_dir = _filepath_input("Folder for the ZIP files:", default=default_dir, only_directories=True)
        args = SimpleNamespace(command="zip", inputs=items, output=output_dir or default_dir, each=True, verbose=False)
    else:
        base = first.name if first.is_dir() else first.stem
        default_out = str(first.parent / f"{base}.zip")
        output_path = _filepath_input("Output ZIP path:", default=default_out)
        args = SimpleNamespace(command="zip", inputs=items, output=output_path or default_out, each=False, verbose=False)
    result = _run(args, "Packing…")

    console.print()
    console.print(Panel(f"[bold green]ZIP Created[/bold green]\n{result.message}"))
    for path in result.output_paths:
        console.print(f"  [cyan]>[/cyan] {path}")
    return 0


def _unzip_interactive() -> int:
    """Unpack a ZIP into a folder."""
    console.print(Panel("[bold]Unzip Archive[/bold]"))

    file_path = _filepath_input("Enter ZIP file path:")
    if not file_path:
        return 1

    default_dir = str(Path(file_path).parent / Path(file_path).stem)
    output_dir = _filepath_input("Folder to unpack into:", default=default_dir, only_directories=True)

    args = SimpleNamespace(command="unzip", input=file_path, output_dir=output_dir or default_dir, verbose=False)
    result = _run(args, "Unpacking…")

    console.print()
    console.print(Panel(f"[bold green]Unzip Complete[/bold green]\n{result.message}"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _excel_to_pdf_interactive() -> int:
    """Convert Excel to PDF."""
    console.print(Panel("[bold]Excel to PDF[/bold]"))

    file_path = _filepath_input("Enter Excel file path:")
    if not file_path:
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}.pdf")
    output_path = _filepath_input("Output PDF path:", default=default_out)

    args = SimpleNamespace(command="excel-to-pdf", input=file_path, output=output_path or default_out, verbose=False)
    result = _run(args, "Converting Excel to PDF…")

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _ppt_to_pdf_interactive() -> int:
    """Convert a PowerPoint presentation to PDF."""
    console.print(Panel(
        "[bold]PowerPoint to PDF[/bold]\n\n"
        "  Accepts PPTX, PPT, PPTM, PPSX, PPS, POTX or ODP.\n"
        "  Uses Microsoft PowerPoint when it is installed, and LibreOffice otherwise."
    ))

    file_path = _filepath_input("Enter presentation path:")
    if not file_path:
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}.pdf")
    output_path = _filepath_input("Output PDF path:", default=default_out)

    args = SimpleNamespace(command="ppt-to-pdf", input=file_path, output=output_path or default_out, verbose=False)
    result = _run(args, "Converting presentation to PDF…")

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _ppt_to_image_interactive() -> int:
    """Save every slide of a presentation as an image."""
    console.print(Panel(
        "[bold]PowerPoint to Images[/bold]\n\n"
        "  Accepts PPTX, PPT, PPTM, PPSX, PPS, POTX or ODP.\n"
        "  Every slide becomes one PNG or JPG, in a folder of their own."
    ))

    file_path = _filepath_input("Enter presentation path:")
    if not file_path:
        return 1

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    try:
        fmt = select(message="Image format:", choices=["PNG (sharp, larger)", "JPG (smaller)"],
                     keybindings=_ESC).execute()
    except KeyboardInterrupt:
        raise _GoBack
    image_format = "jpg" if fmt.startswith("JPG") else "png"

    default_dir = str(Path(file_path).parent / f"{Path(file_path).stem}_slides")
    output_dir = _filepath_input("Folder for the images:", default=default_dir, only_directories=True)

    args = SimpleNamespace(command="ppt-to-image", input=file_path, output_dir=output_dir or default_dir,
                           format=image_format, dpi=None, verbose=False)
    result = _run(args, "Rendering slides…")

    console.print()
    console.print(Panel(f"[bold green]{result.message}[/bold green]"))
    if result.output_paths:
        console.print(f"  [cyan]>[/cyan] {result.output_paths[0].parent}")
    return 0


def _pdf_edit_interactive() -> int:
    """Fix text inside a PDF: find and replace, written back in its own font."""
    from .services import pdf_text_edit as pte

    console.print(Panel(
        "[bold]Edit PDF Text[/bold]\n\n"
        "  Type the text to fix and what it should say. The new text goes where the old was,\n"
        "  at the same size and colour, in the PDF's own font when it has every letter.\n"
        "  Images, lines and backgrounds stay as they are. The original is never changed."
    ))

    file_path = _filepath_input("Enter PDF file path:")
    if not file_path:
        return 1

    # The text as the PDF holds it, so what is typed next can match a piece of it.
    shown = 0
    for run in pte.page_runs(Path(file_path)):
        if shown == 0:
            console.print("[dim]  Text in this PDF (first lines):[/dim]")
        if shown < 12:
            console.print(f"  [dim]p{run.page + 1}[/dim]  {run.text.strip()}  [dim]{run.font}, {run.size:g} pt[/dim]")
        shown += 1
    if not shown:
        console.print("[red]This PDF has no text to edit. A scanned page is a picture of text: use OCR to read it.[/red]")
        return 1

    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    pairs: list[list[str]] = []
    while True:
        try:
            find = text(message="Text to fix" + (" (blank when done):" if pairs else ":"), keybindings=_ESC).execute()
        except KeyboardInterrupt:
            raise _GoBack
        if not find:
            if pairs:
                break
            continue
        try:
            new = text(message=f'Replace "{find}" with:', keybindings=_ESC).execute()
        except KeyboardInterrupt:
            raise _GoBack
        pairs.append([find, new])

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_edited.pdf")
    output_path = _filepath_input("Output PDF path (the original's own path replaces it):", default=default_out)
    out = output_path or default_out

    in_place = pte.same_file(Path(out), Path(file_path))
    if in_place:
        try:
            choice = select(message=f"Replace {Path(file_path).name} with the edited version? It can't be recovered.",
                            choices=["No, keep the original", "Yes, replace it"], keybindings=_ESC).execute()
        except KeyboardInterrupt:
            raise _GoBack
        if choice != "Yes, replace it":
            console.print("[yellow]Nothing was saved. Run it again and choose another output path.[/yellow]")
            return 1

    args = SimpleNamespace(command="pdf-edit", input=file_path, output=None if in_place else out, in_place=in_place,
                           replace=pairs, page=None, align=None, verbose=False)
    result = _run(args, "Editing PDF…")

    console.print()
    console.print(Panel(f"[bold green]PDF Edited[/bold green]\n{result.message}"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _word_to_pdf_interactive() -> int:
    """Convert Word to PDF."""
    console.print(Panel("[bold]Word to PDF[/bold]"))

    file_path = _filepath_input("Enter Word document path:")
    if not file_path:
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}.pdf")
    output_path = _filepath_input("Output PDF path:", default=default_out)

    args = SimpleNamespace(command="word-to-pdf", input=file_path, output=output_path or default_out, verbose=False)
    result = _run(args, "Converting Word to PDF…")

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _lock_interactive() -> int:
    """Lock a PDF with password."""
    console.print(Panel("[bold]Lock PDF[/bold]"))

    file_path = _filepath_input("Enter PDF file path:")
    if not file_path:
        return 1

    try:
        pwd = secret(
            message="Enter password:",
            keybindings={"interrupt": [{"key": "c-c"}, {"key": "escape"}]},
        ).execute()
    except KeyboardInterrupt:
        raise _GoBack
    if not pwd:
        console.print("[red]Password required[/red]")
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_locked.pdf")
    output_path = _filepath_input("Output PDF path:", default=default_out)

    args = SimpleNamespace(command="lock", input=file_path, output=output_path or default_out, password=pwd, verbose=False)
    result = _run(args, "Encrypting PDF…")

    console.print()
    console.print(Panel("[bold green]PDF Locked[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _unlock_interactive() -> int:
    """Unlock a password-protected PDF."""
    console.print(Panel("[bold]Unlock PDF[/bold]"))

    file_path = _filepath_input("Enter encrypted PDF path:")
    if not file_path:
        return 1

    try:
        pwd = secret(
            message="Enter password:",
            keybindings={"interrupt": [{"key": "c-c"}, {"key": "escape"}]},
        ).execute()
    except KeyboardInterrupt:
        raise _GoBack
    if not pwd:
        console.print("[red]Password required[/red]")
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_unlocked.pdf")
    output_path = _filepath_input("Output PDF path:", default=default_out)

    args = SimpleNamespace(command="unlock", input=file_path, output=output_path or default_out, password=pwd, verbose=False)
    result = _run(args, "Decrypting PDF…")

    console.print()
    console.print(Panel("[bold green]PDF Unlocked[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _ocr_interactive() -> int:
    """Extract text from images or PDFs."""
    console.print(Panel("[bold]Extract Text (OCR)[/bold]"))

    file_path = _filepath_input("Enter image or PDF path:")
    if not file_path:
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}.txt")
    output_path = _filepath_input("Output text file path:", default=default_out)

    args = SimpleNamespace(command="ocr", input=file_path, output=output_path or default_out, mode="auto", verbose=False)
    result = _run(args, "Extracting text…")

    console.print()
    console.print(Panel("[bold green]Text Extraction Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _get_conversions(input_format: str, source_ext: str = "") -> list[tuple[str, str]]:
    """The formats a kind of file converts to (from services.kinds, like the desktop app)."""
    from .services.kinds import TARGETS

    kind = {"docx": "word", "xlsx": "excel", "pptx": "presentation"}.get(input_format, input_format)
    targets = [t.lstrip(".") for t in TARGETS.get(kind, ()) if t.lstrip(".") != source_ext]
    return [(input_format, dst) for dst in targets]


# --- the desktop app's tools and editors -------------------------------------------------------

_KEYS = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}


def _ask(message: str, default: str = "") -> str:
    try:
        return text(message=message, default=default, keybindings=_KEYS).execute().strip()
    except KeyboardInterrupt:
        raise _GoBack


def _pick(message: str, options: list[tuple[str, object]]):
    try:
        label = select(message=message, choices=[name for name, _ in options], keybindings=_KEYS).execute()
    except KeyboardInterrupt:
        raise _GoBack
    return dict(options)[label]


def _source_of(noun: str, kinds: tuple[str, ...]) -> Path | None:
    from .services.kinds import file_kind

    value = _filepath_input(f"Enter {noun} path:")
    if not value:
        return None
    source = Path(value).expanduser().resolve()
    if not source.is_file() or file_kind(source) not in kinds:
        console.print(f"[red]That isn't {noun if noun[0] not in 'aeiou' else noun}[/red]")
        return None
    return source


def _finish(args: SimpleNamespace, status: str, title: str) -> int:
    result = _run(args, status)
    console.print()
    console.print(Panel(f"[bold green]{title}[/bold green]\n{result.message}"))
    for path in result.output_paths:
        console.print(f"  [cyan]>[/cyan] {path}")
    return 0


def _out(source: Path, tag: str, suffix: str | None = None) -> str:
    default = source.parent / f"{source.stem}_{tag}{suffix or source.suffix.lower()}"
    return _filepath_input("Output path:", default=str(default)) or str(default)


def _image_to_docx_interactive() -> int:
    from .services.image_edit import READ_SUFFIXES

    console.print(Panel("[bold]Images to Word[/bold]\n\n  Enter image files one at a time, or a folder to use every "
                        "image inside it.\n  To choose a folder, select it and press Enter again."))
    files = _collect_filepaths("image file or folder")
    if not files:
        console.print("[red]At least one image file or folder is required[/red]")
        return 1
    sort, reverse = _ask_order(files, READ_SUFFIXES, "images") if len(files) > 1 or Path(files[0]).is_dir() \
        else ("given", False)
    output = _filepath_input("Output DOCX path (this names the new file):", default=str(Path.cwd() / "images.docx"))
    args = SimpleNamespace(command="image-to-docx", inputs=files, output=output or str(Path.cwd() / "images.docx"),
                           sort=sort, reverse=reverse, verbose=False)
    return _finish(args, "Making the Word document…", "Done")


def _pages_interactive() -> int:
    console.print(Panel("[bold]Organize PDF Pages[/bold]\n\n  Page numbers are those of the original: 1,3-5,last."))
    source = _source_of("PDF", ("pdf",))
    if source is None:
        return 1
    listing = run_operation(SimpleNamespace(command="pages", input=str(source), list=True, order=None, rotate=None,
                                            delete=None, extract=None, output=None))
    console.print(listing.message)
    action = _pick("What to do:", [("Reorder pages", "order"), ("Rotate pages", "rotate"), ("Delete pages", "delete"),
                                   ("Extract pages into a new PDF", "extract")])
    args = SimpleNamespace(command="pages", input=str(source), list=False, order=None, rotate=None, delete=None,
                           extract=None, verbose=False)
    if action == "order":
        args.order = _ask("New order (pages not listed follow as they were):")
    elif action == "rotate":
        pages = _ask("Which pages (blank for all):")
        degrees = _pick("Turn:", [("90° clockwise", "90"), ("180°", "180"), ("90° anticlockwise", "-90")])
        args.rotate = [f"{pages}:{degrees}" if pages else f":{degrees}"]
    elif action == "delete":
        args.delete = _ask("Pages to delete:")
    else:
        args.extract = _ask("Pages to keep, in this order:")
    args.output = _out(source, "extract" if action == "extract" else "organized", ".pdf")
    return _finish(args, "Saving pages…", "Pages saved")


def _watermark_interactive() -> int:
    console.print(Panel("[bold]Watermark PDF[/bold]\n\n  The text is stamped diagonally across every page."))
    source = _source_of("PDF", ("pdf",))
    if source is None:
        return 1
    words = _ask("Text:", "CONFIDENTIAL") or "CONFIDENTIAL"
    opacity = _ask("Opacity, 5 (faint) to 60 (strong) per cent:", "15")
    args = SimpleNamespace(command="watermark", input=str(source), text=words, opacity=int(opacity or 15),
                           output=_out(source, "watermarked", ".pdf"), verbose=False)
    return _finish(args, "Stamping…", "Watermarked")


def _redact_interactive() -> int:
    console.print(Panel("[bold]Redact[/bold]\n\n  Images: cover areas in black, pixelated or blurred.\n"
                        "  PDFs: what's under each box is removed from the file for good.\n"
                        "  Positions are pixels (images) or points (PDFs), or percentages such as 10%."))
    source = _source_of("image or PDF", ("image", "pdf"))
    if source is None:
        return 1
    is_pdf = source.suffix.lower() == ".pdf"
    args = SimpleNamespace(command="redact", input=str(source), box=[], text=[], style="black", verbose=False)
    if is_pdf:
        words = _ask("Words to remove wherever they appear (blank for none):")
        if words:
            args.text.append(words)
        while True:
            box = _ask("A box as PAGES:x,y,width,height, such as 1:72,72,200,40 (blank to finish):")
            if not box:
                break
            args.box.append(box)
    else:
        while True:
            box = _ask("A box as x,y,width,height (blank to finish):")
            if not box:
                break
            args.box.append(box)
        args.style = _pick("Cover with:", [("Black", "black"), ("Pixelate", "pixelate"), ("Blur", "blur")])
    args.output = _out(source, "redacted", None if is_pdf else None)
    return _finish(args, "Redacting…", "Redacted")


def _metadata_interactive() -> int:
    console.print(Panel("[bold]Metadata[/bold]\n\n  Images: see EXIF details, edit fields or strip all metadata.\n"
                        "  PDFs: see and edit the title, author, subject and keywords.\n"
                        "  DOCX: see and edit title, author, subject, keywords and more."))
    source = _source_of("image, PDF or DOCX", ("image", "pdf", "word"))
    if source is None:
        return 1

    _pdf_blank = {key: None for key in ("title", "author", "subject", "keywords", "creator", "producer")}
    _img_blank = {key: None for key in ("title", "artist", "copyright", "description", "date_taken")}
    _docx_blank = {key: None for key in ("title", "author", "subject", "keywords", "description", "category")}
    _all_blank = {**_pdf_blank, **_img_blank, **_docx_blank}

    shown = run_operation(SimpleNamespace(command="metadata", input=str(source), strip=False, clear=False, output=None,
                                          **_all_blank))
    console.print(shown.message)

    suffix = source.suffix.lower()

    if suffix == ".pdf":
        action = _pick("Next:", [("Edit the properties", "edit"), ("Clear them all", "clear"), ("Done", "done")])
        if action == "done":
            return 0
        from .services import pdf_edit

        values = dict(_all_blank)
        if action == "edit":
            current = pdf_edit.read_metadata(source)
            for key in ("title", "author", "subject", "keywords"):
                values[key] = _ask(f"{key.capitalize()}:", current.get(key, ""))
        args = SimpleNamespace(command="metadata", input=str(source), strip=False, clear=action == "clear",
                               output=_out(source, "edited", ".pdf"), verbose=False, **values)
        return _finish(args, "Saving properties…", "Properties saved")

    if suffix == ".docx":
        action = _pick("Next:", [("Edit the properties", "edit"), ("Clear them all", "clear"), ("Done", "done")])
        if action == "done":
            return 0
        from .services.image_tools import DOCX_METADATA_FIELDS, read_docx_metadata

        values = dict(_all_blank)
        if action == "edit":
            current = read_docx_metadata(source)
            labels = {"title": "Title", "author": "Author", "subject": "Subject",
                       "keywords": "Keywords", "description": "Description", "category": "Category"}
            for key in DOCX_METADATA_FIELDS:
                values[key] = _ask(f"{labels[key]}:", current.get(key, ""))
        args = SimpleNamespace(command="metadata", input=str(source), strip=False, clear=action == "clear",
                               output=_out(source, "edited", ".docx"), verbose=False, **values)
        return _finish(args, "Saving properties…", "Properties saved")

    action = _pick("Next:", [("Edit individual fields", "edit"), ("Remove all metadata", "strip"), ("Done", "done")])
    if action == "done":
        return 0
    if action == "strip":
        args = SimpleNamespace(command="metadata", input=str(source), strip=True, clear=False,
                               output=_out(source, "clean"), verbose=False, **_all_blank)
        return _finish(args, "Removing metadata…", "Metadata removed")
    from .services.image_edit import IMAGE_METADATA_FIELDS, read_image_fields

    current = read_image_fields(source)
    labels = {"title": "Title", "artist": "Artist", "copyright": "Copyright",
               "description": "Description", "date_taken": "Date taken"}
    values = dict(_all_blank)
    for key in IMAGE_METADATA_FIELDS:
        values[key] = _ask(f"{labels[key]}:", current.get(key, ""))
    args = SimpleNamespace(command="metadata", input=str(source), strip=False, clear=False,
                           output=_out(source, "edited"), verbose=False, **values)
    return _finish(args, "Saving fields…", "Fields saved")


def _crop_interactive() -> int:
    console.print(Panel("[bold]Crop Image[/bold]"))
    source = _source_of("image", ("image",))
    if source is None:
        return 1
    how = _pick("Crop to:", [("An aspect ratio, centred", "ratio"), ("A box", "box")])
    args = SimpleNamespace(command="crop", input=str(source), box=None, ratio=None, verbose=False)
    if how == "ratio":
        args.ratio = _pick("Ratio:", [(r, r) for r in ("1:1", "16:9", "9:16", "4:3", "3:4")])
    else:
        args.box = _ask("The area to keep, x,y,width,height (pixels or percentages):")
    args.output = _out(source, "cropped")
    return _finish(args, "Cropping…", "Cropped")


def _edit_interactive() -> int:
    console.print(Panel("[bold]Edit Image[/bold]"))
    source = _source_of("image", ("image",))
    if source is None:
        return 1
    try:
        picked = checkbox(message="Changes (Space to pick, Enter to go on):", keybindings=_KEYS, choices=[
            Choice("rotate", "Rotate"), Choice("flip", "Flip"), Choice("grayscale", "Black and white"),
            Choice("brightness", "Brightness"), Choice("contrast", "Contrast"), Choice("saturation", "Saturation"),
            Choice("sharpness", "Sharpness"), Choice("resize", "Resize")]).execute()
    except KeyboardInterrupt:
        raise _GoBack
    args = SimpleNamespace(command="edit", input=str(source), rotate=None, flip=None, grayscale="grayscale" in picked,
                           brightness=None, contrast=None, saturation=None, sharpness=None, resize=None, width=None,
                           height=None, verbose=False)
    if "rotate" in picked:
        args.rotate = _pick("Rotate:", [("90° clockwise", 90), ("180°", 180), ("90° anticlockwise", -90)])
    if "flip" in picked:
        args.flip = [_pick("Flip:", [("Horizontally", "horizontal"), ("Vertically", "vertical")])]
    for name in ("brightness", "contrast", "saturation", "sharpness"):
        if name in picked:
            setattr(args, name, int(_ask(f"{name.capitalize()}, -100 to 100:", "20") or 0))
    if "resize" in picked:
        size = _ask("New width, or WIDTHxHEIGHT:")
        if "x" in size.lower():
            args.resize = size
        elif size:
            args.width = int(size)
    args.output = _out(source, "edited")
    return _finish(args, "Saving edits…", "Edited")


def _annotate_interactive() -> int:
    from .services.annotate_tools import COLORS

    console.print(Panel("[bold]Annotate Image[/bold]\n\n  Positions are pixels or percentages, such as 10%,20%."))
    source = _source_of("image", ("image",))
    if source is None:
        return 1
    color = _pick("Colour:", [(name.capitalize(), name) for name in COLORS])
    args = SimpleNamespace(command="annotate", input=str(source), arrow=[], line=[], highlight=[], rect=[], ellipse=[],
                           text=[], color=color, width=None, verbose=False)
    prompts = {"arrow": "From and to, x1,y1,x2,y2:", "line": "From and to, x1,y1,x2,y2:",
               "highlight": "From and to, x1,y1,x2,y2:", "rect": "Box, x,y,width,height:",
               "ellipse": "Box, x,y,width,height:", "text": "Where and what, x,y,TEXT:"}
    while True:
        tool = _pick("Add:", [("Arrow", "arrow"), ("Box", "rect"), ("Ellipse", "ellipse"), ("Highlight", "highlight"),
                              ("Line", "line"), ("Text", "text"), ("Done: save", None)])
        if tool is None:
            break
        value = _ask(prompts[tool])
        if value:
            getattr(args, tool).append(value)
    args.output = _out(source, "annotated")
    return _finish(args, "Drawing…", "Annotated")


def _add_bg_interactive() -> int:
    console.print(Panel("[bold]Frame on a Background[/bold]\n\n  Padding, rounded corners and a soft shadow follow the "
                        "image's size. Saved as PNG."))
    source = _source_of("image", ("image",))
    if source is None:
        return 1
    args = SimpleNamespace(command="add-bg", input=str(source), gradient=None, colors=None, angle=135.0, solid=None,
                           picture=None, padding=None, radius=None, shadow=None, verbose=False)
    kind = _pick("Background:", [("Gradient", "gradient"), ("Solid colour", "solid"), ("A picture", "picture")])
    if kind == "gradient":
        args.gradient = int(_ask("Gradient 1 to 8:", "1") or 1)
    elif kind == "solid":
        args.solid = _ask("Colour (a name or #rrggbb):", "white")
    else:
        args.picture = _filepath_input("Picture path:")
    args.ratio = _pick("Shape:", [("Auto", "auto"), ("1:1", "1:1"), ("16:9", "16:9"), ("4:5", "4:5"), ("9:16", "9:16")])
    args.output = _out(source, "with_background", ".png")
    return _finish(args, "Framing…", "Framed")


def _mute_interactive() -> int:
    console.print(Panel("[bold]Mute Video[/bold]\n\n  The picture is copied as it is; only the sound is removed."))
    source = _source_of("video", ("video",))
    if source is None:
        return 1
    args = SimpleNamespace(command="mute", input=str(source), output=_out(source, "muted"), verbose=False)
    return _finish(args, "Removing the sound…", "Muted")
