# Changelog

All notable changes to FileX are documented here.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [Unreleased](https://github.com/Madhur-Prakash/FileX/compare/v1.0.0...HEAD)

### Added

- `SECURITY.md`: how to report a security problem privately, and how FileX treats your files, passwords and settings. The README links to it.
- Screenshots of the desktop app in the README.

### Security

- **Lock now encrypts with AES-256.** It used to use RC4-128, which is obsolete and weak. Applies to the CLI's `filex lock` and the desktop app's Lock. PDFs locked by older versions keep their RC4 encryption: unlock them and lock them again to upgrade.

### Changed

- **A new look for the desktop app, "Daylight":** a light theme in place of the dark blue-grey and cyan one. Surfaces are warm paper white and text is near-black, like a native Windows 11 app, with raspberry as the accent. The windows' title bars are light too, even when Windows is in dark mode.
  - The wheel is a white disc. Tool icons are raspberry, and option names are dark. The option under the file fills with a raspberry-to-coral gradient, and the hub has a raspberry rim.
  - Main buttons are a raspberry-to-coral gradient; checkboxes, radio buttons, sliders, selections and section labels are raspberry. The tick on a "saved" card is green.
  - The "F" icon is now raspberry to coral on a white tile, with a deep red folded corner, in the tray, the Start menu, the taskbar and on `FileX.exe`.
  - The editors show pictures on a light canvas and checkerboard.
  - In the settings window, the how-to card shows the Ctrl key lit in raspberry.

### Fixed

- **Compressing a photo keeps its EXIF details, colour profile and XMP.** They used to be dropped, including the rotation flag, so a portrait phone photo could come out sideways and colours could shift. Applies to JPEG, WebP, PNG, HEIC and AVIF, and to images re-encoded inside DOCX and ZIP files.
- **Compress works on HEIC and AVIF images.** It was offered on the wheel but always failed. GIF and ICO no longer offer Compress, since re-encoding them in their own format gains nothing.
- **The PNG quality levels now make a difference.** The level used to be ignored, and every PNG was compressed losslessly the same way.
  - High quality stays lossless.
  - Balanced and Smaller reduce the colours to 256 or 128, the way pngquant and TinyPNG do. The result is dithered so gradients stay smooth, and the image's main colours are kept exact.
  - The reduced version is kept only when it still looks the same and is smaller than the lossless one. Images with soft transparency stay lossless.
- **Phone videos keep their quality when compressed.**
  - HEVC (what iPhones record), AV1 and VP9 now stay HEVC in MP4, MOV and MKV. They used to become H.264 at a share of their bitrate, which looks much worse than the share suggests. The HEVC copy is tagged so Apple devices play it.
  - If ffmpeg has no x265, H.264 gets half as much bitrate again.
  - H.264 output is now 8-bit 4:2:0, so 10-bit HDR phone videos play everywhere.
- **Compressing an animated WebP or PNG keeps every frame.** It used to keep only the first.
- **Unlock works on AES-encrypted PDFs**, which most PDF tools make today. It used to fail with an error about a missing `cryptography` package, which FileX doesn't install.
- **Lock keeps the whole document**, including bookmarks and document properties such as the title and author. It used to copy only the pages.
- Installer: `ISCC /DBuildApp=0` built `FileX.exe` anyway, because Inno Setup reads a command-line value as text, and `#if "0"` is true. It now only packages the existing build, as documented. Setting `BuildApp` inside `FileX.iss` already worked.

---

## [1.0.0](https://github.com/Madhur-Prakash/FileX/compare/v0.2.0...v1.0.0) - 2026-10-19

First stable release. Alongside the CLI, FileX now ships as a Windows desktop app with its own installer: hold Ctrl while dragging any file, and a wheel of everything FileX can do with it opens right there.

### Added

- **Desktop app for Windows** (FileX.exe from the installer, or `filex-gui` from the repository):
  - It waits in the tray and only appears when you **hold Ctrl while dragging a file**, from Explorer, the desktop or any app. A wheel then opens around the file with the options for that file type. There are two rings, Convert and Tools; moving back into the centre switches between them. Drop on an option to run it.
  - Drops are always taken as a copy, so the original never moves.
  - Ordinary drags, and Ctrl-drags that carry no file, are left alone. Until files are dragged into it, the wheel stays invisible.
  - Covers every CLI conversion and tool, plus new ones:
    - compress at three levels or to a target size;
    - New BG, which cuts out the subject and puts it on a colour (the CLI's change-bg);
    - images to HEIC, AVIF and ICO;
    - PDF to JPG and TXT (with OCR for scans);
    - video to MP4, GIF and MP3, and Mute;
    - audio conversion;
    - text files to PDF or DOCX;
    - Watermark, Extract ZIP, and ZIP for any set of files.
  - **New editors, not available in the CLI:**
    - Crop, with handles, aspect ratios and exact pixel sizes;
    - Add BG, with gradients, colours or a picture, plus padding, corners, shadow and canvas ratio;
    - Edit, with rotate, flip, colour adjustments and resize;
    - Annotate, with pen, highlighter, arrows, boxes, ellipses and text;
    - Redact: black box, pixelate or blur on images, and true removal on PDFs;
    - Metadata: view and strip EXIF and GPS, and edit PDF properties;
    - Pages: reorder, rotate, delete or extract PDF pages.
  - Results are saved next to the original under names that are never overwritten. Each job shows a progress card with *Open* and *Show in folder*.
  - Over the wheel, Windows' picture of the dragged file is hidden so it never covers an option; it comes back when the file leaves the wheel.
  - The settings window, opened from the tray, lists recent results: click one to open it, or its folder button to show it in File Explorer. It also holds the Ctrl-drag switch, start with Windows, the output folder, and the paths to ffmpeg, Tesseract and LibreOffice.
  - A dark theme in FileX's own cyan, and the FileX "F" icon (`src/filex/gui/assets/filex.ico`), which stays sharp from 16 to 256 px.
  - Only one copy of FileX runs at a time; starting it again opens the settings.
  - `--self-test REPORT` checks an installation without any UI.
- **Windows installer:** `src/filex/gui/installer/FileX.iss` (Inno Setup 7) builds `FileX-Setup-<version>.exe` in that folder.
  - Compiling installs the build requirements, downloads the background-removal model, and builds `FileX.exe` with `FileX.spec` (PyInstaller).
  - It bundles ffmpeg and Tesseract OCR when the building machine has them, so the installed app needs nothing else.
  - The installer works without admin rights, can start FileX at sign-in, and closes a running FileX before an upgrade.
- `gui` optional dependency group: PySide6-Essentials, pillow-heif and pywin32.
- **Remove background** - new `remove-bg` / `rbg` command:
  - Removes the background from a JPG, PNG, WebP, BMP, or TIFF photo, via the [rembg](https://github.com/danielgatis/rembg) library (no manual model setup - downloads and caches its model on first use, ~176 MB, then works fully offline).
  - Output must be a format that supports transparency: `.png`, `.webp`, or `.tiff`.
  - Available as its own **Remove Background** entry in the interactive menu.
- **Change background color** - new `change-bg` / `cbg` command:
  - Replaces a photo's background with a solid color - a named color (e.g. `red`) or a hex code (e.g. `#ff5733`), parsed via Pillow's `ImageColor`.
  - Output can be any supported image format (JPG, PNG, WebP, BMP, TIFF), since the result is fully opaque.
  - Available as its own **Change Background Color** entry in the interactive menu, offering a preset list of solid colors plus a custom hex/name entry option.
  - Shares the same background-removal step as `remove-bg` before compositing onto the chosen color.
- `rembg[cpu]` added as a runtime dependency (pulls in `onnxruntime` for CPU inference).
- **Favicon generation** - new `favicon` / `fav` command:
  - Generates a multi-resolution Windows `.ico` from any image (JPG, PNG, WebP, BMP, TIFF, or SVG) via ImageMagick's `-define icon:auto-resize`.
  - Non-PNG sources (including SVG, which is rasterized) are automatically normalized to PNG first, reusing the same conversion path as `img-convert`.
  - Default sizes are `16,32,48,64,256`; override with `--sizes` (comma-separated pixel sizes).
  - Available as its own **Generate Favicon** entry in the interactive menu, with a checkbox for size selection (defaults pre-checked) plus a custom-size text field.
  - Progress is reported in two steps: PNG normalization, then `.ico` generation.
- **ZIP compression** - the `compress` / `cmp` command now accepts `.zip` archives, in both `--quality` and `--target-size` modes and from the interactive **Compress File** flow:
  - The archive is repacked entry by entry, deflating only what is worth deflating: formats already held compressed (images, video, audio, nested archives) are stored, entries the source archive already measured keep its verdict, and any remaining entry over 4 MB is probed with a 256 KB sample first - gigabytes of incompressible data are copied at I/O speed instead of being recompressed for nothing.
  - Below quality 100 the media inside the archive is re-encoded too: images via Pillow, PDFs via the existing PDF compressor, videos via ffmpeg, and nested `.zip` / `.docx` / `.xlsx` / `.pptx` files by recursing into them (capped at 3 levels). ODF and EPUB containers are left alone, as they require an uncompressed `mimetype` entry.
  - Each replacement is kept only when it is smaller than the entry it replaces, so no entry grows, and names, order, timestamps, permissions, and the archive comment are preserved.
  - Entries whose nested compressor fails or is unavailable (e.g. a video with no ffmpeg installed) are copied across untouched instead of failing the run.
  - Password-protected archives are rejected with a clear message; a file that is not a readable ZIP reports that rather than a traceback.
  - Progress is reported in bytes rather than per entry, so the bar keeps moving through a single multi-gigabyte file; nested compressors report their own progress into their slice of it.
  - In `--target-size` mode the starting quality is derived from the reduction actually needed and at most three passes are run, instead of walking the full `85 → 10` ladder and repacking the whole archive each time.
  - Entries are streamed through temporary files, so archives far larger than available RAM can be processed. Scratch files are written next to the output, keeping them on the volume the user chose.
- New `filex imagemagick set-path/check/unset-path` commands (and an `imagemagick-path` `config` key) to manage the ImageMagick binary path, following the same resolution order as `ffmpeg`/`libreoffice` (config → env var → PATH → default install locations). Folded into `filex config check` too.
- README: new **Installing on Ubuntu / Debian** section. It explains why `pip install .`, `sudo pip install .`, and `uv pip install .` fail there with `externally-managed-environment` / `No virtual environment found` (PEP 668), and documents `uv tool install .` as the fix, with commands for updating, editable installs, and uninstalling, plus pipx and virtual-environment alternatives.

### Changed

- ffmpeg and LibreOffice no longer flash a console window when FileX runs without one, as the desktop app does.
- **PDF → DOCX now keeps the formatting** of the PDF instead of producing plain, unstyled paragraphs:
  - Conversion is done by [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx), which rebuilds each page as editable Word content - fonts, sizes, colours, bold / italic / underline, alignment and spacing, real Word tables, images, multi-column layouts, and per-page size, orientation and margins.
  - **Two-column layouts** (papers, reports, newsletters) are found by locating the gutter once per page. pdf2docx alone reads any row with a short line, such as the end of a paragraph or a reference label, as single-column, which split pages into dozens of sections, fused left- and right-column lines into one paragraph and could drop a whole column. Full-width titles, tables and figures keep their own bands.
  - **Running headers, footers and page numbers** are recognised by repeating across pages. They come back as real Word headers and footers with live `PAGE` / `NUMPAGES` fields, a different first page or odd/even pages where the PDF has them, and the rule under the header. Before, they sat in the body as stray text and tables.
  - **Text flows like a Word document.** Column and page breaks are only kept where the layout changes. Paragraphs the PDF split across a column or page are rejoined, so a line or two of Word reflow no longer pushes every later page down or leaves near-empty pages. Short pages (slides, forms) keep their page breaks.
  - **Paragraphs and lists**:
    - headings are split from the text under them;
    - list items are split from each other;
    - reference and numbered lists get a real hanging indent;
    - a list label is never run into its text ("[100]C. Shi");
    - justified lines that PyMuPDF splits at wide word gaps are no longer turned into borderless tables;
    - headings keep with the paragraph that follows them.
  - **Bullets** set in Symbol / Wingdings now show as bullets instead of empty boxes, and soft hyphens become Word optional hyphens instead of hyphens printed mid-line.
  - The interactive menu shows per-page progress while converting.
  - A page that cannot be converted is skipped and reported on stderr rather than failing the whole document.
  - Replaces the old text-only path (`pdf_parser`, `word_writer`, `docling_processor`), which extracted plain text with pypdf and lost all layout.
- `pdf2docx` added as a runtime dependency.
- `compress_docx` now shares a single `reencode_image_bytes` helper with the new ZIP repacker instead of inlining its own Pillow re-encode, and picks up WebP media support from it.
- Minimum PyMuPDF version raised from `1.24.0` to `1.24.3`, the first release that provides the `pymupdf` module name.

### Fixed

- `filex --version` still said 0.2.0 and `filex.__version__` said 0.1.0. `--version` now reads `filex.__version__`, and both report 1.0.0.
- Every `filex` command printed `warning: The fitz API is deprecated and will be removed in future. Use import pymupdf instead.` PyMuPDF is now imported as `pymupdf` instead of the legacy `fitz` alias, which also keeps FileX working once PyMuPDF drops `fitz`.

---

## [0.2.0](https://github.com/Madhur-Prakash/FileX/compare/v0.1.0...v0.2.0) - 2026-07-09

### Added

- **Image format conversion** - new `img-convert` / `imgc` command (and generic `convert` support) for converting between JPG, PNG, WebP, BMP, and TIFF, plus rasterizing SVG:
  - Converts between JPG, PNG, WebP, BMP, and TIFF, and rasterizes SVG files into any of those - via PyMuPDF, no new dependency.
  - `-o`/`--output` selects the target format from its extension.
  - `--scale` (default `2.0`) controls SVG render resolution.
  - Transparent sources converted to formats without alpha support (JPG, BMP) are composited onto a white background instead of losing color data.
  - Available as its own interactive menu entry (`Convert Image Format`) and folded into the interactive `Convert Format` flow. Accepts a raster image or an SVG file, only prompting for render scale when the input is SVG.
  - `.svg` is now a recognized input format for discovery.
- **Compress to target size** - new `--target-size <MB>` flag on the `compress` / `cmp` command, and a matching mode in the interactive `Compress File` flow. `--target-size` and `--quality` are mutually exclusive. The tool calculates compression settings automatically:
  - **Video**: derives exact bitrate from `(target_bytes × 8) / duration_s`, giving a single precise encode pass.
  - **PDF / DOCX / Image**: steps through quality levels `[85 → 70 → 55 → 40 → 25 → 10]`, stopping as soon as the output fits.
  - If the file already fits within the target, it is copied as-is with an informational message.
  - Result message reports whether the target was reached, e.g. `fits within 20 MB` or `target 20 MB not reached`.
- **Original size display** - the interactive compress flow now shows the file's current size immediately after path selection, so you can make an informed choice before picking a mode.
- **Real-time compression progress bar** - the interactive `Compress File` flow now displays a live tqdm progress bar with percentage and elapsed time instead of a static spinner:
  ```
  Compressing…  67%|████████████████████░░░░░░░░░░| [00:04]
  ```
- `tqdm >= 4.66` added as a runtime dependency.

### Changed

- **PDF compression progress** - fires on every xref object iterated, giving smooth 0 → 100 % movement for image-heavy PDFs.
- **DOCX compression progress** - fires on every ZIP entry, reflecting actual work done per file in the container.
- **Video compression progress** - switched from `subprocess.run` (blocking, no progress) to `subprocess.Popen` with `-progress pipe:1`:
  - Progress is driven by ffmpeg's own `out_time_ms` output, giving true frame-by-frame accuracy.
  - A pre-flight `_probe_duration_ms` call via `ffmpeg -i` establishes the total duration.
- **Image compression progress** - fires a single callback after the Pillow save completes (image compression is a single-step operation with no internal sub-steps).
- `on_progress(completed, total)` callback threaded through `run_operation` → each `compress_*` function so progress is reported without coupling the service layer to any specific UI library.

### Fixed

- `out_time_ms` units bug:
  - ffmpeg's `-progress` field is named `_ms` but carries **microseconds**.
  - Dividing by 1 000 before comparing against the millisecond duration from `_probe_duration_ms` prevents the bar from jumping to 100 % on the very first progress event.
- Malformed `progress_cmd` that duplicated the `-y` flag due to a stale slice of the original command list; rebuilt as `[ffmpeg, -progress, pipe:1, -nostats] + cmd[1:]`.

---

## [0.1.0](https://github.com/Madhur-Prakash/FileX/releases/tag/v0.1.0) - 2026-06-13

First public release of FileX - a fully offline document conversion CLI for Windows, macOS, and Linux.

### Added

#### Core commands
- `convert` (`c`) - PDF → DOCX, Image → PDF/DOCX
- `merge` (`m`) - merge multiple PDFs into one
- `split` (`sp`) - split a PDF per page or into N-page chunks; output files named `<stem>_page_001.pdf` or `<stem>_part_001_p1-N.pdf`
- `compress` (`cmp`) - reduce file size of PDF, JPEG/PNG/WebP/BMP/TIFF images, DOCX, and video (MP4, MOV, AVI, MKV, WebM); adjustable `--quality` 1–100
- `excel-to-pdf` (`etp`) - convert Excel workbooks (`.xlsx`, `.xlsm`, `.xls`) to PDF via MS Excel or LibreOffice
- `word-to-pdf` (`wtp`) - convert Word documents (`.docx`) to PDF via MS Word or LibreOffice
- `image-to-pdf` (`itp`) - combine one or more images into a single PDF
- `pdf-to-image` (`pti`) - render each PDF page to a PNG (`<stem>_page_001.png`, …)
- `lock` (`lk`) - password-encrypt a PDF
- `unlock` (`ul`) - remove PDF password protection
- `ocr` (`txt`) - extract text from images or PDFs via Tesseract; `--mode auto/image/pdf`

#### CLI behaviour
- All single-file commands default output to `<stem>.<ext>` in the **current working directory** when `-o` is omitted
- `split` and `pdf-to-image` default output directories to `<stem>_split/` and `<stem>_images/` in the current working directory
- Multi-file commands print the output directory path alongside the summary line
- Source file existence validated before any operation begins
- Short aliases for every subcommand

#### Configuration management
- `config set/get/unset/show/check` - persist tool paths across sessions
- `tesseract set-path/check/unset-path` - manage Tesseract binary location
- `ffmpeg set-path/check/unset-path` - manage ffmpeg binary location
- `libreoffice set-path/check/unset-path` - manage LibreOffice `soffice` binary location

#### Interactive mode
- Launched when no subcommand is given (`filex`)
- ASCII art startup animation with progress bar
- Menu-driven flow for convert, merge, split, compress, image-to-pdf, pdf-to-image, lock, unlock, OCR

#### Compression details
- PDF: re-encodes embedded images as JPEG and deflate-compresses all streams
- DOCX: re-encodes embedded media and repacks the ZIP at maximum compression
- Images: Pillow re-encode at the given quality (PNG uses lossless levels)
- Video: H.264/AAC (`libx264`) or VP9/Opus for WebM; quality maps to CRF; resolution capped at 720p below quality 50; `slow` preset for better compression
- `--quality 100` is structure-only (no image re-encoding)
