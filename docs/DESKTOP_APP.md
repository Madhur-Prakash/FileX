# FileX desktop app (Windows)

[← Back to README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · **Desktop app** · [CLI reference](CLI.md) · [Compression](COMPRESSION.md)

The tray app with the **Ctrl-drag wheel**: what it offers, its editors, the Compress dialog, and how to build the installer.

## Contents

- [Install](#install)
- [Using the wheel](#using-the-wheel)
- [What the wheel offers](#what-the-wheel-offers)
- [Editors](#editors)
- [Compressing images and videos](#compressing-images-and-videos)
- [Where results go](#where-results-go)
- [Settings](#settings)
- [Building the installer](#building-the-installer)
- [Checking an installation](#checking-an-installation)
- [What some options need](#what-some-options-need)

---

FileX also runs as a desktop app that stays out of sight:

- **It waits in the tray.**
- **Hold `Ctrl` while dragging a file**, and a wheel of everything FileX can do with that file opens around it.
- **Drop the file on an option**, and the result is saved next to the original. Nothing else ever pops up.
- **It has a light look:** paper white with a raspberry accent, like a native Windows 11 app.
- **Its icon** is a raspberry "F" whose top bar is a folded page. It sits on a white tile in the tray, the Start menu and the taskbar.

<p align="center">
  <img src="images/desktop-wheel.png" width="760" alt="The FileX wheel for a PDF. Left: the Tools ring with Watermark lit up and described in the centre. Right: the Convert ring with DOCX lit up.">
</p>

<p align="center">
  <img src="images/desktop-windows.png" width="860" alt="The FileX settings window with recent results and settings, a card saying a PDF was compressed with Open and Show in folder buttons, and the Compress prompt asking how small the PDF should get.">
</p>

Everything runs on your computer. The app watches only the main mouse button, the pointer and Ctrl, and it never changes your originals. [SECURITY.md](../SECURITY.md) covers what it stores and how passwords are handled.

## Install

**With the installer** (no Python needed on the computer you install on):

1. Build `FileX-Setup-<version>.exe` from `src\filex\gui\installer\FileX.iss`, as described in [Building the installer](#building-the-installer).
2. Run it. FileX installs for your user account; no administrator rights are needed.
3. Tick **Start FileX when I sign in** (it's ticked by default) so the Ctrl-drag wheel is always available.

**From the repository**, if you already work with FileX's Python code:

```powershell
uv pip install -e ".[gui]"
filex-gui
```

`filex-gui` (or `python -m filex.gui`) starts FileX in the tray. Running it again while it's already running opens its settings window.

## Using the wheel

- **Hold Ctrl and drag one or more files.** This works from Explorer, the desktop, or any app you can drag files out of. Ctrl can be pressed before or during the drag.
- **The wheel opens centred on the file.** Move onto an option and let go.
- **Your original is never moved or changed.** FileX always works on a copy.
- **Nothing covers the options.** Over the wheel, Windows' picture of the dragged file is hidden; the centre of the wheel shows the file instead.
- **There are two rings, Convert and Tools.** To switch between them, move back into the centre of the wheel.
- **The centre shows what an option does**, or the file's name and size.
- **Greyed-out options** need a program FileX can't find. The centre says which one.
- **Changed your mind?** Drag back out of the wheel and drop the file somewhere else. Pressing Esc cancels the drag.
- **Ordinary drags, without Ctrl, are never affected.** Neither are Ctrl-drags that carry no file, such as copying selected text. FileX stays out of the way in both cases.

## What the wheel offers

| File | Convert | Tools |
|------|---------|-------|
| PDF | DOCX (formatting kept), JPG, PNG (every page), TXT | Compress, Pages, Split, Watermark, Redact, Metadata, Lock / Unlock |
| Image (JPG, PNG, WEBP, HEIC, AVIF, BMP, TIFF, GIF, ICO) | PNG, JPG, WEBP, HEIC, AVIF, TIFF, BMP, PDF, DOCX, ICO, TXT (OCR) | Compress, Crop, Edit, Annotate, Add BG, Remove BG, New BG, Redact, Metadata |
| SVG | PNG, JPG, WEBP, PDF, ICO | - |
| Word (DOCX, DOC, RTF, ODT) | PDF, TXT | Compress (DOCX) |
| Excel (XLSX, XLS, XLSM, ODS) | PDF | - |
| Video | MP4, GIF, MP3 | Compress, Mute |
| Audio | MP3, WAV, M4A, OGG | - |
| ZIP | - | Compress, Extract |
| Text (TXT, MD, CSV, LOG) | PDF, DOCX | - |

**Several files of one kind** get the same conversions, run on each file. They also get:

- **Images:** combine into one PDF or Word document.
- **PDFs:** merge into one.
- **Any group:** ZIP.

**Mixed files** can be zipped, or compressed when every file supports it.

Some options ask one quick question before they run:

- **Compress:** see [Compressing images and videos](#compressing-images-and-videos) below.
- **Lock / Unlock:** the password.
- **Split:** how many pages go in each file.
- **Watermark:** the text, and how strong it is.
- **New BG:** the colour to put behind the cut-out subject.

## Editors

These tools open a window instead of running straight away:

- **Crop:** drag the handles or draw a new box. Pick an aspect ratio (Free, 1:1, 16:9, 9:16, 4:3, 3:4) or type the size in pixels.
- **Add BG:** frame the image on a gradient, a solid colour or a picture of your own. Sliders set the padding, rounded corners and shadow; Auto, 1:1, 16:9, 4:5 and 9:16 set the shape of the canvas.
- **Edit:** rotate, flip, black and white, brightness, contrast, saturation, sharpness, and resize.
- **Annotate:** pen, highlighter, arrow, rectangle, ellipse and text, in eight colours, with undo and redo.
- **Redact:**
  - On images, cover areas with black boxes, pixelation or blur.
  - On PDFs, draw boxes on any page. The text, pictures and drawings under them are removed from the file, not just covered.
- **Metadata:**
  - On images, see the EXIF details (camera, date, GPS) and save a copy without them.
  - On PDFs, edit the title, author, subject and keywords.
- **Pages:** reorder a PDF's pages by dragging, rotate or delete them, or extract the selected ones into a new PDF.

## Compressing images and videos

Compress opens a dialog with six modes. Your choices are remembered for next time. Every choice here is also a flag of [`filex compress`](COMPRESSION.md), and the interactive menu offers the same six modes.

| Mode | What you get |
|------|--------------|
| **Balanced** (recommended) | Much smaller, with no loss you'd notice. |
| **Maximum compression** | The smallest files; slower, and some fine detail may go. |
| **High quality** | Nearly every detail kept; saves less. |
| **Lossless** | Nothing is lost. Most files are already compressed, so many won't get smaller; then the original is kept. |
| **Custom quality** | Your own quality on a 10 to 100 slider, for images and videos alike. |
| **Fit under** a size | The best quality that fits, checked on the file actually written. If it can't be done at acceptable quality, FileX says so and why. |

**PDFs, Word documents and ZIP archives** use the same dialog. For them, the modes stand for these qualities:

- Balanced is 70, Maximum compression is 45, High quality is 85, and Lossless is 100.
- Custom quality uses your number.
- Fit under steps down through the qualities until the file fits.

See [PDF, DOCX and ZIP](COMPRESSION.md#pdf-docx-and-zip) for what each quality does to them.

**Advanced settings** show the sections for the kinds of file you picked: images, videos, and the quality check.

- **Images:** output format (Automatic, Same as the original, JPEG, WebP, AVIF, JPEG XL, PNG), lossy or lossless, quality, effort, and whether to keep EXIF details, the colour profile, transparency, orientation and the original resolution.
  - Automatic keeps each image's format. The exception is BMP, which has no compression of its own and becomes PNG or JPEG.
  - A format that can't hold a file is explained before you start, for example JPEG with transparency or an animation.
- **Videos:** codec (Automatic, Keep original, H.264, H.265/HEVC, AV1, VP9), container (MP4, MKV, WebM, MOV), quality (CRF), speed, resolution (up to 4K, 1440p, 1080p, 720p, or your own), frame rate, audio (keep, AAC, Opus, or remove it, with a bitrate), and hardware (Automatic, CPU only, or your NVIDIA GPU).
  - Choices this computer can't do are greyed out with the reason.
- **Quality check:** after compressing, FileX measures how alike the copy is to the original (SSIM for images; VMAF, SSIM and PSNR for videos) and keeps it only if it passes. You can set the limits yourself.
- **Numbers say what Automatic gives.**
  - The image quality, video quality (`CRF`), audio bitrate and quality-check limits each show what the chosen mode will use, for example *Automatic: CRF 27* for HEVC with Balanced.
  - Under the `CRF`, a line gives each codec's value and the scale. Lower is better quality and a bigger file: `0-51` for H.264 and HEVC, `0-63` for AV1 and VP9.
  - Choose **Custom** to set your own; it starts from the automatic value.
  - A number the mode doesn't use, such as the `CRF` with Fit under or Lossless, is greyed out with the reason.
- **The mouse wheel only scrolls.**
  - Over a drop-down, number box or slider it scrolls the settings, and never changes the choice.
  - This holds in every FileX window: change a value by clicking, dragging or typing.

**While it runs**, the card shows which file and which step it is on, with **Cancel** (and **Skip file** for several files).

**When it finishes**, the card's **Details** button opens the results. For each file, they show:

- the size before and after (as written to disk), and the space saved;
- the format and codec, and the time taken;
- whether metadata was kept;
- the quality scores;
- a before and after preview.

## Where results go

Results are saved next to the original by default, or in a folder you choose in the settings. Nothing is ever overwritten:

- `Page 001.pdf` becomes `Page 001.docx`, `Page 001 Compressed.pdf`, and so on.
- If a name is already taken, FileX adds a number: `Page 001 Cropped (2).jpg`.

Each job shows its progress in a card in the bottom-right corner. When it finishes, the card has *Open* and *Show in folder* buttons.

## Settings

Click the FileX icon in the tray, or open FileX from the Start menu, to see:

- **Recent results:** click one to open it, or click the folder button at the end of its row to show it in File Explorer. Right-click for both, or to remove it from the list.
- **Settings:** turn the Ctrl-drag wheel on or off (this is also in the tray menu), start FileX with Windows, and choose where results are saved.
- **External programs:** whether ffmpeg, Tesseract OCR and Microsoft Office or LibreOffice were found. Use *Locate…* to point FileX at a copy in an unusual place. FileX uses the same setting as `filex config set`.

Closing the window keeps FileX running in the tray. To stop it, use **Quit FileX** in the tray menu.

## Building the installer

Everything for the installer is in `src\filex\gui\installer\`:

| File | What it is |
|------|------------|
| `FileX.iss` | The Inno Setup 7 script. Compiling it builds everything. |
| `FileX.spec` | The PyInstaller recipe for `FileX.exe`. `FileX.iss` runs it. |
| `filex_gui.py` | The entry point PyInstaller turns into `FileX.exe`. |

Open `FileX.iss` in Inno Setup 7 and choose **Build → Compile**, or run `ISCC FileX.iss`. Compiling does four things:

1. **Installs FileX's requirements and PyInstaller** into the newest Python `3.11+` installed on the machine.
   - It finds Python through the registry, so an active virtual environment is never used by mistake.
   - If that Python is `3.14` or newer, the machine also needs Rust and the C++ Build Tools (see [Which Python to use](INSTALLATION.md#which-python-to-use)). Restart Inno Setup after installing them so it sees the new `PATH`.
   - Or build with an installed `3.13`: `ISCC /DPython="C:\path\to\Python313\python.exe" FileX.iss`.
2. **Downloads the background-removal model**, about 176 MB, once. The installer bundles it, so Remove BG and New BG work offline from the first run.
3. **Builds `FileX.exe`** with PyInstaller into `build\dist\FileX`.
4. **Packs everything into `FileX-Setup-<version>.exe`** in the same folder.
   - `ffmpeg` (with `ffprobe`) and Tesseract OCR are bundled when they're installed on the machine, so video, audio and OCR work without installing anything else.
   - So are the JPEG XL tools (`cjxl`, `djxl`) and `jpegtran` when they're on the `PATH`.
   - `pngquant` is GPL, so it is never bundled.

Good to know:

- The first compile takes several minutes.
- Each step writes a log in `build\` (`pip.log`, `model.log` or `pyinstaller.log`). If a step fails, the error names the log to read.
- The version comes from `pyproject.toml`.

Compiler options (`ISCC /D<name>=<value> FileX.iss`):

| Option | What it does |
|--------|--------------|
| `/DPython="C:\path\python.exe"` | Build with a specific Python. |
| `/DBuildApp=0` | Package the existing `build\dist` without rebuilding. |
| `/DFfmpegExe=""` | Don't bundle ffmpeg. |
| `/DTesseractDir=""` | Don't bundle Tesseract. |
| `/DJxlDir=""` | Don't bundle the JPEG XL tools. |
| `/DJpegtranExe=""` | Don't bundle jpegtran. |
| `/DFfmpegExe=…`, `/DTesseractDir=…`, `/DJxlDir=…` or `/DJpegtranExe=…` | Bundle a copy from a different location. `JxlDir` is the folder holding `cjxl.exe` and `djxl.exe`. |

The installer:

- installs per user, or for all users if you choose that in Setup;
- adds Start-menu and optional desktop shortcuts, which open FileX's settings;
- can start FileX when you sign in;
- asks to close a running FileX before an upgrade;
- on an upgrade, replaces the old version's program files instead of copying over them, so nothing from the old version is left behind; your settings are kept;
- removes FileX and its settings when uninstalled.

`FileX-Setup-*.exe` and `build\` are git-ignored: the installer is far larger than GitHub's 100 MB file limit.

## Checking an installation

```powershell
& "$env:LOCALAPPDATA\Programs\FileX\FileX.exe" --self-test "$env:TEMP\filex-check.txt"
```

- The self-test runs every option on sample files it creates, without opening any windows.
- It writes `PASS`, `FAIL` or `SKIP` for each option to the report.
- It exits with code `1` if something that should work failed.
- `SKIP` means an optional program isn't installed.
- When FileX runs from the repository, use `filex-gui --self-test report.txt`.

## What some options need

The installer bundles ffmpeg, Tesseract and the background-removal model when the building machine has them. When FileX runs from the repository instead:

- **Video and audio**, and compressing GIFs, need ffmpeg ([install](DEPENDENCIES.md#installing-ffmpeg)).
- **JPEG XL, lossless JPEG and pngquant palettes** need their [optional encoders](DEPENDENCIES.md#optional-image-encoders).
- **Reading text from images and scans** needs Tesseract ([install](DEPENDENCIES.md#installing-tesseract)).
- **Remove BG and New BG** download their model, about 176 MB, on first use.

**Word or Excel to PDF** always needs Microsoft Office or LibreOffice on the computer running FileX.

---

[← Back to README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · **Desktop app** · [CLI reference](CLI.md) · [Compression](COMPRESSION.md)
