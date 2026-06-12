<div align="center">

<img width="572" height="212" alt="ascii-art-text" src="https://github.com/user-attachments/assets/d6cba9e3-56f6-4207-be05-d60d92bfd904" />

![Offline](https://img.shields.io/badge/Offline-Ready-2E8B57?style=for-the-badge)
![CLI](https://img.shields.io/badge/CLI-Interactive-0F766E?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FileX](https://img.shields.io/badge/FileX-Document%20Suite-111827?style=for-the-badge)

</div>

FileX is a fully offline Python CLI for document conversion with an interactive menu, a full command-line interface, and a plugin-style architecture.

## Installation

### System-wide install

Open a terminal and run:

```bash
pip install .
```

This installs `filex` so it is available from any terminal on the machine.

### Development install

```bash
pip install -e .
```

This installs FileX in editable mode, allowing you to make changes to the source code and have them reflected immediately without needing to reinstall.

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

## Command Reference

### Convert files

```bash
filex convert input.pdf -o output.docx
filex c input.pdf -o output.docx
filex convert image.png -o image.pdf
```

Supported source formats in convert mode:

- PDF to DOCX
- PDF to TXT
- Image to PDF

### Merge PDFs

```bash
filex merge one.pdf two.pdf -o merged.pdf
filex m one.pdf two.pdf -o merged.pdf
```

### Split a PDF

```bash
filex split report.pdf -o report_split/
filex sp report.pdf -o report_split/
```

### Compress a PDF

```bash
filex compress report.pdf -o report_compressed.pdf
filex cmp report.pdf -o report_compressed.pdf
```

### Excel to PDF

```bash
filex excel-to-pdf workbook.xlsx -o workbook.pdf
filex etp workbook.xlsx -o workbook.pdf
```

### Word to PDF

```bash
filex word-to-pdf document.docx -o document.pdf
filex wtp document.docx -o document.pdf
```

### Image to PDF

```bash
filex image-to-pdf page1.png page2.jpg -o images.pdf
filex itp page1.png page2.jpg -o images.pdf
```

### PDF to Image

```bash
filex pdf-to-image report.pdf -o report_images/
filex pti report.pdf -o report_images/
```

### Lock a PDF

```bash
filex lock report.pdf --password secret -o report_locked.pdf
filex lk report.pdf --password secret -o report_locked.pdf
```

### Unlock a PDF

```bash
filex unlock report_locked.pdf --password secret -o report_unlocked.pdf
filex ul report_locked.pdf --password secret -o report_unlocked.pdf
```

### OCR text extraction

```bash
filex ocr scan.png -o scan.txt
filex txt scan.pdf -o scan.txt --mode pdf
```

OCR source modes:

- `auto` - Detect source type automatically
- `image` - Treat input as an image
- `pdf` - Treat input as a PDF

Override the Tesseract binary for a single run:

```bash
filex ocr scan.png --tesseract-path "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

### Tesseract path configuration

FileX resolves the Tesseract binary in this order:

1. `--tesseract-path` flag on the `ocr` command (per-run override)
2. Saved config (`~/.filex/config.json`)
3. `TESSERACT_CMD` / `TESSERACT_PATH` environment variables
4. Default install location (`C:\Program Files\Tesseract-OCR\tesseract.exe`)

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

#### `filex config` commands

The `config` subcommand manages all saved settings, including the Tesseract path:

**Set a value**:

```bash
filex config set tesseract-path <path>

# eg: filex config set tesseract-path "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

**Get a value**:

```bash
filex config get tesseract-path

# eg: filex config get tesseract-path
# C:\Program Files\Tesseract-OCR\tesseract.exe
```

**Check the resolved Tesseract path** (same as `filex tesseract check`):

```bash
filex config check

# eg: filex config check
# Tesseract found (config): C:\Program Files\Tesseract-OCR\tesseract.exe
```

**Remove a saved value**:

```bash
filex config unset tesseract-path

# eg: filex config unset tesseract-path
# Removed tesseract-path
```

**Show all saved configuration**:

```bash
filex config show

# eg: filex config show
# tesseract-path = C:\Program Files\Tesseract-OCR\tesseract.exe
```

## Interactive Menu

Launch `filex` with no arguments to open the Rich-based interactive menu. It currently exposes:

- Convert Format
- Merge PDFs
- Split PDF
- Compress PDF
- Image to PDF
- PDF to Image
- Excel to PDF
- Word to PDF
- Lock PDF
- Unlock PDF
- OCR / Extract Text

## Notes

- Excel and Word to PDF conversion uses LibreOffice or Windows Office automation when available.
- OCR requires Tesseract to be installed locally. Run `filex tesseract set-path <path>` to point FileX at your installation, or `filex tesseract check` to confirm which binary will be used.
- All conversions run offline once the required local tools are installed.
