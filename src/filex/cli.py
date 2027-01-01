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


def _number(kind: type, low: float, high: float):
    """An argparse type: a number of ``kind`` from ``low`` to ``high``, with a clear error."""
    def parse(text: str):
        try:
            value = kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} isn't a number") from None
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"{text} is out of range: use {low:g} to {high:g}")
        return value
    return parse


def _resolution(text: str) -> int | None:
    """A video's short side: '4k', '1080p', '720' or 'original'."""
    value = text.strip().lower().removesuffix("p")
    if value == "original":
        return None
    if value == "4k":
        return 2160
    return _number(int, 144, 4320)(value)


def _step_action(effect_id: str) -> type[argparse.Action]:
    """An argparse action that adds this effect to ``steps``, keeping the order the flags
    were written in: ImageMagick applies effects one after another, so order matters."""
    class StepAction(argparse.Action):
        def __call__(self, parser, namespace, values, option_string=None) -> None:
            value = values if isinstance(values, str) else None
            namespace.steps = [*(getattr(namespace, "steps", None) or []), (effect_id, value)]

    return StepAction


def _add_magick_parsers(subparsers) -> None:
    """``filex magick`` (effects for one image) and ``filex montage`` (several into one),
    with one flag per effect in the ImageMagick wrapper's catalogue."""
    from .services import magick_tools

    magick = subparsers.add_parser(
        "magick", aliases=["mg"], help="Apply ImageMagick effects to an image (blur, sepia, sketch, border...)",
        description="Apply one or more ImageMagick effects to an image. Effects run in the order you write "
                    "them. A flag alone uses the default shown; give a value to change it, and separate several "
                    "values with commas (--border 20,black). The original is never changed.",
        epilog="Examples:  filex magick photo.jpg --grayscale --blur 3 -o soft.jpg   |   "
               "filex magick logo.png --trim --border 20,white --shadow -o logo_framed.png   |   "
               "filex magick --list")
    magick.add_argument("input", nargs="?", help="Image to work on")
    magick.add_argument("-o", "--output", help="Output image path; its extension chooses the format "
                                               "(default: <name>_magick.<ext> in the current folder)")
    magick.add_argument("--list", dest="list_effects", action="store_true",
                        help="List every effect with its values and defaults")
    for group_name in magick_tools.GROUPS:
        group = magick.add_argument_group(group_name.lower())
        for effect in magick_tools.EFFECTS:
            if effect.group != group_name:
                continue
            defaults = ", ".join(f"{param.name} {param.show(param.default)}" for param in effect.params)
            # argparse fills help text with %-formatting, so a literal "50%" must be doubled.
            text = (effect.hint + (f" (default: {defaults})" if defaults else "")).replace("%", "%%")
            if effect.params:
                group.add_argument(f"--{effect.id}", action=_step_action(effect.id), nargs="?", dest=argparse.SUPPRESS,
                                   metavar=effect.usage(), help=text)
            else:
                group.add_argument(f"--{effect.id}", action=_step_action(effect.id), nargs=0, dest=argparse.SUPPRESS,
                                   help=text)
    magick.add_argument("--raw", action=_step_action(magick_tools.RAW), dest=argparse.SUPPRESS, metavar="ARGS",
                        help="ImageMagick's own arguments, for anything not listed here, in quotes: "
                             "--raw \"-sepia-tone 80%% -flop\"")
    magick.set_defaults(command="magick", steps=None)

    montage = subparsers.add_parser(
        "montage", aliases=["mnt"],
        help="Combine images into a contact sheet, a row, a column or an animated GIF (via ImageMagick)",
        description="Combine several images into one. Give image files, or a folder to use every image directly "
                    "inside it, in name order.")
    montage.add_argument("inputs", nargs="+", help="Image files, or folders of images")
    montage.add_argument("-o", "--output", help="Output path (default: <first name>_<layout>.jpg, or .gif for an "
                                                "animation, in the current folder)")
    montage.add_argument("--layout", choices=list(magick_tools.LAYOUTS), default="grid",
                         help="grid: a contact sheet of thumbnails (default); row: side by side; column: stacked; "
                              "gif: an animation, one image per frame")
    montage.add_argument("--columns", type=_number(int, 1, 100), metavar="N",
                         help="grid: thumbnails across (default: as square as possible)")
    montage.add_argument("--size", type=_number(int, 16, 8000), metavar="PX",
                         help="grid: thumbnail size (default: 320). row: every image this tall. column: every image "
                              "this wide. gif: frame size (default: 480)")
    montage.add_argument("--gap", type=_number(int, 0, 400), default=8, metavar="PX",
                         help="grid: space around each thumbnail (default: 8)")
    montage.add_argument("--background", default="white", metavar="COLOUR",
                         help="Colour behind and between the images: a name or a hex code (default: white)")
    montage.add_argument("--labels", action="store_true", help="grid: print each file's name under its thumbnail")
    montage.add_argument("--delay", type=_number(int, 10, 60000), default=500, metavar="MS",
                         help="gif: how long each frame shows, in milliseconds (default: 500)")
    montage.set_defaults(command="montage")


