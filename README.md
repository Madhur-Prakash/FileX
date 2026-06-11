# ConvertX

ConvertX is a fully offline Python CLI for document conversion with an interactive menu, a full command-line interface, and a plugin-style architecture.

## Installation

### System-wide install

Open an elevated PowerShell window and run:

```bash
python -m pip install .
```

This installs `convertx` so it is available from any terminal on the machine. If you do not have administrator access, install it for your user instead:

```bash
python -m pip install --user .
```

### Development install

```bash
python -m pip install -e .
```

## Usage

Run ConvertX with no arguments to open the interactive menu:

```bash
convertx
```

Show the version:

```bash
convertx -v
```

Show verbose output for a command:

```bash
convertx --verbose convert report.pdf
```

## Command Reference

### Convert files

```bash
convertx convert input.pdf -o output.docx
convertx c input.pdf -o output.docx
convertx convert image.png -o image.pdf
```

Supported source formats in convert mode:

- PDF to DOCX
- PDF to TXT
- Image to PDF

### Merge PDFs

```bash
convertx merge one.pdf two.pdf -o merged.pdf
convertx m one.pdf two.pdf -o merged.pdf
```

### Split a PDF

```bash
convertx split report.pdf -o report_split/
convertx sp report.pdf -o report_split/
```

### Compress a PDF

```bash
convertx compress report.pdf -o report_compressed.pdf
convertx cmp report.pdf -o report_compressed.pdf
```

### Excel to PDF

```bash
convertx excel-to-pdf workbook.xlsx -o workbook.pdf
convertx etp workbook.xlsx -o workbook.pdf
```

### Word to PDF

```bash
convertx word-to-pdf document.docx -o document.pdf
convertx wtp document.docx -o document.pdf
```

### Image to PDF

```bash
convertx image-to-pdf page1.png page2.jpg -o images.pdf
convertx itp page1.png page2.jpg -o images.pdf
```

### PDF to Image

```bash
convertx pdf-to-image report.pdf -o report_images/
convertx pti report.pdf -o report_images/
```

### Lock a PDF

```bash
convertx lock report.pdf --password secret -o report_locked.pdf
convertx lk report.pdf --password secret -o report_locked.pdf
```

### Unlock a PDF

```bash
convertx unlock report_locked.pdf --password secret -o report_unlocked.pdf
convertx ul report_locked.pdf --password secret -o report_unlocked.pdf
```

### OCR text extraction

```bash
convertx ocr scan.png -o scan.txt
convertx txt scan.pdf -o scan.txt --mode pdf
```

OCR source modes:

- `auto` - Detect source type automatically
- `image` - Treat input as an image
- `pdf` - Treat input as a PDF

## Interactive Menu

Launch `convertx` with no arguments to open the Rich-based interactive menu. It currently exposes:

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
- OCR requires Tesseract to be installed locally.
- All conversions run offline once the required local tools are installed.
