<div align="center">

<img width="572" height="212" alt="ascii-art-text" src="https://github.com/user-attachments/assets/d6cba9e3-56f6-4207-be05-d60d92bfd904" />

![Offline](https://img.shields.io/badge/Offline-Ready-2E8B57?style=for-the-badge)
![CLI](https://img.shields.io/badge/CLI-Interactive-0F766E?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FileX](https://img.shields.io/badge/FileX-Document%20Suite-111827?style=for-the-badge)
![Version](https://img.shields.io/badge/Version-2.0.0-E11D48?style=for-the-badge)

</div>

FileX is a fully offline Python CLI for document conversion with an interactive menu, a full command-line interface, and a plugin-style architecture. On Windows it also comes as a [desktop app](#desktop-app-windows) with its own installer: it waits in the tray, and when you hold **Ctrl** while dragging a file, a wheel of everything FileX can do with it opens right there.

> **New in 2.0:** a rebuilt [compression engine](#compressing-images-and-videos) for images and videos. It has six modes, including your own quality and fit-under-a-size. It uses per-codec quality settings calibrated with VMAF, measures quality after compressing, and never writes a half-finished file. The desktop app, [`filex compress`](#compress-a-file) and the [interactive menu](#compress-file-flow) offer the same choices; [`filex encoders`](#checking-that-filex-found-them) shows what this computer can use. The app also has a new light look. See [CHANGELOG.md](CHANGELOG.md) for everything that changed, and [SECURITY.md](SECURITY.md) for how FileX treats your files and passwords and how to report a security problem.

---

https://github.com/user-attachments/assets/b3501cde-adb0-414a-8ef5-20bb58dcff81

---

## Installation

Two options are supported: **uv** (recommended) and **pip**.

### Which Python to use

**Use Python 3.10 to 3.13. Python 3.13 is the best choice.** Every FileX dependency has ready-made builds (wheels) for those versions, so installing needs nothing else.

Check which Python you have with `python --version`. In a virtual environment, use `.venv\Scripts\python --version` on Windows, or `.venv/bin/python --version` on macOS and Linux.

**Python 3.14 or newer needs three extra steps.** FileX uses OxiPNG through the `pyoxipng` package. On every system, `pyoxipng` has ready-made builds only up to Python 3.13. On 3.14 or newer, pip has to compile it from source, which needs **Rust** and a **C++ compiler**. Without them, installing FileX fails with one of these errors:

- `Cargo, the Rust package manager, is not installed or is not on PATH`: Rust is missing (Step 1).
- `` linker `link.exe` not found ``: the C++ Build Tools are missing (Step 2).

Do these steps once, before [installing FileX](#option-a---uv-recommended).

<details>
<summary><strong>Step 1 - Install Rust</strong></summary>

**Windows**, either way:

- With winget:

  ```powershell
  winget install --id Rustlang.Rustup -e
  ```

- Or download **`rustup-init.exe`** (x64) from [rustup.rs](https://rustup.rs/), run it, and press Enter to accept the defaults.

**macOS / Linux:**

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
```

Then open a **new** terminal and run:

```bash
rustup default stable
cargo --version
```

`cargo --version` should print a version, for example `cargo 1.99.1`. On Windows, `rustup show active-toolchain` should end in `-pc-windows-msvc`.

</details>

<details>
<summary><strong>Step 2 - Install a C++ compiler</strong></summary>

**Windows: Microsoft C++ Build Tools** (about 5-7 GB). Rust uses its linker, `link.exe`, and the Windows SDK. Install it either way:

- With winget (installs the **Desktop development with C++** workload with its recommended parts):

  ```powershell
  winget install --id Microsoft.VisualStudio.BuildTools -e --override "--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
  ```

- Or download **Build Tools for Visual Studio** from [visualstudio.microsoft.com/visual-cpp-build-tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/), run it, tick **Desktop development with C++**, keep the default components (*MSVC build tools* and the *Windows SDK*), and click **Install**.
- Already have Visual Studio (Community, Professional or Enterprise)? Open **Visual Studio Installer**, click **Modify**, tick **Desktop development with C++**, and click **Modify** again.

Check it. This prints the product name when the C++ tools are installed, and nothing when they aren't:

```powershell
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property displayName
```

**macOS:** the Xcode command line tools:

```bash
xcode-select --install
```

**Linux:** a C compiler:

| Distribution | Command |
|--------------|---------|
| Ubuntu / Debian | `sudo apt install build-essential` |
| Fedora | `sudo dnf install gcc` |
| Arch Linux | `sudo pacman -S base-devel` |

</details>

<details>
<summary><strong>Step 3 - Install pyoxipng on its own</strong></summary>

Compiling `pyoxipng` first, on its own, keeps the slow part separate: it takes a few minutes, and if it fails, the error is about `pyoxipng` alone. Installing FileX afterwards finds it already there.

1. Open a **new** terminal, so that Rust is on PATH. In VS Code, close and reopen VS Code itself, since its terminals keep the PATH it started with.
2. Install it into the Python that will run FileX:

   | Where FileX goes | Command |
   |------------------|---------|
   | A virtual environment with uv (activate it first) | `uv pip install pyoxipng` |
   | A virtual environment or Python with pip | `python -m pip install pyoxipng` |
   | The Python that builds the Windows installer | `& "C:\Program Files\Python314\python.exe" -m pip install pyoxipng` (use your Python's path) |

3. Check that it works:

   ```bash
   python -c "import oxipng; print('OxiPNG is ready')"
   ```

4. Install FileX as below.

</details>

---

### Option A - uv (recommended)

uv is faster than pip and handles Windows paths correctly, including OneDrive folders and paths with spaces that cause `pip install` to fail with `Failed to canonicalize script path`.

**Step 1 - Install uv** (skip if already installed):

<details>
<summary><strong>Windows</strong></summary>

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

</details>

<details>
<summary><strong>macOS / Linux</strong></summary>

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

</details>

> For all install methods (pip, cargo, winget, brew, etc.) see the [official uv installation docs](https://docs.astral.sh/uv/getting-started/installation/).

**Step 2 - Install FileX**:

```bash
uv pip install .
```

**Development install** (changes take effect immediately without reinstalling):

```bash
uv pip install -e .
```

> **Ubuntu / Debian:** `uv pip install .` fails here with `No virtual environment found` (or `externally managed` with `--system`). Use `uv tool install .` instead - see [Installing on Ubuntu / Debian](#installing-on-ubuntu--debian).

---

### Option B - pip

```bash
pip install .
```

**Development install**:

```bash
pip install -e .
```

> **Windows note:** If your project is stored inside an OneDrive folder or any path with spaces, `pip install` will fail with `Failed to canonicalize script path`. Use **Option A** (uv) instead.

> **Ubuntu / Debian note:** `pip install .` (and `sudo pip install .`) fails here with `externally-managed-environment` - see [Installing on Ubuntu / Debian](#installing-on-ubuntu--debian).

---

### Installing on Ubuntu / Debian

On Ubuntu 23.04 and later (including 24.04 LTS), Debian 12 and later, and other Linux distributions that follow [PEP 668](https://peps.python.org/pep-0668/), neither Option A nor Option B works outside a virtual environment.

**The errors:**

```console
$ pip install .
error: externally-managed-environment

× This environment is externally managed
╰─> To install Python packages system-wide, try apt install
    python3-xyz, where xyz is the package you are trying to
    install.
    ...
```

```console
$ uv pip install .
error: No virtual environment found; run `uv venv` to create an environment, or pass `--system` to install into a non-virtual environment

$ uv pip install --system .
error: The interpreter at `/usr` is externally managed, and indicates the following:
    ...
```

**Why it happens:** the distribution ships a marker file (for example `/usr/lib/python3.12/EXTERNALLY-MANAGED`) that declares the system Python as owned by `apt`. Ubuntu's own tools depend on the packages installed in that interpreter, so pip and uv refuse to install into it: a pip install could upgrade or replace a package those tools need. `sudo` does not help, because this is a policy check, not a permissions problem. `uv pip install` only installs into a virtual environment unless you pass `--system`, and with `--system` it hits the same check.

**The fix - install FileX as a uv tool** (install uv first if needed, see Option A, Step 1):

```bash
uv tool install .
```

This creates a private virtual environment for FileX in `~/.local/share/uv/tools/filex` and links the `filex` command into `~/.local/bin`. The command then works from any directory without activating anything, and the system Python is never touched.

If your shell reports `filex: command not found`, `~/.local/bin` is not on your `PATH` yet:

```bash
uv tool update-shell   # then open a new terminal
```

| Task | Command |
|------|---------|
| Pick up code changes (after `git pull` or local edits) | `uv tool install . --reinstall-package filex` |
| Development install (edits take effect immediately) | `uv tool install --editable .` (run `uv tool uninstall filex` first if you already installed it the regular way) |
| Uninstall | `uv tool uninstall filex` |

**Alternatives:**

- **pipx** works the same way as `uv tool`:

  ```bash
  sudo apt install pipx
  pipx ensurepath   # then open a new terminal
  pipx install .
  ```

- **A project virtual environment**, if you'd rather keep FileX inside the project folder. `filex` is then only available while the environment is active:

  ```bash
  uv venv
  source .venv/bin/activate
  uv pip install -e .
  ```

  If the project folder was copied over from Windows, its existing `.venv` has `Scripts/` and `Lib/` instead of `bin/` and will not work on Linux. Recreate it with `uv venv --clear`.

> **Don't use `--break-system-packages`.** It switches off the safeguard, and FileX's dependencies (Pillow, NumPy, requests, and others) can then replace the apt-managed versions that system tools rely on.

## Installing optional dependencies

Some FileX features require external tools to be installed separately.

| Tool | Required for |
|------|-------------|
| Tesseract | OCR / text extraction from images |
| ffmpeg (with ffprobe) | Video compression, GIF compression, and video quality checks |
| LibreOffice | Word / Excel to PDF conversion (when MS Office is not available) |
| ImageMagick | Favicon generation (`favicon` / `fav`) |
| cjxl / djxl, jpegtran, pngquant | *Optional.* JPEG XL output, lossless JPEG optimisation, and better PNG palettes. See [Optional image encoders](#optional-image-encoders) |

OxiPNG, used for lossless PNG compression, is installed with FileX (the `pyoxipng` package), so it needs nothing extra.

---

### Chocolatey (Windows package manager)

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

### Installing Tesseract

Tesseract is required for OCR operations. After installing, use `filex tesseract set-path` to point FileX at the binary if it isn't found automatically.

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

### Installing ffmpeg

ffmpeg is required for video and GIF compression. After installing, use `filex ffmpeg set-path` to point FileX at the binary if it isn't found automatically.

FileX also uses `ffprobe`, which every ffmpeg build ships beside `ffmpeg`. FileX looks for it in the same folder, then on PATH. Two things depend on which build you install:

- **SVT-AV1**, a much faster AV1 encoder, comes with *full* builds (for example `choco install ffmpeg-full` on Windows). Without it, FileX uses libaom for AV1.
- **VMAF**, the video quality score, needs an ffmpeg built with `libvmaf`. Without it, FileX checks quality with SSIM instead.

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

### Installing LibreOffice

LibreOffice is **optional** if you already have Microsoft Word or Excel installed - FileX will use Microsoft Office first. It is only required when Microsoft Office is not available. After installing, use `filex libreoffice set-path` if it isn't found automatically.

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

### Installing ImageMagick

ImageMagick is required for the `favicon` command (multi-resolution `.ico` generation). After installing, use `filex imagemagick set-path` to point FileX at the binary if it isn't found automatically.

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

### Optional image encoders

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

#### Checking that FileX found them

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

A tool that's missing says `not found`, with where to read about installing it. The *Automatic values* are what each mode uses when you leave a setting on Automatic (in the app) or leave out its flag (in the CLI), for the encoders this computer has.

#### Bundling them in the Windows installer

This part is only for building `FileX-Setup-<version>.exe` yourself (see [Building the installer](#building-the-installer)).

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

#### Troubleshooting the encoders

| Problem | Fix |
|---------|-----|
| `cjxl : The term 'cjxl' is not recognized…` | The terminal was opened before PATH changed. Open a new one; for VS Code, restart VS Code. Then check that the folder in PATH really contains the `.exe` (watch for the extra `x64-windows-static\bin` level with libjxl). |
| The tools work in a terminal, but FileX doesn't list them | FileX looks once, when it starts. Quit it from the tray and start it again. |
| An environment variable is set, but FileX ignores it | It must be the full path of the `.exe`, not the folder, and the file must exist. Restart FileX after setting it. |
| `jpegtran` says a DLL is missing | `jpegtran.exe` was copied without its DLLs. Use it from `C:\libjpeg-turbo64\bin`, where the installer put it. |
| JPEG XL works, but its results have no quality score | FileX needs `djxl` to read a `.jxl` back and measure it. Install it from the same zip as `cjxl`. |
| Installing FileX itself fails with a Rust or `link.exe` error | That's not about these tools: it's OxiPNG on Python 3.14 or newer. See [Which Python to use](#which-python-to-use). |


---

## Desktop app (Windows)

FileX also runs as a desktop app that stays out of sight. It waits in the tray. When you **hold Ctrl while dragging a file**, a wheel of everything FileX can do with that file opens around it. Drop the file on an option, and the result is saved next to the original. Nothing else ever pops up.

The app has a light look, paper white with a raspberry accent, like a native Windows 11 app. Its icon, a raspberry "F" whose top bar is a folded page, sits on a white tile in the tray, the Start menu and the taskbar.

<p align="center">
  <img src="docs/images/desktop-wheel.png" width="760" alt="The FileX wheel for a PDF. Left: the Tools ring with Watermark lit up and described in the centre. Right: the Convert ring with DOCX lit up.">
</p>

<p align="center">
  <img src="docs/images/desktop-windows.png" width="860" alt="The FileX settings window with recent results and settings, a card saying a PDF was compressed with Open and Show in folder buttons, and the Compress prompt asking how small the PDF should get.">
</p>

Everything runs on your computer. The app watches only the main mouse button, the pointer and Ctrl, and it never changes your originals. [SECURITY.md](SECURITY.md) covers what it stores and how passwords are handled.

### Install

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

### Using the wheel

- **Hold Ctrl and drag one or more files.** This works from Explorer, the desktop, or any app you can drag files out of. Ctrl can be pressed before or during the drag.
- **The wheel opens centred on the file.** Move onto an option and let go.
- **Your original is never moved or changed.** FileX always works on a copy.
- **Nothing covers the options.** Over the wheel, Windows' picture of the dragged file is hidden; the centre of the wheel shows the file instead.
- **There are two rings, Convert and Tools.** To switch between them, move back into the centre of the wheel.
- **The centre shows what an option does**, or the file's name and size.
- **Greyed-out options** need a program FileX can't find. The centre says which one.
- **Changed your mind?** Drag back out of the wheel and drop the file somewhere else. Pressing Esc cancels the drag.
- **Ordinary drags, without Ctrl, are never affected.** Neither are Ctrl-drags that carry no file, such as copying selected text. FileX stays out of the way in both cases.

### What the wheel offers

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

### Editors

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

### Compressing images and videos

Compress opens a dialog with six modes. Your choices are remembered for next time. Every choice here is also a flag of [`filex compress`](#compress-a-file), and the interactive menu offers the same six modes.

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

See [PDF, DOCX and ZIP](#pdf-docx-and-zip) for what each quality does to them.

**Advanced settings** show the sections for the kinds of file you picked: images, videos, and the quality check.

- **Images:** output format (Automatic, Same as the original, JPEG, WebP, AVIF, JPEG XL, PNG), lossy or lossless, quality, effort, and whether to keep EXIF details, the colour profile, transparency, orientation and the original resolution.
  - Automatic keeps each image's format. The exception is BMP, which has no compression of its own and becomes PNG or JPEG.
  - A format that can't hold a file is explained before you start, for example JPEG with transparency or an animation.
- **Videos:** codec (Automatic, Keep original, H.264, H.265/HEVC, AV1, VP9), container (MP4, MKV, WebM, MOV), quality (CRF), speed, resolution (up to 4K, 1440p, 1080p, 720p, or your own), frame rate, audio (keep, AAC, Opus, or remove it, with a bitrate), and hardware (Automatic, CPU only, or your NVIDIA GPU).
  - Choices this computer can't do are greyed out with the reason.
- **Quality check:** after compressing, FileX measures how alike the copy is to the original (SSIM for images; VMAF, SSIM and PSNR for videos) and keeps it only if it passes. You can set the limits yourself.
- **Numbers say what Automatic gives.** The image quality, video quality (CRF), audio bitrate and quality-check limits each show what the chosen mode will use, for example *Automatic: CRF 27* for HEVC with Balanced. Under the CRF, a line gives each codec's value and the scale: lower is better quality and a bigger file, 0-51 for H.264 and HEVC, 0-63 for AV1 and VP9. Choose **Custom** to set your own; it starts from the automatic value. A number the mode doesn't use, such as the CRF with Fit under or Lossless, is greyed out with the reason.
- **The mouse wheel only scrolls.** Over a drop-down, number box or slider it scrolls the settings, and never changes the choice. This holds in every FileX window: change a value by clicking, dragging or typing.

While it runs, the card shows which file and which step it is on, with **Cancel** (and **Skip file** for several files). When it finishes, the card's **Details** button opens the results: for each file, the size before and after (as written to disk), the space saved, format and codec, time taken, whether metadata was kept, the quality scores, and a before and after preview.

### Where results go

Results are saved next to the original by default, or in a folder you choose in the settings. Nothing is ever overwritten:

- `Page 001.pdf` becomes `Page 001.docx`, `Page 001 Compressed.pdf`, and so on.
- If a name is already taken, FileX adds a number: `Page 001 Cropped (2).jpg`.

Each job shows its progress in a card in the bottom-right corner. When it finishes, the card has *Open* and *Show in folder* buttons.

### Settings

Click the FileX icon in the tray, or open FileX from the Start menu, to see:

- **Recent results:** click one to open it, or click the folder button at the end of its row to show it in File Explorer. Right-click for both, or to remove it from the list.
- **Settings:** turn the Ctrl-drag wheel on or off (this is also in the tray menu), start FileX with Windows, and choose where results are saved.
- **External programs:** whether ffmpeg, Tesseract OCR and Microsoft Office or LibreOffice were found. Use *Locate…* to point FileX at a copy in an unusual place. FileX uses the same setting as `filex config set`.

Closing the window keeps FileX running in the tray. To stop it, use **Quit FileX** in the tray menu.

### Building the installer

Everything for the installer is in `src\filex\gui\installer\`:

| File | What it is |
|------|------------|
| `FileX.iss` | The Inno Setup 7 script. Compiling it builds everything. |
| `FileX.spec` | The PyInstaller recipe for `FileX.exe`. `FileX.iss` runs it. |
| `filex_gui.py` | The entry point PyInstaller turns into `FileX.exe`. |

Open `FileX.iss` in Inno Setup 7 and choose **Build → Compile**, or run `ISCC FileX.iss`. Compiling does four things:

1. Installs FileX's requirements and PyInstaller into the newest Python 3.11+ installed on the machine. It finds Python through the registry, so an active virtual environment is never used by mistake. If that Python is 3.14 or newer, the machine also needs Rust and the C++ Build Tools (see [Which Python to use](#which-python-to-use)). Restart Inno Setup after installing them so it sees the new PATH. Or build with an installed 3.13: `ISCC /DPython="C:\path\to\Python313\python.exe" FileX.iss`.
2. Downloads the background-removal model, about 176 MB, once. The installer bundles it, so Remove BG and New BG work offline from the first run.
3. Builds `FileX.exe` with PyInstaller into `build\dist\FileX`.
4. Packs everything into **`FileX-Setup-<version>.exe` in the same folder**. If ffmpeg (with ffprobe) and Tesseract OCR are installed on the machine, they're bundled too, so video, audio and OCR work without installing anything else. So are the JPEG XL tools (`cjxl`, `djxl`) and `jpegtran` when they're on the PATH. pngquant is GPL, so it is never bundled.

The first compile takes several minutes. Each step writes a log in `build\` (`pip.log`, `model.log` or `pyinstaller.log`), and if a step fails the error names the log to read. The version comes from `pyproject.toml`.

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

### Checking an installation

```powershell
& "$env:LOCALAPPDATA\Programs\FileX\FileX.exe" --self-test "$env:TEMP\filex-check.txt"
```

The self-test runs every option on sample files it creates, without opening any windows. It writes PASS, FAIL or SKIP for each option to the report and exits with code 1 if something that should work failed. SKIP means an optional program isn't installed. Use `filex-gui --self-test report.txt` when FileX runs from the repository.

### What some options need

The installer bundles ffmpeg, Tesseract and the background-removal model when the building machine has them. When FileX runs from the repository instead:

- **Video and audio**, and compressing GIFs, need ffmpeg ([install](#installing-ffmpeg)).
- **JPEG XL, lossless JPEG and pngquant palettes** need their [optional encoders](#optional-image-encoders).
- **Reading text from images and scans** needs Tesseract ([install](#installing-tesseract)).
- **Remove BG and New BG** download their model, about 176 MB, on first use.

**Word or Excel to PDF** always needs Microsoft Office or LibreOffice on the computer running FileX.

---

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

## Supported formats

| Format | Extensions |
|--------|------------|
| PDF | `.pdf` |
| Word | `.docx` |
| Excel | `.xlsx` `.xls` `.xlsm` |
| Image | `.jpg` `.jpeg` `.png` `.bmp` `.tiff` `.tif` `.webp` |
| SVG | `.svg` (rasterizes to an image format only) |
| Video | `.mp4` `.mov` `.avi` `.mkv` `.webm` `.m4v` `.flv` `.wmv` |
| Archive | `.zip` (compression only) |

`filex compress` also takes `.gif`, `.ico`, `.avif`, and `.heic` / `.heif` images. HEIC needs `pillow-heif`, which the `gui` extra installs.

## Command Reference

### Convert files

```bash
filex convert input.pdf -o output.docx
filex convert image.png -o image.pdf
```

If `-o` is omitted, the output file is saved in your **current working directory** with the same stem as the input (e.g. `input.docx`).

Alias:

```bash
filex c input.pdf -o output.docx
```

Supported conversions:

| Input | Output |
|-------|--------|
| PDF | DOCX, Image (PNG per page) |
| Image (JPG, PNG, BMP, TIFF, WebP) | PDF, DOCX, another image format |
| SVG (`.svg`) | Image (JPG, PNG, WebP, BMP, TIFF) - rasterized |
| DOCX (`.docx`) | PDF |
| Excel (`.xlsx` `.xls` `.xlsm`) | PDF |

**PDF → DOCX keeps the PDF's formatting.** Each page is rebuilt as editable Word content: fonts, sizes, colours, bold / italic / underline, alignment and spacing, tables (as real Word tables), images, bullet and numbered lists, and each page's size, orientation and margins. Two-column layouts stay in two columns. Running headers, footers and page numbers become real Word headers and footers. Text flows from column to column and page to page like any Word document.

What to expect:

- **Line breaks can differ slightly.** Word breaks lines a little differently from whatever produced the PDF. The text reflows instead of being pinned in place, so a page can end a line or two earlier or later than in the PDF.
- **Scanned PDFs** have no text layer, so their pages come across as images. Use `filex ocr` if you need their text.
- **Lines drawn on a form** (blanks to write on) are not carried over; the labels are.

In the interactive menu the format is detected automatically and you choose the target from a list. On the CLI the output format is inferred from the `-o` extension:

```bash
# PDF → DOCX
filex convert report.pdf -o report.docx

# PDF → TXT  (use the ocr command, not convert)
filex ocr report.pdf --mode pdf -o report.txt

# Image → PDF
filex convert scan.png -o scan.pdf

# Image → DOCX
filex convert scan.jpg -o scan.docx

# Image → Image
filex convert photo.jpg -o photo.png

# SVG → PNG (rasterized at 2x by default)
filex convert icon.svg -o icon.png

# DOCX → PDF  (requires LibreOffice or MS Word)
filex word-to-pdf document.docx -o document.pdf
# or: filex wtp document.docx -o document.pdf

# XLSX → PDF  (requires LibreOffice or MS Excel)
filex excel-to-pdf workbook.xlsx -o workbook.pdf
# or: filex etp workbook.xlsx -o workbook.pdf
```

### Merge PDFs

```bash
filex merge one.pdf two.pdf -o merged.pdf
```

If `-o` is omitted, the output is saved in your **current working directory** named after the first input file (e.g. `one.pdf`).

Alias:

```bash
filex m one.pdf two.pdf -o merged.pdf
```

### Split a PDF

Leave pages per file blank in the interactive flow to split one page per file.

```bash
filex split report.pdf -o report_split/
filex split report.pdf -o report_split/ --pages-per-file 3
```

If `-o` is omitted, a folder named `<stem>_split/` is created in your **current working directory**. Files inside are named `<stem>_page_001.pdf`, `<stem>_page_002.pdf`, … for per-page splits, or `<stem>_part_001_p1-3.pdf`, `<stem>_part_002_p4-6.pdf`, … for chunks. The CLI prints the summary and the output directory:

```
Split into 2 files (page per file)
C:\Users\you\Downloads\report_split
```

Alias:

```bash
filex sp report.pdf -o report_split/
filex sp report.pdf -o report_split/ --pages-per-file 3
```

### Compress a file

Supports PDF, images (JPEG, PNG, WebP, AVIF, HEIC, GIF, TIFF, BMP, ICO), DOCX, video (MP4, MOV, MKV, WebM, AVI…), and ZIP archives. Images and videos go through FileX's compression engine, the same one the desktop app uses.

```bash
filex compress report.pdf -o report_compressed.pdf

# Images
filex compress photo.jpg -o photo_compressed.jpg
filex compress screenshot.png --mode lossless -o screenshot_small.png
filex compress photo.heic --format avif -o photo.avif

# Video (requires ffmpeg)
filex compress clip.mp4 -o clip_compressed.mp4
filex compress IMG_0001.mov --mode maximum -o IMG_0001_small.mov
filex compress recording.mkv --video-codec av1 -o recording_av1.mkv

# Word document and ZIP archive
filex compress document.docx -o document_compressed.docx
filex compress project.zip -o project_compressed.zip
```

Alias: `filex cmp`. A progress bar shows while it works. The result gives the measured sizes, the format and codec, and the quality FileX measured, as the desktop app's results window does:

```
Compressed IMG_0001.mov: 48.2 MB → 14.9 MB (69% smaller; MOV, H.265 / HEVC (x265))
  Quality: VMAF 94.2, SSIM 0.982, PSNR 41.3 dB
File saved to IMG_0001_small.mov
```

**Every choice in the desktop app's [Compress dialog](#compressing-images-and-videos) has a flag**, so the CLI and the app compress alike. `filex compress --help` lists them all, with what each one gives in each mode when you leave it out, the numbers the dialog shows as *Automatic*. Flags you leave out mean the same defaults as the dialog.

**The output's extension counts.** For an image or video, an `-o` with a different extension chooses the format or container, unless `--format` or `--container` says otherwise. `-o photo.webp` makes a WebP, and `-o clip.mkv` makes an MKV.

**How much to compress:** choose one, or none for `--quality 85`.

| Flag | In the app | What it does |
|------|------------|--------------|
| `--mode balanced\|maximum\|high\|lossless` | Balanced, Maximum compression, High quality, Lossless | One of the presets. |
| `--quality N` | Custom quality | Your own quality from 1 to 100: the image's own quality, and for video the codec's calibrated CRF for that quality ([below](#how-videos-are-compressed)). `100` means lossless. |
| `--target-size MB` | Fit under | The best quality that fits within that size, checked on the file actually written. |
| `--allow-resize` | *Keep the original resolution* off, *Fit under may lower the resolution* on | With `--target-size`, images and videos may be scaled down to reach the size. |

**Images** (ignored for other files):

| Flag | In the app | What it does |
|------|------------|--------------|
| `--format auto\|original\|jpeg\|webp\|avif\|jxl\|png` | Output format | `auto` keeps the format, except BMP, which has no compression of its own. `jxl` needs [cjxl](#optional-image-encoders). |
| `--image-compression auto\|lossy\|lossless` | Compression | Lossy or lossless; `auto` follows the mode. |
| `--image-quality 10-100` | Quality | The encoder's quality, instead of the mode's (High 90, Balanced 70, Maximum 45, or your `--quality`). One scale for every format. |
| `--effort auto\|fast\|balanced\|maximum` | Effort | How hard to work: `maximum` is slowest and smallest. |
| `--no-keep-exif` | Keep EXIF details | Removes camera, date and location details. |
| `--no-keep-color-profile` | Keep the colour profile | Removes the colour profile. |
| `--no-keep-transparency` | Keep transparency | Puts transparent areas on white, for example to make a JPEG. |
| `--no-keep-orientation` | Keep orientation | Doesn't keep the rotation flag. |

**Videos** (ignored for other files):

| Flag | In the app | What it does |
|------|------------|--------------|
| `--video-codec auto\|copy\|h264\|hevc\|av1\|vp9` | Codec | `auto` keeps the source's codec family; `copy` doesn't re-encode. |
| `--container original\|mp4\|mkv\|webm\|mov` | Container | The file type to write. |
| `--crf 0-63` | Quality (CRF) | The encoder's own CRF (CQ on NVIDIA), instead of the [calibrated one](#how-videos-are-compressed). Lower is better quality and a bigger file: 0-51 for H.264 and HEVC, 0-63 for AV1 and VP9. |
| `--speed auto\|faster\|balanced\|slower` | Speed | `slower` makes smaller files. |
| `--resolution 4k\|1440\|1080\|720\|N` | Resolution | The short side, from 144 to 4320 (`1080p` works too). Never scaled up. |
| `--fps 1-240` | Frame rate | Never raised. |
| `--audio keep\|aac\|opus\|remove` | Audio | Keep the original stream, re-encode it, or remove it. |
| `--audio-bitrate 32-320` | Audio bitrate | In kbps, when re-encoding audio, instead of the mode's (AAC 192, 128 or 96 for High, Balanced or Maximum; Opus three quarters of that). |
| `--hardware auto\|cpu\|nvidia` | Hardware | `auto` uses an NVIDIA GPU for long or large videos. |

**Quality check** (images and videos):

| Flag | In the app | What it does |
|------|------------|--------------|
| `--no-quality-check` | Check the result's quality | Keeps the result without measuring it. |
| `--min-ssim 0.5-1.0` | Minimum similarity (SSIM) | The lowest similarity a result may have, instead of the mode's (High 0.980, Balanced 0.950, Maximum 0.900, Fit under 0.850). |
| `--min-vmaf 40-99` | Minimum VMAF | Videos: the lowest VMAF a result may have, when ffmpeg has libvmaf, instead of the mode's (High 94, Balanced 90, Maximum 82, Fit under 70). |

More examples:

```bash
# A phone video to share: 1080p H.264 with AAC audio, in an MP4
filex compress IMG_0001.mov --video-codec h264 --resolution 1080 --audio aac -o IMG_0001_share.mp4

# A screen recording under 25 MB, allowed to drop to a lower resolution if it must
filex compress recording.mp4 --target-size 25 --allow-resize -o recording_small.mp4

# A photo for the web: WebP, without location and camera details
filex compress IMG_0002.jpg --format webp --no-keep-exif -o IMG_0002.webp

# A PNG compressed losslessly, as hard as possible
filex compress diagram.png --mode lossless --effort maximum -o diagram_small.png
```

`filex encoders` (alias `filex enc`) lists the image and video encoders this computer has, the same list the dialog shows. See [Checking that FileX found them](#checking-that-filex-found-them).

#### How images are compressed

Each format has its own encoder. EXIF details (including the rotation flag phone photos rely on), the colour profile and XMP are kept, as is every frame of an animation.

| Format | Encoder |
|--------|---------|
| JPEG | libjpeg-turbo (Pillow); lossless optimisation by jpegtran when installed |
| PNG | OxiPNG for lossless. Below quality 80, at most 256 colours, dithered, kept only if it still looks the same; by pngquant when you've installed it |
| WebP / AVIF / HEIC | libwebp / libavif / libheif |
| JPEG XL | libjxl's `cjxl` when installed, including lossless JPEG recompression: the original JPEG can be rebuilt exactly from the .jxl |
| GIF | FFmpeg palettes for lossy, Pillow for lossless |
| TIFF | Deflate (lossless), or JPEG inside TIFF |
| ICO | every size stored as an optimised PNG |
| BMP | no compression of its own: saved as PNG or JPEG |

- **Fit under:** a binary search for the highest quality that fits, about seven encodes at most, each measured. It may scale the picture down only if you allow it.
- **Never bigger:** if the result isn't smaller than the original, the original is kept, unless you asked for another format.

#### How videos are compressed

Quality is set the way encoders are meant to be driven: by CRF (or CQ on NVIDIA), not by a share of the original bitrate. The same CRF means different quality on different encoders, so each has its own table. On a real clip, these give about the same VMAF on every encoder (High ≈ 96, Balanced ≈ 94, Maximum ≈ 90):

| Encoder | High | Balanced | Maximum |
|---------|------|----------|---------|
| x264 (H.264) | 20 | 24 | 28 |
| x265 (HEVC) | 22 | 27 | 31 |
| libaom / SVT-AV1 (AV1) | 35 | 43 | 53 |
| libvpx (VP9) | 36 | 42 | 49 |
| NVENC H.264 / HEVC / AV1 | 32 / 31 / 42 | 36 / 36 / 47 | 39 / 40 / 53 |

- **The codec follows the source.** H.264 stays H.264. HEVC (iPhones and most phones) stays 10-bit HEVC, tagged so Apple devices play it. An AV1 video isn't re-encoded at all, since nothing would be gained.
- **Rotation and frame rate:** rotation is applied so the copy plays upright. Resolution and frame rate are only changed if you ask, and resolutions name the short side, so 1080p portrait video is 1080×1920.
- **Audio, subtitles and metadata:** audio is copied when the container can hold it. Subtitles are kept in MKV. Metadata and chapters are kept.
- **HDR:** HDR stays HDR with HEVC and AV1. With H.264, HDR video is tone-mapped to standard range.
- **Hardware:** Automatic uses your NVIDIA GPU for long or large videos, and the CPU otherwise, since the CPU packs tighter. If the GPU encoder fails, the CPU takes over. GPU encoders are only offered after they've been tried on this machine.
- **Fit under:**
  1. FileX works out the bitrate the size allows, after audio and the container's overhead.
  2. It encodes in two passes where the encoder supports it.
  3. It measures the file, and encodes again aiming lower if it came out too big.
  4. If the size is too small for the length at acceptable quality, FileX says how big it needs to be. Allow a lower resolution, and it scales down to fit instead.
- **Safe writing:** every copy is written to a temporary file and renamed into place only when complete. A cancelled or failed job leaves nothing behind, and the original is never touched.

**Optional encoders:** `cjxl` / `djxl` (JPEG XL), `jpegtran` (lossless JPEG) and `pngquant` (better PNG palettes) are used when FileX finds them. See [Optional image encoders](#optional-image-encoders). An ffmpeg *full* build adds SVT-AV1, a much faster AV1 encoder.

The installer bundles ffmpeg and ffprobe, and the libjxl and jpegtran tools when the machine that builds it has them. pngquant is GPL, so it is never bundled.

#### PDF, DOCX and ZIP

`--quality` (default **85**) sets how hard they're compressed:

| Quality | Effect |
|---------|--------|
| `100` | Structure-only - removes unreferenced fonts, resources, and old revision data; recompresses streams; images untouched |
| `95` | Near-lossless - barely any visual difference |
| `85` | Default - good balance of size and quality |
| `65` | Noticeable reduction - smaller file, slight quality loss |
| `40` | Aggressive - smallest file, visible quality loss |

For **PDF**, embedded images are re-encoded as JPEG at the given quality, then all streams are deflate-compressed and duplicate objects are removed.

For **DOCX**, embedded media in `word/media/` is re-encoded and the ZIP container is repacked at maximum compression.

For **ZIP**, the archive is repacked entry by entry. Each entry is deflated only when that is worth doing: formats already held compressed (images, video, audio, nested archives) are stored as-is, entries the source archive already measured keep its verdict, and any remaining entry over 4 MB is probed by deflating a 256 KB sample first - so gigabytes of incompressible data (model weights, encrypted blobs, media) are copied at I/O speed instead of being recompressed for nothing. Below quality 100 the media *inside* the archive is also re-encoded: images and videos through the compression engine, PDFs through the PDF compressor, and nested `.zip` / `.docx` / `.xlsx` / `.pptx` files by recursing into them (up to 3 levels deep). Every replacement is kept only when it is actually smaller than the entry it replaces, so no entry can grow. Nothing is renamed, reordered, or dropped - unpacking the output gives the same files. Entries whose nested compressor is unavailable (for example a video when ffmpeg is not installed) are copied across untouched.

With `--target-size`, PDF and DOCX step through quality levels `85 → 70 → 55 → 40 → 25 → 10`, stopping as soon as the output fits. ZIP starts from the reduction actually needed (`target ÷ original`) and runs at most **three** passes. A file that already fits is copied as-is.

### Excel to PDF

```bash
filex excel-to-pdf workbook.xlsx -o workbook.pdf
```

If `-o` is omitted, the PDF is saved as `<stem>.pdf` in your **current working directory** (e.g. `workbook.pdf`).

Alias:

```bash
filex etp workbook.xlsx -o workbook.pdf
```

### Word to PDF

```bash
filex word-to-pdf document.docx -o document.pdf
```

If `-o` is omitted, the PDF is saved as `<stem>.pdf` in your **current working directory** (e.g. `document.pdf`).

Alias:

```bash
filex wtp document.docx -o document.pdf
```

### Image to PDF

```bash
filex image-to-pdf page1.png page2.jpg -o images.pdf
```

If `-o` is omitted, the PDF is saved as `<first_image_stem>.pdf` in your **current working directory** (e.g. `page1.pdf` for the example above).

Alias:

```bash
filex itp page1.png page2.jpg -o images.pdf
```

### Image format conversion

Convert between image formats (JPG, PNG, WebP, BMP, TIFF) and rasterize SVG files to any of those formats.

```bash
filex img-convert photo.jpg -o photo.png
filex img-convert icon.svg -o icon.png
```

`-o`/`--output` is **required** - the target format is inferred from its extension.

For SVG sources, `--scale` controls the output resolution (default **2.0**, i.e. the SVG's declared size × 2):

```bash
filex img-convert icon.svg -o icon@3x.png --scale 3
```

Alias:

```bash
filex imgc photo.jpg -o photo.png
```

> This is also available through the generic `convert` command (`filex convert photo.jpg -o photo.png`) and as its own **Convert Image Format** entry in the interactive menu. The interactive flow accepts either a raster image (JPG, PNG, WebP, BMP, TIFF) or an SVG file - it only asks for a render scale when the input is SVG.

### Remove background

Remove the background from a photo (JPG, PNG, WebP, BMP, or TIFF), producing a cutout with a transparent background.

```bash
filex remove-bg photo.jpg -o photo_nobg.png
```

If `-o` is omitted, the output is saved as `<stem>.png` in your **current working directory**. The output format **must** support transparency - `.png`, `.webp`, or `.tiff` - since `.jpg` and `.bmp` cannot represent a transparent background.

Alias:

```bash
filex rbg photo.jpg -o photo_nobg.png
```

> The first run downloads a background-removal model (~176 MB, via [rembg](https://github.com/danielgatis/rembg)) and caches it locally - an internet connection is required only once. See [Notes](#notes).

### Change background color

Replace a photo's background with a solid color - either a named color (e.g. `red`) or a hex code (e.g. `#ff5733`).

```bash
filex change-bg photo.jpg -o photo_bg.png --color red
filex change-bg photo.jpg -o photo_bg.png --color "#ff5733"
```

If `-o` is omitted, the output is saved as `<stem>.png` in your **current working directory**. Unlike `remove-bg`, the output can be any supported image format (JPG, PNG, WebP, BMP, TIFF) since the background is now a solid, opaque color.

Alias:

```bash
filex cbg photo.jpg -o photo_bg.png --color red
```

> Uses the same background-removal model as `remove-bg` under the hood, then composites the cutout onto the chosen solid color.

### Generate a favicon

Generate a multi-resolution Windows `.ico` favicon from any image (JPG, PNG, WebP, BMP, TIFF, or SVG) via [ImageMagick](#installing-imagemagick). Non-PNG sources (including SVG, which is rasterized) are automatically converted to PNG first - you don't need to do this yourself.

```bash
filex favicon logo.png -o favicon.ico
```

If `-o` is omitted, the output is saved as `<stem>.ico` in your **current working directory**.

Default icon sizes are **16, 32, 48, 64, 256** (pixels), matching the classic Windows favicon set. Override with `--sizes`, a comma-separated list:

```bash
filex favicon logo.png -o favicon.ico --sizes 16,32,48
```

In the interactive menu, sizes are chosen with a checkbox list (the defaults pre-checked) plus an optional custom-size text field - the equivalent of `--sizes` for people who don't want to type a comma-separated list.

Alias:

```bash
filex fav logo.png -o favicon.ico
```

Progress is reported in two steps: normalizing the source to PNG, then generating the `.ico` - visible as the progress bar fills in the interactive menu, or via `--verbose` on the CLI.

> Requires ImageMagick - see [Installing ImageMagick](#installing-imagemagick). Manage its path the same way as ffmpeg/LibreOffice: `filex imagemagick set-path/check/unset-path`.

### PDF to Image

```bash
filex pdf-to-image report.pdf -o report_images/
```

If `-o` is omitted, a folder named `<stem>_images/` is created in your **current working directory**. Files inside are named `<stem>_page_001.png`, `<stem>_page_002.png`, …. The CLI prints the summary and the output directory:

```
Rendered 3 image(s)
C:\Users\you\Downloads\report_images
```

Alias:

```bash
filex pti report.pdf -o report_images/
```

### Lock a PDF

```bash
filex lock report.pdf --password secret -o report_locked.pdf
```

The copy is encrypted with AES-256, and needs the password to open. If `-o` is omitted, the locked PDF is saved as `<stem>.pdf` in your **current working directory**.

> `--password` is part of the command line, so your shell history can keep it. See [SECURITY.md](SECURITY.md#passwords).

Alias:

```bash
filex lk report.pdf --password secret -o report_locked.pdf
```

### Unlock a PDF

```bash
filex unlock report_locked.pdf --password secret -o report_unlocked.pdf
```

If `-o` is omitted, the unlocked PDF is saved as `<stem>.pdf` in your **current working directory**.

Alias:

```bash
filex ul report_locked.pdf --password secret -o report_unlocked.pdf
```

### OCR text extraction

Extract text from an image or PDF and save it to a `.txt` file.

If `-o` is omitted, the `.txt` file is saved as `<stem>.txt` in your **current working directory**.

**Basic usage** - auto-detects whether the input is an image or PDF:

```bash
filex ocr <input> -o <output>

# eg: filex ocr scan.png -o scan.txt
# eg: filex ocr invoice.pdf -o invoice.txt
```

Alias:

```bash
filex txt <input> -o <output>

# eg: filex txt scan.png -o scan.txt
```

**Force image mode** - treat the input as an image even if the extension is ambiguous:

```bash
filex ocr <input> --mode image -o <output>

# eg: filex ocr page.tiff --mode image -o page.txt
```

**Force PDF mode** - extract embedded text from a PDF without Tesseract:

```bash
filex ocr <input> --mode pdf -o <output>

# eg: filex ocr report.pdf --mode pdf -o report.txt
# eg: filex txt report.pdf --mode pdf -o report.txt
```

OCR source modes (CLI only - the interactive menu always uses `auto`):

- `auto` *(default)* - detects source type from the file extension
- `image` - always run Tesseract OCR on the file
- `pdf` - extract embedded text directly from the PDF (no Tesseract needed)

**Override the Tesseract binary for a single run** - useful when testing a different installation without changing saved config:

```bash
filex ocr <input> --tesseract-path <path> -o <output>

# eg: filex ocr scan.png --tesseract-path "C:\Program Files\Tesseract-OCR\tesseract.exe" -o scan.txt
# eg: filex ocr scan.png --tesseract-path "D:\tools\tesseract\tesseract.exe" -o scan.txt
```

### Tesseract path configuration

FileX resolves the Tesseract binary in this order:

1. `--tesseract-path` flag on the `ocr` command (per-run override)
2. Saved config (`~/.filex/config.json`)
3. `TESSERACT_CMD` / `TESSERACT_PATH` environment variables
4. Default install locations - `C:\Program Files\Tesseract-OCR\tesseract.exe` (Windows), `/opt/homebrew/bin/tesseract` (macOS Homebrew)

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

### ffmpeg path configuration

ffmpeg is required for video compression. FileX resolves it in this order:

1. Saved config (`~/.filex/config.json`)
2. `FFMPEG_PATH` / `FFMPEG_CMD` environment variables
3. System PATH (`ffmpeg` on PATH)
4. Default install locations - `C:\ffmpeg\bin\ffmpeg.exe` / `C:\Program Files\ffmpeg\bin\ffmpeg.exe` (Windows), `/opt/homebrew/bin/ffmpeg` (macOS Homebrew)

#### `filex ffmpeg` commands

**Save your ffmpeg path** (persists across all future runs):

```bash
filex ffmpeg set-path <path>

# eg: filex ffmpeg set-path "C:\ffmpeg\bin\ffmpeg.exe"
```

**Check which binary will be used** and where it was found:

```bash
filex ffmpeg check

# eg: filex ffmpeg check
# ffmpeg found (PATH): C:\ffmpeg\bin\ffmpeg.exe
```

**Remove the saved path**:

```bash
filex ffmpeg unset-path

# eg: filex ffmpeg unset-path
# Removed ffmpeg path
```

### LibreOffice path configuration

LibreOffice is only needed if Microsoft Office is **not** installed. FileX resolves it in this order:

1. Saved config (`~/.filex/config.json`)
2. `LIBREOFFICE_PATH` / `SOFFICE_PATH` environment variables
3. System PATH (`soffice` on PATH)
4. Default install locations - `C:\Program Files\LibreOffice\program\soffice.exe` (Windows), `/Applications/LibreOffice.app/Contents/MacOS/soffice` (macOS)

#### `filex libreoffice` commands

**Save your LibreOffice path**:

```bash
filex libreoffice set-path <path>

# eg: filex libreoffice set-path "C:\Program Files\LibreOffice\program\soffice.exe"
```

**Check which binary will be used**:

```bash
filex libreoffice check

# eg: filex libreoffice check
# LibreOffice found (default): C:\Program Files\LibreOffice\program\soffice.exe
```

**Remove the saved path**:

```bash
filex libreoffice unset-path

# eg: filex libreoffice unset-path
# Removed libreoffice path
```

### ImageMagick path configuration

ImageMagick is required for the `favicon` command. FileX resolves it in this order:

1. Saved config (`~/.filex/config.json`)
2. `IMAGEMAGICK_PATH` / `MAGICK_PATH` environment variables
3. System PATH (`magick` on PATH)
4. Default install locations - `C:\Program Files\ImageMagick-*\magick.exe` (Windows, any installed version), `/opt/homebrew/bin/magick` (macOS Homebrew)

#### `filex imagemagick` commands

**Save your ImageMagick path**:

```bash
filex imagemagick set-path <path>

# eg: filex imagemagick set-path "C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe"
```

**Check which binary will be used**:

```bash
filex imagemagick check

# eg: filex imagemagick check
# ImageMagick found (PATH): C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe
```

**Remove the saved path**:

```bash
filex imagemagick unset-path

# eg: filex imagemagick unset-path
# Removed imagemagick path
```

#### `filex config` commands

The `config` subcommand manages all saved settings:

**Set a value**:

```bash
filex config set <key> <value>

# Keys: tesseract-path, ffmpeg-path, libreoffice-path, imagemagick-path
filex config set tesseract-path "C:\Program Files\Tesseract-OCR\tesseract.exe"
filex config set ffmpeg-path "C:\ffmpeg\bin\ffmpeg.exe"
filex config set libreoffice-path "C:\Program Files\LibreOffice\program\soffice.exe"
filex config set imagemagick-path "C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe"
```

**Get a value**:

```bash
filex config get ffmpeg-path

# eg: filex config get ffmpeg-path
# C:\ffmpeg\bin\ffmpeg.exe
```

**Check resolved paths for all tools**:

```bash
filex config check

# eg: filex config check
# Tesseract found (config): C:\Program Files\Tesseract-OCR\tesseract.exe
#
# ffmpeg found (PATH): C:\ffmpeg\bin\ffmpeg.exe
#
# LibreOffice found (default): C:\Program Files\LibreOffice\program\soffice.exe
#
# ImageMagick found (PATH): C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe
```

**Remove a saved value**:

```bash
filex config unset ffmpeg-path

# eg: filex config unset ffmpeg-path
# Removed ffmpeg-path
```

**Show all saved configuration**:

```bash
filex config show

# eg: filex config show
# tesseract-path = C:\Program Files\Tesseract-OCR\tesseract.exe
# ffmpeg-path = C:\ffmpeg\bin\ffmpeg.exe
# libreoffice-path = C:\Program Files\LibreOffice\program\soffice.exe
```

## Interactive Menu

Launch `filex` with no arguments to open the interactive menu:

```bash
filex
```

On startup, a large animated **FileX** ASCII banner plays, then stays visible at the top of the terminal while the menu is active.

### Available operations

- Convert Format
- Merge PDFs
- Split PDF
- Compress File (PDF, image, DOCX, video, or ZIP)
- Image to PDF
- PDF to Image
- Convert Image Format
- Remove Background
- Change Background Color
- Generate Favicon
- Excel to PDF
- Word to PDF
- Lock PDF
- Unlock PDF
- OCR / Extract Text
- Exit

### Compress File flow

The interactive compress flow walks you through these steps in order:

1. **File path** - enter or browse to the file. The original file size is shown immediately after selection.
2. **How to compress** - the same six modes as the desktop app's Compress dialog:
   - *Balanced (recommended)*, *Maximum compression*, *High quality* or *Lossless*
   - *Custom quality* - then enter a quality from 10 to 100
   - *Fit under a size* - then enter the size in MB (e.g. `20` or `4.5`)
3. **Output format** (images) or **Video codec** (videos) - *Automatic* keeps the format or codec; or choose one, as in the dialog's Advanced settings. PDFs, Word documents and ZIP files skip this step.
4. **Output path** - defaults to `<original_name>_compressed.<ext>` in the same folder

PDFs, Word documents and ZIP files get the same qualities as in the desktop app: Balanced is 70, Maximum compression 45, High quality 85 and Lossless 100. For the rest of the Advanced settings (effort, what to keep, resolution, audio and more), use [`filex compress`](#compress-a-file) or the desktop app.

The result shows the measured sizes and, for images and videos, the quality FileX measured.

`Esc` at steps 2 and 3 steps back to the previous prompt. `Esc` at step 1 returns to the main menu.

### Navigation

| Key | Action |
|-----|--------|
| `↑` / `↓` | Move between menu options |
| `Enter` | Select an operation |
| `Esc` | Step back one prompt, or return to menu from the first prompt |
| `Esc` on the main menu | Exit FileX |

### Behaviour

- After a task completes successfully the tool exits automatically.
- Pressing `Esc` steps back one level: from a sub-prompt back to the previous choice, or from the first prompt back to the main menu.
- Selecting **Exit** or pressing `Esc` on the main menu prints `Goodbye!` and exits.

## Notes

- All conversions run fully offline once the required local tools are installed.
- **OCR** requires Tesseract - see [Installing Tesseract](#installing-tesseract).
- **Video and GIF compression** require ffmpeg, and FileX reads videos with the `ffprobe` that comes with it - see [Installing ffmpeg](#installing-ffmpeg). ffmpeg is also what re-encodes videos found inside a ZIP; without it those entries are copied unchanged.
- **Compressed copies are only kept when they're at least 1% smaller**, unless you asked for another format. Otherwise FileX says so and leaves just the original.
- **ZIP compression** repacks the archive and re-encodes the media inside it. Password-protected archives are rejected, since they cannot be repacked without the password. Use `--quality 100` for a fast lossless repack that never re-encodes anything inside the archive. Scratch files for nested media are written next to the output file, so that volume needs room for the largest entry being re-encoded.
- **Word / Excel to PDF** uses MS Office automation when available, otherwise LibreOffice - see [Installing LibreOffice](#installing-libreoffice).
- **Background removal / background color change** (`remove-bg`, `change-bg`) uses the [rembg](https://github.com/danielgatis/rembg) library. On first use it downloads a ~176 MB model file to `~/.u2net/` - this requires an internet connection once; every run after that is fully offline and reuses the cached model.
- **Favicon generation** (`favicon`) requires ImageMagick - see [Installing ImageMagick](#installing-imagemagick).
- Use `filex config check` to verify all tools are found and see where each was resolved from.
- **Windows / OneDrive users:** always install with `uv pip install .` or `uv pip install -e .`. Standard `pip install` fails on paths containing spaces or OneDrive reparse points.

## Security

FileX runs offline and never uploads your files. To report a security problem, please don't open a public issue: see [SECURITY.md](SECURITY.md) for how to report it privately, and for how FileX handles your files, passwords and settings.

## License

This project is **not open source**. All rights reserved by the original author. Any use - including personal or private use - requires explicit prior written approval from the author. See the [LICENSE](LICENSE.md) file for details.