def _print_pdf_text(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """``filex pdf-edit --list``: the text as the PDF holds it, piece by piece, so a --replace
    can name a piece that exists."""
    from pathlib import Path

    from .services import pdf_text_edit as pte

    page = None
    try:
        for run in pte.page_runs(Path(args.input).expanduser()):
            if args.page and run.page + 1 != args.page:
                continue
            if run.page != page:
                page = run.page
                print(f"Page {page + 1}")
            style = "".join(flag for flag, on in (("B", run.bold), ("I", run.italic)) if on)
            print(f"  {run.text.strip()[:60]:<62}{run.font[:28]:<30}{run.size:>6.1f} pt {style}".rstrip())
    except ConvertXError as exc:
        parser.exit(1, f"filex: {exc}\n")
    if page is None:
        print("No text found. A scanned page is a picture of text: filex ocr reads it.")
    return 0


def _print_effects() -> None:
    """``filex magick --list``: every effect, its flag, values and defaults."""
    from .services import magick_tools

    for group_name in magick_tools.GROUPS:
        print(group_name)
        for effect in magick_tools.EFFECTS:
            if effect.group != group_name:
                continue
            flag = f"--{effect.id}" + (f" {effect.usage()}" if effect.params else "")
            print(f"  {flag:<34}{effect.hint}")
            for param in effect.params:
                limits = f", {param.low:g} to {param.high:g}" if param.kind == "number" else ""
                print(f"  {'':<34}  {param.name}: default {param.show(param.default)}{limits}")
        print()
    print("A flag alone uses its defaults. Effects run in the order written.")
    print("Anything else ImageMagick can do: --raw \"<its own arguments>\"")



def _add_order_options(parser) -> None:
    """--sort and --reverse, for the commands that put several files into one."""
    parser.add_argument("--sort", choices=["given", "name", "date", "size"], default="given",
                        help="The order the files go in: given (as typed; a folder's files in name order), name "
                             "(natural: 2 before 10), date (oldest modified first) or size (smallest first). "
                             "Default: given")
    parser.add_argument("--reverse", action="store_true", help="Turn the order round")


def _add_edit_commands(subparsers) -> None:
    """The desktop app's tools and editors, from the command line."""
    mute = subparsers.add_parser("mute", aliases=["mu"], help="Remove the sound from a video",
                                 description="The same video without its sound. The picture is copied, not re-encoded.")
    mute.add_argument("input", help="Video file")
    mute.add_argument("-o", "--output", help="Output path (default: <name>_muted.<ext> in the current folder)")
    mute.set_defaults(command="mute")

    mark = subparsers.add_parser("watermark", aliases=["wm"], help="Stamp text diagonally across every PDF page")
    mark.add_argument("input", help="PDF file")
    mark.add_argument("--text", default="CONFIDENTIAL", help="The text (default: CONFIDENTIAL)")
    mark.add_argument("--opacity", type=int, default=15, metavar="5-60",
                      help="How strong, in per cent: 5 is faint, 60 is strong (default: 15)")
    mark.add_argument("-o", "--output", help="Output PDF (default: <name>_watermarked.pdf in the current folder)")
    mark.set_defaults(command="watermark")

    pages = subparsers.add_parser(
        "pages", aliases=["pg"], help="Reorder, rotate, delete or extract a PDF's pages",
        description="Organize a PDF's pages, as Organize Pages does in the desktop app. Page numbers are those of "
                    "the original: 1,3-5,last. The original is never changed.",
        epilog="Examples:  filex pages a.pdf --list   |   filex pages a.pdf --order 3,1,2   |   "
               "filex pages a.pdf --rotate 2:90 --delete 5   |   filex pages a.pdf --extract 1-3 -o first.pdf")
    pages.add_argument("input", help="PDF file")
    pages.add_argument("--list", action="store_true", help="Show the pages, their size and rotation, and stop")
    pages.add_argument("--order", metavar="PAGES", help="The new order, such as 3,1,2; pages not listed follow as they were")
    pages.add_argument("--rotate", action="append", metavar="PAGES:DEGREES",
                       help="Turn pages by 90, 180, 270 or -90 degrees, such as 2:90 or 1-3:-90; repeat for more")
    pages.add_argument("--delete", metavar="PAGES", help="Pages to leave out, such as 4,7-9")
    pages.add_argument("--extract", metavar="PAGES",
                       help="Keep only these pages, in this order, as a new PDF (with --rotate if wanted)")
    pages.add_argument("-o", "--output", help="Output PDF (default: <name>_organized.pdf, or <name>_extract.pdf)")
    pages.set_defaults(command="pages")

    meta = subparsers.add_parser(
        "metadata", aliases=["meta"], help="See, edit or remove metadata of images, PDFs or Word documents",
        description="With no options, shows the details. Images: --strip saves a copy without all metadata, or "
                    "set --title, --artist, --copyright, --description, --date-taken to edit individual fields. "
                    "PDFs: set --title, --author, --subject, --keywords, --creator or --producer, or --clear them all. "
                    "Word documents (DOCX): set --title, --author, --subject, --keywords, --description or --category. "
                    "The original is never changed.")
    meta.add_argument("input", help="Image, PDF or DOCX")
    meta.add_argument("--strip", action="store_true", help="Image: save a copy without its metadata")
    for name in ("title", "author", "subject", "keywords", "creator", "producer"):
        meta.add_argument(f"--{name}", help=f"PDF/DOCX: set the {name}")
    meta.add_argument("--artist", help="Image: set the artist")
    meta.add_argument("--copyright", help="Image: set the copyright")
    meta.add_argument("--description", help="Image/DOCX: set the description")
    meta.add_argument("--date-taken", dest="date_taken", help="Image: set the date taken (YYYY:MM:DD HH:MM:SS)")
    meta.add_argument("--category", help="DOCX: set the category")
    meta.add_argument("--clear", action="store_true", help="PDF/DOCX: empty every property (fields you set are kept)")
    meta.add_argument("-o", "--output", help="Output path (default: <name>_clean.<ext> or <name>_edited.<ext>)")
    meta.set_defaults(command="metadata")

    redact = subparsers.add_parser(
        "redact", aliases=["rd"], help="Black out, blur or pixelate areas of an image, or remove them from a PDF",
        description="Images: cover areas in black, pixelated or blurred. PDFs: the text, pictures and drawings under "
                    "each box are removed from the file, not just covered; --text finds words to remove on every page. "
                    "Positions are pixels (images) or points (PDFs), or percentages such as 10%.",
        epilog='Examples:  filex redact id.jpg --box 40,60,300,80 --style blur   |   '
               'filex redact form.pdf --text "Account number" --box 1:72,700,200,30')
    redact.add_argument("input", help="Image or PDF")
    redact.add_argument("--box", action="append", metavar="BOX",
                        help="Image: x,y,width,height. PDF: PAGES:x,y,width,height, such as 1:72,72,200,40 or "
                             "1-3:0,0,100%%,10%%. Repeat for more")
    redact.add_argument("--text", action="append", metavar="WORDS", help="PDF: remove every place these words appear; repeat for more")
    redact.add_argument("--style", choices=["black", "pixelate", "blur"], default="black",
                        help="Images only: how to cover (default: black). PDFs are always black")
    redact.add_argument("-o", "--output", help="Output path (default: <name>_redacted.<ext>)")
    redact.set_defaults(command="redact")

    crop = subparsers.add_parser("crop", aliases=["cr"], help="Crop an image to a box or an aspect ratio")
    crop.add_argument("input", help="Image file")
    crop.add_argument("--box", metavar="x,y,width,height", help="The area to keep, in pixels or percentages")
    crop.add_argument("--ratio", choices=["1:1", "16:9", "9:16", "4:3", "3:4"],
                      help="The largest centred area of this shape")
    crop.add_argument("-o", "--output", help="Output path (default: <name>_cropped.<ext>)")
    crop.set_defaults(command="crop")

    edit = subparsers.add_parser(
        "edit", aliases=["ed"], help="Rotate, flip, black and white, brightness, contrast, saturation, sharpness, resize",
        description="The desktop app's Edit, applied in this order: rotate, flip, the sliders, black and white, resize.")
    edit.add_argument("input", help="Image file")
    edit.add_argument("--rotate", type=int, choices=[90, 180, 270, -90], help="Turn clockwise by this many degrees")
    edit.add_argument("--flip", action="append", choices=["horizontal", "vertical"], help="Mirror; repeat for both")
    edit.add_argument("--grayscale", action="store_true", help="Black and white")
    for name in ("brightness", "contrast", "saturation", "sharpness"):
        edit.add_argument(f"--{name}", type=int, metavar="-100..100", help=f"{name.capitalize()}, from -100 to 100")
    size = edit.add_mutually_exclusive_group()
    size.add_argument("--resize", metavar="WxH", help="New size in pixels, such as 1920x1080")
    size.add_argument("--width", type=int, help="New width; the height follows")
    size.add_argument("--height", type=int, help="New height; the width follows")
    edit.add_argument("-o", "--output", help="Output path (default: <name>_edited.<ext>)")
    edit.set_defaults(command="edit")

    note = subparsers.add_parser(
        "annotate", aliases=["an"], help="Draw arrows, boxes, ellipses, highlights, lines and text on an image",
        description="The desktop app's Annotate marks, at given positions (pixels or percentages). Every option can be "
                    "repeated; one colour and width are used for all marks of a run.",
        epilog='Example:  filex annotate shot.png --arrow 10%,10%,40%,35% --rect 400,300,200,120 --text "60,80,Look here"')
    note.add_argument("input", help="Image file")
    note.add_argument("--arrow", action="append", metavar="x1,y1,x2,y2", help="An arrow pointing at x2,y2")
    note.add_argument("--line", action="append", metavar="x1,y1,x2,y2", help="A straight pen line")
    note.add_argument("--highlight", action="append", metavar="x1,y1,x2,y2", help="A see-through highlighter stroke")
    note.add_argument("--rect", action="append", metavar="x,y,width,height", help="A box outline")
    note.add_argument("--ellipse", action="append", metavar="x,y,width,height", help="An ellipse outline")
    note.add_argument("--text", action="append", metavar="x,y,TEXT", help="Text, its baseline starting at x,y")
    note.add_argument("--color", default="red",
                      help="red, orange, yellow, green, blue, purple, black, white, or #rrggbb (default: red)")
    note.add_argument("--width", type=float, help="Stroke width in pixels; text is 6 times taller (default: sized to the image)")
    note.add_argument("-o", "--output", help="Output path (default: <name>_annotated.<ext>)")
    note.set_defaults(command="annotate")

    frame = subparsers.add_parser(
        "add-bg", aliases=["abg"], help="Frame an image on a gradient, colour or picture, with corners and a shadow",
        description="The desktop app's Add BG. Defaults follow the image's size: padding a tenth of its longest side, "
                    "corners a 25th of its shortest, a shadow a 60th of its longest. Saved as PNG.")
    frame.add_argument("input", help="Image file")
    frame.add_argument("--gradient", type=int, metavar="1-8", help="One of the app's eight gradients (default: 1)")
    frame.add_argument("--colors", metavar="C1,C2,...", help="Your own gradient, such as #f6d365,#fda085")
    frame.add_argument("--angle", type=float, default=135.0, help="Gradient direction in degrees (default: 135)")
    frame.add_argument("--solid", metavar="COLOR", help="A solid colour instead, such as white or #1b1b1f")
    frame.add_argument("--picture", metavar="PATH", help="A picture instead, filling the background")
    frame.add_argument("--padding", type=int, help="Space around the image, in pixels")
    frame.add_argument("--radius", type=int, help="Rounded corners, in pixels (0 for square)")
    frame.add_argument("--shadow", type=int, help="Shadow softness, in pixels (0 for none)")
    frame.add_argument("--ratio", choices=["auto", "1:1", "16:9", "4:5", "9:16"], default="auto",
                       help="Shape of the result (default: auto, just the padding)")
    frame.add_argument("-o", "--output", help="Output PNG (default: <name>_with_background.png)")
    frame.set_defaults(command="add-bg")

    docx = subparsers.add_parser("image-to-docx", aliases=["itd"],
                                 help="Put images, or the images in a folder, into one Word document")
    docx.add_argument("inputs", nargs="+", help="Image files, or a folder to use the images inside it")
    docx.add_argument("-o", "--output", help="Output DOCX path, which names the new file")
    _add_order_options(docx)
    docx.set_defaults(command="image-to-docx")

def build_parser() -> argparse.ArgumentParser:
    from .services.compression import explain
    from .services.compression.models import Audio, CompressionSettings, Mode

    fit_under = CompressionSettings(mode=Mode.TARGET)

    parser = argparse.ArgumentParser(prog="filex", description="Offline document conversion CLI")
    subparsers = parser.add_subparsers(dest="command")

    convert_parser = subparsers.add_parser(
        "convert", aliases=["c"], help="Convert one file to another format",
        description="Convert a file to another format: the same conversions as the desktop app's Convert ring. "
                    "PDF to DOCX or TXT; images to PNG, JPG, WEBP, HEIC, AVIF, TIFF, BMP, ICO, PDF, DOCX or TXT (OCR); "
                    "SVG to PNG, JPG, WEBP, PDF or ICO; Word to PDF (DOCX also to TXT); Excel and PowerPoint to PDF; "
                    "video to MP4, GIF or MP3; audio to MP3, WAV, M4A or OGG; text (TXT, MD, CSV, LOG) to PDF or DOCX. "
                    "The format comes from --to, or from -o's extension.",
        epilog="Examples:  filex convert report.pdf   |   filex convert clip.mov --to gif   |   "
               "filex convert song.flac --to mp3   |   filex convert notes.md -o notes.docx")
    convert_parser.add_argument("input", help="File to convert")
    convert_parser.add_argument("-o", "--output", help="Output file path (its extension can choose the format)")
    convert_parser.add_argument("--to", metavar="FORMAT",
                                help="The format to make, such as pdf, docx, png, gif, mp3 (default: PDF to DOCX, "
                                     "an image, document, deck or text file to PDF, video to MP4, audio to MP3)")
    convert_parser.set_defaults(command="convert")

    merge_parser = subparsers.add_parser(
        "merge", aliases=["m"], help="Merge PDF files",
        description="Merge PDFs into one, in the order given (a folder's PDFs in name order), or sorted with --sort.",
        epilog="Examples:  filex merge b.pdf a.pdf c.pdf   |   filex merge *.pdf --sort name -o Report.pdf   |   "
               "filex merge scans --sort date --reverse")
    merge_parser.add_argument("inputs", nargs="+", help="PDF files to merge, or a folder to merge the PDFs inside it")
    merge_parser.add_argument("-o", "--output", help="Output PDF path, which names the new file")
    _add_order_options(merge_parser)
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

    compress_parser = subparsers.add_parser(
        "compress", aliases=["cmp"], help="Reduce file size of a PDF, image, DOCX, video, or ZIP",
        description="Compress a file. Images and videos go through the same compression engine as the desktop "
                    "app, with every option its Compress dialog has. PDF, DOCX and ZIP files use the mode or "
                    "--quality only.")
    compress_parser.add_argument("input", help="PDF, image (JPEG/PNG/WebP/AVIF/HEIC/GIF/TIFF/BMP/ICO), DOCX, video (MP4/MOV/MKV/WebM…), or ZIP file to compress")
    compress_parser.add_argument("-o", "--output", help="Output file path")

    how = compress_parser.add_argument_group("how much to compress (choose one; default: --quality 85)")
    compress_mode = how.add_mutually_exclusive_group()
    compress_mode.add_argument("--quality", type=int, default=85, metavar="1-100",
                               help="Your own quality, like the app's Custom quality (100 = lossless; for PDF/DOCX/ZIP "
                                    "100 = structure-only, no image re-encoding)")
    compress_mode.add_argument("--mode", choices=["balanced", "maximum", "high", "lossless"],
                               help="A preset instead of a number: balanced, maximum (compression), high (quality) or lossless")
    compress_mode.add_argument("--target-size", dest="target_size_mb", type=_number(float, 0.001, 1_000_000), metavar="MB",
                               help="The best quality that fits within this size in MB (e.g. 20)")
    how.add_argument("--allow-resize", action="store_true",
                     help="With --target-size: images and videos may be scaled down to reach the size")

    images = compress_parser.add_argument_group("images (ignored for other files)")
    images.add_argument("--format", dest="image_format", choices=["auto", "original", "jpeg", "webp", "avif", "jxl", "png"],
                        help="Output format (default: auto, which keeps the format unless it has no compression of its own)")
    images.add_argument("--image-compression", dest="image_kind", choices=["auto", "lossy", "lossless"],
                        help="Lossy or lossless (default: auto, from the mode)")
    images.add_argument("--image-quality", dest="image_quality", type=_number(int, 10, 100), metavar="10-100",
                        help="The image encoder's quality, on one scale for every format (default: from the mode: "
                             f"{explain.per_mode(lambda s: s.quality_scale())}, or your --quality)")
    images.add_argument("--effort", dest="image_effort", choices=["auto", "fast", "balanced", "maximum"],
                        help="How hard to work; maximum is slowest and smallest (default: auto)")
    images.add_argument("--keep-exif", action=argparse.BooleanOptionalAction, default=True,
                        help="Keep EXIF details: camera, date, location")
    images.add_argument("--keep-color-profile", dest="keep_icc", action=argparse.BooleanOptionalAction, default=True,
                        help="Keep the colour profile")
    images.add_argument("--keep-transparency", action=argparse.BooleanOptionalAction, default=True,
                        help="Keep transparency (off: transparent areas are put on white)")
    images.add_argument("--keep-orientation", action=argparse.BooleanOptionalAction, default=True,
                        help="Keep the orientation, so portrait photos stay upright")

    videos = compress_parser.add_argument_group("videos (ignored for other files)")
    videos.add_argument("--video-codec", dest="video_codec", choices=["auto", "copy", "h264", "hevc", "av1", "vp9"],
                        help="Codec (default: auto, which keeps the source's codec family; copy doesn't re-encode)")
    videos.add_argument("--container", dest="video_container", choices=["original", "mp4", "mkv", "webm", "mov"],
                        help="Container (default: original)")
    videos.add_argument("--crf", dest="video_crf", type=_number(int, 0, 63), metavar="0-63",
                        help="The encoder's own CRF (CQ on NVIDIA); lower is better quality and a bigger file. 0-51 "
                             "for H.264 and HEVC, 0-63 for AV1 and VP9 (default: measured per codec, High/Balanced/"
                             f"Maximum: {explain.crf_table()}; NVIDIA CQ {explain.crf_table(gpu=True)})")
    videos.add_argument("--speed", dest="video_speed", choices=["auto", "faster", "balanced", "slower"],
                        help="Encoder speed; slower makes smaller files (default: auto)")
    videos.add_argument("--resolution", dest="video_height", type=_resolution, metavar="HEIGHT",
                        help="The short side: 4k (2160), 1440, 1080, 720, or any from 144 to 4320 (default: original; "
                             "never scaled up)")
    videos.add_argument("--fps", dest="video_fps", type=_number(float, 1, 240), metavar="1-240",
                        help="Frame rate (default: original; never raised)")
    videos.add_argument("--audio", dest="video_audio", choices=["keep", "aac", "opus", "remove"],
                        help="Audio: keep the original stream, re-encode to AAC or Opus, or remove it (default: keep)")
    videos.add_argument("--audio-bitrate", dest="audio_kbps", type=_number(int, 32, 320), metavar="32-320",
                        help="Audio bitrate in kbps, when re-encoding audio (default: from the mode: AAC "
                             f"{explain.per_mode(lambda s: explain.default_audio_kbps(s.quality_scale(), Audio.AAC))}; "
                             "Opus three quarters of that)")
    videos.add_argument("--hardware", dest="video_hardware", choices=["auto", "cpu", "nvidia"],
                        help="Encode on the CPU or an NVIDIA GPU (default: auto, the GPU for long or large videos)")

    check = compress_parser.add_argument_group("quality check (images and videos)")
    check.add_argument("--no-quality-check", dest="quality_check", action="store_false",
                       help="Keep the result without measuring how alike it is to the original")
    check.add_argument("--min-ssim", type=_number(float, 0.5, 1.0), metavar="0.5-1.0",
                       help="Lowest similarity (SSIM) a result may have (default: from the mode: "
                            f"{explain.per_mode(lambda s: f'{s.min_ssim():.3f}')}, Fit under {fit_under.min_ssim():.3f})")
    check.add_argument("--min-vmaf", type=_number(float, 40, 99), metavar="40-99",
                       help="Videos: lowest VMAF a result may have, when ffmpeg has libvmaf (default: from the "
                            f"mode: {explain.per_mode(lambda s: round(s.min_vmaf()))}, Fit under {round(fit_under.min_vmaf())})")
    compress_parser.set_defaults(command="compress", target_size_mb=None, mode=None)

    encoders_parser = subparsers.add_parser("encoders", aliases=["enc"],
                                            help="List the image and video encoders compression can use")
    encoders_parser.set_defaults(command="encoders")

    excel_parser = subparsers.add_parser("excel-to-pdf", aliases=["etp"], help="Convert Excel workbooks to PDF")
    excel_parser.add_argument("input", help="Excel workbook to convert")
    excel_parser.add_argument("-o", "--output", help="Output PDF path")
    excel_parser.set_defaults(command="excel-to-pdf")

    word_parser = subparsers.add_parser("word-to-pdf", aliases=["wtp"], help="Convert Word documents to PDF")
    word_parser.add_argument("input", help="Word document to convert")
    word_parser.add_argument("-o", "--output", help="Output PDF path")
    word_parser.set_defaults(command="word-to-pdf")

    edit_parser = subparsers.add_parser(
        "pdf-edit", aliases=["pe"], help="Fix text inside a PDF, in its own font and place",
        description="Replace text inside a PDF where it stands: the old text is taken out and the new text is "
                    "written at the same spot, size and colour, in the PDF's own font when it holds every "
                    "character (otherwise the same font from this computer, or the closest one). Images, lines "
                    "and backgrounds are kept. The original is never changed.",
        epilog='Examples:  filex pdf-edit invoice.pdf --replace Smiht Smith   |   '
               'filex pdf-edit invoice.pdf --replace "$1,200" "$1,250" --replace "1 Dec" "5 Dec" -o fixed.pdf   |   '
               "filex pdf-edit invoice.pdf --list")
    edit_parser.add_argument("input", help="PDF to edit")
    edit_parser.add_argument("-o", "--output", help="Output PDF path (default: <name>_edited.pdf in the current folder)")
    edit_parser.add_argument("--in-place", action="store_true",
                             help="Replace the original PDF with the edited one instead of saving a new file "
                                  "(the original can't be recovered afterwards)")
    edit_parser.add_argument("--replace", nargs=2, action="append", metavar=("OLD", "NEW"),
                             help="Replace OLD with NEW wherever it appears; give it again for more changes")
    edit_parser.add_argument("--page", type=_number(int, 1, 100000), metavar="N",
                             help="Only change page N (default: every page)")
    edit_parser.add_argument("--align", choices=["left", "right", "centre", "center"],
                             help="Which edge of the old text the new text keeps (default: right for numbers, so "
                                  "amounts stay lined up; left for everything else)")
    edit_parser.add_argument("--list", dest="list_text", action="store_true",
                             help="Print the text as the PDF holds it, piece by piece, with each piece's font and size")
    edit_parser.set_defaults(command="pdf-edit")

    ppt_parser = subparsers.add_parser(
        "ppt-to-pdf", aliases=["pptp"], help="Convert a PowerPoint presentation (PPTX, PPT, ODP...) to PDF",
        description="Convert a presentation to PDF, one page per slide, with Microsoft PowerPoint when it is "
                    "installed and LibreOffice otherwise.")
    ppt_parser.add_argument("input", help="Presentation to convert (.pptx, .ppt, .pptm, .ppsx, .pps, .potx, .odp)")
    ppt_parser.add_argument("-o", "--output", help="Output PDF path (default: <name>.pdf in the current folder)")
    ppt_parser.set_defaults(command="ppt-to-pdf")

    ppt_image_parser = subparsers.add_parser(
        "ppt-to-image", aliases=["ppti"], help="Save every slide of a presentation as an image",
        description="Save every slide of a presentation as a PNG or JPG, with Microsoft PowerPoint when it is "
                    "installed and LibreOffice otherwise.")
    ppt_image_parser.add_argument("input", help="Presentation to render (.pptx, .ppt, .pptm, .ppsx, .pps, .potx, .odp)")
    ppt_image_parser.add_argument("-o", "--output-dir",
                                  help="Folder for the images (default: <name>_slides/ in the current folder)")
    ppt_image_parser.add_argument("--format", choices=["png", "jpg"], default="png",
                                  help="Image format (default: png)")
    ppt_image_parser.add_argument("--dpi", type=_number(int, 36, 600), default=150, metavar="36-600",
                                  help="Resolution (default: 150, about 2000 px wide for a 16:9 slide)")
    ppt_image_parser.set_defaults(command="ppt-to-image")

    image_to_pdf_parser = subparsers.add_parser("image-to-pdf", aliases=["itp"], help="Convert images to PDF")
    image_to_pdf_parser.add_argument("inputs", nargs="+",
                                     help="Image files to combine into a PDF, or a folder to use the images inside it")
    image_to_pdf_parser.add_argument("-o", "--output", help="Output PDF path, which names the new file")
    _add_order_options(image_to_pdf_parser)
    image_to_pdf_parser.set_defaults(command="image-to-pdf")
    _add_edit_commands(subparsers)

    pdf_to_image_parser = subparsers.add_parser("pdf-to-image", aliases=["pti"], help="Convert a PDF to image files")
    pdf_to_image_parser.add_argument("input", help="PDF file to render")
    pdf_to_image_parser.add_argument("-o", "--output-dir", help="Directory to write image files")
    pdf_to_image_parser.add_argument("--format", choices=["png", "jpg"], default="png",
                                     help="Image format, one file per page (default: png)")
    pdf_to_image_parser.set_defaults(command="pdf-to-image")

    img_convert_parser = subparsers.add_parser(
        "img-convert", aliases=["imgc"],
        help="Convert between image formats (jpg, png, webp, bmp, tiff) and rasterize SVG",
    )
    img_convert_parser.add_argument("input", help="Image or SVG file to convert")
    img_convert_parser.add_argument("-o", "--output", required=True,
                                    help="Output image file path; the extension selects the format: jpg, png, webp, "
                                         "bmp, tiff, heic, avif, ico or gif")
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

    _add_magick_parsers(subparsers)

    upscale_parser = subparsers.add_parser(
        "upscale", aliases=["up"], help="Make a photo or video bigger and sharper, with AI (Real-ESRGAN) or standard",
        description="Upscale a photo or a video. AI (Real-ESRGAN) rebuilds detail on the graphics card; Standard "
                    "(Lanczos with a light sharpen) is fast but adds no detail. The default size is 1080p, and 4K is "
                    "the most: a size past what the method can do is made as large as it allows, and FileX says so.",
        epilog="Examples:  filex upscale photo.jpg   |   filex upscale clip.mp4 --to 4k --model anime   |   "
               "filex upscale scan.png --scale 3 --method standard -o big.png")
    upscale_parser.add_argument("input", help="Photo (JPG, PNG, WEBP, HEIC, AVIF, TIFF...) or video (MP4, MOV, MKV...)")
    upscale_parser.add_argument("-o", "--output", help="Output path (default: <name>_upscaled.<ext> in the current folder; "
                                                       "videos are saved as MP4, or MKV/MOV when they were)")
    size = upscale_parser.add_mutually_exclusive_group()
    size.add_argument("--to", metavar="SIZE",
                      help="The size to reach on the short side: 720p, 1080p, 1440p or 4k (default: 1080p)")
    size.add_argument("--scale", type=int, choices=[2, 3, 4], help="Make it 2, 3 or 4 times larger (up to 4K)")
    upscale_parser.add_argument("--method", choices=["ai", "standard"],
                                help="ai: Real-ESRGAN, sharper, needs a graphics card with Vulkan; standard: fast, "
                                     "no new detail (default: ai when Real-ESRGAN is installed)")
    upscale_parser.add_argument("--model", choices=["photo", "video", "anime"],
                                help="AI only: what it is. photo: a real photo; video: real camera footage, the "
                                     "sharpest, but slow; anime: drawings, cartoons, anime and screen recordings, "
                                     "photo or video, many times faster on video. photo and video must match the file "
                                     "(default: photo or video, whichever the file is)")
    upscale_parser.set_defaults(command="upscale")

    zip_parser = subparsers.add_parser(
        "zip", aliases=["z"], help="Pack files and whole folders into one .zip",
        description="Pack files and folders into one ZIP. A folder keeps its name and everything inside it, "
                    "empty sub-folders included. Files that are already compressed (images, video, archives) are "
                    "stored as they are; the rest are deflated.")
    zip_parser.add_argument("inputs", nargs="+", help="Files and folders to pack")
    zip_parser.add_argument("-o", "--output", help="Output .zip path (default: <first name>.zip in the current folder). "
                                                   "With --each: the folder the ZIP files go in")
    zip_parser.add_argument("--each", action="store_true",
                            help="One .zip per file or folder given, each named after it, instead of one for all")
    zip_parser.set_defaults(command="zip")

    unzip_parser = subparsers.add_parser("unzip", aliases=["uz"], help="Unpack a .zip into a folder")
    unzip_parser.add_argument("input", help="ZIP file to unpack")
    unzip_parser.add_argument("-o", "--output-dir", help="Folder to unpack into (default: <name>/ in the current folder)")
    unzip_parser.set_defaults(command="unzip")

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

    _config_keys = ["tesseract-path", "ffmpeg-path", "libreoffice-path", "imagemagick-path", "realesrgan-path"]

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
    "realesrgan-path": _cfg.REALESRGAN_PATH_KEY,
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


def _print_realesrgan_check() -> None:
    from .services.upscale import _candidates, resolve_realesrgan

    resolved = resolve_realesrgan()
    if resolved:
        path, source = resolved
        print(f"Real-ESRGAN found ({source}): {path}")
    else:
        print("Real-ESRGAN not found (AI upscaling unavailable; Standard upscaling still works). Checked:")
        for candidate, source in _candidates():
            print(f"  [{source}] {candidate}")
        print("Set a path with:  filex config set realesrgan-path <path>")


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
        print()
        _print_realesrgan_check()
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
    "excel-to-pdf", "etp", "word-to-pdf", "wtp", "pdf-edit", "pe", "ppt-to-pdf", "pptp", "ppt-to-image", "ppti", "image-to-pdf", "itp",
    "pdf-to-image", "pti", "img-convert", "imgc", "remove-bg", "rbg", "change-bg", "cbg",
    "favicon", "fav", "upscale", "up", "magick", "mg", "montage", "mnt", "zip", "z", "unzip", "uz",
    "lock", "lk", "unlock", "ul", "ocr", "txt",
    "mute", "mu", "watermark", "wm", "pages", "pg", "metadata", "meta", "redact", "rd", "crop", "cr",
    "edit", "ed", "annotate", "an", "add-bg", "abg", "image-to-docx", "itd",
    "config", "cfg", "tesseract", "ffmpeg", "libreoffice", "imagemagick", "encoders", "enc",
}


