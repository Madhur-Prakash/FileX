"""Interactive CLI for FileX with rich output."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from InquirerPy.inquirer import select, secret, filepath
from rich.console import Console
from rich.panel import Panel

from .discovery import discover_input
from .operations import run_operation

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
    fires as soon as the user types '\\' — no backspace required.
    """
    _ESC = {"interrupt": [{"key": "c-c"}, {"key": "escape"}]}
    current = default
    nav = False
    while True:
        if nav:
            display_msg = f"Inside '{Path(current).name}' — type \\ to browse files:"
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


def _run(args: SimpleNamespace, status: str):
    """Run an operation with a spinner."""
    with console.status(f"[cyan]{status}[/cyan]", spinner="dots"):
        return run_operation(args)


def interactive_mode() -> int:
    """Launch an interactive CLI with main menu."""
    operations = [
        ("[*] Convert Format",   "convert",      "Convert PDF to DOCX, images to PDF, etc."),
        ("[*] Merge PDFs",       "merge",         "Combine multiple PDF files into one"),
        ("[*] Split PDF",        "split",         "Split a PDF into individual pages"),
        ("[*] Compress PDF",     "compress",      "Reduce PDF file size"),
        ("[*] Image to PDF",     "image-to-pdf",  "Convert JPG, PNG to PDF"),
        ("[*] PDF to Image",     "pdf-to-image",  "Render PDF pages as PNG images"),
        ("[*] Excel to PDF",     "excel-to-pdf",  "Convert Excel workbooks to PDF"),
        ("[*] Word to PDF",      "word-to-pdf",   "Convert Word documents to PDF"),
        ("[*] Lock PDF",         "lock",          "Encrypt PDF with password"),
        ("[*] Unlock PDF",       "unlock",        "Decrypt password-protected PDF"),
        ("[*] OCR/Extract Text", "ocr",           "Extract text from images or PDFs"),
        ("[x] Exit",             "exit",          "Quit FileX"),
    ]
    choices = [f"{op[0]:26} {op[2]}" for op in operations]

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
        "excel-to-pdf": _excel_to_pdf_interactive,
        "word-to-pdf": _word_to_pdf_interactive,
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


def _convert_interactive() -> int:
    """Convert a file to another format."""
    console.print(Panel("[bold]Convert Format[/bold]"))

    file_path = _filepath_input("Enter file path to convert:")
    if not file_path:
        return 1

    try:
        discovered = discover_input(file_path)
    except Exception as exc:
        console.print(f"[red]Error: {exc}[/red]")
        return 1

    console.print(f"[green][OK][/green] Detected: [cyan]{discovered.path.name}[/cyan] ([yellow]{discovered.input_format}[/yellow])")

    conversions = _get_conversions(discovered.input_format)
    if not conversions:
        console.print(f"[red]No converters for {discovered.input_format}[/red]")
        return 1

    choices = [f"{src} → {dst}" for src, dst in conversions]
    conversion = select(message="Convert to:", choices=choices).execute()
    _, dst_fmt = conversion.split(" → ")

    if dst_fmt == "image":
        default_dir = str(Path.cwd() / f"{Path(file_path).stem}_images")
        output_dir = _filepath_input("Output directory:", default=default_dir, only_directories=True)
        args = SimpleNamespace(command="pdf-to-image", input=str(discovered.path), output_dir=output_dir or default_dir, verbose=False)
        result = _run(args, "Rendering pages to images…")
        console.print()
        console.print(Panel(f"[bold green]Rendering Complete: {len(result.output_paths)} images[/bold green]"))
        for path in result.output_paths:
            console.print(f"  [cyan]>[/cyan] {path}")
        return 0

    output_default = discovered.path.parent / f"{discovered.path.stem}.{dst_fmt}"
    output_path = _filepath_input("Output file path:", default=str(output_default))

    args = SimpleNamespace(command="convert", input=str(discovered.path), output=output_path or str(output_default), verbose=False)
    result = _run(args, f"Converting to {dst_fmt.upper()}…")

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    for path in result.output_paths:
        console.print(f"  [cyan]>[/cyan] {path}")
    return 0


