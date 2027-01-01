# Changelog

All notable changes to FileX are documented here.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

[README](README.md) · [Installation](docs/INSTALLATION.md) · [Dependencies](docs/DEPENDENCIES.md) · [Desktop app](docs/DESKTOP_APP.md) · [CLI](docs/CLI.md) · [Compression](docs/COMPRESSION.md) · [Upload Worker](filex-upload/README.md) · [Security](SECURITY.md) · [License](LICENSE.md)

---

## [Unreleased]

### Added

- **Metadata editing for image EXIF fields.** The metadata tool now lets you edit individual EXIF fields on images — title, artist, copyright, description and date taken — from the desktop app, the CLI (`--title`, `--artist`, `--copyright`, `--description`, `--date-taken`) and the interactive menu, in addition to the existing strip-all option.
- **Metadata editing for DOCX documents.** The metadata tool now reads and edits Word document properties — title, author, subject, keywords, description and category — and can clear them all. Available on the desktop wheel (METADATA on DOCX files), the CLI (`filex metadata notes.docx --title "…"`) and the interactive menu.
- **Chocolatey package.** FileX can be installed with `choco install filex`. The package downloads and runs the same installer from GitHub Releases, silently, and enables start-on-sign-in.
- **Winget manifests** for FileX 2.7.0 (`Filex.Filex` installer, locale and version manifests).
- **Upload worker** (`filex-upload/`): a Cloudflare Worker with a companion Python upload script for distributing FileX release assets.

### Changed

- **Documentation navigation** updated across all guides with links to Upload Worker, Security, Changelog and License.
- **Edit Text shows the PDF before text analysis finishes.** The first page preview appears as soon as it is rendered; selectable-text details and OCR language choices continue loading in the background.

### Fixed

- **Installer silent mode** no longer passes `SUPPRESSMSGBOXES` in Chocolatey install and uninstall scripts, fixing silent upgrades.

---

## [2.7.0](https://github.com/Madhur-Prakash/FileX/compare/v2.6.0...v2.7.0) - 2026-12-26

### Added

- **Report a bug / Share feedback** in Settings. Users can save up to 20 local drafts for later or open a prefilled email draft to the FileX maintainers. The recipient addresses are not shown in the app UI; reports contain only the FileX version, category and the user's description, and nothing is sent automatically.
- **Metadata editor for images and DOCX files.** The metadata tool now supports editing individual fields on images (title, artist, copyright, description, date taken) and full property editing on DOCX documents (title, author, subject, keywords, description, category), in addition to the existing PDF support. Available on the desktop wheel, the CLI (`filex metadata`), and the interactive menu.

### Changed

- **Announcement: FileX is now open source under the MIT License.** The project has transitioned from closed-source licensing; see [LICENSE.md](LICENSE.md) for the license terms.
- **PDF text editing uses consistent fallback fonts.** It prefers a usable font embedded in the PDF, then uses bundled FiraGO or PyMuPDF's built-in CJK font instead of choosing a substitute installed on the current computer. Fallback fonts are embedded in the saved PDF.
- **Edit Text offers safe layout choices for longer replacements.** The desktop editor can shrink text to fit the gap or wrap it onto clear lines below; overlap and page-bound checks still block unsafe results.
- **Edit Text shows the PDF before text analysis finishes.** The first page preview appears as soon as it is rendered; selectable-text details and OCR language choices continue loading in the background.
- **PDF pages identify image text as non-editable.** A persistent notice distinguishes image and mixed pages; OCR stays read-only, and text embedded in images is never replaced with an overlay.

### Fixed

- **Unsafe PDF text replacements are refused.** Before previewing or saving, FileX checks replacement bounds against nearby text, other edits, separate placed images and the page. It refuses overlaps or clipping while preserving full-page backgrounds and images beneath the original text.
- **Scanned-page text can be recognized in Edit Text.** OCR results are shown in a copyable, read-only field; installed Tesseract language packs can be selected, the scanned image is not modified, and recognized words are not editable.
- **Edit Text format choices no longer clip.** The layout options are stacked in the side panel so every button label remains visible.
- **Tesseract stays hidden while Edit Text checks OCR languages.** Console windows no longer flash when opening image or scanned PDF pages.

## [2.6.0](https://github.com/Madhur-Prakash/FileX/compare/v2.5.0...v2.6.0) - 2026-12-09

The command line now does everything the desktop app does: every option on the wheel has a `filex` command, and both run the same code, so they make the same files.

### Added

