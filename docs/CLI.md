# FileX CLI reference

[← README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · [Desktop app](DESKTOP_APP.md) · **CLI** · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)

Every `filex` command with its alias and examples, the tool-path settings, and the interactive menu.

> `filex compress` has many flags, so it has its own page: [Compression guide](COMPRESSION.md).

## Contents

- [Usage](#usage)
- [Supported formats](#supported-formats)
- [Command Reference](#command-reference)
  - [Convert files](#convert-files)
  - [Merge PDFs](#merge-pdfs)
  - [Split a PDF](#split-a-pdf)
  - [Compress a file](#compress-a-file)
  - [Excel to PDF](#excel-to-pdf)
  - [Word to PDF](#word-to-pdf)
  - [Edit PDF text](#edit-pdf-text)
  - [PowerPoint to PDF](#powerpoint-to-pdf)
  - [PowerPoint to images](#powerpoint-to-images)
  - [Image to PDF](#image-to-pdf)
  - [Images to Word](#images-to-word)
  - [Image format conversion](#image-format-conversion)
  - [Remove background](#remove-background)
  - [Change background color](#change-background-color)
  - [Generate a favicon](#generate-a-favicon)
  - [Upscale photos and videos](#upscale-photos-and-videos)
  - [Image effects (ImageMagick)](#image-effects-imagemagick)
  - [Combine images](#combine-images)
  - [Zip files and folders](#zip-files-and-folders)
  - [Unzip an archive](#unzip-an-archive)
  - [PDF to Image](#pdf-to-image)
  - [Lock a PDF](#lock-a-pdf)
  - [Unlock a PDF](#unlock-a-pdf)
  - [OCR text extraction](#ocr-text-extraction)
  - [Organize PDF pages](#organize-pdf-pages)
  - [Watermark a PDF](#watermark-a-pdf)
  - [Redact](#redact)
  - [Metadata](#metadata)
  - [Crop an image](#crop-an-image)
  - [Edit an image](#edit-an-image)
  - [Annotate an image](#annotate-an-image)
  - [Frame an image on a background](#frame-an-image-on-a-background)
  - [Mute a video](#mute-a-video)
  - [Tesseract path configuration](#tesseract-path-configuration)
  - [ffmpeg path configuration](#ffmpeg-path-configuration)
  - [LibreOffice path configuration](#libreoffice-path-configuration)
  - [ImageMagick path configuration](#imagemagick-path-configuration)
- [Interactive Menu](#interactive-menu)
  - [Available operations](#available-operations)
  - [Choosing a folder](#choosing-a-folder)
  - [Compress File flow](#compress-file-flow)
  - [Navigation](#navigation)
  - [Behaviour](#behaviour)

---

## Usage

Run FileX with no arguments to open the interactive menu:

```bash
filex
```

Show the version:

```bash
filex -v
```

Show verbose output for a command:

```bash
filex --verbose convert report.pdf
```

## Supported formats

| Format | Extensions |
|--------|------------|
| PDF | `.pdf` |
| Word | `.docx` `.doc` `.rtf` `.odt` |
| Excel | `.xlsx` `.xls` `.xlsm` `.ods` |
| PowerPoint | `.pptx` `.ppt` `.pptm` `.ppsx` `.pps` `.ppsm` `.potx` `.pot` `.odp` (to PDF or slide images) |
| Image | `.jpg` `.jpeg` `.png` `.webp` `.heic` `.heif` `.avif` `.bmp` `.tiff` `.tif` `.gif` `.ico` |
| SVG | `.svg` (rasterizes to an image format, or to PDF) |
| Video | `.mp4` `.mov` `.avi` `.mkv` `.webm` `.m4v` `.flv` `.wmv` |
| Audio | `.mp3` `.wav` `.m4a` `.aac` `.flac` `.ogg` `.wma` |
| Text | `.txt` `.md` `.csv` `.log` |
| Archive | `.zip` (compress, unzip) |
| Folder | any folder (`filex zip`, `filex merge`, `filex image-to-pdf`, `filex image-to-docx`, `filex montage`) |

HEIC needs `pillow-heif`, which the `gui` extra installs. Video and audio need [ffmpeg](DEPENDENCIES.md#installing-ffmpeg).

**The command line and the desktop app offer the same things.** Every option on the app's wheel has a command, and `filex convert` offers exactly the formats of the wheel's Convert ring: see [the same from the command line](DESKTOP_APP.md#the-same-from-the-command-line).

## Command Reference

### Convert files

```bash
filex convert input.pdf -o output.docx
filex convert image.png -o image.pdf
filex convert clip.mov --to gif
filex convert song.flac --to mp3
filex convert notes.md --to docx
```

**`filex convert` makes the same files as the desktop app's Convert ring:** the same formats, through the same code.

- **The format** comes from `--to` (`pdf`, `docx`, `png`, `gif`, `mp3`…) or from the extension of `-o`. If both are given they must agree.
- **Without either,** a PDF becomes DOCX; an image, Word or Excel file, presentation or text file becomes PDF; a video becomes MP4; audio becomes MP3. A file already in that format (an MP4, an MP3) or an SVG must be told which format to become.
- **If `-o` is omitted,** the output is saved in your **current working directory** with the same stem as the input (e.g. `input.docx`).
- **A format the file doesn't convert to** stops with the list of those it does.

Alias:

```bash
filex c input.pdf -o output.docx
```

Supported conversions:

| Input | Output |
|-------|--------|
| PDF | DOCX (formatting kept), TXT (the text layer, or OCR for a scan). JPG or PNG pages: [`filex pdf-to-image`](#pdf-to-image) |
| Image (JPG, PNG, WEBP, HEIC, AVIF, BMP, TIFF, GIF, ICO) | PNG, JPG, WEBP, HEIC, AVIF, TIFF, BMP, ICO, PDF, DOCX, TXT (OCR) |
| SVG | PNG, JPG, WEBP, ICO (rasterized), PDF (vector) |
| Word (DOCX, DOC, RTF, ODT) | PDF; TXT (DOCX only) |
| Excel (XLSX, XLS, XLSM, ODS) | PDF |
| PowerPoint | PDF. Slide images: [`filex ppt-to-image`](#powerpoint-to-images) |
| Video (MP4, MOV, MKV, WEBM, AVI…) | MP4 (H.264), GIF (the first 15 seconds, 12 frames a second, up to 640 px wide), MP3 |
| Audio (MP3, WAV, M4A, AAC, FLAC, OGG, WMA) | MP3, WAV, M4A, OGG |
| Text (TXT, MD, CSV, LOG) | PDF (A4 pages), DOCX (a paragraph per line) |

Word, Excel and PowerPoint need Microsoft Office or [LibreOffice](DEPENDENCIES.md#installing-libreoffice); video and audio need [ffmpeg](DEPENDENCIES.md#installing-ffmpeg); TXT from an image or scan needs [Tesseract](DEPENDENCIES.md#installing-tesseract).

**PDF → DOCX keeps the PDF's formatting.** Each page is rebuilt as editable Word content:

- **Text:** fonts, sizes, colours, bold / italic / underline, alignment and spacing.
- **Structure:** tables (as real Word tables), images, and bullet and numbered lists.
- **Pages:** each page's size, orientation and margins.
- **Columns:** two-column layouts stay in two columns.
- **Headers and footers:** running headers, footers and page numbers become real Word headers and footers.
- **Flow:** text flows from column to column and page to page like any Word document.

What to expect:

- **Line breaks can differ slightly.** Word breaks lines a little differently from whatever produced the PDF. The text reflows instead of being pinned in place, so a page can end a line or two earlier or later than in the PDF.
- **Scanned PDFs** have no text layer, so their pages come across as images. Use `filex ocr` if you need their text.
- **Lines drawn on a form** (blanks to write on) are not carried over; the labels are.

In the interactive menu the format is detected automatically and you choose the target from a list of the formats above. More examples:

```bash
# PDF → DOCX
filex convert report.pdf -o report.docx

# PDF → TXT  (a scan is read with OCR)
filex convert report.pdf --to txt

# Video → GIF, audio → WAV
filex convert clip.mp4 --to gif
filex convert voice.m4a -o voice.wav

# Markdown → Word
filex convert notes.md --to docx

# Image → PDF
filex convert scan.png -o scan.pdf

# Image → DOCX
filex convert scan.jpg -o scan.docx

# Image → Image
filex convert photo.jpg -o photo.png

# SVG → PNG (rasterized at 2x by default)
filex convert icon.svg -o icon.png

# DOCX → PDF  (requires LibreOffice or MS Word)
filex word-to-pdf document.docx -o document.pdf
# or: filex wtp document.docx -o document.pdf

# XLSX → PDF  (requires LibreOffice or MS Excel)
filex excel-to-pdf workbook.xlsx -o workbook.pdf
# or: filex etp workbook.xlsx -o workbook.pdf
```

### Merge PDFs

```bash
filex merge one.pdf two.pdf -o merged.pdf
filex merge Invoices/ -o invoices.pdf          # every PDF directly inside the folder
filex merge *.pdf --sort name -o Report.pdf    # in name order, whatever order the shell gives
filex merge scans/ --sort date --reverse       # newest first
```

**The order the PDFs go in:**

- **By default, the order you write them.** `filex merge c.pdf a.pdf b.pdf` gives c, then a, then b.
- **A folder stands for the PDFs directly inside it**, in natural name order (`2.pdf` before `10.pdf`). Sub-folders are not searched. Files and folders can be mixed.
- **`--sort` puts them in another order,** after folders are opened up:

  | `--sort` | Order |
  |----------|-------|
  | `given` | As written (the default) |
  | `name` | Natural name order: `page 2` before `page 10`, case ignored |
  | `date` | Date modified, oldest first |
  | `size` | Smallest first |

- **`--reverse`** turns any of them round: `--sort date --reverse` is newest first.
- **FileX prints the order it used**, for example `Merged 3 PDFs, in this order: intro.pdf, page 2.pdf, page 10.pdf`.
- Every page of each PDF goes in, one PDF after another.

**The name of the new file:** `-o` names it, for example `-o "Semester 3.pdf"`. Without `-o`, the output is saved in your **current working directory**, named after the first input file (e.g. `one.pdf`), or `<folder>_merged.pdf` when the first input is a folder.

Alias:

```bash
filex m one.pdf two.pdf -o merged.pdf
```

### Split a PDF

Leave pages per file blank in the interactive flow to split one page per file.

```bash
filex split report.pdf -o report_split/
filex split report.pdf -o report_split/ --pages-per-file 3
```

- **`--pages-per-file N`** (or its short form **`--chunk N`**) puts N pages in each file; the default is one page per file.
- **No `-o`?** A folder named `<stem>_split/` is created in your **current working directory**.
- **Per-page splits** are named `<stem>_page_001.pdf`, `<stem>_page_002.pdf`, …
- **Chunks** are named `<stem>_part_001_p1-3.pdf`, `<stem>_part_002_p4-6.pdf`, …

The CLI prints the summary and the output directory:

```
Split into 2 files (page per file)
C:\Users\you\Downloads\report_split
```

Alias:

```bash
filex sp report.pdf -o report_split/
filex sp report.pdf -o report_split/ --pages-per-file 3
```

### Compress a file

```bash
filex compress report.pdf -o report_compressed.pdf
filex compress photo.jpg --mode balanced -o photo_small.jpg
filex compress clip.mp4 --target-size 25 -o clip_small.mp4
```

- **Alias:** `filex cmp`.
- **Works on:** PDF, images, DOCX, video and ZIP archives.
- **Every flag, with examples:** see the [Compression guide](COMPRESSION.md).
- **What this computer can use:** `filex encoders` (alias `filex enc`) lists the image and video encoders FileX found. See [Checking that FileX found them](DEPENDENCIES.md#checking-that-filex-found-them).

### Excel to PDF

```bash
filex excel-to-pdf workbook.xlsx -o workbook.pdf
```

If `-o` is omitted, the PDF is saved as `<stem>.pdf` in your **current working directory** (e.g. `workbook.pdf`).

Alias:

```bash
filex etp workbook.xlsx -o workbook.pdf
```

### Word to PDF

```bash
filex word-to-pdf document.docx -o document.pdf
```

If `-o` is omitted, the PDF is saved as `<stem>.pdf` in your **current working directory** (e.g. `document.pdf`).

Alias:

```bash
filex wtp document.docx -o document.pdf
```

### Edit PDF text

Fix searchable text inside a PDF where it stands, such as a typo in a name or a wrong amount. This is find-and-replace; the desktop app's [Edit Text](DESKTOP_APP.md#edit-text-fix-a-pdf-in-place) lets you click the line instead.

```bash
filex pdf-edit invoice.pdf --replace "Smiht" "Smith"
filex pdf-edit invoice.pdf --replace "$1,200" "$1,250" --replace "1 Dec" "5 Dec" -o fixed.pdf
filex pdf-edit invoice.pdf --list
filex pdf-edit invoice.pdf --replace "Smiht" "Smith" --in-place   # overwrite invoice.pdf itself
```

| Flag | What it does |
|------|--------------|
| `--replace OLD NEW` | Replace `OLD` with `NEW` everywhere it appears. Give it again for more changes. |
| `--page N` | Only change page `N`. Default: every page. |
| `--align left\|right\|centre` | Which edge of the old text the new text keeps. Default: `right` for numbers, `left` for everything else. |
| `--list` | Print the text as the PDF holds it, piece by piece, with each piece's font and size. |
| `--in-place` | Replace the original PDF with the edited one instead of saving a new file. The original can't be recovered afterwards. |
| `-o` | The output PDF. Default: `<stem>_edited.pdf` in your **current working directory**. |

How it works:

- **Only the text is replaced.** The old text is taken out and the new text is written at the same spot, size and colour. Images, lines, table borders and coloured backgrounds under or around it stay exactly as they were.
- **The same font decision on every computer.** FileX uses the PDF's embedded font when it contains every character. Otherwise it uses a bundled FiraGO font, or PyMuPDF's built-in CJK font; it never chooses a substitute based on installed fonts. Fallback fonts are embedded in the saved PDF.
- **FileX tells you** when the PDF's embedded subset lacks a character and a fallback is needed.
- **Numbers keep their right edge,** so a longer amount still lines up in its column. Other text keeps its left edge.
- **No silent overlap or clipping.** FileX checks the rendered replacement against nearby text, placed images and page bounds. If it would overlap other text, intrude into a nearby image or run off the page, the edit is refused; shorten it or reduce its size. The desktop editor also offers **Shrink to fit** and **Wrap if clear**; the CLI keeps the original size and line and refuses unsafe collisions. Full-page/background images are preserved.
- **Scanned pages contain image text, not editable text.** OCR can extract their words, but does not add a text layer for `pdf-edit` to change.
- **Copy and search still work:** the new text is real text, not a picture of it.
- **The original stays as it was** unless you pass `--in-place`. `-o` naming the original itself is refused, so it can't be replaced by accident. Even with `--in-place`, the edited PDF is written in full first and swapped in at once, so a failed save leaves the original untouched.

**`OLD` must be one piece of text in one style.** A PDF holds text in pieces, each in one font, size and colour. Text that spans two styles, such as a bold word followed by a normal one, isn't found. `--list` shows the pieces:

```
Page 1
  Invoice 2087                       Calibri-Bold     20.0 pt B
  Jonathon Smiht                     Calibri-Bold     12.0 pt B
  Total due: $1,200 by 1 December    Calibri          12.0 pt
```

The CLI prints what it changed:

```
Edited invoice.pdf:
  "Smiht" -> "Smith": 1 time (page 1)
File saved to C:\Users\you\Documents\invoice_edited.pdf
```

- **Scanned PDFs** are pictures of text and have nothing to edit. Use [`filex ocr`](#ocr-text-extraction) to read them.
- **Password-protected PDFs** must be [unlocked](#unlock-a-pdf) first.

Alias: `filex pe`.

### PowerPoint to PDF

```bash
filex ppt-to-pdf slides.pptx -o slides.pdf
filex convert slides.pptx                       # the same; convert sends presentations to PDF
```

- **One page per slide.** Hidden slides are left out, as in a slide show.
- **Works with** `.pptx`, `.ppt`, `.pptm`, `.ppsx`, `.pps`, `.ppsm`, `.potx`, `.pot` and `.odp`.
- **Uses Microsoft PowerPoint** when it's installed (Windows), and [LibreOffice](DEPENDENCIES.md#installing-libreoffice) otherwise. If PowerPoint can't open a deck, LibreOffice gets a try.
- **No `-o`?** The PDF is saved as `<stem>.pdf` in your **current working directory**.
- **Your deck is never changed:** PowerPoint opens it read-only.
- **No half-written files:** the PDF is made in a scratch folder and moved into place when complete, so a failed conversion leaves nothing behind.

Alias:

```bash
filex pptp slides.pptx -o slides.pdf
```

### PowerPoint to images

Save every slide as a PNG or JPG.

```bash
filex ppt-to-image slides.pptx -o slides/
filex ppt-to-image slides.pptx --format jpg --dpi 300
```

| Flag | What it does |
|------|--------------|
| `-o`, `--output-dir` | The folder for the images. Default: `<stem>_slides/` in your **current working directory**. |
| `--format png\|jpg` | The image format. Default: `png`. |
| `--dpi 36-600` | The resolution. Default: `150`, about 2000 px wide for a 16:9 slide. `300` is print quality. |

- **Files are named** `<stem>_slide_001.png`, `<stem>_slide_002.png`, …, in slide order.
- **The slides look exactly like the PDF:** FileX converts the deck to PDF first, then renders each page.

The CLI prints the summary and the folder:

```
Saved 12 slide(s) as PNG
Files saved to C:\Users\you\Documents\slides
```

Alias:

```bash
filex ppti slides.pptx -o slides/
```

### Image to PDF

```bash
filex image-to-pdf page1.png page2.jpg -o images.pdf
filex image-to-pdf Scans/ -o scans.pdf         # every image directly inside the folder
```

- **A folder stands for the images directly inside it**, in natural name order (`page 2` before `page 10`). Sub-folders are not searched.
- **Files and folders can be mixed**, and become pages in the order you write them.
- **`--sort name|date|size` and `--reverse`** choose another order, as for [merge](#merge-pdfs), and FileX prints the order it used.
- **`-o` names the PDF.** Without it, the PDF is saved in your **current working directory** as `<first_image_stem>.pdf` (e.g. `page1.pdf` for the first example), or `<folder>.pdf` when the first input is a folder.

Alias:

```bash
filex itp page1.png page2.jpg -o images.pdf
```

### Images to Word

```bash
filex image-to-docx page1.png page2.jpg -o pages.docx
filex image-to-docx Scans/ --sort name -o scans.docx
```

- **One Word document, one image per page,** like the desktop app's DOCX for several images.
- **The order** is as written, or `--sort name|date|size` and `--reverse`, as for [merge](#merge-pdfs). FileX prints the order it used.
- **A folder** stands for the images directly inside it, in natural name order.
- **`-o` names the file.** Without it, `<first image>.docx` (or `<folder>.docx`) in your **current working directory**.

Alias: `filex itd`.

### Image format conversion

Convert between image formats (JPG, PNG, WEBP, BMP, TIFF, HEIC, AVIF, ICO, GIF) and rasterize SVG files to any of those formats. HEIC, AVIF, ICO and GIF are written the way the desktop app writes them (an ICO with every size from 16 to 256 px).

```bash
filex img-convert photo.jpg -o photo.png
filex img-convert icon.svg -o icon.png
```

`-o`/`--output` is **required** - the target format is inferred from its extension.

For SVG sources, `--scale` controls the output resolution (default **2.0**, i.e. the SVG's declared size × 2):

```bash
filex img-convert icon.svg -o icon@3x.png --scale 3
```

Alias:

```bash
filex imgc photo.jpg -o photo.png
```

> This is also available through the generic `convert` command (`filex convert photo.jpg -o photo.png`) and as its own **Convert Image Format** entry in the interactive menu. The interactive flow accepts an image (JPG, PNG, WEBP, HEIC, AVIF, BMP, TIFF, GIF, ICO) or an SVG file, offers every format above, and only asks for a render scale when the input is SVG.

### Remove background

Remove the background from a photo (JPG, PNG, WebP, BMP, or TIFF), producing a cutout with a transparent background.

```bash
filex remove-bg photo.jpg -o photo_nobg.png
```

If `-o` is omitted, the output is saved as `<stem>.png` in your **current working directory**. The output format **must** support transparency - `.png`, `.webp`, or `.tiff` - since `.jpg` and `.bmp` cannot represent a transparent background.

Alias:

```bash
filex rbg photo.jpg -o photo_nobg.png
```

> The first run downloads a background-removal model (~176 MB, via [rembg](https://github.com/danielgatis/rembg)) and caches it locally - an internet connection is required only once. See [Notes](../README.md#notes).

### Change background color

Replace a photo's background with a solid color - either a named color (e.g. `red`) or a hex code (e.g. `#ff5733`).

```bash
filex change-bg photo.jpg -o photo_bg.png --color red
filex change-bg photo.jpg -o photo_bg.png --color "#ff5733"
```

If `-o` is omitted, the output is saved as `<stem>.png` in your **current working directory**. Unlike `remove-bg`, the output can be any supported image format (JPG, PNG, WebP, BMP, TIFF) since the background is now a solid, opaque color.

Alias:

```bash
filex cbg photo.jpg -o photo_bg.png --color red
```

> Uses the same background-removal model as `remove-bg` under the hood, then composites the cutout onto the chosen solid color.

### Generate a favicon

Generate a multi-resolution Windows `.ico` favicon from any image (JPG, PNG, WebP, BMP, TIFF, or SVG) via [ImageMagick](DEPENDENCIES.md#installing-imagemagick). Non-PNG sources (including SVG, which is rasterized) are automatically converted to PNG first - you don't need to do this yourself.

```bash
filex favicon logo.png -o favicon.ico
```

If `-o` is omitted, the output is saved as `<stem>.ico` in your **current working directory**.

Default icon sizes are **16, 32, 48, 64, 256** (pixels), matching the classic Windows favicon set. Override with `--sizes`, a comma-separated list:

```bash
filex favicon logo.png -o favicon.ico --sizes 16,32,48
```

In the interactive menu, sizes are chosen with a checkbox list (the defaults pre-checked) plus an optional custom-size text field - the equivalent of `--sizes` for people who don't want to type a comma-separated list.

Alias:

```bash
filex fav logo.png -o favicon.ico
```

Progress is reported in two steps: normalizing the source to PNG, then generating the `.ico` - visible as the progress bar fills in the interactive menu, or via `--verbose` on the CLI.

> Requires ImageMagick - see [Installing ImageMagick](DEPENDENCIES.md#installing-imagemagick). Manage its path the same way as ffmpeg/LibreOffice: `filex imagemagick set-path/check/unset-path`.

### Upscale photos and videos

Make a photo or video bigger, and sharper where possible.

```bash
filex upscale photo.jpg                                  # AI, to 1080p
filex upscale clip.mp4 --to 4k --model anime             # AI, to 4K, with the fast model
filex upscale scan.png --scale 3 --method standard -o big.png
```

Two methods:

| | **AI** (Real-ESRGAN) | **Standard** |
|---|---|---|
| What it does | A neural network rebuilds sharp edges, texture and detail | Lanczos resampling with a light sharpen |
| Result | Visibly crisper; faces and fine textures can look a little smooth or "painted" | Bigger and smooth, but no new detail: a soft picture stays soft |
| Speed | Photos: seconds. Video: every frame is upscaled, so it takes a while | Photos: instant. Video: about as long as compressing it |
| Needs | [Real-ESRGAN](DEPENDENCIES.md#installing-real-esrgan) and a graphics card with Vulkan (bundled in the installer) | Nothing extra; `ffmpeg` for video |

| Flag | What it does |
|------|--------------|
| `--to 720p\|1080p\|1440p\|4k` | The size to reach, measured on the short side (1080p is 1920 × 1080 for a widescreen picture). Default: `1080p`. |
| `--scale 2\|3\|4` | Make it 2, 3 or 4 times larger instead. |
| `--method ai\|standard` | Default: `ai` when Real-ESRGAN is installed, `standard` otherwise. |
| `--model photo\|video\|anime` | AI only: what it is. `photo` for a real photo, `video` for real camera footage (the sharpest, but slow), `anime` for drawings, cartoons, anime and screen recordings, photo or video (many times faster on video). `photo` and `video` must match the file: `--model video` on a photo stops with *is a photo, not a video*. Default: `photo` or `video`, whichever the file is. |
| `-o` | The output. Default: `<stem>_upscaled.<ext>` in your **current working directory**. |

How the size is decided:

- **4K is the most FileX makes.** A scale that would go past 4K stops at 4K, and FileX says so.
- **Each method has a limit:** AI goes up to 4×, Standard up to 8×. A size past the limit is made as large as the method allows, with a note: a 240p clip asked for 1080p with AI comes out 4× larger, at 960p.
- **Already big enough?** A picture that is already that size or larger is left alone, with the reason.

What you get:

- **Photos keep their format** (JPG stays JPG, PNG stays PNG), their colour profile and their transparency. GIFs and icons become PNG.
- **Videos keep every frame, their length and their sound** (Opus stays Opus in MKV). The picture is re-encoded as H.264 (MP4, or MKV and MOV when they were). Portrait phone videos come out upright. HDR video comes out in standard range.
- **A live progress bar** shows how far it is, the current step and the time left: for AI video, frame by frame.
- **Nothing half-finished is left behind** if it fails or you press `Ctrl+C`.

```
Upscaling  62%|██████████████████▋           | [01:20<00:49], AI, frame 97–144 of 144 · about 1 min left
Upscaled clip.mp4 -> clip_upscaled.mp4: 640×360 → 1920×1080 (AI, video)
```

**How long it takes.** Measured on a laptop RTX 4060:

| Method and model | 640×480 to 1080p | 1080p to 4K |
|------------------|------------------|-------------|
| AI, *Anime / art* (`--model anime`) | about 5 frames a second | about 1.5 frames a second |
| AI, *Video* (`--model video`) | about 3 frames a second | about 4 to 5 seconds a frame |
| Standard | about 110 frames a second | about 18 frames a second |

For a one-minute clip at 30 frames a second (1,800 frames), that is:

| Method and model | 640×480 to 1080p | 1080p to 4K |
|------------------|------------------|-------------|
| AI, *Anime / art* | about 6 minutes | about 20 minutes |
| AI, *Video* | about 11 minutes | about 2 hours |
| Standard | under half a minute | under 2 minutes |

A slower graphics card, or one busy with other work, takes longer: the progress bar's time left is measured as it goes. For long or 4K videos, *Anime / art* or Standard are usually the practical choice.

> **AI on video takes a while.** Every frame is upscaled. `--model video` is the sharpest for real footage and the slowest; `--model anime` is many times faster. A graphics card busy with other work, such as a game or a training job, makes it much slower, and FileX retries a failed batch with less graphics memory before giving up.

Alias: `filex up`.

### Image effects (ImageMagick)

`filex magick` is FileX's wrapper around [ImageMagick](DEPENDENCIES.md#installing-imagemagick): 42 effects, each a flag with checked values and sensible defaults.

```bash
filex magick photo.jpg --grayscale --blur 3 -o soft.jpg
filex magick logo.png --trim --border 20,white --shadow -o logo_framed.png
filex magick scan.jpg --deskew --normalize --sharpen -o scan_clean.jpg
filex magick --list
```

How it works:

- **Effects run in the order you write them.** `--border 20 --blur 4` blurs the border too; `--blur 4 --border 20` keeps it crisp.
- **A flag alone uses its defaults.** `--blur` is the same as `--blur 4`.
- **Several values are separated by commas**, in the order shown below: `--border 20,black`. Leave one empty to keep its default: `--border ,black`.
- **Write the image first**, then the flags: `filex magick photo.jpg --blur 3`.
- **Units are optional:** `--resize 50` and `--resize 50%` mean the same.
- **Colours** are a name (`white`, `black`, `gray20`, `none`) or a hex code in quotes (`"#ff5733"`).
- **`-o` chooses the format** by its extension. Without `-o`, the result is `<name>_magick.<ext>` in your **current working directory**.
- **Your original is never changed**, and FileX refuses to write the result over it.
- **Phone photos are turned upright first**, so `--mirror` and `--crop-ratio 16:9` mean what they do on screen.
- **`--list`** prints every effect with its values, defaults and ranges.

Alias: `filex mg`.

**Size and shape**

| Flag | Values (defaults) | What it does |
|------|-------------------|--------------|
| `--resize PERCENT` | `percent` 50% (1 to 1000) | Scale the picture to a percentage of its size |
| `--fit WIDTH,HEIGHT` | `width` 1920 px, `height` 1080 px (1 to 30000) | Shrink to fit inside a box, keeping the shape; never enlarges |
| `--rotate DEGREES,BACKGROUND` | `degrees` 90° (-360 to 360), `background` white | Turn by any angle; the corners get the colour you choose |
| `--flip` | - | Upside down (top to bottom) |
| `--mirror` | - | Left to right, as in a mirror |
| `--crop-ratio RATIO` | `ratio` 1:1 | Cut to an aspect ratio around the centre, such as `16:9` or `1:1` |
| `--trim FUZZ` | `fuzz` 10% (0 to 100) | Cut away plain borders around the picture |
| `--deskew` | - | Straighten a scan that is slightly rotated |

**Colour**

| Flag | Values (defaults) | What it does |
|------|-------------------|--------------|
| `--grayscale` | - | Shades of grey |
| `--sepia AMOUNT` | `amount` 80% (0 to 100) | The brown tone of an old photograph |
| `--negate` | - | Invert every colour |
| `--brightness-contrast BRIGHTNESS,CONTRAST` | `brightness` 10, `contrast` 10 (-100 to 100) | Lighter or darker, flatter or punchier |
| `--saturation AMOUNT` | `amount` 140% (0 to 300) | More or less colour; 100 leaves it as it is |
| `--hue AMOUNT` | `amount` 120 (0 to 200) | Rotate every colour around the colour wheel; 100 leaves it as it is |
| `--gamma VALUE` | `value` 1.2 (0.1 to 5) | Lift or deepen the mid-tones; 1 leaves it as it is |
| `--auto-level` | - | Stretch the tones to use the full range |
| `--normalize` | - | Stronger contrast, from the picture's own darkest and lightest |
| `--equalize` | - | Spread the tones evenly (strong) |
| `--tint COLOR,AMOUNT` | `color` #e11d48, `amount` 30% (0 to 100) | Wash the picture with a colour |
| `--monochrome` | - | Only black and white dots, like a newspaper |
| `--threshold LEVEL` | `level` 50% (0 to 100) | Black below a brightness, white above it |
| `--posterize LEVELS` | `levels` 4 (2 to 64) | Only a few levels of each colour, like a poster |
| `--solarize LEVEL` | `level` 50% (0 to 100) | Invert the tones above a brightness |
| `--transparent COLOR,FUZZ` | `color` white, `fuzz` 10% (0 to 100) | Make one colour see-through |

**Blur and sharpen**

| Flag | Values (defaults) | What it does |
|------|-------------------|--------------|
| `--blur RADIUS` | `radius` 4 px (0.1 to 100) | Soften the whole picture |
| `--sharpen RADIUS` | `radius` 1.5 px (0.1 to 20) | Crisper edges |
| `--denoise` | - | Smooth away grain |
| `--despeckle` | - | Remove specks, as on a scan |
| `--noise AMOUNT` | `amount` 0.5 (0.05 to 5) | Film-like grain |

**Artistic**

| Flag | Values (defaults) | What it does |
|------|-------------------|--------------|
| `--charcoal STRENGTH` | `strength` 2 (0.5 to 10) | A charcoal drawing |
| `--sketch STRENGTH` | `strength` 10 (1 to 50) | A pencil sketch, in grey |
| `--oil-paint RADIUS` | `radius` 4 px (1 to 20) | Brush strokes, like an oil painting |
| `--emboss STRENGTH` | `strength` 2 (0.5 to 10) | Raised, as if pressed into metal |
| `--edge RADIUS` | `radius` 1 px (1 to 10) | Only the outlines, light on dark |
| `--vignette SOFTNESS` | `softness` 40 px (1 to 200) | Fade the corners to black |

**Distort**

| Flag | Values (defaults) | What it does |
|------|-------------------|--------------|
| `--swirl DEGREES` | `degrees` 90° (-720 to 720) | Twist the picture around its centre |
| `--implode AMOUNT` | `amount` 0.5 (-2 to 2) | Pull the centre in; below zero pushes it out |
| `--wave HEIGHT,LENGTH` | `height` 10 px (1 to 200), `length` 100 px (4 to 2000) | Ripple the picture up and down |

**Finish**

| Flag | Values (defaults) | What it does |
|------|-------------------|--------------|
| `--border SIZE,COLOR` | `size` 20 px (1 to 2000), `color` white | A plain border all the way round |
| `--shadow BLUR,OFFSET` | `blur` 10 px (1 to 100), `offset` 8 px (0 to 200) | A soft shadow under the picture |
| `--strip` | - | Remove camera, date and location details |
| `--quality VALUE` | `value` 85 (1 to 100) | How hard a JPEG or WebP result is compressed; higher is better |

Good to know:

- **Transparency needs a format that has it.** `--transparent` and `--shadow` leave see-through areas, so without `-o` a JPG or BMP is saved as `.png`.
- **Animated GIFs keep every frame** when the result is a `.gif` too. Into any other format, the first frame is used.
- **Anything else ImageMagick can do:** pass its own arguments in quotes with `--raw`. It can be mixed with the flags above, and keeps its place in the order:

  ```bash
  filex magick photo.jpg --grayscale --raw "-sigmoidal-contrast 5x50%" -o punchy.jpg
  ```

> Requires ImageMagick 7 (the `magick` program) - see [Installing ImageMagick](DEPENDENCIES.md#installing-imagemagick).

### Combine images

`filex montage` puts several images into one, via ImageMagick. Give image files, or a folder to use every image directly inside it, in name order (`page 2` before `page 10`).

```bash
filex montage holiday/ -o holiday_sheet.jpg                       # a contact sheet of a folder
filex montage a.png b.png c.png --layout row -o strip.png         # side by side
filex montage frames/ --layout gif --delay 200 -o frames.gif      # an animation
filex montage scans/ --columns 4 --size 400 --labels -o index.jpg # named thumbnails, 4 across
```

| `--layout` | What you get |
|------------|--------------|
| `grid` (default) | A contact sheet: a grid of thumbnails, all the same size |
| `row` | The images side by side |
| `column` | The images stacked |
| `gif` | An animation, one image per frame |

| Flag | Used by | What it does |
|------|---------|--------------|
| `--columns N` | `grid` | Thumbnails across. Default: as square as possible. |
| `--size PX` | all | `grid`: thumbnail size (default `320`). `row`: every image this tall. `column`: every image this wide. `gif`: frame size (default `480`). |
| `--gap PX` | `grid` | Space around each thumbnail (default `8`). |
| `--labels` | `grid` | Print each file's name under its thumbnail. |
| `--delay MS` | `gif` | How long each frame shows, in milliseconds (default `500`). |
| `--background COLOUR` | all | The colour behind and between the images (default `white`). |

- **No `-o`?** The result is `<first name>_<layout>.jpg` (or `.gif` for an animation) in your **current working directory**.
- **At least two images** are needed.
- **An animation** is saved as `.gif` or `.webp`.

Alias: `filex mnt`.

### Zip files and folders

Pack files and whole folders into one `.zip`.

```bash
filex zip Reports/ -o reports.zip
filex zip notes.txt photo.jpg Reports/ -o bundle.zip
```

- **A folder keeps its name and its whole tree**, empty sub-folders included. Unpacking gives the same folder back.
- **Files and folders can be mixed** in one command.
- **Nothing is compressed twice:** files that are already compressed (images, video, audio, PDFs, archives) are stored as they are, which is fast; everything else is deflated.
- **No half-written archives:** the ZIP is written under a temporary name and renamed when complete.
- **The ZIP never packs itself**, even when `-o` puts it inside the folder being packed.
- **No `-o`?** The result is `<first name>.zip` in your **current working directory**.

**One ZIP for each** with `--each`:

```bash
filex zip ProjectA/ ProjectB/ ProjectC/ --each             # ProjectA.zip, ProjectB.zip, ProjectC.zip here
filex zip ProjectA/ ProjectB/ --each -o backups/           # the same, inside backups/
```

- Each file or folder given gets its own `.zip`, named after it.
- With `--each`, `-o` is the **folder** the ZIP files go in (default: your current working directory).

The CLI prints what was packed and the sizes:

```
Packed 128 files into reports.zip: 45.2 MB → 31.7 MB
File saved to C:\Users\you\Documents\reports.zip
```

Alias: `filex z`.

> To make an existing ZIP smaller by re-encoding the media inside it, use [`filex compress`](COMPRESSION.md#pdf-docx-and-zip).

### Unzip an archive

```bash
filex unzip reports.zip -o reports/
```

- **No `-o`?** A folder named after the archive is created in your **current working directory**.
- **Entries that try to escape the folder** (`../name`) stop the extraction, and nothing is written.
- **Password-protected archives** are refused.

Alias: `filex uz`.

### PDF to Image

```bash
filex pdf-to-image report.pdf -o report_images/
filex pdf-to-image report.pdf --format jpg
```

If `-o` is omitted, a folder named `<stem>_images/` is created in your **current working directory**. Files inside are named `<stem>_page_001.png`, `<stem>_page_002.png`, …. **`--format png|jpg`** chooses the image format (default `png`). The CLI prints the summary and the output directory:

```
Rendered 3 image(s)
C:\Users\you\Downloads\report_images
```

Alias:

```bash
filex pti report.pdf -o report_images/
```

### Lock a PDF

```bash
filex lock report.pdf --password secret -o report_locked.pdf
```

The copy is encrypted with AES-256, and needs the password to open. If `-o` is omitted, the locked PDF is saved as `<stem>.pdf` in your **current working directory**.

> `--password` is part of the command line, so your shell history can keep it. See [SECURITY.md](../SECURITY.md#passwords).

Alias:

```bash
filex lk report.pdf --password secret -o report_locked.pdf
```

### Unlock a PDF

```bash
filex unlock report_locked.pdf --password secret -o report_unlocked.pdf
```

If `-o` is omitted, the unlocked PDF is saved as `<stem>.pdf` in your **current working directory**.

Alias:

```bash
filex ul report_locked.pdf --password secret -o report_unlocked.pdf
```

### OCR text extraction

Extract text from an image or PDF and save it to a `.txt` file.

If `-o` is omitted, the `.txt` file is saved as `<stem>.txt` in your **current working directory**.

**A scanned PDF**, which has no text layer, is read page by page with OCR, as the desktop app does (it needs Tesseract).

**Basic usage** - auto-detects whether the input is an image or PDF:

```bash
filex ocr <input> -o <output>

# eg: filex ocr scan.png -o scan.txt
# eg: filex ocr invoice.pdf -o invoice.txt
```

Alias:

```bash
filex txt <input> -o <output>

# eg: filex txt scan.png -o scan.txt
```

**Force image mode** - treat the input as an image even if the extension is ambiguous:

```bash
filex ocr <input> --mode image -o <output>

# eg: filex ocr page.tiff --mode image -o page.txt
```

**Force PDF mode** - extract embedded text from a PDF without Tesseract:

```bash
filex ocr <input> --mode pdf -o <output>

# eg: filex ocr report.pdf --mode pdf -o report.txt
# eg: filex txt report.pdf --mode pdf -o report.txt
```

OCR source modes (CLI only - the interactive menu always uses `auto`):

- `auto` *(default)* - detects source type from the file extension
- `image` - always run Tesseract OCR on the file
- `pdf` - extract embedded text directly from the PDF (no Tesseract needed)

**Override the Tesseract binary for a single run** - useful when testing a different installation without changing saved config:

```bash
filex ocr <input> --tesseract-path <path> -o <output>

# eg: filex ocr scan.png --tesseract-path "C:\Program Files\Tesseract-OCR\tesseract.exe" -o scan.txt
# eg: filex ocr scan.png --tesseract-path "D:\tools\tesseract\tesseract.exe" -o scan.txt
```

### Organize PDF pages

The desktop app's **Organize Pages**, from the command line: reorder, rotate, delete or extract pages.

```bash
filex pages report.pdf --list                          # the pages, their size and rotation
filex pages report.pdf --order 3,1,2                   # 3, 1, 2, then the rest as they were
filex pages report.pdf --rotate 2:90 --rotate 5-6:-90  # turn pages
filex pages report.pdf --delete 4,7-9
filex pages report.pdf --extract 1-3,last -o first.pdf # a new PDF of just these pages
```

| Option | What it does |
|--------|--------------|
| `--list` | Shows each page's size (points and millimetres) and rotation, and changes nothing. |
| `--order PAGES` | The new order. Pages not listed follow, in their old order. |
| `--rotate PAGES:DEGREES` | Turns pages by `90`, `180`, `270` or `-90`. Repeat for different pages; `:90` alone turns every page. |
| `--delete PAGES` | Leaves pages out. At least one page must stay. |
| `--extract PAGES` | Keeps only these pages, in this order (with `--rotate` if you like). Not with `--order` or `--delete`. |
| `-o` | The new PDF. Default: `<name>_organized.pdf`, or `<name>_extract.pdf`, in your **current working directory**. |

- **Page numbers are those of the original PDF**, from 1. Ranges (`3-5`, or `5-3` for backwards) and `last` work everywhere.
- **The original is never changed.** FileX prints the new order, such as `Saved 3 of 4 pages, in this order: 3, 1, 2`.

Alias: `filex pg`.

### Watermark a PDF

```bash
filex watermark report.pdf                       # CONFIDENTIAL, 15% strength
filex watermark report.pdf --text DRAFT --opacity 30
```

- **The text is stamped diagonally across every page**, in grey, as the desktop app's Watermark does.
- **`--opacity 5-60`** is the strength in per cent (default `15`); **`--text`** defaults to `CONFIDENTIAL`.
- **`-o`** names the result; default `<name>_watermarked.pdf` in your **current working directory**.

Alias: `filex wm`.

### Redact

Hide parts of an image, or remove parts of a PDF for good, as the desktop app's **Redact** does.

```bash
filex redact id-card.jpg --box 40,60,300,80 --style blur
filex redact photo.png --box 10%,80%,30%,15% --box 600,40,120,120
filex redact statement.pdf --text "Account number" --text 12345678
filex redact form.pdf --box 1:72,700,200,30 --box 2-3:0,0,100%,10%
```

| Option | Images | PDFs |
|--------|--------|------|
| `--box` | `x,y,width,height` in pixels | `PAGES:x,y,width,height` in points (72 to an inch), on those pages |
| `--text WORDS` | - | Every place the words appear, on every page |
| `--style` | `black` (default), `pixelate` or `blur` | Always black |

- **Any number can be a percentage** of the picture or page: `0,0,100%,10%` is the top tenth. Repeat `--box` and `--text` for more.
- **On a PDF, what is under each box is removed from the file**, the text, pictures and drawings, not just covered. FileX says how many places matched `--text`, and stops if nothing did.
- **`-o`** names the result; default `<name>_redacted.<ext>` in your **current working directory**.

Alias: `filex rd`.

### Metadata

See what a file says about itself, edit individual fields, or strip everything from an image.

```bash
filex metadata photo.jpg                       # format, size, EXIF and GPS
filex metadata photo.jpg --strip               # a copy without EXIF, GPS, XMP or comments
filex metadata photo.jpg --title "Sunset" --artist "Jane" --copyright "2026 Jane"
filex metadata photo.jpg --description "Beach at dusk" --date-taken "2026:06:15 19:30:00"
filex metadata report.pdf                      # title, author, subject, keywords, creator, producer
filex metadata report.pdf --title "Q3 report" --author "Finance"
filex metadata report.pdf --clear              # empty every property
filex metadata notes.docx                      # title, author, subject, keywords, description, category
filex metadata notes.docx --title "Meeting notes" --author "Team"
filex metadata notes.docx --clear              # empty every property
```

- **With no options it only shows** the details, and saves nothing.
- **Images:** `--title`, `--artist`, `--copyright`, `--description` and `--date-taken` edit individual EXIF fields and keep the others; `--strip` saves a copy with only the pixels. Default name `<name>_edited.<ext>` (fields) or `<name>_clean.<ext>` (strip). Don't combine `--strip` with individual fields.
- **PDFs:** `--title`, `--author`, `--subject`, `--keywords`, `--creator` and `--producer` set those fields and keep the others; `--clear` empties them all first. Default name `<name>_edited.pdf`.
- **DOCX:** `--title`, `--author`, `--subject`, `--keywords`, `--description` and `--category` set those fields and keep the others; `--clear` empties them all first. Default name `<name>_edited.docx`.

Alias: `filex meta`.

### Crop an image

```bash
filex crop photo.jpg --ratio 16:9            # the largest centred 16:9 area
filex crop photo.jpg --box 120,80,800,600    # x,y,width,height in pixels
filex crop photo.jpg --box 10%,10%,80%,80%
```

- **`--ratio`** is `1:1`, `16:9`, `9:16`, `4:3` or `3:4`, the desktop app's choices; **`--box`** is any area. Give one of them.
- **The format is kept** (PNG when Pillow can't write the original's). Default name `<name>_cropped.<ext>`.

Alias: `filex cr`.

### Edit an image

The desktop app's **Edit**, applied in this order: rotate, flip, the sliders, black and white, resize.

```bash
filex edit photo.jpg --rotate 90 --flip horizontal
filex edit photo.jpg --brightness 20 --contrast 10 --saturation -30 --sharpness 40
filex edit photo.jpg --grayscale --width 1200
filex edit photo.jpg --resize 1920x1080
```

| Option | What it does |
|--------|--------------|
| `--rotate 90\|180\|270\|-90` | Turns clockwise (`-90` anticlockwise). |
| `--flip horizontal\|vertical` | Mirrors; repeat for both. |
| `--grayscale` | Black and white. |
| `--brightness`, `--contrast`, `--saturation`, `--sharpness` | `-100` to `100`, like the sliders. |
| `--resize WxH`, `--width W`, `--height H` | A new size; with only a width or a height, the other follows. |

Default name `<name>_edited.<ext>` in your **current working directory**. Alias: `filex ed`.

### Annotate an image

The desktop app's **Annotate** marks, drawn at the positions you give.

```bash
filex annotate screenshot.png --arrow 10%,10%,40%,35% --rect 400,300,200,120 --color red
filex annotate screenshot.png --highlight 100,220,600,220 --text "60,80,Look here" --color yellow
```

| Option | Draws |
|--------|-------|
| `--arrow x1,y1,x2,y2` | An arrow pointing at `x2,y2` |
| `--line x1,y1,x2,y2` | A straight pen line |
| `--highlight x1,y1,x2,y2` | A see-through highlighter stroke |
| `--rect x,y,width,height` | A box outline |
| `--ellipse x,y,width,height` | An ellipse outline |
| `--text x,y,TEXT` | Text, its baseline starting at `x,y` |

- **Repeat any option** for more marks; positions are pixels or percentages.
- **`--color`** is one of the editor's colours (`red`, `orange`, `yellow`, `green`, `blue`, `purple`, `black`, `white`) or `#rrggbb`; one colour per run. Default `red`.
- **`--width`** is the stroke in pixels (text is six times taller). Default: sized to the picture, as in the editor.
- Default name `<name>_annotated.<ext>`. Alias: `filex an`.

### Frame an image on a background

The desktop app's **Add BG**: the image on a gradient, colour or picture, with padding, rounded corners and a soft shadow.

```bash
filex add-bg screenshot.png                          # the first gradient
filex add-bg screenshot.png --gradient 5 --ratio 16:9
filex add-bg screenshot.png --colors "#f6d365,#fda085" --angle 90
filex add-bg screenshot.png --solid white --radius 0 --shadow 0
filex add-bg screenshot.png --picture wallpaper.jpg --padding 120
```

| Option | What it does |
|--------|--------------|
| `--gradient 1-8` | One of the app's eight gradients (default `1`). |
| `--colors C1,C2,...` and `--angle` | Your own gradient, and its direction in degrees (default `135`). |
| `--solid COLOR` | A plain colour instead. |
| `--picture PATH` | A picture instead, filling the background. |
| `--padding`, `--radius`, `--shadow` | In pixels. Defaults follow the image: padding a tenth of its longest side, corners a 25th of its shortest, shadow a 60th of its longest. `0` turns corners or shadow off. |
| `--ratio auto\|1:1\|16:9\|4:5\|9:16` | The shape of the result; `auto` (default) is just the padding. |

Saved as PNG, default `<name>_with_background.png`. Alias: `filex abg`.

### Mute a video

```bash
filex mute clip.mp4
filex mute clip.mov -o silent.mov
```

The same video without its sound, as the desktop app's **Mute**. The picture is copied, not re-encoded, so it is quick and loses nothing. Needs [ffmpeg](DEPENDENCIES.md#installing-ffmpeg). Default name `<name>_muted.<ext>`. Alias: `filex mu`.

### Tesseract path configuration

FileX resolves the Tesseract binary in this order:

1. `--tesseract-path` flag on the `ocr` command (per-run override)
2. Saved config (`~/.filex/config.json`)
3. `TESSERACT_CMD` / `TESSERACT_PATH` environment variables
4. Default install locations - `C:\Program Files\Tesseract-OCR\tesseract.exe` (Windows), `/opt/homebrew/bin/tesseract` (macOS Homebrew)

#### `filex tesseract` commands

**Save your Tesseract path** (persists across all future runs):

```bash
filex tesseract set-path <path>

# eg: filex tesseract set-path "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

**Check which binary will be used** and where it was found:

```bash
filex tesseract check

# eg: filex tesseract check
# Tesseract found (config): C:\Program Files\Tesseract-OCR\tesseract.exe
```

**Remove the saved path**:

```bash
filex tesseract unset-path

# eg: filex tesseract unset-path
# Removed tesseract path
```

### ffmpeg path configuration

ffmpeg is required for video compression. FileX resolves it in this order:

1. Saved config (`~/.filex/config.json`)
2. `FFMPEG_PATH` / `FFMPEG_CMD` environment variables
3. System PATH (`ffmpeg` on PATH)
4. Default install locations - `C:\ffmpeg\bin\ffmpeg.exe` / `C:\Program Files\ffmpeg\bin\ffmpeg.exe` (Windows), `/opt/homebrew/bin/ffmpeg` (macOS Homebrew)

#### `filex ffmpeg` commands

**Save your ffmpeg path** (persists across all future runs):

```bash
filex ffmpeg set-path <path>

# eg: filex ffmpeg set-path "C:\ffmpeg\bin\ffmpeg.exe"
```

**Check which binary will be used** and where it was found:

```bash
filex ffmpeg check

# eg: filex ffmpeg check
# ffmpeg found (PATH): C:\ffmpeg\bin\ffmpeg.exe
```

**Remove the saved path**:

```bash
filex ffmpeg unset-path

# eg: filex ffmpeg unset-path
# Removed ffmpeg path
```

### LibreOffice path configuration

LibreOffice is only needed if Microsoft Office is **not** installed. FileX resolves it in this order:

1. Saved config (`~/.filex/config.json`)
2. `LIBREOFFICE_PATH` / `SOFFICE_PATH` environment variables
3. System PATH (`soffice` on PATH)
4. Default install locations - `C:\Program Files\LibreOffice\program\soffice.exe` (Windows), `/Applications/LibreOffice.app/Contents/MacOS/soffice` (macOS)

#### `filex libreoffice` commands

**Save your LibreOffice path**:

```bash
filex libreoffice set-path <path>

# eg: filex libreoffice set-path "C:\Program Files\LibreOffice\program\soffice.exe"
```

**Check which binary will be used**:

```bash
filex libreoffice check

# eg: filex libreoffice check
# LibreOffice found (default): C:\Program Files\LibreOffice\program\soffice.exe
```

**Remove the saved path**:

```bash
filex libreoffice unset-path

# eg: filex libreoffice unset-path
# Removed libreoffice path
```

### ImageMagick path configuration

ImageMagick is required for the `favicon`, `magick` and `montage` commands. FileX resolves it in this order:

1. Saved config (`~/.filex/config.json`)
2. `IMAGEMAGICK_PATH` / `MAGICK_PATH` environment variables
3. System PATH (`magick` on PATH)
4. Default install locations - `C:\Program Files\ImageMagick-*\magick.exe` (Windows, any installed version), `/opt/homebrew/bin/magick` (macOS Homebrew)

#### `filex imagemagick` commands

**Save your ImageMagick path**:

```bash
filex imagemagick set-path <path>

# eg: filex imagemagick set-path "C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe"
```

**Check which binary will be used**:

```bash
filex imagemagick check

# eg: filex imagemagick check
# ImageMagick found (PATH): C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe
```

**Remove the saved path**:

```bash
filex imagemagick unset-path

# eg: filex imagemagick unset-path
# Removed imagemagick path
```

#### `filex config` commands

The `config` subcommand (alias `filex cfg`) manages all saved settings:

**Set a value**:

```bash
filex config set <key> <value>

# Keys: tesseract-path, ffmpeg-path, libreoffice-path, imagemagick-path
filex config set tesseract-path "C:\Program Files\Tesseract-OCR\tesseract.exe"
filex config set ffmpeg-path "C:\ffmpeg\bin\ffmpeg.exe"
filex config set libreoffice-path "C:\Program Files\LibreOffice\program\soffice.exe"
filex config set imagemagick-path "C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe"
```

**Get a value**:

```bash
filex config get ffmpeg-path

# eg: filex config get ffmpeg-path
# C:\ffmpeg\bin\ffmpeg.exe
```

**Check resolved paths for all tools**:

```bash
filex config check

# eg: filex config check
# Tesseract found (config): C:\Program Files\Tesseract-OCR\tesseract.exe
#
# ffmpeg found (PATH): C:\ffmpeg\bin\ffmpeg.exe
#
# LibreOffice found (default): C:\Program Files\LibreOffice\program\soffice.exe
#
# ImageMagick found (PATH): C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe
```

**Remove a saved value**:

```bash
filex config unset ffmpeg-path

# eg: filex config unset ffmpeg-path
# Removed ffmpeg-path
```

**Show all saved configuration**:

```bash
filex config show

# eg: filex config show
# tesseract-path = C:\Program Files\Tesseract-OCR\tesseract.exe
# ffmpeg-path = C:\ffmpeg\bin\ffmpeg.exe
# libreoffice-path = C:\Program Files\LibreOffice\program\soffice.exe
```

## Interactive Menu

Launch `filex` with no arguments to open the interactive menu:

```bash
filex
```

On startup, a large animated **FileX** ASCII banner plays, then stays visible at the top of the terminal while the menu is active.

### Available operations

- Convert Format
- Merge PDFs (asks for the order: as entered, by name, date or size, and shows it)
- Split PDF
- Compress File (PDF, image, DOCX, video, or ZIP)
- Image to PDF (asks for the order, like Merge PDFs)
- PDF to Image (PNG or JPG)
- Convert Image Format (JPG, PNG, WEBP, HEIC, AVIF, BMP, TIFF, GIF or ICO)
- Remove Background
- Change Background Color
- Generate Favicon
- Upscale Photo or Video (AI or standard, to 1080p by default, 4K at most)
- Image Effects (the `filex magick` effects, picked from a checklist)
- Combine Images (contact sheet, row, column or animated GIF)
- Zip Files or Folders
- Unzip Archive
- Excel to PDF
- Edit PDF Text (find and replace, with overlap and page-bound checks)
- Word to PDF
- PowerPoint to PDF
- PowerPoint to Images (PNG or JPG, one per slide)
- Lock PDF
- Unlock PDF
- OCR / Extract Text
- Images to Word (asks for the order, like Merge PDFs)
- Organize PDF Pages (reorder, rotate, delete or extract)
- Watermark PDF
- Redact (boxes on images or PDFs, or words in a PDF)
- Metadata (see it; edit an image's, PDF's or DOCX's fields, or strip an image's)
- Crop Image (to a ratio or a box)
- Edit Image (pick the changes from a checklist)
- Annotate Image (add marks one by one, then save)
- Frame on a Background (gradient, colour or picture)
- Mute Video
- Exit

### Choosing a folder

**Zip Files or Folders** and **Combine Images** take folders as well as files:

1. Type or browse to the folder and press `Enter`. The prompt changes to *Inside '<folder>'*.
2. Press `Enter` again to choose the folder itself, or type `\` to pick a file inside it.
3. Leave the next prompt blank to finish the list.

### Compress File flow

The interactive compress flow walks you through these steps in order:

1. **File path** - enter or browse to the file. The original file size is shown immediately after selection.
2. **How to compress** - the same six modes as the desktop app's Compress dialog:
   - *Balanced (recommended)*, *Maximum compression*, *High quality* or *Lossless*
   - *Custom quality* - then enter a quality from 10 to 100
   - *Fit under a size* - then enter the size in MB (e.g. `20` or `4.5`)
3. **Output format** (images) or **Video codec** (videos) - *Automatic* keeps the format or codec; or choose one, as in the dialog's Advanced settings. PDFs, Word documents and ZIP files skip this step.
4. **Output path** - defaults to `<original_name>_compressed.<ext>` in the same folder

PDFs, Word documents and ZIP files get the same qualities as in the desktop app: Balanced is 70, Maximum compression 45, High quality 85 and Lossless 100. For the rest of the Advanced settings (effort, what to keep, resolution, audio and more), use [`filex compress`](COMPRESSION.md) or the desktop app.

The result shows the measured sizes and, for images and videos, the quality FileX measured.

`Esc` at steps 2 and 3 steps back to the previous prompt. `Esc` at step 1 returns to the main menu.

### Navigation

| Key | Action |
|-----|--------|
| `↑` / `↓` | Move between menu options |
| `Enter` | Select an operation |
| `Esc` | Step back one prompt, or return to menu from the first prompt |
| `Esc` on the main menu | Exit FileX |

### Behaviour

- After a task completes successfully the tool exits automatically.
- Pressing `Esc` steps back one level: from a sub-prompt back to the previous choice, or from the first prompt back to the main menu.
- Selecting **Exit** or pressing `Esc` on the main menu prints `Goodbye!` and exits.

---

[← README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · [Desktop app](DESKTOP_APP.md) · **CLI** · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)
