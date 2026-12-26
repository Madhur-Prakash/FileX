# PyInstaller recipe for FileX.exe, the FileX desktop app.
#
# FileX.iss runs this when you compile the installer. To build only the app:
#     python -m PyInstaller --noconfirm --distpath build\dist --workpath build\work FileX.spec
# (from this folder). The result is build\dist\FileX\FileX.exe.

import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                  VarFileInfo, VarStruct, VSVersionInfo)

HERE = Path(SPECPATH)          # src/filex/gui/installer
GUI = HERE.parent
ROOT = HERE.parents[3]         # repository root

VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
numbers = tuple(int(part) for part in (VERSION.split(".") + ["0", "0", "0"])[:4])

hidden = (collect_submodules("filex") + collect_submodules("pdf2docx") + collect_submodules("rembg")
          + collect_submodules("pymupdf_fonts")
          + ["pillow_heif", "oxipng", "win32com.client", "pythoncom", "pywintypes"])
datas = [(str(GUI / "assets"), "filex/gui/assets")] + collect_data_files("rembg") + collect_data_files("pymatting")
# Package metadata for FileX and everything it depends on: some libraries read their
# own version at import time (pymatting, behind Remove BG, fails without it), and the
# settings window shows FileX's.
datas += copy_metadata("filex", recursive=True)

# The background-removal model ships with the app, so Remove BG works offline from the
# first run. rembg says where it keeps the model (the folder moved between versions) and
# fetches it if it is missing. In the app it sits flat in models\, where FileX points
# rembg through U2NET_HOME, which old and new rembg versions both read.
from rembg.sessions.u2net import U2netSession

model = Path(U2netSession.download_models())
datas.append((str(model), "models"))

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "FileX"),
            StringStruct("FileDescription", "FileX - Ctrl-drag a file to convert, compress and edit it"),
            StringStruct("FileVersion", VERSION),
            StringStruct("InternalName", "FileX"),
            StringStruct("OriginalFilename", "FileX.exe"),
            StringStruct("ProductName", "FileX"),
            StringStruct("ProductVersion", VERSION),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

a = Analysis(
    [str(HERE / "filex_gui.py")],
    pathex=[str(ROOT / "src")],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FileX",
    icon=str(GUI / "assets" / "filex.ico"),
    version=version_info,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="FileX", upx=False)