- **New commands**, each with an entry in the interactive menu:
  - **`filex pages`** (`pg`): reorder (`--order`), rotate (`--rotate PAGES:DEGREES`), delete (`--delete`) or extract (`--extract`) a PDF's pages, or `--list` them. Page numbers are the original's, with ranges and `last`.
  - **`filex watermark`** (`wm`): text stamped diagonally across every page, `--text` and `--opacity 5-60`.
  - **`filex redact`** (`rd`): on images, `--box` areas in black, pixelated or blurred (`--style`); on PDFs, `--box PAGES:x,y,w,h` areas and `--text` words are removed from the file for good.
  - **`filex metadata`** (`meta`): shows an image's EXIF and GPS or a PDF's properties; `--strip` saves an image without them; `--title`, `--author`, `--subject`, `--keywords`, `--creator`, `--producer` and `--clear` edit a PDF's.
  - **`filex crop`** (`cr`): `--box` or `--ratio 1:1|16:9|9:16|4:3|3:4`.
  - **`filex edit`** (`ed`): `--rotate`, `--flip`, `--grayscale`, `--brightness`, `--contrast`, `--saturation`, `--sharpness`, `--resize` / `--width` / `--height`.
  - **`filex annotate`** (`an`): `--arrow`, `--line`, `--highlight`, `--rect`, `--ellipse` and `--text`, in the editor's colours and proportions (`src/filex/services/annotate_tools.py`).
  - **`filex add-bg`** (`abg`): the app's Add BG, with `--gradient 1-8`, `--colors`, `--solid` or `--picture`, `--padding`, `--radius`, `--shadow` and `--ratio`.
  - **`filex mute`** (`mu`): the video without its sound, the picture copied as it is.
  - **`filex image-to-docx`** (`itd`): images, or a folder's, into one Word document, with `--sort` and `--reverse`.
- Positions in these commands are pixels (images) or points (PDF pages), or percentages of the picture or page, such as `10%,10%,50%,20%`.
- **`filex convert --to FORMAT`**, and every conversion of the app's Convert ring: video to MP4, GIF or MP3; audio to MP3, WAV, M4A or OGG; text and Markdown to PDF or DOCX; DOCX to TXT; DOC, RTF, ODT and ODS to PDF; images (now also HEIC, AVIF, GIF and ICO) to HEIC, AVIF or ICO; SVG to PDF or ICO; PDF to TXT. A format a file doesn't convert to stops with the list of those it does.
- **`filex pdf-to-image --format png|jpg`**, as the app's JPG and PNG.
- **`filex img-convert`** writes HEIC, AVIF, ICO and GIF too.
- **The same from the command line:** a table in the desktop app guide of every wheel option and its command.

### Changed

- **The app and the CLI share their code.** Conversions (`src/filex/services/convert_any.py`), file kinds and formats (`services/kinds.py`), and ffmpeg for video and audio (`services/media_tools.py`) moved out of the desktop app, which now calls them like the CLI does.
- **`filex ocr` reads a scanned PDF** page by page with OCR when it has no text layer, as the app's PDF to TXT does.
- **Interactive Convert** offers the same formats as the app for every kind of file, video, audio and text included.
- **Tests** check that every wheel option has a command, that both offer the same conversions and make the same files, and that every command and flag is documented.

## [2.5.0](https://github.com/Madhur-Prakash/FileX/compare/v2.4.0...v2.5.0) - 2026-12-09

Choose the order files are combined in and the name of the new file, in the app and on the command line; and Organize Pages rebuilt around a large view of the PDF.

### Added

