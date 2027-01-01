# FileX desktop app (Windows)

[← README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · **Desktop app** · [CLI](CLI.md) · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)

The tray app with the **Ctrl-drag wheel**: what it offers, its editors, the Compress dialog, and how to build the installer.

## Contents

- [Install](#install)
- [Using the wheel](#using-the-wheel)
- [What the wheel offers](#what-the-wheel-offers)
- [The same from the command line](#the-same-from-the-command-line)
- [Editors](#editors)
- [Edit Text: fix a PDF in place](#edit-text-fix-a-pdf-in-place)
- [Folders](#folders)
- [Order and name: several files into one](#order-and-name-several-files-into-one)
- [Organize Pages](#organize-pages)
- [Upscale: bigger and sharper](#upscale-bigger-and-sharper)
- [Magick: ImageMagick effects](#magick-imagemagick-effects)
- [Compressing images and videos](#compressing-images-and-videos)
- [Where results go](#where-results-go)
- [Progress: every job in one place](#progress-every-job-in-one-place)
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

**With Chocolatey:** run `choco install filex`. The package downloads and runs the same `FileX-Setup` executable listed in [GitHub Releases](https://github.com/Madhur-Prakash/FileX/releases), silently, and enables **Start FileX when I sign in**. It does not install external tools separately; set up any tools your features need as described in [Dependencies](DEPENDENCIES.md).

**From the repository**, if you already work with FileX's Python code:

```powershell
uv pip install -e ".[gui]"
filex-gui
```

`filex-gui` (or `python -m filex.gui`) starts FileX in the tray. Running it again while it's already running opens its settings window.

## Using the wheel

- **Hold Ctrl and drag one or more files, or folders.** This works from Explorer, the desktop, or any app you can drag files out of. Ctrl can be pressed before or during the drag.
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
| PDF | DOCX (formatting kept), JPG, PNG (every page), TXT | Compress, Edit Text, Pages, Split, Watermark, Redact, Metadata, Lock / Unlock |
| Image (JPG, PNG, WEBP, HEIC, AVIF, BMP, TIFF, GIF, ICO) | PNG, JPG, WEBP, HEIC, AVIF, TIFF, BMP, PDF, DOCX, ICO, TXT (OCR) | Compress, Crop, Edit, Annotate, Add BG, Remove BG, New BG, Redact, Metadata, Magick, Upscale |
| SVG | PNG, JPG, WEBP, PDF, ICO | - |
| Word (DOCX, DOC, RTF, ODT) | PDF; TXT (DOCX only) | Compress (DOCX), Metadata (DOCX) |
| Excel (XLSX, XLS, XLSM, ODS) | PDF | - |
| PowerPoint (PPTX, PPT, PPTM, PPSX, PPSM, PPS, POTX, POT, ODP) | PDF, JPG, PNG (every slide) | - |
| Video | MP4, GIF, MP3 | Compress, Upscale, Mute |
| Audio | MP3, WAV, M4A, OGG | - |
| ZIP | - | Compress, Extract |
| Text (TXT, MD, CSV, LOG) | PDF, DOCX | - |
| Folder | PDF (when it holds images) | ZIP, Merge (when it holds PDFs), Sheet (when it holds images) |

**Several files of one kind** get the same conversions, run on each file. They also get:

- **Images:** combine into one PDF or Word document, or a **Sheet** (contact sheet, row, column or animated GIF).
- **PDFs:** merge into one.
- **Any group:** ZIP.

Before several files become one, you choose their order and the new file's name: see [Order and name](#order-and-name-several-files-into-one).

**Mixed files** can be zipped, or compressed when every file supports it.

**Folders** have options of their own: see [Folders](#folders) below. A folder dragged together with files can be zipped with them.

Some options ask one quick question before they run:

- **Compress:** see [Compressing images and videos](#compressing-images-and-videos) below.
- **Lock / Unlock:** the password.
- **Split:** how many pages go in each file.
- **Magick:** which effects to apply. See [Magick](#magick-imagemagick-effects) below.
- **Upscale:** AI or standard, and how big. See [Upscale](#upscale-bigger-and-sharper) below.
- **Merge, and one PDF, DOCX or ZIP from several files:** the order and the new file's name. See [Order and name](#order-and-name-several-files-into-one) below.
- **Sheet:** the layout (contact sheet, row, column or animated GIF) and its size.
- **Watermark:** the text, and how strong it is.
- **New BG:** the colour to put behind the cut-out subject.

## The same from the command line

Everything on the wheel has a `filex` command that does the same, with the same code, so a file made either way comes out the same. Editors that you draw in take positions instead: pixels or percentages for images, points for PDF pages.

| On the wheel | Command |
|--------------|---------|
| Any conversion on the Convert ring | [`filex convert FILE --to FORMAT`](CLI.md#convert-files): the same formats as the ring |
| PDF or PowerPoint to JPG / PNG (every page) | [`filex pdf-to-image --format jpg`](CLI.md#pdf-to-image), [`filex ppt-to-image`](CLI.md#powerpoint-to-images) |
| Compress | [`filex compress`](CLI.md#compress-a-file) |
| Edit Text | [`filex pdf-edit`](CLI.md#edit-pdf-text) |
| Pages | [`filex pages`](CLI.md#organize-pdf-pages) |
| Split | [`filex split`](CLI.md#split-a-pdf) |
| Watermark | [`filex watermark`](CLI.md#watermark-a-pdf) |
| Redact | [`filex redact`](CLI.md#redact) |
| Metadata | [`filex metadata`](CLI.md#metadata) |
| Lock / Unlock | [`filex lock`](CLI.md#lock-a-pdf), [`filex unlock`](CLI.md#unlock-a-pdf) |
| Merge (PDFs, or a folder's) | [`filex merge`](CLI.md#merge-pdfs) |
| PDF / DOCX from several images, or a folder's | [`filex image-to-pdf`](CLI.md#image-to-pdf), [`filex image-to-docx`](CLI.md#images-to-word) |
| Crop | [`filex crop`](CLI.md#crop-an-image) |
| Edit | [`filex edit`](CLI.md#edit-an-image) |
| Annotate | [`filex annotate`](CLI.md#annotate-an-image) |
| Add BG | [`filex add-bg`](CLI.md#frame-an-image-on-a-background) |
| Remove BG / New BG | [`filex remove-bg`](CLI.md#remove-background), [`filex change-bg`](CLI.md#change-background-color) |
| Magick | [`filex magick`](CLI.md#image-effects-imagemagick) |
| Sheet | [`filex montage`](CLI.md#combine-images) |
| Upscale | [`filex upscale`](CLI.md#upscale-photos-and-videos) |
| Mute | [`filex mute`](CLI.md#mute-a-video) |
| ZIP / ZIP EACH | [`filex zip`](CLI.md#zip-files-and-folders), `filex zip --each` |
| Extract (a ZIP) | [`filex unzip`](CLI.md#unzip-an-archive) |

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
  - On images, see the EXIF details (camera, date, GPS), edit individual fields (title, artist, copyright, description, date taken) or save a copy without them.
  - On PDFs, edit the title, author, subject and keywords.
  - On DOCX files, edit the title, author, subject, keywords, description and category.
- **Edit Text:** click searchable text in a PDF and type the fix; embedded fonts are preferred, with the same bundled fallbacks on every computer. See [Edit Text](#edit-text-fix-a-pdf-in-place).
- **Pages:** the PDF large on the left, its pages small on the right to reorder by dragging, rotate, delete or extract, and a name for the new file. See [Organize Pages](#organize-pages).

## Edit Text: fix a PDF in place

**Edit Text** is on the Tools ring for a PDF. It opens the page, and every piece of text on it can be clicked, like a document.

The first page preview appears as soon as it has rendered. Selectable-text details and, when needed, OCR language choices continue loading in the background; text becomes clickable when its details are ready. OCR recognition itself runs only when you choose **Recognize image text (read-only)**.

1. **Click the line** to fix. An edit box opens right on it, in a matching font.
2. **Type the fix** and press `Enter`. `Esc` puts the line back as it was; clicking elsewhere keeps what you typed.
3. **Check the side panel**, which shows for the chosen line:
   - **Font:** what the PDF says, for example *Embedded subset of HelveticaNeue-Bold*.
   - **Written in:** the font the fix will be written in. A green ✓ means the PDF's own embedded font. Amber explains when FileX's bundled fallback font is needed.
   - **Size, Colour, Style** (bold, italic), **Keep** (left, right or centre edge) and **Format**:
     **Keep line**, **Shrink to fit** or **Wrap if clear**.
4. **Save** the result:
   - **Save copy** writes `<name> Edited.pdf` beside the original, which stays as it was.
   - **Save as…** saves under any name, in any folder. Choose the original's own name and folder to **replace the original** with the edited version: FileX asks first, and the old version can't be recovered afterwards. Replacing another existing file asks too.

Good to know:

- **The page is a live preview,** made by the same code that saves, so what you see is what is saved.
- **Changes** lists every fix on every page. Click one to go back to it; **Put this line back** undoes one, and **Undo all** undoes everything.
- **Fit width** (the default) makes the text big enough to click; **Whole page** shows the page at once.
- **Edit Text is greyed out on a locked PDF:** unlock it first.
- **Image text is never edited as if it were real PDF text.** A page notice distinguishes image pages from mixed pages. On a mixed page, selectable PDF text remains editable, but text baked into an image is not. **Recognize image text (read-only)** runs OCR and puts the result in a selectable, copyable box; it does not alter the image or add replacement text. Where Tesseract has more than one language pack, choose an OCR language above the results; install the matching language data for other scripts.

How the fix is written:

- **Only the text is replaced.** The old text is taken out and the new text is written at the same spot, size and colour. Images, lines, table borders and coloured backgrounds under or around it stay exactly as they were.
- **The same font decision on every computer.** FileX uses the PDF's embedded font when it contains every character. Otherwise it uses a bundled FiraGO font, or PyMuPDF's built-in CJK font; it never chooses a substitute based on fonts installed on that computer. The fallback font is embedded in the saved PDF so another computer does not need it.
- **FileX tells you** when the PDF's embedded subset lacks a character and a fallback is needed.
- **Numbers keep their right edge,** so a longer amount still lines up in its column. Other text keeps its left edge.
- **Format choices handle longer replacements.** **Shrink to fit** reduces the font to fit before nearby content (not below 5 pt). **Wrap if clear** puts extra words on lines below, at the same size. The preview checks every added line against text, images and page bounds; if there is no safe space, the edit is refused.
- **No silent text overlap or clipping.** Before saving (and in the page preview), FileX checks the replacement against nearby text, placed images and the page bounds. If the replacement would overlap another text run, intrude into a nearby image, or run off the page, it is refused; shorten it or reduce its size. A full-page image or an image completely behind the edited text is treated as a background and preserved.
- **Mixed pages keep their images.** FileX replaces the text layer and leaves image content in place. Text-only redaction is used when removing the old text; photos and page backgrounds are not removed. A separate picture next to the text is protected by the overlap check.
- **Copy and search still work:** the new text is real text, not a picture of it.
- **The original stays as it was** unless you choose to replace it with **Save as…**. Even then the edited PDF is written in full first and swapped in at once, so a failed save leaves the original untouched.

The same from the command line: [`filex pdf-edit`](CLI.md#edit-pdf-text).

## Folders

Hold `Ctrl` and drag a folder, and the wheel shows what FileX can do with the folder as a whole. The centre shows a folder, how many files it holds and their total size.

| Option | When it shows | What it does |
|--------|---------------|--------------|
| **ZIP** | Always | Packs the whole folder into `<folder>.zip`, beside it. |
| **ZIP EACH** | Several folders dragged | One `.zip` per folder, each beside its folder. |
| **PDF** | The folder holds images | Every image directly inside it becomes one page of `<folder>.pdf`. You choose the order (name order to start with) and the name first. |
| **MERGE** | The folder holds two or more PDFs | Merges them into `<folder> Merged.pdf`. You choose the order (name order to start with) and the name first. |
| **SHEET** | The folder holds two or more images | A contact sheet, row, column or animated GIF of them. Needs ImageMagick. |

How zipping a folder works:

- **The folder keeps its name and its whole tree**, empty sub-folders included. Unpacking gives the same folder back.
- **Several folders, or folders with files,** go into one ZIP named after the first, such as `Photos + 2 more.zip`.
- **Nothing is compressed twice.** Images, videos, PDFs and archives are stored as they are, which is fast; everything else is deflated.
- **The card has a Cancel button.** A cancelled or failed ZIP leaves nothing behind: it is written under a temporary name and renamed when complete.
- **Your folder is never changed.**

Good to know:

- **PDF, MERGE and SHEET use the files directly inside the folder**, not those in its sub-folders. ZIP takes everything.
- **Name order is natural:** `page 2` comes before `page 10`.
- **With several folders,** PDF, MERGE and SHEET make one result per folder, in name order and named after each folder, without asking.
- **A very large folder never holds the wheel back.** FileX measures it for a moment only; past that, the centre shows a count such as `20,000+ files`.

The same from the command line:

| On the wheel | Command |
|--------------|---------|
| ZIP | [`filex zip Folder/`](CLI.md#zip-files-and-folders) |
| ZIP EACH | [`filex zip A/ B/ --each`](CLI.md#zip-files-and-folders) |
| PDF | [`filex image-to-pdf Folder/`](CLI.md#image-to-pdf) |
| MERGE | [`filex merge Folder/`](CLI.md#merge-pdfs) |
| SHEET | [`filex montage Folder/`](CLI.md#combine-images) |

## Order and name: several files into one

When several files become one, FileX first shows them in a small window, so you choose **the order they go in** and **the name of the new file**:

<p align="center">
  <img src="images/desktop-order-and-name.png" width="460" alt="The Merge PDFs window: four PDFs listed in order with thumbnails, size and date, Sort by As dropped, Name, Date modified or Size, Reverse, Move up, Move down and Leave out, and the new file's name with where it will be saved.">
</p>

It opens for:

- **Merge** with several PDFs.
- **PDF** or **DOCX** with several images (one document from all of them).
- **ZIP** with several files or folders (the name only: order doesn't matter in a ZIP).
- **MERGE** or **PDF** on one folder: the PDFs or images inside it, in name order to start with.

**Why it asks:** Windows doesn't tell an app the order you clicked files in. A drag from Explorer lists them in the folder's order, with the file you grabbed first. So the window shows that order, and you fix it if it isn't what you want.

**The order:**

- **Drag** a file up or down, or select it and use **Move up** and **Move down**.
- **Sort by** *As dropped*, *Name* (natural: `page 2` before `page 10`), *Date modified* (oldest first) or *Size* (smallest first). **Reverse** turns the list round.
- **Leave out** drops a file from this merge without touching it. At least two files stay.
- Each row shows a picture of the file (a PDF's first page, or the image), its size and its date, so you can tell similar names apart.

**The name:** type it without the extension, which is added for you. The window says where the file will be saved, and if that name is taken it shows the name FileX will use instead, such as `Semester 3 (2).pdf`: nothing is ever overwritten. Names Windows refuses (with `\ / : * ? " < > |`, or `CON`, `NUL` and so on) are pointed out before you can start.

**Cancel** runs nothing. On the command line, `--sort`, `--reverse` and `-o` do the same: see [Merge PDFs](CLI.md#merge-pdfs).

## Organize Pages

**Pages** is on the Tools ring for a PDF.

<p align="center">
  <img src="images/desktop-pages.png" width="860" alt="Organize Pages: page 2 of a six-page PDF shown large on the left with Fit page, Fit width and the zoom buttons below, and on the right the pages as thumbnails two to a row with number badges, Rotate left, Rotate right, Delete, Extract and Select all, and Save as with the new file's name.">
</p>

**On the left, the PDF itself**, large, page after page, exactly as it will be saved: in the new order and turned the new way. Scroll through it like any PDF viewer.

- **Fit page** shows each whole page; **Fit width** makes pages as wide as the window, for reading small print.
- **Zoom:** **−** and **+** below the page, or **Ctrl + mouse wheel**, from 25% to 400%. The percentage between them is of the page's actual size. A page zoomed wider than the view scrolls sideways; **Fit page** or **Fit width** goes back to fitting.
- **Click a page** to select it (Ctrl + click adds to the selection). It is outlined in the accent colour, here and on the right.
- Below, *Page 2 of 6* says where you are.
- A page that moved shows where it came from: *3 · page 5 of the original*.

**On the right, the pages small,** two to a row with their new numbers:

- **Drag** pages to reorder them. Ctrl or Shift + click selects several.
- **Click one** to bring it into view on the left.
- **Rotate left** and **Rotate right** turn the selected pages; **Delete** removes them (at least one page stays).
- **Extract…** saves the selected pages as a new PDF and asks what to call it.
- **Select all**, and a count of pages and of those selected.

**Save as:** the new file's name, `<name> Organized` to start with. The original is never changed. **Reset** brings back the PDF as it opened.

## Upscale: bigger and sharper

**Upscale** is on the Tools ring for photos (one or several) and videos. It opens a small window:

- **Method:**
  - **AI · Real-ESRGAN** rebuilds sharp edges and detail on the graphics card.
  - **Standard** is fast and smooth, but adds no new detail.

  AI is greyed out, with the reason, when Real-ESRGAN isn't installed.
- **What is it?** (AI only): **Photo**, **Video** or **Anime / art**.
  - **Photo** for a real photo, **Video** for real camera footage (the sharpest, but slow).
  - **Anime / art** for drawings, cartoons, anime and screen recordings, photo or video. On video it is many times faster.
  - Only the one that matches the file can be picked: for a photo, *Video* is greyed out, and for a video, *Photo* is. Point at the greyed one to see why.
- **Size:** **720p**, **1080p** (the default), **1440p** or **4K**, measured on the short side, or **2×**, **3×** or **4×**.
- **Before you start**, it shows the size it will come out, for example `1280 × 720 → 1920 × 1080`, and explains when that is less than asked. For a video it shows the length and number of frames.
- **Your choices are remembered.**

| | **AI** (Real-ESRGAN) | **Standard** |
|---|---|---|
| What it does | A neural network rebuilds sharp edges, texture and detail | Lanczos resampling with a light sharpen |
| Result | Visibly crisper; faces and fine textures can look a little smooth or "painted" | Bigger and smooth, but no new detail: a soft picture stays soft |
| Speed | Photos: seconds. Video: every frame is upscaled, so it takes a while | Photos: instant. Video: about as long as compressing it |
| Needs | [Real-ESRGAN](DEPENDENCIES.md#installing-real-esrgan) and a graphics card with Vulkan (bundled in the installer) | Nothing extra; `ffmpeg` for video |

AI on video takes a while, because every frame is upscaled. On a laptop RTX 4060, a one-minute clip at 30 frames a second takes about 6 minutes from 640×480 to 1080p with *Anime / art* and about 11 with *Video*; from 1080p to 4K, about 20 minutes with *Anime / art* and about 2 hours with *Video*. Standard takes under 2 minutes either way. See [how long it takes](CLI.md#upscale-photos-and-videos).

While it runs, the card shows the step and, for AI video, the frames done and the time left, with **Cancel** (and **Skip file** for several files). Each result is saved beside the original as `<name> Upscaled`.

- **4K is the most FileX makes.** A scale that would go past it stops at 4K.
- **AI goes up to 4×, Standard up to 8×.** A size past that is made as large as the method allows, with a note.
- **Photos keep their format, colour profile and transparency. Videos keep every frame, their length and their sound, and portrait phone videos come out upright.**
- **FileX picks the graphics card:** on a laptop with both integrated and dedicated graphics, it uses the dedicated one, which is several times faster.
- **Everything is on your computer:** the installer includes Real-ESRGAN and its models in `tools\realesrgan` inside the FileX folder, so nothing is downloaded. See [Installing Real-ESRGAN](DEPENDENCIES.md#installing-real-esrgan).

The same from the command line: [`filex upscale`](CLI.md#upscale-photos-and-videos).

## Magick: ImageMagick effects

**Magick** is on the Tools ring for images. It opens a window with everything FileX's ImageMagick wrapper offers: 42 effects, from blur and sepia to pencil sketch, drop shadow and straightening a scan.

- **Effects are tiles.** Click one to switch it on; it lights up. Click it again to switch it off. Hover a tile to read what it does.
- **Find an effect quickly:** type in the search box, or pick a group: `Shape`, `Colour`, `Focus`, `Art`, `Distort` or `Finish`. `All` shows every group under its heading.
- **Each effect that is on gets a numbered card** under *Applied*, with what it does and its settings:
  - a slider with a number box for amounts. The slider covers the useful range; type in the box for anything larger, such as a blur of `80 px`.
  - a swatch for colours, which opens the colour picker.
  - a drop-down for aspect ratios, which also takes one you type.
- **Effects are applied from the top down,** so their order changes the result. The arrows on a card move it earlier or later, and the cross switches it off. **Clear all** empties the stack.
- **The preview updates as you change things.** It is made by ImageMagick itself, on a smaller copy of the picture.
- **Hold to see the original** shows the picture as it was, for as long as you hold the button.
- **Several images at once:** the preview shows the first, and **Apply to N images** runs the same effects on each.
- **Your effects are remembered** for next time.

Results:

- Each result is saved beside the original as `<name> Magick.<ext>`, in the original's format.
- **Colour to transparent** and **Drop shadow** leave see-through areas, so a JPG or BMP is saved as PNG.
- Phone photos are turned upright first, so **Mirror** and **Crop to ratio** do what you see.

**Sheet** (several images, or a folder of them) asks for one of four layouts:

| Layout | What you get | Settings |
|--------|--------------|----------|
| **Contact sheet** | A grid of thumbnails, all the same size | Thumbnail size, how many across, the gap, file names under each |
| **Row** | The pictures side by side | A common height, or each picture's own size |
| **Column** | The pictures stacked | A common width, or each picture's own size |
| **Animated GIF** | One picture after another | Frame size and seconds per picture |

Every layout also has a background colour, and all but the GIF let you save as JPG, PNG or WEBP.

- **Magick and Sheet need ImageMagick.** Without it they stay on the wheel, greyed out. See [Installing ImageMagick](DEPENDENCIES.md#installing-imagemagick), or use *Locate…* in the settings.
- **Every effect is also a flag** of [`filex magick`](CLI.md#image-effects-imagemagick), and the layouts are [`filex montage`](CLI.md#combine-images).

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

Each job shows its progress in a card in the bottom-right corner. When it finishes, the card has *Open* and *Show in folder* buttons. Every job, running or finished, is also in the [Progress](#progress-every-job-in-one-place) window.

## Progress: every job in one place

Each job shows its progress in a card in the bottom-right corner. The **Progress** window keeps every job of this session, so closing a card never loses track of one.

<p align="center">
  <img src="images/desktop-progress.png" width="520" alt="The Progress window: an upscale of three videos at 62 percent with Skip file and Cancel, a compression at 41 percent, a ZIP waiting its turn, and finished jobs below with Open and Show in folder, one cancelled and one that failed with its reason.">
</p>

**Open it from:**

- **The tray menu:** **Progress** (it reads *Progress · 2 running* while jobs run). The tray icon's tooltip also says how many jobs are running.
- **The settings window:** the **Progress** button at the top right, in the accent colour while anything runs.
- **A working card:** its **Show progress** link.

<p align="center">
  <img src="images/desktop-progress-card.png" width="420" alt="A working card for an upscale of three videos, with its status line, progress bar, a Show progress link, Skip file and Cancel.">
</p>

**Running** jobs come first, oldest first. Each shows:

- **What it is doing**, the same line as its card: the file, the step and, for AI upscaling, the frames done and the time left.
- **A progress bar** with the percentage, when the job reports one; otherwise a moving bar.
- **How long it has been running.**
- **Cancel**, and **Skip file** for a batch, for the jobs that can be stopped: compress, zip and upscale. Cancel here or on the card does the same; nothing half-finished is kept.
- **Waiting:** two jobs run at a time. A third waits its turn and says so, and can be cancelled before it starts.

**Finished** jobs follow, newest first, with the time they finished and how long they took:

- **Done:** the result, its folder, and **Open** and **Show in folder**.
- **Didn't work:** the reason, the same message the card showed.
- **Cancelled**, or nothing to do (for example a file already as small as it gets).
- **Details**, for a compression of several files: the per-file results.

**Clear finished** empties the finished list; running jobs stay. The list keeps the last 50 finished jobs and starts empty each time FileX starts. Files you made are also kept in **Recent results** in the settings window.

**Closing a card while its job runs only hides the card.** The job goes on, and when it finishes a result card appears again, so you don't miss it. A finished card closes by itself after 4 seconds; point at it to keep it open, or close it with the **×**.

## Settings

Click the FileX icon in the tray, or open FileX from the Start menu, to see:

- **Progress**, at the top right: opens the [Progress](#progress-every-job-in-one-place) window, and says how many jobs are running.
- **Recent results:** click one to open it, or click the folder button at the end of its row to show it in File Explorer. Right-click for both, or to remove it from the list.
- **Settings:** turn the Ctrl-drag wheel on or off (this is also in the tray menu), start FileX with Windows, choose where results are saved, and use **Report a bug / Share feedback**.
- **Feedback is opt-in.** Save up to 20 drafts locally in FileX to finish later, or open a prefilled email draft in your default email app. Saved feedback drafts stay in FileX's local settings on this device; they are not uploaded. The recipients appear in the email draft, not in FileX's UI. Email includes only the FileX version, category and the description you type. No PDF, filename, logs or screenshots are attached, and FileX never sends the email for you.
- **External programs:** whether ffmpeg, Tesseract OCR, Microsoft Office or LibreOffice, and ImageMagick were found. Use *Locate…* to point FileX at a copy in an unusual place. FileX uses the same setting as `filex config set`.

Closing the window keeps FileX running in the tray. To stop it, use **Quit FileX** in the tray menu. The tray menu also has **Progress** and **Settings and recent files**.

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
   - So is ImageMagick, as its whole folder, when `magick.exe` is on the `PATH`. Magick and Sheet then work without installing anything else. On a computer that already has ImageMagick installed, FileX uses that copy and keeps the bundled one as the fallback.
   - So is Real-ESRGAN, with its models, from `C:\Tools\realesrgan` or the `PATH`. AI upscaling then works without installing anything else.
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
| `/DMagickDir=""` | Don't bundle ImageMagick. |
| `/DRealesrganDir=""` | Don't bundle Real-ESRGAN (the installed app then offers Standard upscaling only). |
| `/DRealesrganDir="D:\realesrgan"` | Bundle Real-ESRGAN from this folder (the one holding `realesrgan-ncnn-vulkan.exe` and `models`). |
| `/DMagickDir="C:\Program Files\ImageMagick-7.1.2-Q16-HDRI"` | Bundle ImageMagick from this folder (the one holding `magick.exe`). |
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

The installer bundles ffmpeg, Tesseract, ImageMagick and the background-removal model when the building machine has them. When FileX runs from the repository instead:

- **Video and audio**, and compressing GIFs, need ffmpeg ([install](DEPENDENCIES.md#installing-ffmpeg)).
- **JPEG XL, lossless JPEG and pngquant palettes** need their [optional encoders](DEPENDENCIES.md#optional-image-encoders).
- **Reading text from images and scans** needs Tesseract ([install](DEPENDENCIES.md#installing-tesseract)).
- **Magick and Sheet** need ImageMagick ([install](DEPENDENCIES.md#installing-imagemagick)).
- **AI upscaling** needs Real-ESRGAN ([install](DEPENDENCIES.md#installing-real-esrgan)); Standard upscaling needs nothing, and `ffmpeg` for video.
- **Remove BG and New BG** download their model, about 176 MB, on first use.

**Word, Excel or PowerPoint to PDF** always needs Microsoft Office or LibreOffice on the computer running FileX. So do slide images, which are rendered from that PDF: a one-slide deck gives one image beside it, and a longer one a `<name> Slides` folder.

---

[← README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · **Desktop app** · [CLI](CLI.md) · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)
