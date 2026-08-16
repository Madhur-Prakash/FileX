# Security Policy

## Supported Versions

FileX is under active development. Security fixes are made to the latest released version only.

| Version | Supported |
| ------- | --------- |
| 0.2.x   | ✅ |
| < 0.2   | ❌ |

## Scope

FileX is a local, offline command-line tool. It does not run a server, does not expose any network port, and does not transmit your files anywhere. The relevant security surface is limited to:

- Parsing of untrusted input files (PDF, DOCX, XLSX, images, SVG, video) via third-party libraries (PyMuPDF, python-docx, Pillow, pypdf, etc.)
- Local file system operations (reading/writing files at user-supplied paths)
- One-time model/tool downloads performed by optional dependencies (Tesseract, ffmpeg, LibreOffice, and the [rembg](https://github.com/danielgatis/rembg) background-removal model), which are fetched over HTTPS from their official sources on first use and cached locally
- The `config` command, which stores tool paths in a local config file (`~/.filex/config.json`) — no credentials or secrets are stored

FileX does not collect telemetry, does not phone home, and does not require an account or API key.

## Reporting a Vulnerability

If you discover a security vulnerability in FileX, please report it privately rather than opening a public GitHub issue.

**Contact:** Madhur Prakash Mangal — [madhurprakash2005@gmail.com](mailto:madhurprakash2005@gmail.com)

Please include:

- A description of the vulnerability and its potential impact
- Steps to reproduce (a minimal example file or command is ideal)
- The FileX version and OS you're running

**Response time:** As FileX is maintained by a single author, please allow a reasonable amount of time for a response and a fix. You will receive an acknowledgment once the report is reviewed, and a follow-up once a fix is available.

## Disclosure

Please give the maintainer a reasonable opportunity to address a reported vulnerability before any public disclosure. Coordinated disclosure is appreciated.
