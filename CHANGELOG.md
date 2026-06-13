# Changelog

All notable changes to FileX are documented here.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

---

## [0.1.0](https://github.com/Madhur-Prakash/FileX/releases/tag/v0.1.0) - 2026-06-13

First public release of FileX — a fully offline document conversion CLI for Windows, macOS, and Linux.

### Added

#### Core commands
- `convert` (`c`) — PDF → DOCX, Image → PDF/DOCX
- `merge` (`m`) — merge multiple PDFs into one
- `split` (`sp`) — split a PDF per page or into N-page chunks; output files named `<stem>_page_001.pdf` or `<stem>_part_001_p1-N.pdf`
- `compress` (`cmp`) — reduce file size of PDF, JPEG/PNG/WebP/BMP/TIFF images, DOCX, and video (MP4, MOV, AVI, MKV, WebM); adjustable `--quality` 1–100
- `excel-to-pdf` (`etp`) — convert Excel workbooks (`.xlsx`, `.xlsm`, `.xls`) to PDF via MS Excel or LibreOffice
- `word-to-pdf` (`wtp`) — convert Word documents (`.docx`) to PDF via MS Word or LibreOffice
- `image-to-pdf` (`itp`) — combine one or more images into a single PDF
- `pdf-to-image` (`pti`) — render each PDF page to a PNG (`<stem>_page_001.png`, …)
- `lock` (`lk`) — password-encrypt a PDF
- `unlock` (`ul`) — remove PDF password protection
- `ocr` (`txt`) — extract text from images or PDFs via Tesseract; `--mode auto/image/pdf`

#### CLI behaviour
- All single-file commands default output to `<stem>.<ext>` in the **current working directory** when `-o` is omitted
- `split` and `pdf-to-image` default output directories to `<stem>_split/` and `<stem>_images/` in the current working directory
- Multi-file commands print the output directory path alongside the summary line
- Source file existence validated before any operation begins
- Short aliases for every subcommand

#### Configuration management
- `config set/get/unset/show/check` — persist tool paths across sessions
- `tesseract set-path/check/unset-path` — manage Tesseract binary location
- `ffmpeg set-path/check/unset-path` — manage ffmpeg binary location
- `libreoffice set-path/check/unset-path` — manage LibreOffice `soffice` binary location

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