- **Order and name window** (`src/filex/gui/combine_dialog.py`), before several files become one: Merge with several PDFs, PDF or DOCX from several images, ZIP of several files (the name only), and MERGE or PDF on one folder.
  - The files in order, each with a picture (a PDF's first page, or the image), its size and its date.
  - Drag to reorder, **Move up** / **Move down**, **Sort by** *As dropped*, *Name* (natural), *Date modified* or *Size*, **Reverse**, and **Leave out**.
  - **The new file's name**, with where it will be saved; a name that is taken shows the name FileX will use instead, and names Windows refuses are pointed out before starting.
  - Why: Windows doesn't tell an app the order files were clicked in. A drag from Explorer lists them in the folder's order with the grabbed file first, which is what Merge used until now.
- **`--sort given|name|date|size` and `--reverse`** for `filex merge` and `filex image-to-pdf`, applied after folders are opened up. Both commands now print the order they used, such as `Merged 3 PDFs, in this order: intro.pdf, page 2.pdf, page 10.pdf`.
- **Interactive menu:** *Merge PDFs* and *Images to PDF* ask for the order (as entered, by name, by date either way, or by size) and show the resulting list before asking for the output name.
- `src/filex/services/ordering.py`: the sorts and the file-name check, shared by the app and the CLI.

### Changed

- **Organize Pages, rebuilt** (`src/filex/gui/editors/pages.py`):
  - **The PDF large on the left,** page after page in the new order and rotation, rendered as it scrolls into view, with **Fit page** (the default) and **Fit width**, and *Page 2 of 6* below. Click a page to select it; a moved page shows where it came from.
  - **Zoom:** **−** and **+** below the large view, or **Ctrl + mouse wheel**, from 25% to 400% of the page's actual size, with the percentage shown. A page zoomed wider than the view scrolls sideways; **Fit page** and **Fit width** go back to fitting.
  - **The pages small on the right,** two to a row with number badges, to drag, rotate, delete, extract or select all. Clicking one brings it into view on the left.
  - **Save as:** name the new file (`<name> Organized` to start with). **Extract…** asks for the name of the extracted PDF.
- Merge and the combine options on the wheel use the order and name chosen; with several folders, folder PDF and MERGE still make one result per folder without asking.

## [2.4.0](https://github.com/Madhur-Prakash/FileX/compare/v2.3.1...v2.4.0) - 2026-12-09

A Progress window in the desktop app: every job, running and finished, stays in one place, even after you close its card.

### Added

- **Progress window** (`src/filex/gui/progress_window.py`): every job of this session.
  - **Running** jobs: what each is doing (the same status line as its card), a progress bar with the percentage, the time it has been running, and **Cancel** and **Skip file** for the jobs that can be stopped (compress, zip, upscale).
  - **Waiting** jobs: two jobs run at a time; a third says it is waiting its turn and can be cancelled before it starts.
  - **Finished** jobs, newest first, with the time they finished and how long they took: the result with **Open** and **Show in folder**, the reason a job didn't work, *Cancelled*, and **Details** for a compression of several files.
  - **Clear finished**, and a summary such as *2 running · 5 finished · 1 didn't work*. The last 50 finished jobs are kept for the session.
- **Ways to open it:** **Progress** in the tray menu (*Progress · 2 running* while jobs run), a **Progress** button at the top of the settings window (in the accent colour while anything runs), and a **Show progress** link on every working card. The tray icon's tooltip says how many jobs are running.

### Changed

- **Closing a working card only hides it.** The job goes on, its × says so, and when it finishes a result card appears again, so the result isn't missed.
- **Cancel reads as cancelled,** on the card and in Progress, not as a failure; Cancel on the card and in Progress are the same button.
- Jobs are tracked in one place (`Job` in `src/filex/gui/runner.py`), which the card and the Progress window both show.

## [2.3.1](https://github.com/Madhur-Prakash/FileX/compare/v2.3.0...v2.3.1) - 2026-12-02

A small fix to the desktop app: result cards now have a visible close button, and close sooner.

### Changed

- **Result cards close sooner and have a close button.** A finished job's card now closes after 4 seconds instead of 7 (pointing at it still keeps it open), and the **×** in its corner, which showed blank, is visible.

## [2.3.0](https://github.com/Madhur-Prakash/FileX/compare/v2.2.0...v2.3.0) - 2026-12-01

Upscale photos and videos, to 1080p by default or up to 4K: with AI (Real-ESRGAN, bundled with its models) or the standard method, in the desktop app, the CLI and the interactive menu.

### Added

- **Upscale photos and videos** (`src/filex/services/upscale.py`), in the desktop app, the CLI and the interactive menu.
  - **Two methods:** **AI** with [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (`realesrgan-ncnn-vulkan`, BSD-3), which rebuilds edges and detail on the graphics card; and **Standard**, Lanczos with a light sharpen (Pillow for photos, ffmpeg for video), fast but with no new detail.
  - **What is it?** *Photo*, *Video* or *Anime / art* (on video, the much faster `realesr-animevideov3`). Only the choice that matches the file can be picked: the app greys out the other and says why when you point at it, and the CLI stops `--model video` on a photo, and `--model photo` on a video. On the CLI, `--model photo`, `video` or `anime`; left out, it matches the file.
  - **Sizes:** 720p, **1080p by default**, 1440p or 4K (on the short side), or 2×, 3× or 4×. **4K is the most FileX makes.** A size past a method's limit (AI 4×, Standard 8×) is made as large as the method allows, with a note.
  - **In the app:** **Upscale** on the Tools ring for photos and videos. Its window shows the size it will come out before starting, greys out AI with the reason when Real-ESRGAN is missing, and remembers your choices. The card shows the step, frames done and time left, with Cancel and Skip file.
  - **`filex upscale`** (alias `up`): `--to`, `--scale`, `--method`, `--model`, with a live progress bar showing the step and time left.
  - **Interactive menu:** *Upscale Photo or Video*.
  - **Video:** AI upscales frame by frame in small batches streamed into the encoder, so the disk never holds more than one batch. Every frame, the length and the sound are kept, even when the soundtrack ends slightly before the picture. The picture is H.264 (HEVC past 4K), in MP4 (or MKV/MOV when it was, with their audio as it was); portrait phone videos come out upright.
  - **Speed,** on a laptop RTX 4060: from 640×480 to 1080p, about 5 frames a second with *Anime / art*, 3 with *Video*, 110 with Standard; from 1080p to 4K, about 1.5 frames a second with *Anime / art*, 4 to 5 seconds a frame with *Video*, 18 frames a second with Standard. The docs give the numbers, and the progress shows the time left.
  - **Photos** keep their format, colour profile and transparency.
  - **The dedicated graphics card is used:** on a laptop with integrated and dedicated graphics, Real-ESRGAN would pick the integrated one, several times slower; FileX picks the dedicated one.
  - The `x4plus` models (*Photo*, *Video*, and *Anime / art* on photos) always run at 4× and are resized to the size chosen: asked for 2× directly, they run dozens of times slower. On video, when the size is less than 4×, frames are first shrunk to a quarter of it so the model makes that size itself: 1080p to 4K with *Video* runs four times faster (403 s instead of 1622 s for 90 frames), with no visible difference.
  - A failed Real-ESRGAN batch is retried once with small tiles, which need far less graphics memory; if it still fails, FileX says the card may be busy or out of memory.
  - A cancelled or failed upscale leaves nothing behind.
  - **The models ship with Real-ESRGAN** in the `models` folder beside it (*Photo* and *Video* 33 MB, *Anime / art* 9 MB for photos and 3 × 1.2 MB for videos) and are never downloaded. In the installed app they are in `tools\realesrgan\models` inside the FileX folder.
  - **The installer bundles Real-ESRGAN** with its models (about 45 MB) from `C:\Tools\realesrgan` or the `PATH`; `/DRealesrganDir=""` leaves it out.
  - Real-ESRGAN is listed in `filex encoders`, `filex config check` (with `filex config set realesrgan-path`) and the app's *External programs*.
  - The self-test checks Standard upscaling, and AI upscaling when Real-ESRGAN is there.

## [2.2.0](https://github.com/Madhur-Prakash/FileX/compare/v2.1.0...v2.2.0) - 2026-11-29

Edit a PDF's text in place, in its own font, and PowerPoint presentations to PDF and slide images: in the desktop app, the CLI and the interactive menu.

### Added

- **Edit a PDF's text in place, in its own font** (`src/filex/services/pdf_text_edit.py`).
  - **In the app:** **Edit Text** on the Tools ring for a PDF. Click a line and an edit box opens on it; type the fix and press `Enter`. The side panel shows the line's font (for example *Embedded subset of Calibri-Bold*), which font the fix is written in, and its size, colour, bold, italic and the edge to keep. The page is a live preview made by the same code that saves. **Save copy** writes `<name> Edited.pdf`; **Save as…** saves under any name and folder, including over the original, which FileX asks to confirm first. Fit width or whole page; a list of every change, with undo.
  - **`filex pdf-edit`** (alias `pe`): `--replace OLD NEW` (repeatable), `--page`, `--align`, `--in-place` to replace the original, and `--list` to see the text as the PDF holds it.
  - **Interactive menu:** *Edit PDF Text*.
  - Only the text is replaced: images, lines and backgrounds under it are kept. The new text goes at the same baseline, size and colour.
  - **The font**, in order: the PDF's own embedded font when it has every character typed (each embedded copy is tried, as Word embeds several); otherwise the same font installed on this computer; otherwise the closest standard font; failing that, another installed font that has every character. FileX says when and why another font is used.
  - Numbers keep their right edge, so amounts stay lined up in their column.
  - An edit that would also remove neighbouring text is refused, and nothing is saved.
  - The new text is real text: it copies and searches with ordinary spaces.
  - The self-test checks it.
- **PowerPoint to PDF and images**, in the desktop app, the CLI and the interactive menu (`src/filex/services/presentation_tools.py`).
  - Works with `.pptx`, `.ppt`, `.pptm`, `.ppsx`, `.pps`, `.ppsm`, `.potx`, `.pot` and `.odp`.
  - Uses Microsoft PowerPoint when it's installed, read-only, and LibreOffice otherwise. If PowerPoint can't open a deck, LibreOffice gets a try.
  - One PDF page per visible slide: hidden slides are left out, as in a slide show.
  - Slide images are rendered from the PDF, so they match it exactly. The default is 150 dpi, about 2000 px wide for a 16:9 slide; `--dpi` takes 36 to 600.
  - **On the wheel:** a presentation offers **PDF**, **JPG** and **PNG**, greyed out when neither program is there. A one-slide deck gives one image; a longer one, a `<name> Slides` folder.
  - **`filex ppt-to-pdf`** (alias `pptp`) and **`filex ppt-to-image`** (alias `ppti`), with `--format png|jpg` and `--dpi`. `filex convert slides.pptx` makes a PDF too.
  - **Interactive menu:** *PowerPoint to PDF* and *PowerPoint to Images*, and *Convert Format* offers both for a presentation.
  - The conversion runs in a scratch folder and the result is moved into place when complete: a failed conversion leaves nothing behind, and a file that shares the deck's name is never overwritten. LibreOffice gets a profile of its own, so it also works while LibreOffice is open.
  - PowerPoint is closed again afterwards when FileX started it and nothing else was opened in it.
  - The app's settings now say LibreOffice and Microsoft Office are used for PowerPoint too.

## [2.1.0](https://github.com/Madhur-Prakash/FileX/compare/v2.0.0...v2.1.0) - 2026-11-14

Folders on the wheel, a wrapper around ImageMagick in the app, the CLI and the menu, `filex zip` and `filex unzip`, and the documentation split into guides.

### Added

- **Folders on the wheel.** Hold `Ctrl` and drag a folder, and the wheel shows options for the folder as a whole. Before, a folder got *No options for this file yet*.
  - **ZIP** packs the whole folder into `<folder>.zip`. It keeps the folder's name and its tree, empty sub-folders included.
  - **ZIP EACH**, for several folders: one `.zip` per folder.
  - **PDF**, when the folder holds images: every image inside as one PDF, in natural name order.
  - **MERGE**, when the folder holds two or more PDFs.
  - **SHEET**, when the folder holds two or more images.
  - The centre of the wheel shows a folder, how many files it holds and their size. A very large folder is measured for a moment only, so the wheel still opens at once.
  - A folder dragged together with files can be zipped with them.
- **Magick: a wrapper around ImageMagick** (`src/filex/services/magick_tools.py`), in the desktop app, the CLI and the interactive menu.
  - **42 effects** in six groups (size and shape, colour, blur and sharpen, artistic, distort, finish), each with named settings, defaults and checked ranges. One catalogue drives all three interfaces.
  - **In the app:** **Magick** on the Tools ring for images. Effects are tiles you switch on, with a search box and group chips to find them. Each one that is on gets a numbered card with a slider, colour swatch or ratio list for its settings, and arrows to change the order. The preview is rendered by ImageMagick, with *Hold to see the original* to compare. It works on several images at once, and remembers your effects.
  - **`filex magick`** (alias `mg`): one flag per effect, applied in the order written, for example `filex magick photo.jpg --grayscale --blur 3 -o soft.jpg`. `--list` prints every effect; `--raw "..."` passes ImageMagick's own arguments for anything else.
  - **`filex montage`** (alias `mnt`), and **Sheet** in the app: several images, or a folder of them, into a contact sheet, a row, a column or an animated GIF.
  - **Interactive menu:** *Image Effects* and *Combine Images*.
  - ImageMagick is never handed your file names, which it reads meaning into (`name[0]`, `%d`): it works on plainly named links or copies in a scratch folder, and the result is moved into place when complete. Originals are never changed.
  - Phone photos are turned upright before the effects run.
  - **ImageMagick** is listed under *External programs* in the app's settings, with *Locate…*.
  - **The installer bundles ImageMagick** when `magick.exe` is on the building machine's `PATH` (`/DMagickDir=""` leaves it out).
- **`filex zip`** (alias `z`) packs files and whole folders into one `.zip`, and **`filex unzip`** (alias `uz`) unpacks one. The interactive menu has *Zip Files or Folders* and *Unzip Archive*.
  - **`--each`** makes one `.zip` per file or folder given, like the wheel's ZIP EACH. `-o` is then the folder they go in. The menu asks *One ZIP with everything* or *One ZIP for each*.
- **`filex merge` and `filex image-to-pdf` take folders.** A folder stands for the PDFs, or the images, directly inside it, in natural name order (`page 2` before `page 10`), like the wheel's MERGE and PDF for a folder. The interactive menu's *Merge PDFs* and *Image to PDF* take a folder too.
- **The self-test** checks zipping a folder and, when ImageMagick is there, Magick effects and sheets.
- **Guides in `docs/`.** The documentation is split into five guides that link to each other:
  - [Installation](docs/INSTALLATION.md): which Python to use, installing with `uv` or `pip`, development installs, and the fix for Ubuntu / Debian.
  - [Dependencies](docs/DEPENDENCIES.md): installing `Tesseract`, `ffmpeg`, `LibreOffice`, `ImageMagick` and the optional image encoders (`cjxl` / `djxl`, `jpegtran`, `pngquant`) on Windows, macOS and Linux.
  - [Desktop app](docs/DESKTOP_APP.md): the wheel, the editors, the Compress dialog, settings, and building the installer.
  - [CLI reference](docs/CLI.md): every `filex` command with its alias and examples, the tool-path settings, and the interactive menu.
  - [Compression](docs/COMPRESSION.md): every `filex compress` flag, and how images, videos, PDFs, Word documents and ZIP archives are compressed.
- **More in the installation steps**, in the README and the Installation guide:
  - creating and activating a virtual environment, for `uv` and for `pip`;
  - the three kinds of install: regular, development (`-e`), and development with the desktop app (`-e ".[gui]"`);
  - checking the installation (`filex -v`, `filex config check`, `filex encoders`);
  - updating and uninstalling;
  - which Python packages are installed and what each is for;
  - a troubleshooting table for the common install errors.
- **A table of contents** in the README and in every guide. Each guide also has a navigation bar, at the top and the bottom, linking to the README and the other guides.
- **In the README:** a features table, a table of every command with its alias, and a list of the optional external tools with what each one is needed for and a link to its install steps.

### Changed

- **ZIP in the desktop app is safer and faster.**
  - Files that are already compressed (images, video, PDFs, archives) are stored instead of being deflated again.
  - The archive is written under a temporary name and renamed when complete, and the card has a **Cancel** button.
  - Empty folders are kept, two items with the same name no longer collide, and a ZIP saved inside the folder being packed no longer packs itself.
  - The result says how much was packed: `Packed 128 files into Photos.zip (45.2 MB → 31.7 MB)`.
- **Results for a folder are named after the whole folder.** `Photos v1.2` gives `Photos v1.2.zip`, not `Photos v1.zip`.
- **Extract refuses password-protected archives** with a clear message, and checks every entry before writing any.
- **The README is now an overview.** It keeps the installation steps, the dependency list, and summaries of the desktop app and the CLI. The step-by-step detail moved to the guides in `docs/`; nothing was removed.
- **Easier to read:** long paragraphs in the README and the guides are now short points, and commands, flags, tool names and versions are in `backticks`.
- **`filex encoders`** now names the guide to read when a tool is missing, for example `see docs/DEPENDENCIES.md: Optional image encoders`, instead of pointing at the README.

---

## [2.0.0](https://github.com/Madhur-Prakash/FileX/compare/v1.0.0...v2.0.0) - 2026-11-08

A new compression engine for images and videos, with the same choices in the desktop app, the CLI and the interactive menu, and a new light look for the desktop app.

### Added

- **A compression engine for images and videos**, shared by the desktop app, the CLI and ZIP and DOCX compression (`src/filex/services/compression/`).
  - **Six modes** in the Compress dialog:
    - Balanced (recommended)
    - Maximum compression
    - High quality
    - Lossless
    - **Custom quality**: your own 10-100 slider, for images and videos alike
    - **Fit under** a size: the best quality that fits, checked on the file actually written. When the size can't be reached at acceptable quality, FileX says so, and how big the file needs to be.
  - **Advanced settings:**
    - Images: output format (Automatic, Original, JPEG, WebP, AVIF, JPEG XL, PNG), lossy or lossless, quality, effort, and keeping EXIF details, colour profile, transparency, orientation and resolution.
    - Videos: codec (H.264, H.265/HEVC, AV1, VP9, or keep the stream without re-encoding), container (MP4, MKV, WebM, MOV), CRF quality, speed, resolution up to 4K or your own, frame rate, audio (keep, AAC, Opus, remove) and bitrate, and hardware (CPU or NVIDIA GPU).
    - The quality limits.
    - Your choices are remembered.
    - **Each number says what Automatic gives.** Image quality, video quality (CRF), audio bitrate and the quality limits read, for example, *Automatic: CRF 27*, worked out from the mode, codec and hardware. Below the CRF, a line gives each codec's value and the scale (lower is better; 0-51 for H.264 and HEVC, 0-63 for AV1 and VP9). **Custom** opens a number box that starts from the automatic value. A number the mode doesn't use (the CRF with Fit under or Lossless, for example) is greyed out with the reason.
  - **Image encoders:**
    - OxiPNG (new dependency: `pyoxipng`, MIT) for lossless PNG. It has ready-made builds for Python 3.10 to 3.13. On Python 3.14 or newer, pip compiles it from source, which needs Rust and a C++ compiler (on Windows, the Microsoft C++ Build Tools). See [Which Python to use](docs/INSTALLATION.md#which-python-to-use).
    - libwebp, libavif and libheif.
    - FFmpeg palettes for GIF.
    - Optimised PNG entries for icons.
    - Deflate or JPEG inside TIFF.
    - Optional when installed: pngquant for PNG palettes, jpegtran for lossless JPEG, and `cjxl` for JPEG XL, including lossless JPEG recompression.
    - BMP is saved as PNG or JPEG.
  - **Video encoders:** x264, x265, SVT-AV1, libaom AV1, VP9, and NVIDIA NVENC for H.264, HEVC and AV1. Each is found and, for GPUs, tried on the machine before it's offered.
  - **A quality check:** after compressing, FileX measures how alike the copy is to the original and keeps it only if it passes. It uses SSIM and PSNR for images, and VMAF, SSIM and PSNR for videos. Quality is raised automatically when needed.
  - **A results window** (Details on the card): for each file, the measured size before and after, the space saved, format and codec, time, metadata, quality scores, and a before and after preview.
  - **While compressing:** a status line (which file, which pass), **Cancel**, and **Skip file** for several files.
- **The CLI has every choice of the Compress dialog**, so the CLI and the app compress alike (`filex compress --help` lists them in groups):
  - How much: `--mode balanced|maximum|high|lossless`, alongside `--quality` (now the app's Custom quality) and `--target-size`, plus `--allow-resize`.
  - Images: `--format`, `--image-compression`, `--image-quality`, `--effort`, and `--no-keep-exif`, `--no-keep-color-profile`, `--no-keep-transparency`, `--no-keep-orientation`.
  - Videos: `--video-codec`, `--container`, `--crf`, `--speed`, `--resolution` (`4k`, `1080p` or any short side), `--fps`, `--audio`, `--audio-bitrate` and `--hardware`.
  - Quality check: `--no-quality-check`, `--min-ssim` and `--min-vmaf`.
  - Out-of-range values are refused with the range to use.
  - A different extension on `-o` chooses the image format or video container, unless `--format` or `--container` says otherwise.
  - `filex compress` shows a progress bar, and always prints the measured result with the quality scores (VMAF, SSIM, PSNR), as the results window does.
  - A test fails if a dialog setting has no flag, to keep the two in sync.
  - `--help` gives each number's automatic value per mode, the same as the dialog's *Automatic* (for example `--crf`: H.264 20/24/28, HEVC 22/27/31, AV1 35/43/53, VP9 36/42/49 for High/Balanced/Maximum). The app and the CLI take these from one place in the engine.
- **`filex encoders`** (alias `enc`) lists the image and video encoders compression can use and where each was found: OxiPNG, AVIF, HEIC, JPEG XL, jpegtran, pngquant, ffmpeg, ffprobe, the video encoders, NVIDIA GPU encoders, and whether VMAF is available. It ends with the automatic values for this computer's encoders: the CRF or CQ for each mode, image quality, audio bitrate and quality-check limits.
- `SECURITY.md`: how to report a security problem privately, and how FileX treats your files, passwords and settings. The README links to it.
- Screenshots of the desktop app in the README.
- **Setup guides in the README:**
  - *Which Python to use*: Python 3.13 is recommended. For Python 3.14 or newer, three steps with install commands and checks: install Rust (winget or rustup), install a C++ compiler (the Microsoft C++ Build Tools with *Desktop development with C++* on Windows, the Xcode command line tools on macOS, or `build-essential` on Linux), then compile `pyoxipng` on its own before installing FileX.
  - *Optional image encoders*: step-by-step installation of `cjxl` / `djxl` (libjxl), `jpegtran` (libjpeg-turbo) and `pngquant` on Windows, macOS and Linux. It covers which download to pick, adding them to PATH or using `CJXL_PATH`, `DJXL_PATH`, `JPEGTRAN_PATH` and `PNGQUANT_PATH`, checking that FileX found them, bundling them in the installer, and troubleshooting.

### Changed

- **The mouse wheel only scrolls.** Over a drop-down, number box or slider, it used to change the value as the page scrolled past. Now it scrolls the window and never changes a choice, in every FileX window. Values change by clicking, dragging or typing.
- **The interactive menu's Compress offers the app's six modes**, with Custom quality and Fit under prompting for the number. It then asks for the output format (images) or video codec (videos). This replaces its old quality presets (Structure only, Maximum, High, Medium, Low).
- **Video quality is set by CRF (CQ on NVIDIA), not by a share of the original bitrate.** The same CRF means different quality on different encoders, so each has its own values. They were measured on a real clip to give about the same VMAF on every encoder.
- **Video:**
  - The codec follows the source. HEVC (iPhones and most phones) stays 10-bit HEVC, tagged so Apple devices play it. AV1 videos aren't re-encoded for nothing.
  - Rotation is applied so copies play upright. Resolutions name the short side, so 1080p portrait video is 1080×1920.
  - Audio is copied when the container can hold it. HDR is kept with HEVC and AV1, and tone-mapped for H.264, whose output is 8-bit 4:2:0 so it plays everywhere.
- **Fit under a size, for video:** two-pass encoding where the encoder supports it, then the file is measured and encoded again if it came out too big. It may lower the resolution only when you allow it.
- **Fit under a size, for images:** a binary search for the highest quality that fits. It may scale down only when you allow it.
- **Compress now works on every image FileX reads:** HEIC, AVIF, GIF, ICO and BMP too. It used to fail on HEIC and AVIF.
- **Compression writes through a temporary file** and renames it into place only when complete. A cancelled or failed job leaves nothing behind.
- **The installer also bundles `ffprobe.exe`**, and the JPEG XL tools (`cjxl.exe`, `djxl.exe`) and `jpegtran.exe` when they're on the build machine's PATH.
  - The compile prints a `FileX: bundling …` line for each one it finds.
  - `ISCC /DJxlDir=…` and `/DJpegtranExe=…` take them from another folder, or leave them out when set to `""`.
  - pngquant is GPL, so it's never bundled.
- **A new look for the desktop app, "Daylight":** a light theme in place of the dark blue-grey and cyan one. Surfaces are warm paper white and text is near-black, like a native Windows 11 app, with raspberry as the accent. The windows' title bars are light too, even when Windows is in dark mode.
  - The wheel is a white disc. Tool icons are raspberry, and option names are dark. The option under the file fills with a raspberry-to-coral gradient, and the hub has a raspberry rim.
  - Main buttons are a raspberry-to-coral gradient; checkboxes, radio buttons, sliders, selections and section labels are raspberry. The tick on a "saved" card is green.
  - The "F" icon is now raspberry to coral on a white tile, with a deep red folded corner, in the tray, the Start menu, the taskbar and on `FileX.exe`.
  - The editors show pictures on a light canvas and checkerboard.
  - In the settings window, the how-to card shows the Ctrl key lit in raspberry.

### Security

- **Lock now encrypts with AES-256.** It used to use RC4-128, which is obsolete and weak. Applies to the CLI's `filex lock` and the desktop app's Lock. PDFs locked by older versions keep their RC4 encryption: unlock them and lock them again to upgrade.

### Fixed

- **Compressing a photo keeps its EXIF details, colour profile and XMP.** They used to be dropped, including the rotation flag, so a portrait phone photo could come out sideways and colours could shift.
- **The PNG quality levels now make a difference.** They used to be ignored: every PNG was compressed losslessly the same way.
- **Compressing an animated WebP or PNG keeps every frame.** It used to keep only the first.
- **Unlock works on AES-encrypted PDFs**, which most PDF tools make today. It used to fail with an error about a missing `cryptography` package, which FileX doesn't install.
- **Lock keeps the whole document**, including bookmarks and document properties such as the title and author. It used to copy only the pages.
- **`filex --version` reported 1.0.0.** The number was written in the code separately from `pyproject.toml`. It now reads the installed version, so `pyproject.toml` is the only place to change it.
- **The CLI no longer crashes on a "→" in its output** when the output is piped or redirected on Windows (cp1252). Characters the output can't show are replaced instead. Before, this only happened with `--verbose`.
- **Installer: upgrades left the old version's files behind.** Setup copied the new files over the old ones and never removed files the new build no longer had. After upgrading from 1.0, the settings window showed "FileX 1.0.0", because a leftover `filex-1.0.0.dist-info` was found first. Setup now clears the app's `_internal` and `tools` folders before installing; settings are kept.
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
