# Optional dependencies

[← README](../README.md) · [Installation](INSTALLATION.md) · **Dependencies** · [Desktop app](DESKTOP_APP.md) · [CLI](CLI.md) · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)

FileX works without any of these. Each external tool switches on the features listed beside it, and this page shows how to install every one of them on Windows, macOS and Linux.

## Contents

- [Chocolatey (Windows package manager)](#chocolatey-windows-package-manager)
- [Installing Tesseract](#installing-tesseract)
- [Installing ffmpeg](#installing-ffmpeg)
- [Installing LibreOffice](#installing-libreoffice)
- [Installing ImageMagick](#installing-imagemagick)
- [Installing Real-ESRGAN](#installing-real-esrgan)
- [Optional image encoders](#optional-image-encoders)
  - [Checking that FileX found them](#checking-that-filex-found-them)
  - [Bundling them in the Windows installer](#bundling-them-in-the-windows-installer)
  - [Troubleshooting the encoders](#troubleshooting-the-encoders)

---

Some FileX features require external tools to be installed separately.

| Tool | Required for |
|------|-------------|
| Tesseract | OCR / text extraction from images |
| ffmpeg (with ffprobe) | Video and audio conversion (`convert`), muting (`mute`), video and GIF compression and quality checks, and upscaling video |
| LibreOffice | Word / Excel / PowerPoint to PDF, and slide images (when MS Office is not available) |
| ImageMagick | Image effects (`magick`), combining images (`montage`), favicon generation (`favicon`); in the desktop app, Magick and Sheet |
| Real-ESRGAN | AI upscaling of photos and videos (`upscale`); bundled in the Windows installer. See [Installing Real-ESRGAN](#installing-real-esrgan) |
| cjxl / djxl, jpegtran, pngquant | *Optional.* JPEG XL output, lossless JPEG optimisation, and better PNG palettes. See [Optional image encoders](#optional-image-encoders) |

OxiPNG, used for lossless PNG compression, is installed with FileX (the `pyoxipng` package), so it needs nothing extra.

---

## Chocolatey (Windows package manager)

The easiest way to install all optional dependencies on Windows is via **Chocolatey**.

Check if it is already installed:

```powershell
choco --version
```

If not installed:

1. Open PowerShell **as Administrator**
2. Run:

```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072
iex ((New-Object System.Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1'))
```

3. Verify: `choco --version`

> For alternative install methods (offline, non-admin, etc.) see the [official Chocolatey setup docs](https://docs.chocolatey.org/en-us/choco/setup/#more-install-options).

Once Chocolatey is installed you can install any tool with a single command (see sections below).

---

## Installing Tesseract

- **Needed for:** OCR operations (`filex ocr`).
- **Not found automatically?** Use `filex tesseract set-path` to point FileX at the binary.

<details>
<summary><strong>Windows</strong></summary>

**Option A - Chocolatey** (recommended, installs and adds to PATH automatically):

```powershell
choco install tesseract
```

**Option B - Installer**:

1. Download from the [UB Mannheim Tesseract wiki](https://github.com/UB-Mannheim/tesseract/wiki)
2. Run with default settings
3. Add to PATH manually: `C:\Program Files\Tesseract-OCR`
4. Verify: `tesseract --version`

If FileX can't find it automatically:
```bash
filex tesseract set-path "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

</details>

<details>
<summary><strong>macOS</strong></summary>

```bash
brew install tesseract
```

</details>

<details>
<summary><strong>Linux</strong></summary>

Ubuntu / Debian:
```bash
sudo apt install tesseract-ocr
```

Fedora / RHEL:
```bash
sudo dnf install tesseract
```

Arch Linux:
```bash
sudo pacman -S tesseract
```

</details>

---

## Installing ffmpeg

- **Needed for:** converting video (to MP4, GIF or MP3) and audio (`filex convert`, and the app's Convert ring), removing the sound (`filex mute`, the app's **Mute**), video and GIF compression, and upscaling video (`filex upscale`, both methods). Without it these options are greyed out on the wheel, and the commands say ffmpeg is missing.
- **Not found automatically?** Use `filex ffmpeg set-path` to point FileX at the binary.
- **`ffprobe` is used too.** Every ffmpeg build ships it beside `ffmpeg`. FileX looks for it in the same folder, then on `PATH`.

Two things depend on which build you install:

- **`SVT-AV1`**, a much faster AV1 encoder, comes with *full* builds (for example `choco install ffmpeg-full` on Windows). Without it, FileX uses `libaom` for AV1.
- **`VMAF`**, the video quality score, needs an ffmpeg built with `libvmaf`. Without it, FileX checks quality with `SSIM` instead.

<details>
<summary><strong>Windows</strong></summary>

**Option A - Chocolatey** (recommended):

```powershell
choco install ffmpeg
```

**Option B - Manual**:

1. Download a Windows build from [ffmpeg.org/download.html](https://ffmpeg.org/download.html) → Windows → select a build (e.g. gyan.dev or BtbN)
2. Extract the archive to a folder, e.g. `C:\ffmpeg`
3. Add `C:\ffmpeg\bin` to your PATH, or point FileX directly:

```bash
filex ffmpeg set-path "C:\ffmpeg\bin\ffmpeg.exe"
```

Verify: `ffmpeg -version`

</details>

<details>
<summary><strong>macOS</strong></summary>

```bash
brew install ffmpeg
```

</details>

<details>
<summary><strong>Linux</strong></summary>

Ubuntu / Debian:
```bash
sudo apt install ffmpeg
```

Fedora / RHEL:
```bash
sudo dnf install ffmpeg
```

Arch Linux:
```bash
sudo pacman -S ffmpeg
```

</details>

---

## Installing LibreOffice

- **Needed for:** Word / Excel / PowerPoint to PDF and PowerPoint slide images, and only when Microsoft Office is not available.
- **Already have Microsoft Word or Excel?** LibreOffice is **optional**: FileX uses Microsoft Office first.
- **Not found automatically?** Use `filex libreoffice set-path`.

<details>
<summary><strong>Windows</strong></summary>

**Option A - Chocolatey**:

```powershell
choco install libreoffice-fresh
```

**Option B - Installer**:

1. Download from [libreoffice.org](https://www.libreoffice.org/download/download-libreoffice/)
2. Run the installer with default settings

If FileX can't find it:
```bash
filex libreoffice set-path "C:\Program Files\LibreOffice\program\soffice.exe"
```

</details>

<details>
<summary><strong>macOS</strong></summary>

```bash
brew install --cask libreoffice
```

Or download the `.dmg` from [libreoffice.org](https://www.libreoffice.org/download/download-libreoffice/) and drag to Applications.

If FileX can't find it:
```bash
filex libreoffice set-path "/Applications/LibreOffice.app/Contents/MacOS/soffice"
```

</details>

<details>
<summary><strong>Linux</strong></summary>

Ubuntu / Debian:
```bash
sudo apt install libreoffice
```

Fedora / RHEL:
```bash
sudo dnf install libreoffice
```

Arch Linux:
```bash
sudo pacman -S libreoffice-fresh
```

</details>

---

## Installing ImageMagick

- **Needed for:**
  - [`filex magick`](CLI.md#image-effects-imagemagick): effects such as blur, sepia, sketch, border and drop shadow.
  - [`filex montage`](CLI.md#combine-images): contact sheets, rows, columns and animated GIFs from several images.
  - `filex favicon`: multi-resolution `.ico` generation.
  - In the desktop app, [Magick and Sheet](DESKTOP_APP.md#magick-imagemagick-effects) on the wheel.
- **Version:** ImageMagick 7, which has the `magick` program. Version 6 (only `convert`) is not found.
- **Not found automatically?** Use `filex imagemagick set-path` to point FileX at the binary.

<details>
<summary><strong>Windows</strong></summary>

**Option A - Chocolatey** (recommended, installs and adds to PATH automatically):

```powershell
choco install imagemagick -y
```

**Option B - Installer**:

1. Download from the [ImageMagick download page](https://imagemagick.org/script/download.php#windows)
2. Run the installer with default settings (make sure "Add application directory to your system path" is checked)
3. Verify: `magick -version`

If FileX can't find it automatically:
```bash
filex imagemagick set-path "C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe"
```

</details>

<details>
<summary><strong>macOS</strong></summary>

```bash
brew install imagemagick
```

</details>

<details>
<summary><strong>Linux</strong></summary>

Ubuntu / Debian:
```bash
sudo apt install imagemagick
```

Fedora / RHEL:
```bash
sudo dnf install ImageMagick
```

Arch Linux:
```bash
sudo pacman -S imagemagick
```

</details>

---

## Installing Real-ESRGAN

- **Needed for:** **AI** upscaling, in [`filex upscale`](CLI.md#upscale-photos-and-videos) and the desktop app's [Upscale](DESKTOP_APP.md#upscale-bigger-and-sharper). **Standard** upscaling needs nothing.
- **Already included** in the Windows installer, so an installed FileX needs nothing extra.
- **What it is:** `realesrgan-ncnn-vulkan`, the portable build of [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (BSD-3 licence), with its models. About 45 MB.
- **The models ship with it,** in a `models` folder beside the program, and are never downloaded:

  | Model | File | Size | Used for |
  |-------|------|------|----------|
  | *Photo* and *Video* | `realesrgan-x4plus` | 33 MB | Real photos and camera footage |
  | *Anime / art*, photos | `realesrgan-x4plus-anime` | 9 MB | Drawings, cartoons and screenshots |
  | *Anime / art*, videos | `realesr-animevideov3-x2`, `-x3`, `-x4` | 1.2 MB each | Cartoons, anime and screen recordings; much faster |

  | FileX runs from | Program and models |
  |-----------------|--------------------|
  | The installed app | `%LOCALAPPDATA%\Programs\FileX\tools\realesrgan\` and its `models\` folder |
  | The repository | Wherever you put Real-ESRGAN, such as `C:\Tools\realesrgan\`, with `models\` beside the program |
- **It needs a graphics card with Vulkan support:** almost any NVIDIA, AMD or Intel card from the last decade, integrated graphics included. Keep the graphics driver up to date.

<details>
<summary><strong>Windows</strong></summary>

1. Open the [Real-ESRGAN v0.2.5.0 release](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0) and download **`realesrgan-ncnn-vulkan-20220424-windows.zip`**.
2. Extract it to `C:\Tools\realesrgan`, so that `C:\Tools\realesrgan\realesrgan-ncnn-vulkan.exe` exists, with the `models` folder beside it.
3. That's all: FileX looks in `C:\Tools\realesrgan` itself. The sample images and the demo video in the zip aren't needed.

Elsewhere is fine too: add the folder to your `PATH`, or point FileX at the program:

```bash
filex config set realesrgan-path "D:\Apps\realesrgan\realesrgan-ncnn-vulkan.exe"
```

</details>

<details>
<summary><strong>macOS / Linux</strong></summary>

Download the `macos` or `ubuntu` zip from the same release, extract it, and put the folder on your `PATH`, or run `filex config set realesrgan-path <path to realesrgan-ncnn-vulkan>`. Keep the `models` folder beside the program.

</details>

Check it:

```bash
filex encoders        # the "Upscaling" line shows where Real-ESRGAN was found
filex config check    # so does its last line
```

In the desktop app, Real-ESRGAN is listed under *External programs* in the settings, with *Locate…*.

FileX finds Real-ESRGAN in this order: the path saved with `filex config set realesrgan-path`, the `REALESRGAN_PATH` environment variable, the installed app's own copy, your `PATH`, then `C:\Tools\realesrgan`.

---

## Optional image encoders

FileX compresses images without any of these. Three free command-line tools let it do more. Install all three, some, or none: each one works on its own.

| Tool | Project | Licence | Adds | Without it |
|------|---------|---------|------|------------|
| `cjxl` / `djxl` | [libjxl](https://github.com/libjxl/libjxl) | BSD-3-Clause | **JPEG XL** as an output format. This includes lossless JPEG recompression: the `.jxl` is smaller, and the exact original JPEG can be rebuilt from it. | JPEG XL can't be chosen. It's greyed out in the Compress dialog, with the reason. |
| `jpegtran` | [libjpeg-turbo](https://libjpeg-turbo.org/) | IJG / BSD-3-Clause / zlib | **Lossless mode for JPEGs.** It rewrites the file's compression without changing a single pixel, usually a few percent smaller. | In Lossless mode, JPEGs are left as they are. |
| `pngquant` | [pngquant](https://pngquant.org/) | GPL-3.0 | **Better PNG palettes** in Balanced, Maximum and Custom below 80. It can also reduce PNGs with soft (partly transparent) edges. | FileX uses its own palette, and PNGs with soft transparency stay lossless. |

FileX looks for each tool in this order:

1. The `tools` folder of an installed FileX. The installer puts `cjxl`, `djxl` and `jpegtran` there when the machine that built it had them.
2. An environment variable: `CJXL_PATH`, `DJXL_PATH`, `JPEGTRAN_PATH` or `PNGQUANT_PATH`, set to the program file itself.
3. Your `PATH`.

FileX looks once, when it starts. After installing a tool, restart FileX.

<details>
<summary><strong>Windows</strong></summary>

The steps use these folders. You can choose others, as long as you use the same ones in Step 4.

| Tool | Folder |
|------|--------|
| `cjxl.exe`, `djxl.exe` | `C:\Tools\libjxl\x64-windows-static\bin` |
| `jpegtran.exe` | `C:\libjpeg-turbo64\bin` |
| `pngquant.exe` | `C:\Tools\pngquant` |

**Step 1 - JPEG XL (`cjxl`, `djxl`)**

1. Open the [latest libjxl release](https://github.com/libjxl/libjxl/releases/latest) and scroll down to **Assets**.
2. Download **`jxl-x64-windows-static.zip`**.
   - On an ARM PC, choose the `arm64` Windows zip if there is one. The x64 one also runs there, more slowly.
   - Ignore the `jxl-debs-…`, `linux`, `.7z` and *Source code* files.
3. Right-click the zip, choose **Extract All…**, enter `C:\Tools\libjxl` as the folder, and click **Extract**.
4. Check that `C:\Tools\libjxl\x64-windows-static\bin\cjxl.exe` exists. That folder also holds `djxl.exe` and other libjxl programs; FileX only uses those two. They're "static" builds, so they need no extra DLLs.

**Step 2 - jpegtran**

1. Open the [latest libjpeg-turbo release](https://github.com/libjpeg-turbo/libjpeg-turbo/releases/latest) and scroll down to **Assets**.
2. Download **`libjpeg-turbo-<version>-vc-x64.exe`**, for example `libjpeg-turbo-3.2.1-vc-x64.exe`.
   - On an ARM PC, download `…-vc-arm64.exe` instead.
   - Ignore the `gcc`, `x86`, `.dmg`, `.rpm`, `.tar.gz` and *Source code* files.
3. Run it. Windows may ask for permission. Keep the default folder, `C:\libjpeg-turbo64`, and click through to **Finish**.
4. Check that `C:\libjpeg-turbo64\bin\jpegtran.exe` exists. Leave the DLLs beside it in that folder: `jpegtran.exe` needs them.

**Step 3 - pngquant**

1. Open [pngquant.org](https://pngquant.org/). Under **Download → Command-line**, click **Binary for Windows**. It downloads `pngquant-windows.zip`.
   - The GUI apps listed there (Pngyu, PNGoo and others) aren't what FileX uses.
2. Right-click the zip, choose **Extract All…**, enter `C:\Tools` as the folder, and click **Extract**.
3. Check that `C:\Tools\pngquant\pngquant.exe` exists.

**Step 4 - Add the folders to your PATH**

1. Open the Start menu, type **environment variables**, and choose **Edit environment variables for your account**.
2. Under **User variables**, select **Path** and click **Edit…**.
3. Click **New** and paste one folder. Repeat for each tool you installed:

   ```
   C:\Tools\libjxl\x64-windows-static\bin
   C:\libjpeg-turbo64\bin
   C:\Tools\pngquant
   ```

4. Click **OK** in both windows.

*Instead of PATH*, you can point FileX at each program directly:

1. In the same window, under **User variables**, click **New…**.
2. Enter the variable name and the full path of the `.exe`, not its folder:

| Variable name | Variable value |
|---------------|----------------|
| `CJXL_PATH` | `C:\Tools\libjxl\x64-windows-static\bin\cjxl.exe` |
| `DJXL_PATH` | `C:\Tools\libjxl\x64-windows-static\bin\djxl.exe` |
| `JPEGTRAN_PATH` | `C:\libjpeg-turbo64\bin\jpegtran.exe` |
| `PNGQUANT_PATH` | `C:\Tools\pngquant\pngquant.exe` |

**Step 5 - Check them**

Open a **new** terminal: one that was already open still has the old PATH. If you use VS Code's terminal, close and reopen VS Code itself. Then run:

```powershell
cjxl --version
jpegtran -version
pngquant --version
```

Each one should print a version number, for example `cjxl v0.12.0`, `libjpeg-turbo version 3.2.1` and `3.0.3`.

**Step 6 - Restart FileX**

Right-click the FileX icon in the tray, choose **Quit FileX**, and start FileX again from the Start menu. Then see [Checking that FileX found them](#checking-that-filex-found-them).

</details>

<details>
<summary><strong>macOS</strong></summary>

With [Homebrew](https://brew.sh/):

```bash
brew install jpeg-xl jpeg-turbo pngquant
```

Check them in a new terminal:

```bash
cjxl --version
jpegtran -version
pngquant --version
```

If `jpegtran` isn't found, Homebrew may have installed jpeg-turbo without linking it into your PATH. `brew info jpeg-turbo` says "keg-only" when that's the case. Point FileX at it directly by adding this line to `~/.zshrc`:

```bash
export JPEGTRAN_PATH="$(brew --prefix jpeg-turbo)/bin/jpegtran"
```

</details>

<details>
<summary><strong>Linux</strong></summary>

**Ubuntu 24.04 or newer, and Debian 12 or newer:**

```bash
sudo apt install libjxl-tools libjpeg-turbo-progs pngquant
```

**Ubuntu 22.04 and 20.04** don't have `libjxl-tools`.

1. Install the other two from apt:

   ```bash
   sudo apt install libjpeg-turbo-progs pngquant
   ```

2. From the [latest libjxl release](https://github.com/libjxl/libjxl/releases/latest), download `jxl-debs-amd64-ubuntu-22.04.tar` (or `-ubuntu-20.04.tar`).
3. Install the tools (`jxl_…deb`) and the library they need (`libjxl_…deb`):

   ```bash
   tar -xf jxl-debs-amd64-ubuntu-22.04.tar
   sudo apt install ./jxl_*.deb ./libjxl_*.deb
   ```

**Fedora:**

```bash
sudo dnf install libjxl-utils libjpeg-turbo-utils pngquant
```

**Arch Linux:**

```bash
sudo pacman -S libjxl libjpeg-turbo pngquant
```

Check them with `cjxl --version`, `jpegtran -version` and `pngquant --version`.

</details>

### Checking that FileX found them

**In the desktop app:**

1. Ctrl-drag an image onto the wheel and choose **Compress**.
2. Open **Advanced settings**.
3. Under **Images**, the line **Image encoders found:** lists what FileX found, for example *OxiPNG, AVIF, HEIC, JPEG XL, jpegtran, pngquant*.

Close the dialog without compressing if you were only checking.

**From the command line:**

```bash
filex encoders
```

It lists every encoder compression can use, and where each one was found:

```
Image encoders
  OxiPNG (lossless PNG)   found
  AVIF                    found
  HEIC                    found
  JPEG XL (cjxl)          C:\Tools\libjxl\x64-windows-static\bin\cjxl.EXE
  JPEG XL reader (djxl)   C:\Tools\libjxl\x64-windows-static\bin\djxl.EXE
  jpegtran                C:\libjpeg-turbo64\bin\jpegtran.EXE
  pngquant                C:\Tools\pngquant\pngquant.EXE

Video
  ffmpeg                  C:\ProgramData\chocolatey\bin\ffmpeg.EXE
  ffprobe                 C:\ProgramData\chocolatey\bin\ffprobe.exe
  Encoders                libx264, libx265, libaom-av1, libvpx-vp9
  NVIDIA GPU              NVIDIA GeForce RTX 4060 Laptop GPU: av1_nvenc, h264_nvenc, hevc_nvenc
  Quality check           VMAF, SSIM and PSNR

Automatic values (High / Balanced / Maximum compression)
  H.264 (x264)            CRF 20 / 24 / 28
  H.265 / HEVC (x265)     CRF 22 / 27 / 31
  AV1 (libaom)            CRF 35 / 43 / 53
  VP9 (libvpx)            CRF 36 / 42 / 49
  H.264 NVENC             CQ 32 / 36 / 39
  H.265 / HEVC NVENC      CQ 31 / 36 / 40
  AV1 NVENC               CQ 42 / 47 / 53
  Image quality           90 / 70 / 45
  Audio bitrate           AAC 192 / 128 / 96 kbps, Opus 144 / 96 / 72 kbps
  Quality check limits    SSIM 0.980 / 0.950 / 0.900, VMAF 94 / 90 / 82
```

- **A missing tool** says `not found`, with where to read about installing it.
- **The *Automatic values*** are what each mode uses when you leave a setting on Automatic (in the app) or leave out its flag (in the CLI), for the encoders this computer has.

### Bundling them in the Windows installer

This part is only for building `FileX-Setup-<version>.exe` yourself (see [Building the installer](DESKTOP_APP.md#building-the-installer)).

- When `cjxl.exe` and `jpegtran.exe` are on the PATH of the machine that compiles `FileX.iss`, the installer includes them, together with `djxl.exe` and the DLLs beside `jpegtran.exe`. Users of that installer then get JPEG XL and lossless JPEG with nothing to install.
- The compile output confirms it with lines like:

  ```
  FileX: bundling the JPEG XL tools from C:\Tools\libjxl\x64-windows-static\bin
  FileX: bundling C:\libjpeg-turbo64\bin\jpegtran.exe
  ```

  No such line means the tool wasn't found.
- **Restart Inno Setup after changing PATH.** It keeps the PATH it started with.
- To leave a tool out, or take it from somewhere else, use the compiler options:

  ```powershell
  ISCC /DJxlDir="" /DJpegtranExe="" FileX.iss                       # bundle neither
  ISCC /DJxlDir="D:\libjxl\bin" FileX.iss                           # the folder holding cjxl.exe and djxl.exe
  ISCC /DJpegtranExe="D:\libjpeg-turbo\bin\jpegtran.exe" FileX.iss
  ```

- **pngquant is never bundled**, because it's GPL-licensed. People who want it install it themselves, as above; an installed FileX finds it on their PATH.

### Troubleshooting the encoders

| Problem | Fix |
|---------|-----|
| `cjxl : The term 'cjxl' is not recognized…` | The terminal was opened before PATH changed. Open a new one; for VS Code, restart VS Code. Then check that the folder in PATH really contains the `.exe` (watch for the extra `x64-windows-static\bin` level with libjxl). |
| The tools work in a terminal, but FileX doesn't list them | FileX looks once, when it starts. Quit it from the tray and start it again. |
| An environment variable is set, but FileX ignores it | It must be the full path of the `.exe`, not the folder, and the file must exist. Restart FileX after setting it. |
| `jpegtran` says a DLL is missing | `jpegtran.exe` was copied without its DLLs. Use it from `C:\libjpeg-turbo64\bin`, where the installer put it. |
| JPEG XL works, but its results have no quality score | FileX needs `djxl` to read a `.jxl` back and measure it. Install it from the same zip as `cjxl`. |
| Installing FileX itself fails with a Rust or `link.exe` error | That's not about these tools: it's OxiPNG on Python 3.14 or newer. See [Which Python to use](INSTALLATION.md#which-python-to-use). |

---

[← README](../README.md) · [Installation](INSTALLATION.md) · **Dependencies** · [Desktop app](DESKTOP_APP.md) · [CLI](CLI.md) · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)
