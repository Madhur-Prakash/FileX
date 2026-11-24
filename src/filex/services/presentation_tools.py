"""PowerPoint presentations (.pptx, .ppt and their relatives) to PDF and to slide images.

A deck is turned into a PDF by Microsoft PowerPoint when it is installed (Windows, through
COM automation), and by LibreOffice otherwise. Slide images are rendered from that PDF, so
they look exactly like the PDF does.

Both programs write somewhere FileX chooses: a scratch folder of its own. The result is
moved into place only when it is complete, so a failed conversion leaves nothing behind,
and a file that happens to share the deck's name is never overwritten.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

from ..exceptions import ConvertXError, UnsupportedFormatError
from ..utils import NO_WINDOW, ensure_parent

# PowerPoint's own formats, its slide shows, and OpenDocument presentations.
PRESENTATION_EXTS = {".pptx", ".ppt", ".pptm", ".ppsx", ".pps", ".ppsm", ".potx", ".pot", ".odp"}
IMAGE_FORMATS = {".png", ".jpg", ".jpeg"}
DEFAULT_DPI = 150

_PP_SAVE_AS_PDF = 32  # PowerPoint's ppSaveAsPDF
_LIBREOFFICE_TIMEOUT = 600  # seconds: a very large deck takes a while, a hung one never ends


def check_source(source: Path) -> None:
    if source.suffix.lower() not in PRESENTATION_EXTS:
        raise UnsupportedFormatError(
            f"{source.name} is not a presentation - use "
            + ", ".join(sorted(ext.lstrip(".").upper() for ext in PRESENTATION_EXTS)))
    if not source.is_file():
        raise ConvertXError(f"File not found: {source}")


@contextmanager
def _scratch() -> Iterator[Path]:
    folder = Path(tempfile.mkdtemp(prefix="filex-slides-"))
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _deliver(produced: Path, target: Path) -> None:
    """Move a finished file into place, never leaving a half-written one under its name."""
    ensure_parent(target)
    part = target.with_name(target.name + ".part")
    try:
        shutil.move(str(produced), str(part))
        os.replace(part, target)
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise ConvertXError(f"Couldn't save {target.name}: {exc.strerror or exc}") from exc


# --- the two converters ----------------------------------------------------------------


def _with_powerpoint(source: Path, pdf: Path) -> None:
    """Microsoft PowerPoint, through COM. Raises if it isn't installed or can't open the deck."""
    import win32com.client  # type: ignore[import-not-found]

    try:
        app = win32com.client.GetActiveObject("PowerPoint.Application")
        started = False
    except Exception:
        # PowerPoint refuses to hide its own window, so it isn't asked to; the deck itself
        # opens without one (WithWindow), and read-only, so the original is never touched.
        app = win32com.client.Dispatch("PowerPoint.Application")
        started = True
    deck = app.Presentations.Open(str(source.resolve()), ReadOnly=True, Untitled=False, WithWindow=False)
    try:
        deck.SaveAs(str(pdf.resolve()), _PP_SAVE_AS_PDF)
    finally:
        deck.Close()
        # Only quit a PowerPoint FileX started, and only if nothing else was opened in it since.
        if started and app.Presentations.Count == 0:
            app.Quit()


def _with_libreoffice(source: Path, folder: Path) -> Path:
    """LibreOffice, headless. Returns the PDF it wrote into ``folder``."""
    from .libreoffice_tools import find_soffice

    try:
        soffice = find_soffice()
    except FileNotFoundError as exc:
        raise ConvertXError(str(exc)) from exc
    # A profile of its own, so this works even while LibreOffice is open on the desktop
    # (a second instance sharing the user's profile hands the job over and exits at once).
    profile = (folder / "profile").resolve().as_uri()
    command = [soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore",
               "--convert-to", "pdf", "--outdir", str(folder), str(source.resolve())]
    try:
        result = subprocess.run(command, capture_output=True, text=True, errors="replace",
                                timeout=_LIBREOFFICE_TIMEOUT, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired as exc:
        raise ConvertXError(f"LibreOffice took more than {_LIBREOFFICE_TIMEOUT // 60} minutes on "
                            f"{source.name} and was stopped") from exc
    except OSError as exc:
        raise ConvertXError(f"LibreOffice couldn't be started: {exc}") from exc
    produced = folder / f"{source.stem}.pdf"
    if result.returncode != 0 or not produced.exists():
        detail = (result.stderr or result.stdout or "").strip()[-600:]
        raise ConvertXError(f"LibreOffice couldn't convert {source.name}"
                            + (f":\n{detail}" if detail else ". The file may be damaged or password-protected."))
    return produced


def _powerpoint_available() -> bool:
    if sys.platform != "win32":
        return False
    import importlib.util
    import winreg

    if importlib.util.find_spec("win32com") is None:  # pywin32, from the gui extra
        return False
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "PowerPoint.Application"))
    except OSError:
        return False
    return True


def available() -> bool:
    """Whether this computer can convert presentations: PowerPoint or LibreOffice."""
    if _powerpoint_available():
        return True
    from .libreoffice_tools import resolve_libreoffice_path

    return resolve_libreoffice_path() is not None


# --- what FileX calls -----------------------------------------------------------------


def presentation_to_pdf(source: Path, target: Path) -> None:
    """A deck as a PDF, one page per slide. Hidden slides are left out, as in a slide show."""
    check_source(source)
    if target.suffix.lower() != ".pdf":
        raise UnsupportedFormatError(f"The output must be a .pdf file, not {target.suffix or 'a name without an extension'}")
    with _scratch() as folder:
        pdf = folder / "slides.pdf"
        powerpoint_error: Exception | None = None
        if _powerpoint_available():
            try:
                _with_powerpoint(source, pdf)
            except Exception as exc:  # PowerPoint can't open it: LibreOffice may still
                powerpoint_error = exc
                pdf.unlink(missing_ok=True)
        if not pdf.exists():
            try:
                pdf = _with_libreoffice(source, folder)
            except ConvertXError as exc:
                if powerpoint_error is None:
                    raise
                raise ConvertXError(f"PowerPoint couldn't convert {source.name} ({_com_message(powerpoint_error)}), "
                                    f"and neither could LibreOffice: {exc}") from exc
        _deliver(pdf, target)


def _com_message(exc: Exception) -> str:
    """The readable part of a COM error, which arrives as a nested tuple."""
    details = getattr(exc, "excepinfo", None) or (exc.args[2] if len(getattr(exc, "args", ())) > 2 else None)
    if isinstance(details, tuple) and len(details) > 2 and details[2]:
        return str(details[2]).strip()
    return str(exc).strip() or exc.__class__.__name__


def presentation_to_images(
    source: Path,
    folder: Path,
    suffix: str = ".png",
    dpi: int = DEFAULT_DPI,
    name: Callable[[int], str] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[Path]:
    """Every slide as an image in ``folder``; ``name(i)`` gives each file's stem (slide i,
    counting from 0). Returns the files, in slide order."""
    suffix = suffix.lower()
    if suffix not in IMAGE_FORMATS:
        raise UnsupportedFormatError(f"Slides can be saved as PNG or JPG, not {suffix.lstrip('.').upper() or 'that'}")
    if not 36 <= dpi <= 600:
        raise ConvertXError("The resolution is out of range: use 36 to 600 dpi")
    from .pdf_edit import pages_to_images

    with _scratch() as scratch:
        pdf = scratch / "slides.pdf"
        if on_progress:
            on_progress(0, 1)
        presentation_to_pdf(source, pdf)
        folder.mkdir(parents=True, exist_ok=True)

        def step(done: int, total: int) -> None:
            if on_progress:
                on_progress(done, total)

        return pages_to_images(pdf, folder, ".jpg" if suffix == ".jpeg" else suffix, dpi=dpi, on_progress=step,
                               name=name or (lambda index: f"{source.stem}_slide_{index + 1:03d}"))
