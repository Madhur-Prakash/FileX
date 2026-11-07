"""Command line entrypoint for FileX."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from .exceptions import ConvertXError
from .output import startup_animation
from .converters import load_builtin_converters
from .operations import run_operation
from .interactive import interactive_mode
from . import __version__
from . import config as _cfg


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="filex", description="Offline document conversion CLI")
    subparsers = parser.add_subparsers(dest="command")

    convert_parser = subparsers.add_parser("convert", aliases=["c"], help="Convert one file to another format")
    convert_parser.add_argument("input", help="File to convert")
    convert_parser.add_argument("-o", "--output", help="Output file path")
    convert_parser.set_defaults(command="convert")

    merge_parser = subparsers.add_parser("merge", aliases=["m"], help="Merge PDF files")
    merge_parser.add_argument("inputs", nargs="+", help="PDF files to merge")
    merge_parser.add_argument("-o", "--output", help="Output PDF path")
    merge_parser.set_defaults(command="merge")

    split_parser = subparsers.add_parser("split", aliases=["sp"], help="Split a PDF into pages or page chunks")
    split_parser.add_argument("input", help="PDF file to split")
    split_parser.add_argument("-o", "--output-dir", help="Directory to write split files")
    split_parser.add_argument(
        "--pages-per-file",
        "--chunk",
        dest="chunk",
        type=int,
        default=1,
        metavar="N",
        help="Pages per output file (default: 1 - one file per page)",
    )
    split_parser.set_defaults(command="split")

    compress_parser = subparsers.add_parser("compress", aliases=["cmp"], help="Reduce file size of a PDF, image, DOCX, video, or ZIP")
    compress_parser.add_argument("input", help="PDF, image (JPEG/PNG/WebP/AVIF/HEIC/GIF/TIFF/BMP/ICO), DOCX, video (MP4/MOV/MKV/WebM…), or ZIP file to compress")
    compress_parser.add_argument("-o", "--output", help="Output file path")
    compress_mode = compress_parser.add_mutually_exclusive_group()
    compress_mode.add_argument("--quality", type=int, default=85, metavar="1-100",
                               help="Image quality for lossy compression (default: 85; 100 = structure-only, no image re-encoding)")
    compress_mode.add_argument("--mode", choices=["balanced", "maximum", "high", "lossless"],
                               help="A preset instead of a number: balanced, maximum (compression), high (quality) or lossless")
    compress_mode.add_argument("--target-size", dest="target_size_mb", type=float, metavar="MB",
                               help="Compress to fit within this size in MB (e.g. 20). Auto-selects settings; mutually exclusive with --quality")
    compress_parser.add_argument("--format", dest="image_format", choices=["auto", "original", "jpeg", "webp", "avif", "jxl", "png"],
                                 help="Images: output format (default: auto, which keeps the format unless it has no compression of its own)")
    compress_parser.add_argument("--video-codec", dest="video_codec", choices=["auto", "copy", "h264", "hevc", "av1", "vp9"],
                                 help="Videos: codec (default: auto, which keeps the source's codec family)")
    compress_parser.set_defaults(command="compress", target_size_mb=None, mode=None, image_format=None, video_codec=None)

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

    img_convert_parser = subparsers.add_parser(
        "img-convert", aliases=["imgc"],
        help="Convert between image formats (jpg, png, webp, bmp, tiff) and rasterize SVG",
    )
    img_convert_parser.add_argument("input", help="Image or SVG file to convert")
    img_convert_parser.add_argument("-o", "--output", required=True, help="Output image file path (extension selects the target format)")
    img_convert_parser.add_argument("--scale", type=float, default=2.0, help="Render scale for SVG sources (default: 2.0); ignored for raster sources")
    img_convert_parser.set_defaults(command="img-convert")

    remove_bg_parser = subparsers.add_parser(
        "remove-bg", aliases=["rbg"],
        help="Remove the background from a photo",
    )
    remove_bg_parser.add_argument("input", help="Image file (jpg, png, webp, bmp, tiff) to remove the background from")
    remove_bg_parser.add_argument("-o", "--output", help="Output image path - must be .png, .webp, or .tiff (needs transparency)")
    remove_bg_parser.set_defaults(command="remove-bg")

    change_bg_parser = subparsers.add_parser(
        "change-bg", aliases=["cbg"],
        help="Replace a photo's background with a solid color",
    )
    change_bg_parser.add_argument("input", help="Image file (jpg, png, webp, bmp, tiff) to change the background of")
    change_bg_parser.add_argument("-o", "--output", help="Output image path")
    change_bg_parser.add_argument("--color", required=True, help="Solid color name (e.g. 'red') or hex code (e.g. '#ff5733')")
    change_bg_parser.set_defaults(command="change-bg")

    favicon_parser = subparsers.add_parser(
        "favicon", aliases=["fav"],
        help="Generate a multi-resolution .ico favicon from any image (via ImageMagick)",
    )
    favicon_parser.add_argument("input", help="Image or SVG file to build the favicon from")
    favicon_parser.add_argument("-o", "--output", help="Output .ico path")
    favicon_parser.add_argument(
        "--sizes", default="16,32,48,64,256",
        help="Comma-separated icon sizes in pixels (default: 16,32,48,64,256)",
    )
    favicon_parser.set_defaults(command="favicon")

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
    ocr_parser.add_argument("--tesseract-path", dest="tesseract_path", metavar="PATH", help="Path to tesseract.exe (overrides saved config and env vars)")
    ocr_parser.set_defaults(command="ocr")

    config_parser = subparsers.add_parser("config", aliases=["cfg"], help="Manage FileX configuration")
    config_sub = config_parser.add_subparsers(dest="config_action")

    _config_keys = ["tesseract-path", "ffmpeg-path", "libreoffice-path", "imagemagick-path"]

    config_set = config_sub.add_parser("set", help="Set a configuration value")
    config_set.add_argument("key", choices=_config_keys, help="Configuration key")
    config_set.add_argument("value", help="Value to store")

    config_get = config_sub.add_parser("get", help="Get a configuration value")
    config_get.add_argument("key", choices=_config_keys, help="Configuration key")

    config_sub.add_parser("show", help="Show all saved configuration")

    config_unset = config_sub.add_parser("unset", help="Remove a configuration value")
    config_unset.add_argument("key", choices=_config_keys, help="Configuration key to remove")

    config_sub.add_parser("check", help="Show the resolved paths for all tools")

    config_parser.set_defaults(command="config")

    tesseract_parser = subparsers.add_parser("tesseract", help="Manage the Tesseract binary path")
    tesseract_sub = tesseract_parser.add_subparsers(dest="tesseract_action")

    tesseract_set = tesseract_sub.add_parser("set-path", help="Save the Tesseract binary path")
    tesseract_set.add_argument("path", metavar="PATH", help="Path to tesseract.exe")

    tesseract_sub.add_parser("check", help="Show the resolved Tesseract path and whether it exists")
    tesseract_sub.add_parser("unset-path", help="Remove the saved Tesseract path")

    tesseract_parser.set_defaults(command="tesseract")

    ffmpeg_parser = subparsers.add_parser("ffmpeg", help="Manage the ffmpeg binary path")
    ffmpeg_sub = ffmpeg_parser.add_subparsers(dest="ffmpeg_action")

    ffmpeg_set = ffmpeg_sub.add_parser("set-path", help="Save the ffmpeg binary path")
    ffmpeg_set.add_argument("path", metavar="PATH", help="Path to ffmpeg executable")

    ffmpeg_sub.add_parser("check", help="Show the resolved ffmpeg path and whether it exists")
    ffmpeg_sub.add_parser("unset-path", help="Remove the saved ffmpeg path")

    ffmpeg_parser.set_defaults(command="ffmpeg")

    lo_parser = subparsers.add_parser("libreoffice", help="Manage the LibreOffice soffice binary path")
    lo_sub = lo_parser.add_subparsers(dest="libreoffice_action")

    lo_set = lo_sub.add_parser("set-path", help="Save the soffice binary path")
    lo_set.add_argument("path", metavar="PATH", help="Path to soffice executable")

    lo_sub.add_parser("check", help="Show the resolved soffice path and whether it exists")
    lo_sub.add_parser("unset-path", help="Remove the saved soffice path")

    lo_parser.set_defaults(command="libreoffice")

    magick_parser = subparsers.add_parser("imagemagick", help="Manage the ImageMagick (magick) binary path")
    magick_sub = magick_parser.add_subparsers(dest="imagemagick_action")

    magick_set = magick_sub.add_parser("set-path", help="Save the ImageMagick binary path")
    magick_set.add_argument("path", metavar="PATH", help="Path to magick executable")

    magick_sub.add_parser("check", help="Show the resolved ImageMagick path and whether it exists")
    magick_sub.add_parser("unset-path", help="Remove the saved ImageMagick path")

    magick_parser.set_defaults(command="imagemagick")

    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}", help="Show version")
    parser.add_argument("--verbose", action="store_true", help="Show verbose logs")
    return parser


_KEY_MAP = {
    "tesseract-path": _cfg.TESSERACT_PATH_KEY,
    "ffmpeg-path": _cfg.FFMPEG_PATH_KEY,
    "libreoffice-path": _cfg.LIBREOFFICE_PATH_KEY,
    "imagemagick-path": _cfg.IMAGEMAGICK_PATH_KEY,
}


def _print_libreoffice_check() -> None:
    from .services.libreoffice_tools import _candidate_paths, resolve_libreoffice_path

    resolved = resolve_libreoffice_path()
    if resolved:
        path, source = resolved
        print(f"LibreOffice found ({source}): {path}")
    else:
        print("LibreOffice not found. Checked:")
        for candidate, source in _candidate_paths():
            print(f"  [{source}] {candidate}")
        print("Set a path with:  filex libreoffice set-path <path>")


def _print_ffmpeg_check() -> None:
    from .services.video_tools import _candidate_paths, resolve_ffmpeg_path

    resolved = resolve_ffmpeg_path()
    if resolved:
        path, source = resolved
        print(f"ffmpeg found ({source}): {path}")
    else:
        print("ffmpeg not found. Checked:")
        for candidate, source in _candidate_paths():
            print(f"  [{source}] {candidate}")
        print("Set a path with:  filex ffmpeg set-path <path>")


def _print_imagemagick_check() -> None:
    from .services.favicon_tools import _candidate_paths, resolve_imagemagick_path

    resolved = resolve_imagemagick_path()
    if resolved:
        path, source = resolved
        print(f"ImageMagick found ({source}): {path}")
    else:
        print("ImageMagick not found. Checked:")
        for candidate, source in _candidate_paths():
            print(f"  [{source}] {candidate}")
        print("Set a path with:  filex imagemagick set-path <path>")


def _print_tesseract_check() -> None:
    from .services.ocr import _candidate_paths, resolve_tesseract_path

    resolved = resolve_tesseract_path()
    if resolved:
        path, source = resolved
        print(f"Tesseract found ({source}): {path}")
    else:
        print("Tesseract not found. Checked:")
        for candidate, source in _candidate_paths():
            print(f"  [{source}] {candidate}")
        print("Set a path with:  filex tesseract set-path <path>")


def _handle_config(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    action = getattr(args, "config_action", None)

    if action == "set":
        internal_key = _KEY_MAP[args.key]
        _cfg.set_value(internal_key, args.value)
        print(f"Saved {args.key} = {args.value}")
        return 0

    if action == "get":
        internal_key = _KEY_MAP[args.key]
        value = _cfg.get(internal_key)
        if value is None:
            print(f"{args.key} is not set")
        else:
            print(value)
        return 0

    if action == "show":
        data = _cfg.all_values()
        if not data:
            print("No configuration saved.")
        else:
            for k, v in data.items():
                display_key = next((dk for dk, ik in _KEY_MAP.items() if ik == k), k)
                print(f"{display_key} = {v}")
        return 0

    if action == "unset":
        internal_key = _KEY_MAP[args.key]
        removed = _cfg.unset(internal_key)
        print(f"Removed {args.key}" if removed else f"{args.key} was not set")
        return 0

    if action == "check":
        _print_tesseract_check()
        print()
        _print_ffmpeg_check()
        print()
        _print_libreoffice_check()
        print()
        _print_imagemagick_check()
        return 0

    parser.parse_args(["config", "--help"])
    return 0


def _handle_ffmpeg(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    action = getattr(args, "ffmpeg_action", None)

    if action == "set-path":
        _cfg.set_value(_cfg.FFMPEG_PATH_KEY, args.path)
        print(f"Saved ffmpeg path = {args.path}")
        return 0

    if action == "check" or action is None:
        _print_ffmpeg_check()
        return 0

    if action == "unset-path":
        removed = _cfg.unset(_cfg.FFMPEG_PATH_KEY)
        print("Removed ffmpeg path" if removed else "ffmpeg path was not set")
        return 0

    parser.parse_args(["ffmpeg", "--help"])
    return 0


def _handle_libreoffice(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    action = getattr(args, "libreoffice_action", None)

    if action == "set-path":
        _cfg.set_value(_cfg.LIBREOFFICE_PATH_KEY, args.path)
        print(f"Saved libreoffice path = {args.path}")
        return 0

    if action == "check" or action is None:
        _print_libreoffice_check()
        return 0

    if action == "unset-path":
        removed = _cfg.unset(_cfg.LIBREOFFICE_PATH_KEY)
        print("Removed libreoffice path" if removed else "libreoffice path was not set")
        return 0

    parser.parse_args(["libreoffice", "--help"])
    return 0


def _handle_imagemagick(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    action = getattr(args, "imagemagick_action", None)

    if action == "set-path":
        _cfg.set_value(_cfg.IMAGEMAGICK_PATH_KEY, args.path)
        print(f"Saved imagemagick path = {args.path}")
        return 0

    if action == "check" or action is None:
        _print_imagemagick_check()
        return 0

    if action == "unset-path":
        removed = _cfg.unset(_cfg.IMAGEMAGICK_PATH_KEY)
        print("Removed imagemagick path" if removed else "imagemagick path was not set")
        return 0

    parser.parse_args(["imagemagick", "--help"])
    return 0


def _handle_tesseract(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    action = getattr(args, "tesseract_action", None)

    if action == "set-path":
        _cfg.set_value(_cfg.TESSERACT_PATH_KEY, args.path)
        print(f"Saved tesseract path = {args.path}")
        return 0

    if action == "check" or action is None:
        _print_tesseract_check()
        return 0

    if action == "unset-path":
        removed = _cfg.unset(_cfg.TESSERACT_PATH_KEY)
        print("Removed tesseract path" if removed else "tesseract path was not set")
        return 0

    parser.parse_args(["tesseract", "--help"])
    return 0


_SUBCOMMANDS = {
    "convert", "c", "merge", "m", "split", "sp", "compress", "cmp",
    "excel-to-pdf", "etp", "word-to-pdf", "wtp", "image-to-pdf", "itp",
    "pdf-to-image", "pti", "img-convert", "imgc", "remove-bg", "rbg", "change-bg", "cbg",
    "favicon", "fav",
    "lock", "lk", "unlock", "ul", "ocr", "txt",
    "config", "cfg", "tesseract", "ffmpeg", "libreoffice", "imagemagick",
}


def app(argv: Sequence[str] | None = None) -> int:
    load_builtin_converters()

    raw = list(argv) if argv is not None else sys.argv[1:]

    # Legacy shorthand: `filex file.pdf` → inject "convert" before the file
    first_pos = next((i for i, a in enumerate(raw) if not a.startswith("-")), None)
    if first_pos is not None and raw[first_pos] not in _SUBCOMMANDS:
        raw = raw[:first_pos] + ["convert"] + raw[first_pos:]

    parser = build_parser()
    args = parser.parse_args(raw)

    is_interactive = getattr(args, "command", None) is None

    if is_interactive:
        startup_animation(keep_art=True)
        return interactive_mode()

    if getattr(args, "command", None) == "config":
        return _handle_config(args, parser)

    if getattr(args, "command", None) == "tesseract":
        return _handle_tesseract(args, parser)

    if getattr(args, "command", None) == "ffmpeg":
        return _handle_ffmpeg(args, parser)

    if getattr(args, "command", None) == "libreoffice":
        return _handle_libreoffice(args, parser)

    if getattr(args, "command", None) == "imagemagick":
        return _handle_imagemagick(args, parser)

    try:
        result = run_operation(args)
    except ConvertXError as exc:
        parser.exit(1, f"filex: {exc}\n")

    if getattr(args, "verbose", False):
        print(result.message)
        for output_path in result.output_paths:
            print(output_path)
    else:
        if len(result.output_paths) == 1:
            print(f"File saved to {result.output_paths[0]}")
        else:
            print(result.message)
            if result.output_paths:
                print(f"Files saved to {result.output_paths[0].parent}")

    return 0


if __name__ == "__main__":
    raise SystemExit(app())
