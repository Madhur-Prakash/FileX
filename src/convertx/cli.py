"""Command line entrypoint for ConvertX."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .exceptions import ConvertXError
from .output import print_banner
from .converters import load_builtin_converters
from .operations import run_operation
from .interactive import interactive_mode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="convertx", description="Offline document conversion CLI")
    subparsers = parser.add_subparsers(dest="command")

    convert_parser = subparsers.add_parser("convert", aliases=["c"], help="Convert one file to another format")
    convert_parser.add_argument("input", help="File to convert")
    convert_parser.add_argument("-o", "--output", help="Output file path")
    convert_parser.set_defaults(command="convert")

    merge_parser = subparsers.add_parser("merge", aliases=["m"], help="Merge PDF files")
    merge_parser.add_argument("inputs", nargs="+", help="PDF files to merge")
    merge_parser.add_argument("-o", "--output", help="Output PDF path")
    merge_parser.set_defaults(command="merge")

    split_parser = subparsers.add_parser("split", aliases=["sp"], help="Split a PDF into single-page PDFs")
    split_parser.add_argument("input", help="PDF file to split")
    split_parser.add_argument("-o", "--output-dir", help="Directory to write split pages")
    split_parser.set_defaults(command="split")

    compress_parser = subparsers.add_parser("compress", aliases=["cmp"], help="Reduce a PDF by removing unused objects and metadata")
    compress_parser.add_argument("input", help="PDF file to compress")
    compress_parser.add_argument("-o", "--output", help="Output PDF path")
    compress_parser.set_defaults(command="compress")

    excel_parser = subparsers.add_parser("excel-to-pdf", aliases=["etp"], help="Convert Excel workbooks to PDF")
    excel_parser.add_argument("input", help="Excel workbook to convert")
    excel_parser.add_argument("-o", "--output", help="Output PDF path")
    excel_parser.set_defaults(command="excel-to-pdf")

    word_parser = subparsers.add_parser("word-to-pdf", aliases=["wtp"], help="Convert Word documents to PDF")
    word_parser.add_argument("input", help="Word document to convert")
    word_parser.add_argument("-o", "--output", help="Output PDF path")
    word_parser.set_defaults(command="word-to-pdf")

    image_to_pdf_parser = subparsers.add_parser("image-to-pdf", aliases=["itp"], help="Convert images to PDF")
    image_to_pdf_parser.add_argument("inputs", nargs="+", help="Image files to combine into a PDF")
    image_to_pdf_parser.add_argument("-o", "--output", help="Output PDF path")
    image_to_pdf_parser.set_defaults(command="image-to-pdf")

    pdf_to_image_parser = subparsers.add_parser("pdf-to-image", aliases=["pti"], help="Convert a PDF to image files")
    pdf_to_image_parser.add_argument("input", help="PDF file to render")
    pdf_to_image_parser.add_argument("-o", "--output-dir", help="Directory to write image files")
    pdf_to_image_parser.set_defaults(command="pdf-to-image")

    lock_parser = subparsers.add_parser("lock", aliases=["lk"], help="Encrypt a PDF")
    lock_parser.add_argument("input", help="PDF file to lock")
    lock_parser.add_argument("-o", "--output", help="Output PDF path")
    lock_parser.add_argument("--password", required=True, help="Password to protect the PDF")
    lock_parser.set_defaults(command="lock")

    unlock_parser = subparsers.add_parser("unlock", aliases=["ul"], help="Decrypt a PDF")
    unlock_parser.add_argument("input", help="PDF file to unlock")
    unlock_parser.add_argument("-o", "--output", help="Output PDF path")
    unlock_parser.add_argument("--password", required=True, help="Password for the encrypted PDF")
    unlock_parser.set_defaults(command="unlock")

    ocr_parser = subparsers.add_parser("ocr", aliases=["txt"], help="Extract text from images or PDFs")
    ocr_parser.add_argument("input", help="Image or PDF file to OCR")
    ocr_parser.add_argument("-o", "--output", help="Output text file path")
    ocr_parser.add_argument("--mode", choices=["auto", "image", "pdf"], default="auto", help="OCR source mode")
    ocr_parser.set_defaults(command="ocr")

    parser.add_argument("input", nargs="?", help="File to convert (legacy shorthand for convert)")
    parser.add_argument("-o", "--output", help="Output file path")
    parser.add_argument("-v", "--version", action="version", version="%(prog)s 0.1.0", help="Show version")
    parser.add_argument("--verbose", action="store_true", help="Show verbose logs")
    return parser


def app(argv: Sequence[str] | None = None) -> int:
    load_builtin_converters()
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    print_banner()

    if getattr(args, "command", None) is None and not args.input:
        return interactive_mode()

    try:
        if getattr(args, "command", None) is None:
            args = argparse.Namespace(command="convert", input=args.input, output=args.output, verbose=getattr(args, "verbose", False))

        result = run_operation(args)
    except ConvertXError as exc:
        parser.exit(1, f"convertx: {exc}\n")

    if getattr(args, "verbose", False):
        print(result.message)
        for output_path in result.output_paths:
            print(output_path)
    else:
        if len(result.output_paths) == 1:
            print(result.output_paths[0])
        else:
            print(result.message)

    return 0


if __name__ == "__main__":
    raise SystemExit(app())
