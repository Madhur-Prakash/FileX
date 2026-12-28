# Installing FileX

[← README](../README.md) · **Installation** · [Dependencies](DEPENDENCIES.md) · [Desktop app](DESKTOP_APP.md) · [CLI](CLI.md) · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)

How to install the `filex` command with **uv** or **pip**, or the Windows desktop app with **Chocolatey**; which Python to use; and what to do on Ubuntu / Debian.

For Tesseract, ffmpeg and the other external tools, see [Dependencies](DEPENDENCIES.md).

## Contents

- [Windows desktop app (Chocolatey)](#windows-desktop-app-chocolatey)
- [Which Python to use](#which-python-to-use)
- [Option A - uv (recommended)](#option-a---uv-recommended)
- [Option B - pip](#option-b---pip)
- [Installing on Ubuntu / Debian](#installing-on-ubuntu--debian)
- [Checking the installation](#checking-the-installation)
- [Updating and uninstalling](#updating-and-uninstalling)
- [What gets installed](#what-gets-installed)
- [Troubleshooting](#troubleshooting)

---

For the command-line `filex` app, two options are supported: **uv** (recommended) and **pip**.

## Windows desktop app (Chocolatey)

Install the desktop app without Python:

```powershell
choco install filex
```

The Chocolatey package downloads and runs the same `FileX-Setup` executable listed in [GitHub Releases](https://github.com/Madhur-Prakash/FileX/releases). It does not install external tools separately; set up any tools a feature needs as described in [Dependencies](DEPENDENCIES.md). The installer runs silently and enables **Start FileX when I sign in**.

## Which Python to use

**Use Python `3.10` to `3.13`. Python `3.13` is the best choice.**

- Every FileX dependency has ready-made builds (wheels) for those versions, so installing needs nothing else.
- Check which Python you have:

  | Where | Command |
  |-------|---------|
  | Any terminal | `python --version` |
  | A virtual environment on Windows | `.venv\Scripts\python --version` |
  | A virtual environment on macOS / Linux | `.venv/bin/python --version` |

**Python `3.14` or newer needs three extra steps.**

- FileX uses `OxiPNG` through the `pyoxipng` package.
- On every system, `pyoxipng` has ready-made builds only up to Python `3.13`.
- On `3.14` or newer, pip has to compile it from source, which needs **Rust** and a **C++ compiler**.

Without them, installing FileX fails with one of these errors:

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

## Option A - uv (recommended)

Why `uv`:

- It is faster than `pip`.
- It handles Windows paths correctly, including OneDrive folders and paths with spaces. Those make `pip install` fail with `Failed to canonicalize script path`.

Run every command from the FileX project folder, the one that holds `pyproject.toml`.

**Step 1 - Install uv** (skip if `uv --version` already prints a version):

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

**Step 2 - Create and activate a virtual environment** (skip if one is already active):

```bash
uv venv
```

This creates a `.venv` folder in the project. Activate it:

| System | Command |
|--------|---------|
| Windows (PowerShell) | `.venv\Scripts\activate` |
| Windows (Command Prompt) | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

- Your prompt shows `(.venv)` (or the project's name) while the environment is active.
- The `filex` command is only available while it is active. Activate it again in each new terminal.

**Step 3 - Install FileX.** Choose the kind of install you need:

- **Regular install**, to use FileX:

  ```bash
  uv pip install .
  ```

  After changing or pulling new code, run the same command again to pick the changes up.

- **Development install**, to work on FileX's code:

  ```bash
  uv pip install -e .
  ```

  - `-e` means *editable*: FileX runs straight from the `src\filex` folder.
  - Changes to the code take effect immediately, without reinstalling.
  - Reinstall only when `pyproject.toml` changes, for example when a dependency is added.

- **Development install with the desktop app:**

  ```bash
  uv pip install -e ".[gui]"
  ```

  - The `gui` extra adds `PySide6-Essentials` (Qt), `pillow-heif` (HEIC images) and, on Windows, `pywin32` (Word and Excel automation).
  - It gives you the `filex-gui` command. See [Desktop app](DESKTOP_APP.md#install).

**Step 4 - Check it:** see [Checking the installation](#checking-the-installation).

> **Ubuntu / Debian:** `uv pip install .` fails here with `No virtual environment found` (or `externally managed` with `--system`). Use `uv tool install .` instead - see [Installing on Ubuntu / Debian](#installing-on-ubuntu--debian).

---

## Option B - pip

**Step 1 - Create and activate a virtual environment** (recommended, so FileX's packages stay separate from your other projects):

```bash
python -m venv .venv
```

| System | Activate it with |
|--------|------------------|
| Windows (PowerShell) | `.venv\Scripts\activate` |
| Windows (Command Prompt) | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

**Step 2 - Install FileX.** Choose the kind of install you need:

- **Regular install**, to use FileX:

  ```bash
  pip install .
  ```

- **Development install**, to work on FileX's code. Changes take effect immediately, without reinstalling:

  ```bash
  pip install -e .
  ```

- **Development install with the desktop app** (adds `PySide6-Essentials`, `pillow-heif` and, on Windows, `pywin32`):

  ```bash
  pip install -e ".[gui]"
  ```

**Step 3 - Check it:** see [Checking the installation](#checking-the-installation).

> **Windows note:** If your project is stored inside an OneDrive folder or any path with spaces, `pip install` will fail with `Failed to canonicalize script path`. Use **Option A** (uv) instead.

> **Ubuntu / Debian note:** `pip install .` (and `sudo pip install .`) fails here with `externally-managed-environment` - see [Installing on Ubuntu / Debian](#installing-on-ubuntu--debian).

---

## Installing on Ubuntu / Debian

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

**Why it happens:**

- The distribution ships a marker file (for example `/usr/lib/python3.12/EXTERNALLY-MANAGED`) that declares the system Python as owned by `apt`.
- Ubuntu's own tools depend on the packages installed in that interpreter. A pip install could upgrade or replace a package those tools need, so `pip` and `uv` refuse to install into it.
- `sudo` does not help, because this is a policy check, not a permissions problem.
- `uv pip install` only installs into a virtual environment unless you pass `--system`, and with `--system` it hits the same check.

**The fix - install FileX as a uv tool** (install uv first if needed, see Option A, Step 1):

```bash
uv tool install .
```

- This creates a private virtual environment for FileX in `~/.local/share/uv/tools/filex`.
- It links the `filex` command into `~/.local/bin`, so the command works from any directory without activating anything.
- The system Python is never touched.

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

---

## Checking the installation

Run these in the terminal where you installed FileX:

| Command | What you should see |
|---------|---------------------|
| `filex -v` | The version, for example `filex 2.7.0`. |
| `filex config check` | Where `Tesseract`, `ffmpeg`, `LibreOffice` and `ImageMagick` were found, or that they weren't. |
| `filex encoders` | The image and video encoders compression can use on this computer. |
| `filex` | The interactive menu. Press `Esc` to leave it. |

- **A tool shows as not found?** That's fine: FileX works without it, and only the features that need it are unavailable. See [Dependencies](DEPENDENCIES.md) to install it.
- **Next:** the [CLI reference](CLI.md) lists every command.

## Updating and uninstalling

| Task | With `uv` | With `pip` |
|------|-----------|------------|
| Pick up new code (regular install) | `uv pip install .` | `pip install .` |
| Pick up new code (development install) | Nothing to do | Nothing to do |
| Pick up a new dependency in `pyproject.toml` | `uv pip install -e .` | `pip install -e .` |
| Uninstall | `uv pip uninstall filex` | `pip uninstall filex` |

For a `uv tool` install, see the table in [Installing on Ubuntu / Debian](#installing-on-ubuntu--debian).

## What gets installed

Installing FileX also installs these Python packages. You don't install them yourself.

| Package | Used for |
|---------|----------|
| `pypdf`, `PyMuPDF` | Reading, writing and rendering PDFs |
| `python-docx`, `pdf2docx` | Word documents, and PDF to DOCX |
| `Pillow` | Images |
| `pyoxipng` | `OxiPNG`, for lossless PNG compression |
| `pytesseract` | Talking to `Tesseract` for OCR. Tesseract itself is [installed separately](DEPENDENCIES.md#installing-tesseract). |
| `rembg[cpu]` | Background removal |
| `rich`, `inquirerpy`, `tqdm` | Terminal output, the interactive menu and progress bars |

The `gui` extra adds:

| Package | Used for |
|---------|----------|
| `PySide6-Essentials` | The desktop app's windows (Qt) |
| `pillow-heif` | `HEIC` / `HEIF` images |
| `pywin32` (Windows only) | Word and Excel automation |

External programs such as `ffmpeg` are **not** Python packages. They are covered in [Dependencies](DEPENDENCIES.md).

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `Cargo, the Rust package manager, is not installed or is not on PATH` | You're on Python `3.14` or newer and Rust is missing. Follow [Which Python to use](#which-python-to-use), Step 1. |
| `` linker `link.exe` not found `` | The C++ Build Tools are missing. Follow [Which Python to use](#which-python-to-use), Step 2. |
| `Failed to canonicalize script path` | `pip` on a OneDrive folder or a path with spaces. Use [Option A](#option-a---uv-recommended) (`uv`). |
| `externally-managed-environment` | The system Python on Ubuntu / Debian. See [Installing on Ubuntu / Debian](#installing-on-ubuntu--debian). |
| `No virtual environment found` | Run `uv venv` and activate it, or use `uv tool install .`. |
| `filex` is not recognised | The virtual environment isn't active in this terminal. Activate it again. After a `uv tool` install, run `uv tool update-shell` and open a new terminal. |
| A `.venv` copied from Windows doesn't work on Linux | Recreate it with `uv venv --clear`. |

---

[← README](../README.md) · **Installation** · [Dependencies](DEPENDENCIES.md) · [Desktop app](DESKTOP_APP.md) · [CLI](CLI.md) · [Compression](COMPRESSION.md) · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)
