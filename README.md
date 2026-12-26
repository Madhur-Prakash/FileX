<div align="center">

<img width="572" height="212" alt="ascii-art-text" src="https://github.com/user-attachments/assets/d6cba9e3-56f6-4207-be05-d60d92bfd904" />

![Offline](https://img.shields.io/badge/Offline-Ready-2E8B57?style=for-the-badge)
![CLI](https://img.shields.io/badge/CLI-Interactive-0F766E?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FileX](https://img.shields.io/badge/FileX-Document%20Suite-111827?style=for-the-badge)
![Version](https://img.shields.io/badge/Version-2.7.0-E11D48?style=for-the-badge)

**Convert, compress, merge, split, lock and OCR your files, fully offline.**

[Installation](docs/INSTALLATION.md) · [Dependencies](docs/DEPENDENCIES.md) · [Desktop app](docs/DESKTOP_APP.md) · [CLI reference](docs/CLI.md) · [Compression](docs/COMPRESSION.md) · [Changelog](CHANGELOG.md)

</div>

---

FileX is a document toolkit that runs entirely on your computer. It comes in three forms:

- **Interactive menu:** run `filex` and pick an operation from a list.
- **Command line:** one command per job, such as `filex convert`, `filex compress` and `filex merge`.
- **Desktop app (Windows):** it waits in the tray. Hold `Ctrl` while dragging a file, and a wheel of everything FileX can do with it opens right there.

https://github.com/user-attachments/assets/b3501cde-adb0-414a-8ef5-20bb58dcff81

## Table of contents

- [What's new in 2.6](#whats-new-in-26)
- [Features](#features)
- [Documentation](#documentation)
- [Installation](#installation)
  - [Step 1 - Check your Python](#step-1---check-your-python)
  - [Step 2 - Install FileX](#step-2---install-filex)
  - [Step 3 - Check that it works](#step-3---check-that-it-works)
- [Dependencies](#dependencies)
- [Desktop app (Windows)](#desktop-app-windows)
- [CLI at a glance](#cli-at-a-glance)
- [Supported formats](#supported-formats)
- [Notes](#notes)
- [Security](#security)
- [License](#license)

## What's new in 2.6

- **Everything in the app is now on the command line too.** New commands: [`filex pages`](docs/CLI.md#organize-pdf-pages), [`watermark`](docs/CLI.md#watermark-a-pdf), [`redact`](docs/CLI.md#redact), [`metadata`](docs/CLI.md#metadata), [`crop`](docs/CLI.md#crop-an-image), [`edit`](docs/CLI.md#edit-an-image), [`annotate`](docs/CLI.md#annotate-an-image), [`add-bg`](docs/CLI.md#frame-an-image-on-a-background), [`mute`](docs/CLI.md#mute-a-video) and [`image-to-docx`](docs/CLI.md#images-to-word), each with an interactive-menu entry.
- **`filex convert` does every conversion the app does,** with `--to`: video to MP4, GIF or MP3, audio to MP3, WAV, M4A or OGG, text and Markdown to PDF or DOCX, images to HEIC, AVIF or ICO, and more. The app and the CLI now share the same code, so they make the same files. See [the same from the command line](docs/DESKTOP_APP.md#the-same-from-the-command-line).

### In 2.5

- **You choose the order and the name.** Merging PDFs, or making one PDF, DOCX or ZIP from several files, first shows them in order: drag them, sort by name, date or size, or reverse, and name the new file. Windows doesn't tell an app the order you clicked files in, so FileX asks. On the CLI, `filex merge --sort name|date|size --reverse -o "Name.pdf"`. See [Order and name](docs/DESKTOP_APP.md#order-and-name-several-files-into-one).
- **Organize Pages, rebuilt:** the PDF large on the left, page after page as it will be saved, with zoom from 25% to 400%, and the pages small on the right to drag, rotate, delete or extract. Name the new file before you save. See [Organize Pages](docs/DESKTOP_APP.md#organize-pages).

### In 2.4

- **A Progress window for every job.** Long jobs, such as upscaling, compressing or converting, show in a card in the corner. Close the card and the job is still in **Progress**, with its bar, status line, time taken, *Cancel* and *Skip file*, and the result once it finishes. Open it from the tray menu, the settings window, or *Show progress* on a card. See [Progress](docs/DESKTOP_APP.md#progress-every-job-in-one-place).
- **A closed card comes back when its job finishes**, so you never miss a result.

### In 2.3

- **Upscale photos and videos:** make them bigger and sharper, to 1080p by default or up to 4K. **AI** with Real-ESRGAN rebuilds sharp edges and detail on the graphics card; **Standard** is fast but adds no detail. `Upscale` in the app, [`filex upscale`](docs/CLI.md#upscale-photos-and-videos) on the command line, with a live progress bar. See [Upscale](docs/DESKTOP_APP.md#upscale-bigger-and-sharper).
- **Real-ESRGAN and its models come with the installer**, so AI upscaling works offline from the first run.
- **2.3.1:** result cards have a visible **×** to close them, and close by themselves after 4 seconds.
- **Version 2.2** brought editing a PDF's text in place and PowerPoint to PDF; **2.1** folders on the wheel and `Magick` effects; **2.0** the rebuilt compression engine.

See [CHANGELOG.md](CHANGELOG.md) for everything that changed.

## Features

| Area | What FileX does |
|------|-----------------|
| **Convert** | `PDF` ↔ `DOCX`, images ↔ `PDF`, image formats (incl. `HEIC`, `AVIF`, `ICO`), `SVG`, Word, Excel and PowerPoint to `PDF`, slide images, video to `MP4` / `GIF` / `MP3`, audio formats, text and Markdown to `PDF` / `DOCX` |
| **Compress** | `PDF`, images, `DOCX`, video and `ZIP`, by mode, by quality, or to fit under a size |
| **Zip** | Pack files and whole folders into one `.zip`, and unpack archives |
| **PDF tools** | Fix searchable text using embedded or consistent bundled fonts, merge, split, organize pages, watermark, redact, edit properties, lock and unlock (`AES-256`), render pages to images |
| **Image tools** | Crop, edit, annotate, redact, strip EXIF, frame on a background, remove or change the background, generate a multi-size `.ico` favicon |
| **Upscale** | Photos and videos to 1080p (default) or up to 4K: AI with Real-ESRGAN, or standard |
| **Image effects** | 42 `ImageMagick` effects (blur, sepia, sketch, border, drop shadow...), and contact sheets, strips and GIFs from several images |
| **OCR** | Extract text from images and scanned PDFs with `Tesseract` |
| **Video and audio** | Convert, mute, compress and upscale video; convert audio (needs `ffmpeg`) |
| **Desktop app** | The `Ctrl`-drag wheel for files and folders, with visual editors for all of the above, and a Progress window for every job. Everything it does is also a `filex` command |

## Documentation

The details live in the [`docs/`](docs/) folder. Each guide links to the others.

| Guide | What's inside |
|-------|---------------|
| [Installation](docs/INSTALLATION.md) | Which Python to use, installing with `uv` or `pip`, and the fix for Ubuntu / Debian |
| [Dependencies](docs/DEPENDENCIES.md) | Step-by-step installs for `Tesseract`, `ffmpeg`, `LibreOffice`, `ImageMagick` and the optional image encoders |
| [Desktop app](docs/DESKTOP_APP.md) | The wheel, the editors, the Compress dialog, settings, and building the installer |
| [CLI reference](docs/CLI.md) | Every `filex` command with its alias, the tool-path settings, and the interactive menu |
| [Compression](docs/COMPRESSION.md) | Every `filex compress` flag, and how each kind of file is compressed |
| [Changelog](CHANGELOG.md) | What changed in each release |
| [Security](SECURITY.md) | How FileX treats your files and passwords, and how to report a problem |

## Installation

Two installers are supported: **`uv`** (recommended) and **`pip`**. Run every command below from the FileX project folder.

### Step 1 - Check your Python

```bash
python --version
```

| Your Python | What to do |
|-------------|------------|
| `3.10` to `3.13` | Nothing extra. Every dependency has a ready-made build. **`3.13` is the best choice.** |
| `3.14` or newer | Install `Rust` and a `C++ compiler` first, then `pyoxipng` on its own. Follow the three steps in [Which Python to use](docs/INSTALLATION.md#which-python-to-use). |

- **Why `3.14` needs more:** FileX uses `OxiPNG` through the `pyoxipng` package, which has ready-made builds only up to Python `3.13`. On newer versions `pip` compiles it from source.
- **The errors you'd see without them:**
  - `Cargo, the Rust package manager, is not installed or is not on PATH` means `Rust` is missing.
  - `` linker `link.exe` not found `` means the C++ Build Tools are missing.

### Step 2 - Install FileX

#### Option A - `uv` (recommended)

`uv` is faster than `pip`, and it handles Windows paths correctly, including OneDrive folders and paths with spaces.

1. **Install `uv`** (skip this if `uv --version` already works):

   | System | Command |
   |--------|---------|
   | Windows (PowerShell) | `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
   | macOS / Linux | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

   Other ways to install it (`pip`, `winget`, `brew` and more) are in the [official uv installation docs](https://docs.astral.sh/uv/getting-started/installation/).

2. **Create and activate a virtual environment** (skip this if you already have one active):

   ```bash
   uv venv
   ```

   | System | Activate it with |
   |--------|------------------|
   | Windows (PowerShell) | `.venv\Scripts\activate` |
   | macOS / Linux | `source .venv/bin/activate` |

3. **Install FileX.** Choose one:

   | Kind of install | Command | When to use it |
   |-----------------|---------|----------------|
   | Regular | `uv pip install .` | You only want to use FileX. |
   | Development | `uv pip install -e .` | You're changing FileX's code. Edits take effect immediately, without reinstalling. |
   | Development, with the desktop app | `uv pip install -e ".[gui]"` | You also want `filex-gui`. This adds `PySide6`, `pillow-heif` and, on Windows, `pywin32`. |

#### Option B - `pip`

| Kind of install | Command |
|-----------------|---------|
| Regular | `pip install .` |
| Development (edits take effect immediately) | `pip install -e .` |
| Development, with the desktop app | `pip install -e ".[gui]"` |

> **Windows:** if the project is inside a OneDrive folder, or any path with spaces, `pip install` fails with `Failed to canonicalize script path`. Use **Option A** (`uv`) instead.

#### Ubuntu / Debian

On Ubuntu `23.04` and later, Debian `12` and later, and other distributions that follow [PEP 668](https://peps.python.org/pep-0668/), Options A and B fail outside a virtual environment:

- `pip install .` (and `sudo pip install .`) fails with `externally-managed-environment`.
- `uv pip install .` fails with `No virtual environment found`.

Install FileX as a `uv` tool instead. The `filex` command then works from any folder, and the system Python is never touched:

| Task | Command |
|------|---------|
| Install | `uv tool install .` |
| Development install (edits take effect immediately) | `uv tool install --editable .` |
| Pick up code changes after `git pull` | `uv tool install . --reinstall-package filex` |
| Fix `filex: command not found` | `uv tool update-shell`, then open a new terminal |
| Uninstall | `uv tool uninstall filex` |

- **Don't use `--break-system-packages`.** It switches off the safeguard that protects the system's own Python packages.
- **Why this happens, and the `pipx` and virtual-environment alternatives:** see [Installing on Ubuntu / Debian](docs/INSTALLATION.md#installing-on-ubuntu--debian).

### Step 3 - Check that it works

```bash
filex -v                 # prints the version
filex config check       # shows which external tools FileX found
filex                    # opens the interactive menu
```

Then try a first command:

```bash
filex convert report.pdf -o report.docx
filex ppt-to-pdf slides.pptx -o slides.pdf
filex compress clip.mp4 -o clip_small.mp4
```

- **`filex` not recognised?** The virtual environment isn't active in this terminal. Activate it again (Step 2), or open a new terminal after a `uv tool` install.
- **A feature says a tool is missing?** Some features need an external program. See [Dependencies](#dependencies) below.
- **Every step, with explanations and troubleshooting:** [Installation guide](docs/INSTALLATION.md).

## Dependencies

**Python packages** are installed with FileX, so they need nothing extra. That includes `OxiPNG` (the `pyoxipng` package), used for lossless PNG compression.

**External tools** are optional. Each one switches on the features beside it:

| Tool | Needed for | Install guide |
|------|------------|---------------|
| `Tesseract` | OCR: extracting text from images and scans | [Installing Tesseract](docs/DEPENDENCIES.md#installing-tesseract) |
| `ffmpeg` (with `ffprobe`) | Video and audio conversion, Mute, video compression, GIF compression and quality checks, and upscaling video | [Installing ffmpeg](docs/DEPENDENCIES.md#installing-ffmpeg) |
| `LibreOffice` | Word / Excel / PowerPoint to PDF, when Microsoft Office is not installed | [Installing LibreOffice](docs/DEPENDENCIES.md#installing-libreoffice) |
| `Real-ESRGAN` | AI upscaling (`filex upscale`); bundled in the Windows installer | [Installing Real-ESRGAN](docs/DEPENDENCIES.md#installing-real-esrgan) |
| `ImageMagick` | Image effects (`filex magick`), combining images (`filex montage`) and favicons (`filex favicon`) | [Installing ImageMagick](docs/DEPENDENCIES.md#installing-imagemagick) |
| `cjxl` / `djxl` | `JPEG XL` output, including lossless JPEG recompression | [Optional image encoders](docs/DEPENDENCIES.md#optional-image-encoders) |
| `jpegtran` | Lossless mode for JPEGs | [Optional image encoders](docs/DEPENDENCIES.md#optional-image-encoders) |
| `pngquant` | Better PNG palettes | [Optional image encoders](docs/DEPENDENCIES.md#optional-image-encoders) |

- **On Windows**, [Chocolatey](docs/DEPENDENCIES.md#chocolatey-windows-package-manager) installs the first four with one command each.
- **Check what FileX found:**
  - `filex config check` shows where `Tesseract`, `ffmpeg`, `LibreOffice` and `ImageMagick` were found.
  - `filex encoders` lists the image and video encoders compression can use.
- **A tool in an unusual place?** Point FileX at it, for example `filex ffmpeg set-path "C:\ffmpeg\bin\ffmpeg.exe"`. See [path configuration](docs/CLI.md#tesseract-path-configuration).

The full guide for Windows, macOS and Linux is in [Dependencies](docs/DEPENDENCIES.md).

## Desktop app (Windows)

<p align="center">
  <img src="docs/images/desktop-wheel.png" width="760" alt="The FileX wheel for a PDF. Left: the Tools ring with Watermark lit up and described in the centre. Right: the Convert ring with DOCX lit up.">
</p>

- **Hold `Ctrl` and drag a file.** A wheel opens around it with two rings, `Convert` and `Tools`.
- **Folders work too.** Drag a folder to `ZIP` it whole, turn the images inside into one `PDF`, merge its PDFs, or make a contact sheet. See [Folders](docs/DESKTOP_APP.md#folders).
- **Drop the file on an option.** The result is saved next to the original.
- **Your original is never changed.** FileX always works on a copy, and nothing is ever overwritten.
- **Editors are built in:** `Crop`, `Edit`, `Annotate`, `Redact`, `Metadata`, `Add BG` and `Pages`.
- **`Edit Text` fixes searchable PDF text:** it prefers the PDF's embedded font and uses the same bundled fallbacks on every computer. It offers shrink-to-fit and safe wrapping for longer replacements, and refuses unsafe overlaps. On scanned pages, OCR results can be selected and copied without changing the image; scanned words are not editable. See [Edit Text](docs/DESKTOP_APP.md#edit-text-fix-a-pdf-in-place).
- **Presentations too.** Drag a `.pptx`, `.ppt` or `.odp` to get a `PDF`, or every slide as a `JPG` or `PNG`.
- **`Upscale`** makes photos and videos bigger and sharper, to 1080p or up to 4K, with AI (Real-ESRGAN) or the standard method. See [Upscale](docs/DESKTOP_APP.md#upscale-bigger-and-sharper).
- **`Magick`** applies ImageMagick effects with a live preview. See [Magick](docs/DESKTOP_APP.md#magick-imagemagick-effects).
- **`Progress`** shows every job, running and finished, even after you close its card. See [Progress](docs/DESKTOP_APP.md#progress-every-job-in-one-place).
- **Report a bug or share feedback** from Settings: save up to 20 local drafts for later or open a prefilled email draft when ready. Nothing is sent automatically, and no document data is included.
- **Everything runs on your computer.** The app watches only the main mouse button, the pointer and `Ctrl`.

Run it from the repository:

```powershell
uv pip install -e ".[gui]"
filex-gui
```

Or build `FileX-Setup-<version>.exe`, which needs no Python on the computer you install on. See [Building the installer](docs/DESKTOP_APP.md#building-the-installer).

Everything else is in the [Desktop app guide](docs/DESKTOP_APP.md).

## CLI at a glance

```bash
filex                # open the interactive menu
filex -v             # show the version
filex <command> --help
```

| Command | Alias | What it does |
|---------|-------|--------------|
| `filex convert` | `c` | Convert any file to another format: documents, images, video, audio and text (`--to`) |
| `filex merge` | `m` | Merge several PDFs, or the PDFs in a folder, into one |
| `filex split` | `sp` | Split a PDF into pages or chunks |
| `filex compress` | `cmp` | Compress a `PDF`, image, `DOCX`, video or `ZIP` |
| `filex encoders` | `enc` | List the encoders this computer has |
| `filex image-to-pdf` | `itp` | Combine images, or the images in a folder, into one PDF |
| `filex image-to-docx` | `itd` | Combine images, or the images in a folder, into one Word document |
| `filex pdf-to-image` | `pti` | Render every PDF page as a `PNG` or `JPG` |
| `filex img-convert` | `imgc` | Convert between image formats, or rasterize an `SVG` |
| `filex pdf-edit` | `pe` | Fix searchable text in a `PDF`, with overlap and page-bound checks |
| `filex word-to-pdf` | `wtp` | Convert `DOCX` to `PDF` |
| `filex excel-to-pdf` | `etp` | Convert Excel workbooks to `PDF` |
| `filex ppt-to-pdf` | `pptp` | Convert a PowerPoint presentation (`PPTX`, `PPT`, `ODP`...) to `PDF` |
| `filex ppt-to-image` | `ppti` | Save every slide of a presentation as a `PNG` or `JPG` |
| `filex remove-bg` | `rbg` | Remove a photo's background |
| `filex change-bg` | `cbg` | Replace the background with a solid colour |
| `filex favicon` | `fav` | Generate a multi-resolution `.ico` |
| `filex upscale` | `up` | Make a photo or video bigger and sharper: AI or standard, up to 4K |
| `filex magick` | `mg` | Apply ImageMagick effects to an image |
| `filex montage` | `mnt` | Combine images into a contact sheet, row, column or GIF |
| `filex zip` | `z` | Pack files and whole folders into one `.zip`, or one each with `--each` |
| `filex unzip` | `uz` | Unpack a `.zip` into a folder |
| `filex lock` / `filex unlock` | `lk` / `ul` | Add or remove a PDF password |
| `filex pages` | `pg` | Reorder, rotate, delete or extract a PDF's pages |
| `filex watermark` | `wm` | Stamp text across every page of a PDF |
| `filex redact` | `rd` | Hide areas of an image, or remove areas or words from a PDF |
| `filex metadata` | `meta` | See or strip an image's EXIF, or see or edit a PDF's properties |
| `filex crop` | `cr` | Crop an image to a box or an aspect ratio |
| `filex edit` | `ed` | Rotate, flip, black and white, brightness, contrast, saturation, sharpness, resize |
| `filex annotate` | `an` | Draw arrows, boxes, ellipses, highlights, lines and text on an image |
| `filex add-bg` | `abg` | Frame an image on a gradient, colour or picture |
| `filex mute` | `mu` | Remove the sound from a video |
| `filex ocr` | `txt` | Extract text from an image or PDF |
| `filex config` | `cfg` | Save, show and check tool paths |

- **No `-o`?** The result is saved in your **current working directory**, named after the input.
- **Examples and options for every command:** [CLI reference](docs/CLI.md).
- **Every `filex compress` flag:** [Compression guide](docs/COMPRESSION.md).

## Supported formats

| Format | Extensions |
|--------|------------|
| PDF | `.pdf` |
| Word | `.docx` `.doc` `.rtf` `.odt` |
| Excel | `.xlsx` `.xls` `.xlsm` `.ods` |
| PowerPoint | `.pptx` `.ppt` `.pptm` `.ppsx` `.ppsm` `.pps` `.potx` `.pot` `.odp` |
| Image | `.jpg` `.jpeg` `.png` `.webp` `.heic` `.heif` `.avif` `.bmp` `.tiff` `.tif` `.gif` `.ico` |
| SVG | `.svg` (to an image format, or to PDF) |
| Video | `.mp4` `.mov` `.avi` `.mkv` `.webm` `.m4v` `.flv` `.wmv` |
| Audio | `.mp3` `.wav` `.m4a` `.aac` `.flac` `.ogg` `.wma` |
| Text | `.txt` `.md` `.csv` `.log` |
| Archive | `.zip` (compress, unzip) |
| Folder | any folder (`filex zip`, `filex merge`, `filex image-to-pdf`, `filex image-to-docx`, `filex montage`, and the desktop app's wheel) |

- The command line and the [desktop app's wheel](docs/DESKTOP_APP.md#what-the-wheel-offers) take the same files.
- `HEIC` needs `pillow-heif`, which the `gui` extra installs. Video and audio need `ffmpeg`.

## Notes

- **Offline:** every operation runs offline once the tools it needs are installed.
- **One download:** `remove-bg` and `change-bg` use [rembg](https://github.com/danielgatis/rembg). On first use it downloads a model of about 176 MB to `~/.u2net/`. Every run after that is offline.
- **Never bigger:** a compressed copy is only kept when it's at least `1%` smaller, unless you asked for another format. Otherwise FileX says so and leaves just the original.
- **ZIP compression:**
  - It repacks the archive and re-encodes the media inside it.
  - Password-protected archives are rejected, since they can't be repacked without the password.
  - `--quality 100` gives a fast lossless repack that never re-encodes anything inside.
  - Scratch files are written next to the output file, so that drive needs room for the largest entry being re-encoded.
- **Videos inside a ZIP** are re-encoded with `ffmpeg`. Without it, those entries are copied unchanged.
- **Word / Excel / PowerPoint to PDF** uses Microsoft Office when it's installed, and `LibreOffice` otherwise. PowerPoint slide images are rendered from that PDF, and hidden slides are left out.

## Security

- FileX runs offline and **never uploads your files**.
- Found a security problem? Please **don't open a public issue**. [SECURITY.md](SECURITY.md) explains how to report it privately.
- The same page covers how FileX handles your files, passwords and settings.

## License

This project is **not open source**. All rights reserved by the original author. Any use, including personal or private use, requires explicit prior written approval from the author. See the [LICENSE](LICENSE.md) file for details.
