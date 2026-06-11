"""Interactive CLI for FileX with rich output."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from InquirerPy.inquirer import select, secret, confirm, filepath
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.markdown import Markdown

from .discovery import discover_input
from .operations import run_operation

console = Console()


def interactive_mode() -> int:
    """Launch an interactive CLI with main menu."""
    console.print()
    console.print(Panel("[bold cyan]FileX - Document Conversion Suite[/bold cyan]", expand=False))
    console.print("[yellow]Fully offline document converter with multiple format support[/yellow]")
    console.print()

    operations = [
        ("[*] Convert Format", "convert", "Convert PDF to DOCX, images to PDF, etc."),
        ("[*] Merge PDFs", "merge", "Combine multiple PDF files into one"),
        ("[*] Split PDF", "split", "Split a PDF into individual pages"),
        ("[*] Compress PDF", "compress", "Reduce PDF file size"),
        ("[*] Image to PDF", "image-to-pdf", "Convert JPG, PNG to PDF"),
        ("[*] PDF to Image", "pdf-to-image", "Render PDF pages as PNG images"),
        ("[*] Excel to PDF", "excel-to-pdf", "Convert Excel workbooks to PDF"),
        ("[*] Word to PDF", "word-to-pdf", "Convert Word documents to PDF"),
        ("[*] Lock PDF", "lock", "Encrypt PDF with password"),
        ("[*] Unlock PDF", "unlock", "Decrypt password-protected PDF"),
        ("[*] OCR/Extract Text", "ocr", "Extract text from images or PDFs"),
    ]

    choices = [f"{op[0]:25} {op[2]}" for op in operations]
    selected = select(
        message="Select an operation:",
        choices=choices,
        border=True,
    ).execute()

    selected_op = next((op[1] for op in operations if op[0] in selected), None)
    if not selected_op:
        console.print("[red]Invalid selection[/red]")
        return 1

    console.print()
    return _handle_operation(selected_op)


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
        try:
            return handler()
        except Exception as exc:
            console.print(f"[red]Error: {exc}[/red]")
            return 1
    else:
        console.print(f"[red]Unknown operation: {operation}[/red]")
        return 1


def _convert_interactive() -> int:
    """Convert a file to another format."""
    console.print(Panel("[bold]Convert Format[/bold]"))

    file_path = filepath(message="Enter file path to convert:").execute()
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
    src_fmt, dst_fmt = conversion.split(" → ")

    # Special handling for image output format
    if dst_fmt == "image":
        output_dir = filepath(message="Output directory:", default=str(Path.cwd() / f"{Path(file_path).stem}_images"), only_directories=True).execute()
        args = SimpleNamespace(command="pdf-to-image", input=str(discovered.path), output_dir=output_dir or str(Path.cwd() / f"{Path(file_path).stem}_images"), verbose=False)
        result = run_operation(args)
        console.print()
        console.print(Panel(f"[bold green]Rendering Complete: {len(result.output_paths)} images[/bold green]"))
        for path in result.output_paths:
            console.print(f"  [cyan]>[/cyan] {path}")
        return 0

    output_default = discovered.path.parent / f"{discovered.path.stem}.{dst_fmt}"
    output_path = filepath(message="Output file path:", default=str(output_default)).execute()

    args = SimpleNamespace(command="convert", input=str(discovered.path), output=output_path or str(output_default), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    for path in result.output_paths:
        console.print(f"  [cyan]>[/cyan] {path}")
    return 0


def _merge_interactive() -> int:
    """Merge multiple PDF files."""
    console.print(Panel("[bold]Merge PDFs[/bold]"))

    files: list[str] = []
    while True:
        f = filepath(message=f"Add PDF file ({len(files)} added so far — leave blank to finish):" if files else "Enter first PDF file path:").execute()
        if not f:
            break
        files.append(f.strip())
        if not confirm(message="Add another PDF?", default=True).execute():
            break
    if len(files) < 2:
        console.print("[red]At least 2 PDF files are required to merge[/red]")
        return 1
    output_path = filepath(message="Output PDF path:", default=str(Path.cwd() / "merged.pdf")).execute()

    args = SimpleNamespace(command="merge", inputs=files, output=output_path or str(Path.cwd() / "merged.pdf"), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]Merge Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _split_interactive() -> int:
    """Split a PDF into pages."""
    console.print(Panel("[bold]Split PDF[/bold]"))

    file_path = filepath(message="Enter PDF file path:").execute()
    if not file_path:
        return 1

    output_dir = filepath(message="Output directory:", default=str(Path.cwd() / f"{Path(file_path).stem}_split"), only_directories=True).execute()

    args = SimpleNamespace(command="split", input=file_path, output_dir=output_dir or str(Path.cwd() / f"{Path(file_path).stem}_split"), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel(f"[bold green]Split Complete: {len(result.output_paths)} pages[/bold green]"))
    return 0


def _compress_interactive() -> int:
    """Compress a PDF."""
    console.print(Panel("[bold]Compress PDF[/bold]"))

    file_path = filepath(message="Enter PDF file path:").execute()
    if not file_path:
        return 1

    output_path = filepath(message="Output PDF path:", default=str(Path(file_path).parent / f"{Path(file_path).stem}_compressed.pdf")).execute()

    args = SimpleNamespace(command="compress", input=file_path, output=output_path or str(Path(file_path).parent / f"{Path(file_path).stem}_compressed.pdf"), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]Compression Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _image_to_pdf_interactive() -> int:
    """Convert images to PDF."""
    console.print(Panel("[bold]Images to PDF[/bold]"))

    files: list[str] = []
    while True:
        f = filepath(message=f"Add image file ({len(files)} added so far — leave blank to finish):" if files else "Enter first image file path:").execute()
        if not f:
            break
        files.append(f.strip())
        if not confirm(message="Add another image?", default=True).execute():
            break
    if not files:
        console.print("[red]At least one image file is required[/red]")
        return 1
    output_path = filepath(message="Output PDF path:", default=str(Path.cwd() / "images.pdf")).execute()

    args = SimpleNamespace(command="image-to-pdf", inputs=files, output=output_path or str(Path.cwd() / "images.pdf"), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _pdf_to_image_interactive() -> int:
    """Convert PDF to images."""
    console.print(Panel("[bold]PDF to Images[/bold]"))

    file_path = filepath(message="Enter PDF file path:").execute()
    if not file_path:
        return 1

    output_dir = filepath(message="Output directory:", default=str(Path.cwd() / f"{Path(file_path).stem}_images"), only_directories=True).execute()

    args = SimpleNamespace(command="pdf-to-image", input=file_path, output_dir=output_dir or str(Path.cwd() / f"{Path(file_path).stem}_images"), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel(f"[bold green]Rendering Complete: {len(result.output_paths)} images[/bold green]"))
    return 0


def _excel_to_pdf_interactive() -> int:
    """Convert Excel to PDF."""
    console.print(Panel("[bold]Excel to PDF[/bold]"))

    file_path = filepath(message="Enter Excel file path:").execute()
    if not file_path:
        return 1

    output_path = filepath(message="Output PDF path:", default=str(Path(file_path).parent / f"{Path(file_path).stem}.pdf")).execute()

    args = SimpleNamespace(command="excel-to-pdf", input=file_path, output=output_path or str(Path(file_path).parent / f"{Path(file_path).stem}.pdf"), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _word_to_pdf_interactive() -> int:
    """Convert Word to PDF."""
    console.print(Panel("[bold]Word to PDF[/bold]"))

    file_path = filepath(message="Enter Word document path:").execute()
    if not file_path:
        return 1

    output_path = filepath(message="Output PDF path:", default=str(Path(file_path).parent / f"{Path(file_path).stem}.pdf")).execute()

    args = SimpleNamespace(command="word-to-pdf", input=file_path, output=output_path or str(Path(file_path).parent / f"{Path(file_path).stem}.pdf"), verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]Conversion Complete[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _lock_interactive() -> int:
    """Lock a PDF with password."""
    console.print(Panel("[bold]Lock PDF[/bold]"))

    file_path = filepath(message="Enter PDF file path:").execute()
    if not file_path:
        return 1

    pwd = secret(message="Enter password:").execute()
    if not pwd:
        console.print("[red]Password required[/red]")
        return 1

    output_path = filepath(message="Output PDF path:", default=str(Path(file_path).parent / f"{Path(file_path).stem}_locked.pdf")).execute()

    args = SimpleNamespace(command="lock", input=file_path, output=output_path or str(Path(file_path).parent / f"{Path(file_path).stem}_locked.pdf"), password=pwd, verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]PDF Locked[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _unlock_interactive() -> int:
    """Unlock a password-protected PDF."""
    console.print(Panel("[bold]Unlock PDF[/bold]"))

    file_path = filepath(message="Enter encrypted PDF path:").execute()
    if not file_path:
        return 1

    pwd = secret(message="Enter password:").execute()
    if not pwd:
        console.print("[red]Password required[/red]")
        return 1

    output_path = filepath(message="Output PDF path:", default=str(Path(file_path).parent / f"{Path(file_path).stem}_unlocked.pdf")).execute()

    args = SimpleNamespace(command="unlock", input=file_path, output=output_path or str(Path(file_path).parent / f"{Path(file_path).stem}_unlocked.pdf"), password=pwd, verbose=False)
    result = run_operation(args)

    console.print()
    console.print(Panel("[bold green]PDF Unlocked[/bold green]"))
    console.print(f"  [cyan]>[/cyan] {result.output_paths[0]}")
    return 0


def _ocr_interactive() -> int:
    """Extract text from images or PDFs."""
    console.print(Panel("[bold]Extract Text (OCR)[/bold]"))

    file_path = filepath(message="Enter image or PDF path:").execute()
    if not file_path:
        return 1

    mode_choice = select(
        message="Detection mode:",
        choices=["Auto-detect", "Image", "PDF"],
    ).execute()

    mode_map = {"Auto-detect": "auto", "Image": "image", "PDF": "pdf"}
    mode = mode_map[mode_choice]

    output_path = filepath(message="Output text file path:", default=str(Path(file_path).parent / f"{Path(file_path).stem}.txt")).execute()

    args = SimpleNamespace(command="ocr", input=file_path, output=output_path or str(Path(file_path).parent / f"{Path(file_path).stem}.txt"), mode=mode, verbose=False)
    result = run_operation(args)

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