def _merge_interactive() -> int:
    """Merge multiple PDF files."""
    console.print(Panel("[bold]Merge PDFs[/bold]"))

    files = _collect_filepaths("PDF file")
    if len(files) < 2:
        console.print("[red]At least 2 PDF files are required to merge[/red]")
        return 1

    output_path = _filepath_input("Output PDF path:", default=str(Path.cwd() / "merged.pdf"))
    args = SimpleNamespace(command="merge", inputs=files, output=output_path or str(Path.cwd() / "merged.pdf"), verbose=False)
    result = _run(args, f"Merging {len(files)} PDFs…")

    console.print()
    console.print(Panel("[bold green]Merge Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _split_interactive() -> int:
    """Split a PDF into pages."""
    console.print(Panel("[bold]Split PDF[/bold]"))

    file_path = _filepath_input("Enter PDF file path:")
    if not file_path:
        return 1

    default_dir = str(Path.cwd() / f"{Path(file_path).stem}_split")
    output_dir = _filepath_input("Output directory:", default=default_dir, only_directories=True)

    args = SimpleNamespace(command="split", input=file_path, output_dir=output_dir or default_dir, verbose=False)
    result = _run(args, "Splitting PDF into pages…")

    console.print()
    console.print(Panel(f"[bold green]Split Complete: {len(result.output_paths)} pages[/bold green]"))
    return 0


def _compress_interactive() -> int:
    """Compress a PDF."""
    console.print(Panel("[bold]Compress PDF[/bold]"))

    file_path = _filepath_input("Enter PDF file path:")
    if not file_path:
        return 1

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}_compressed.pdf")
    output_path = _filepath_input("Output PDF path:", default=default_out)

    args = SimpleNamespace(command="compress", input=file_path, output=output_path or default_out, verbose=False)
    result = _run(args, "Compressing PDF…")

    console.print()
    console.print(Panel("[bold green]Compression Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _image_to_pdf_interactive() -> int:
    """Convert images to PDF."""
    console.print(Panel("[bold]Images to PDF[/bold]"))

    files = _collect_filepaths("image file")
    if not files:
        console.print("[red]At least one image file is required[/red]")
        return 1

    output_path = _filepath_input("Output PDF path:", default=str(Path.cwd() / "images.pdf"))
    args = SimpleNamespace(command="image-to-pdf", inputs=files, output=output_path or str(Path.cwd() / "images.pdf"), verbose=False)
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

    try:
        mode_choice = select(
            message="Detection mode:",
            choices=["Auto-detect", "Image", "PDF"],
            keybindings={"interrupt": [{"key": "c-c"}, {"key": "escape"}]},
        ).execute()
    except KeyboardInterrupt:
        raise _GoBack

    mode_map = {"Auto-detect": "auto", "Image": "image", "PDF": "pdf"}
    mode = mode_map[mode_choice]

    default_out = str(Path(file_path).parent / f"{Path(file_path).stem}.txt")
    output_path = _filepath_input("Output text file path:", default=default_out)

    args = SimpleNamespace(command="ocr", input=file_path, output=output_path or default_out, mode=mode, verbose=False)
    result = _run(args, "Extracting text…")

    console.print()
    console.print(Panel("[bold green]Text Extraction Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _get_conversions(input_format: str) -> list[tuple[str, str]]:
    """Get available conversions for a format."""
    conversions: dict[str, list[str]] = {
        "pdf": ["docx", "txt", "image"],
        "image": ["pdf", "docx"],
        "docx": ["pdf"],
        "xlsx": ["pdf"],
    }
    return [(input_format, dst) for dst in conversions.get(input_format, [])]
