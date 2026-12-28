# Security Policy

The FileX CLI and Windows desktop app work on your own files, on your own computer. This page covers how to report a security problem, and how these apps treat your files, passwords and settings. For the optional Cloudflare upload service, see its separate [upload guide](filex-upload/README.md). For the project overview and related guides, see the [README](README.md).

[README](README.md) · [Installation](docs/INSTALLATION.md) · [Dependencies](docs/DEPENDENCIES.md) · [Desktop app](docs/DESKTOP_APP.md) · [CLI](docs/CLI.md) · [Compression](docs/COMPRESSION.md) · [Upload Worker](filex-upload/README.md) · **Security** · [Changelog](CHANGELOG.md) · [License](LICENSE.md)

---

## License and distribution

FileX is now **open-source software under the [MIT License](LICENSE.md)**. The license permits use, modification, distribution, sublicensing, and sale subject to its conditions. Copies or substantial portions must include the copyright and permission notices.

- For the official unmodified app, prefer releases from the [FileX GitHub repository](https://github.com/Madhur-Prakash/FileX). Third-party builds may have been modified; review their source and origin before running them.

## Supported versions

Security fixes go into the latest release.

| Version | Supported |
|---------|-----------|
| 2.7.0 (CLI and Windows desktop app) | Yes |
| 1.0.x and 0.x | No. Please update. |

## Reporting a vulnerability

**Please don't report security problems in a public GitHub issue.**

Email **[madhurprakash2005@gmail.com](mailto:madhurprakash2005@gmail.com)** with `FileX security` in the subject. Please include:

- the FileX version (`pyproject.toml`, or **Apps > Installed apps** for the desktop app), and your Windows and Python versions;
- what an attacker could do, and what they need (a file you open, local access, and so on);
- steps to reproduce. Attach a sample file if it is safe to share; otherwise describe how to make one.

Please give the problem time to be fixed before you share the details publicly.

## How FileX handles your files

### It works offline

- Every conversion and tool in the CLI and Windows desktop app runs on your computer. Those apps have no accounts, telemetry, analytics, ads or update checks, and never upload your files.
- The one download: when FileX is installed from the repository, Remove BG and New BG fetch their background-removal model (about 176 MB) the first time they're used. They go through [rembg](https://github.com/danielgatis/rembg) to do so. The desktop installer already includes the model, so it never downloads anything.

### Separate Cloudflare upload service

The optional service in [`filex-upload/`](filex-upload/README.md) is separate from the desktop app and CLI. When you deploy it and explicitly run its Python upload client, the selected file is sent to your configured Cloudflare Worker and stored in the R2 bucket bound to that Worker. The service requires a bearer token; deployment, access to the Cloudflare account, and storage policies are managed by whoever deploys it.

### Your originals are never changed

- Results are new files, saved next to the original or in the folder you choose. If a name is taken, FileX adds a number instead of overwriting.
- The one exception is one you choose: **Edit Text** can replace the PDF being edited, through **Save as…** with the original's own name and folder (or `filex pdf-edit --in-place`). FileX asks first, and the edited PDF is written in full before it is swapped in, so a failed save leaves the original as it was.
- Dropping a file on the wheel always copies; Explorer never moves or deletes the original.
- **Extract** unpacks a ZIP into a new folder. It refuses archives whose entries would be written outside that folder.

### Passwords

- **Lock** encrypts the PDF with **AES-256**, the strongest encryption the PDF standard offers. **Unlock** removes any standard PDF encryption, given the password.
- In the desktop app, the password is typed into a masked field and used for that one job. It is never saved, logged or shown in a progress card.
- In the CLI, `--password` is part of the command line. Your shell history can keep it, and other programs running as your account can see it while FileX runs. On a shared computer, use the desktop app, or clear the history afterwards.

### Redaction and metadata

- **Redact** on a PDF removes the text, pictures and drawings under each box from the file; it doesn't just cover them. On an image, the black box, pixelation or blur is written into the pixels.
- Redaction only removes what is under the boxes you draw. Check whether the same information appears elsewhere: on other pages, or in the file's metadata (clear that with **Metadata**).
- **Metadata** can clear a PDF's document properties, including its XMP metadata, and can save an image without its EXIF details (camera, date, GPS).

## How the desktop app behaves

- **Ctrl-drag detection.** Windows doesn't announce drags to other programs. So about every 30 ms, FileX reads:
  - whether the main mouse button is down;
  - the pointer position;
  - whether Ctrl is down.

  It installs no system-wide hooks and reads no other key, so it can't see what you type.
- **Permissions.** FileX runs as you, with your permissions. The installer installs it for your account only, with no administrator rights. You can choose an all-users install, and only that asks for them.
- **Starting with Windows.** This adds a `FileX` value under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. Turning the setting off, or uninstalling, removes it.
- **What it stores:**
  - **Settings and recent results:** the paths of files FileX made, kept in `HKCU\Software\FileX`. The uninstaller removes this key. You can remove single entries from the settings window.
  - **Paths to external programs:** in `%USERPROFILE%\.filex\config.json`.
  - **Your files:** never; FileX keeps no copies of them.
- **One copy at a time.** A second launch only asks the running copy to show its window, through a local named pipe. The running copy ignores whatever is sent over it, so the pipe can't be used to run actions or pass it files.

## External programs

Some options call other programs:

| Program | Used for |
|---------|----------|
| ffmpeg and ffprobe | video and audio, GIF re-encoding |
| Tesseract | OCR |
| Microsoft Word / Excel, or LibreOffice | Word and Excel to PDF |
| ImageMagick | the CLI's favicon command |
| cjxl / djxl, jpegtran, pngquant (optional) | JPEG XL, lossless JPEG, PNG palettes |

- FileX starts these programs directly, with file paths as separate arguments. Nothing goes through a command shell, so file names can't inject commands. Word and Excel are driven through their automation interface.
- FileX uses whichever copy it finds, in this order:
  1. the path you set (`filex config set`, or **Locate…** in the desktop app);
  2. an environment variable;
  3. `PATH`;
  4. a standard install location.

  The optional image tools are looked for in the installed app's `tools` folder, then in `CJXL_PATH`, `DJXL_PATH`, `JPEGTRAN_PATH` or `PNGQUANT_PATH`, then on `PATH`. Only point FileX at programs you trust: it runs them with your permissions.
- The installer bundles the ffmpeg, ffprobe and Tesseract found on the machine that built it, and the cjxl, djxl and jpegtran tools when it has them. pngquant is GPL, so FileX never bundles it: it uses a copy only if you installed one.
- Compression writes to a hidden temporary file beside the result and renames it into place only when it's complete; the original is only ever read.

## Opening files from strangers

FileX reads files with widely used libraries:

- PyMuPDF and pypdf for PDF;
- Pillow for images;
- python-docx for Word;
- ffmpeg for video.

A file crafted to attack one of them could affect FileX as well. To keep the risk down:

- Keep FileX up to date: install the latest release, or `uv pip install -e ".[gui]"` again from an updated checkout.
- Be as careful with untrusted files in FileX as in any other program that opens them.