def _print_encoders() -> None:
    """What the compression engine found: the CLI's version of the Compress dialog's
    "encoders found" lines."""
    from .services.compression.encoder_registry import capabilities

    caps = capabilities()
    guide = "see docs/DEPENDENCIES.md: Optional image encoders"

    def row(name: str, value: str) -> None:
        print(f"  {name:<24}{value}")

    print("Image encoders")
    row("OxiPNG (lossless PNG)", "found" if caps.oxipng else "not installed: PNGs are optimised by Pillow alone "
                                                             "(see docs/INSTALLATION.md: Which Python to use)")
    row("AVIF", "found" if caps.avif else "not available in this Pillow")
    row("HEIC", "found" if caps.heif else "not installed (pip install pillow-heif, or the gui extra)")
    row("JPEG XL (cjxl)", caps.cjxl or f"not found ({guide})")
    row("JPEG XL reader (djxl)", caps.djxl or f"not found ({guide})")
    row("jpegtran", caps.jpegtran or f"not found ({guide})")
    row("pngquant", caps.pngquant or f"not found ({guide})")
    print()
    print("Upscaling")
    from .services.upscale import resolve_realesrgan

    found = resolve_realesrgan()
    row("Real-ESRGAN (AI)", str(found[0]) if found else
        "not found: AI upscaling unavailable, Standard works (see docs/DEPENDENCIES.md: Installing Real-ESRGAN)")
    print()
    print("Video")
    row("ffmpeg", caps.ffmpeg or "not found (see docs/DEPENDENCIES.md: Installing ffmpeg)")
    row("ffprobe", caps.ffprobe or "not found")
    if caps.ffmpeg:
        names = ("libx264", "libx265", "libsvtav1", "libaom-av1", "libvpx-vp9")
        row("Encoders", ", ".join(e for e in names if e in caps.video_encoders) or "none")
        gpus = ", ".join(sorted(caps.gpu_encoders))
        row("NVIDIA GPU", f"{caps.gpu or 'NVIDIA'}: {gpus}" if gpus else "none working")
        row("Quality check", "VMAF, SSIM and PSNR" if caps.vmaf else "SSIM and PSNR (this ffmpeg has no libvmaf)")
        _print_automatic(caps)


