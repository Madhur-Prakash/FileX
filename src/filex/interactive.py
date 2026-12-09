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
        ("[*] Image to PDF",     "image-to-pdf",  "Convert JPG, PNG to PDF"),
        ("[*] PDF to Image",     "pdf-to-image",  "Render PDF pages as PNG images"),
        ("[*] Convert Image Format", "img-convert", "Convert JPG, PNG, WebP, BMP, TIFF, or rasterize SVG"),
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
  [bold green]PDF[/bold green]      →  [bold #eb8034]DOCX, TXT, Image (PNG per page)[/bold #eb8034]
  [bold green]Image[/bold green]    →  [bold #eb8034]PDF, DOCX, JPG · PNG · WEBP · BMP · TIFF[/bold #eb8034]
  [bold green]SVG[/bold green]      →  [bold #eb8034]JPG · PNG · WEBP · BMP · TIFF (rasterized)[/bold #eb8034]
  [bold green]DOCX[/bold green]     →  [bold #eb8034]PDF[/bold #eb8034]
  [bold green]XLSX[/bold green]     →  [bold #eb8034]PDF[/bold #eb8034]  [bold #eb8034](also XLS · XLSM)[/bold #eb8034]
  [bold green]PPTX[/bold green]     →  [bold #eb8034]PDF, Images (one per slide)[/bold #eb8034]  [bold #eb8034](also PPT · ODP)[/bold #eb8034]"""


def _convert_interactive() -> int:
    """Convert a file to another format."""
    console.print(Panel(f"[bold]Convert Format[/bold]\n\n{_CONVERT_SUMMARY}"))

    file_path = _filepath_input("Enter file path to convert:")
    if not file_path:
        return 1

    try:
        discovered = discover_input(file_path)
    except Exception as exc:
        console.print(f"[red]Error: {exc}[/red]")
        return 1

    console.print(f"[green][OK][/green] Detected: [cyan]{discovered.path.name}[/cyan] ([yellow]{discovered.input_format}[/yellow])")

    conversions = _get_conversions(discovered.input_format, discovered.path.suffix.lower().lstrip("."))
    if not conversions:
        console.print(f"[red]No converters for {discovered.input_format}[/red]")
        return 1

    choices = [f"{src} → {dst}" for src, dst in conversions]
    conversion = select(message="Convert to:", choices=choices).execute()
    _, dst_fmt = conversion.split(" → ")

    if dst_fmt == "image":
        slides = discovered.input_format == "pptx"
        default_dir = str(Path.cwd() / f"{Path(file_path).stem}_{'slides' if slides else 'images'}")
        output_dir = _filepath_input("Output directory:", default=default_dir, only_directories=True)
        if slides:
            args = SimpleNamespace(command="ppt-to-image", input=str(discovered.path), output_dir=output_dir or default_dir,
                                   format="png", dpi=None, verbose=False)
        else:
            args = SimpleNamespace(command="pdf-to-image", input=str(discovered.path), output_dir=output_dir or default_dir,
                                   verbose=False)
        result = _run(args, "Rendering slides to images…" if slides else "Rendering pages to images…")
        console.print()
        console.print(Panel(f"[bold green]Rendering Complete: {len(result.output_paths)} images[/bold green]"))
        for path in result.output_paths:
            console.print(f"  [cyan]>[/cyan] {path}")
        return 0

    output_default = discovered.path.parent / f"{discovered.path.stem}.{dst_fmt}"
    output_path = _filepath_input("Output file path:", default=str(output_default))
    out = output_path or str(output_default)

    src_fmt = discovered.input_format
    if src_fmt == "docx" and dst_fmt == "pdf":
        args = SimpleNamespace(command="word-to-pdf", input=str(discovered.path), output=out, verbose=False)
    elif src_fmt == "xlsx" and dst_fmt == "pdf":
        args = SimpleNamespace(command="excel-to-pdf", input=str(discovered.path), output=out, verbose=False)
    elif src_fmt == "pptx" and dst_fmt == "pdf":
        args = SimpleNamespace(command="ppt-to-pdf", input=str(discovered.path), output=out, verbose=False)
    elif dst_fmt == "txt":
        args = SimpleNamespace(command="ocr", input=str(discovered.path), output=out, mode="pdf", verbose=False)
    else:
        args = SimpleNamespace(command="convert", input=str(discovered.path), output=out, verbose=False)

    result = _run(args, f"Converting to {dst_fmt.upper()}…")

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

    default_dir = str(Path.cwd() / f"{Path(file_path).stem}_images")
    output_dir = _filepath_input("Output directory:", default=default_dir, only_directories=True)

    args = SimpleNamespace(command="pdf-to-image", input=file_path, output_dir=output_dir or default_dir, verbose=False)
    result = _run(args, "Rendering PDF pages to images…")

    console.print()
    console.print(Panel(f"[bold green]Rendering Complete: {len(result.output_paths)} images[/bold green]"))
    return 0


def _img_convert_interactive() -> int:
    """Convert between image formats, or rasterize an SVG."""
    console.print(Panel(
        "[bold]Convert Image Format[/bold]\n\n"
        "  Accepts either:\n"
        "  • A JPG, PNG, WEBP, BMP, or TIFF image  →  converts to any other of those\n"
        "  • An SVG file  →  rasterized into JPG, PNG, WEBP, BMP, or TIFF"
    ))

    file_path = _filepath_input("Enter file path (.jpg, .png, .webp, .bmp, .tiff, or .svg):")
    if not file_path:
        return 1

    source_ext = Path(file_path).suffix.lower().lstrip(".")
    is_svg = source_ext == "svg"

    target_choices = [ext for ext in ("jpg", "png", "webp", "bmp", "tiff") if ext != source_ext]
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
    """Get available conversions for a format."""
    conversions: dict[str, list[str]] = {
        "pdf": ["docx", "txt", "image"],
        "image": ["pdf", "docx", "jpg", "png", "webp", "bmp", "tiff"],
        "svg": ["png", "jpg", "webp", "bmp", "tiff"],
        "docx": ["pdf"],
        "xlsx": ["pdf"],
        "pptx": ["pdf", "image"],
    }
    targets = [dst for dst in conversions.get(input_format, []) if dst != source_ext]
    return [(input_format, dst) for dst in targets]