def _print_automatic(caps) -> None:
    """What Automatic gives in each mode, as the Compress dialog's "Automatic: ..." shows."""
    from .services.compression import explain
    from .services.compression.models import Audio, CompressionSettings
    from .services.compression.video_engine import ENCODERS, crf_for

    def row(name: str, value: str) -> None:
        print(f"  {name:<24}{value}")

    scales = [CompressionSettings(mode=mode).quality_scale() for mode, _ in explain.PRESETS]
    print()
    print("Automatic values (High / Balanced / Maximum compression)")
    for encoder in ENCODERS:
        if encoder.name in caps.gpu_encoders or (not encoder.gpu and encoder.name in caps.video_encoders):
            kind = "CQ" if encoder.gpu else "CRF"
            row(encoder.label.replace(" (NVIDIA NVENC)", " NVENC"),
                f"{kind} " + " / ".join(str(crf_for(encoder, scale)) for scale in scales))
    row("Image quality", " / ".join(str(scale) for scale in scales))
    aac = " / ".join(str(explain.default_audio_kbps(scale, Audio.AAC)) for scale in scales)
    opus = " / ".join(str(explain.default_audio_kbps(scale, Audio.OPUS)) for scale in scales)
    row("Audio bitrate", f"AAC {aac} kbps, Opus {opus} kbps")
    ssim = " / ".join(f"{CompressionSettings(mode=mode).min_ssim():.3f}" for mode, _ in explain.PRESETS)
    vmaf = " / ".join(str(round(CompressionSettings(mode=mode).min_vmaf())) for mode, _ in explain.PRESETS)
    row("Quality check limits", f"SSIM {ssim}, VMAF {vmaf}")
    print("  (--quality N sits on the same scale; see filex compress --help for each flag)")


def _run_with_bar(args: argparse.Namespace, title: str):
    """Run an operation with a live progress bar on stderr: how far it is, its current step
    and the time left, from the work's own progress (hidden when output isn't a terminal)."""
    from tqdm import tqdm

    bar = tqdm(total=1000, desc=title, leave=False, disable=None,
               bar_format="{desc} {percentage:3.0f}%|{bar:30}| [{elapsed}<{remaining}]{postfix}")

    def on_progress(done: int, total: int) -> None:
        if total > 0:
            value = min(1000, round(done * 1000 / total))
            if value != bar.n:
                bar.n = value
                bar.refresh()

    def on_status(text: str) -> None:
        bar.set_postfix_str(text, refresh=True)

    try:
        return run_operation(args, on_progress=on_progress, on_status=on_status)
    finally:
        bar.close()


def _run_compress(args: argparse.Namespace):
    """``compress`` with a progress bar on stderr (hidden when it isn't a terminal)."""
    from tqdm import tqdm

    bar = tqdm(total=100, desc="Compressing", unit="%", bar_format="{desc} {percentage:3.0f}%|{bar:30}| [{elapsed}]",
               leave=False, disable=None)
    last = [0]

    def on_progress(done: int, total: int) -> None:
        if total > 0:
            pct = min(100, round(done * 100 / total))
            if pct < last[0]:  # another attempt started
                bar.reset()
                last[0] = 0
            bar.update(pct - last[0])
            last[0] = pct

    try:
        return run_operation(args, on_progress=on_progress)
    finally:
        bar.close()


def _tolerant_streams() -> None:
    """Output piped or redirected on Windows is cp1252, which has no '→': print a stand-in
    rather than crash after the work is done."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):  # not a text stream that can be reconfigured
            pass


def app(argv: Sequence[str] | None = None) -> int:
    _tolerant_streams()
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

    if getattr(args, "command", None) == "encoders":
        _print_encoders()
        return 0

    if args.command == "pdf-edit" and getattr(args, "list_text", False):
        return _print_pdf_text(args, parser)

    if args.command == "magick":
        if getattr(args, "list_effects", False):
            _print_effects()
            return 0
        if not args.input:
            parser.exit(2, "filex: magick needs an image (or --list to see the effects)\n")

    try:
        if args.command == "compress":
            result = _run_compress(args)
        elif args.command == "upscale":
            result = _run_with_bar(args, "Upscaling")
        else:
            result = run_operation(args)
    except ConvertXError as exc:
        parser.exit(1, f"filex: {exc}\n")

    if args.command == "compress":  # the measured result, like the app's results window
        print(result.message)
        print(f"File saved to {result.output_paths[0]}")
    elif args.command in ("zip", "magick", "montage", "pdf-edit", "upscale", "merge", "image-to-pdf", "convert",
                          "mute", "watermark", "pages", "metadata", "redact", "crop", "edit", "annotate", "add-bg",
                          "image-to-docx") and len(result.output_paths) <= 1:
        # what was done (for merge, the order the files went in), then where it is
        print(result.message)
        if len(result.output_paths) == 1:
            print(f"File saved to {result.output_paths[0]}")
        elif not result.output_paths:  # shown, not saved: metadata, pages --list
            pass
        else:  # zip --each
            print(f"Files saved to {result.output_paths[0].parent}")
    elif args.command == "unzip":
        print(result.message)
        print(f"Files saved to {result.output_paths[0]}")
    elif getattr(args, "verbose", False):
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
