"""Edit the text of a PDF where it stands, in its own font.

A PDF has no paragraphs to retype: it has runs of text, each drawn in one font, size and
colour at one spot. Editing one here means:

1. **Taking the old run out.** A redaction is laid over the middle band of the run's
   characters and applied to text only, so the images, lines and fills around and under it
   stay exactly as they were. Every other run on the page is then checked: if any of them
   lost text, the edit is refused rather than damaging the page.
2. **Writing the new text** at the same baseline, size and colour, in the best font there is:
   - the PDF's **own embedded font**, when it holds every character typed (a subset only
     holds the characters the document used, so a fix needing a new letter may not fit);
   - otherwise **the same font installed on this computer**, found by name;
   - otherwise the **closest standard font**: sans, serif or mono, bold or italic as the
     original was.

The result is always a new file: the original is never changed. Everything here works on
PyMuPDF documents, so the desktop app can preview an edit on a copy of the page before it
is saved.
"""

from __future__ import annotations

import functools
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import pymupdf

from ..exceptions import ConvertXError
from ..utils import ensure_parent

LEFT, RIGHT, CENTRE = "left", "right", "centre"

# Amounts and other numbers, which usually sit in right-aligned columns.
_NUMBER = re.compile(r"^[\s$€£¥₹+\-(]*[\d.,\s]+[)%]?\s*$")


def default_align(text: str) -> str:
    """Which edge an edit keeps unless told otherwise: the right for a number, so a longer
    amount still lines up in its column; the left for everything else."""
    return RIGHT if _NUMBER.match(text) else LEFT


# PyMuPDF's span flags.
_ITALIC, _SERIF, _MONO, _BOLD = 2, 4, 8, 16
_SUBSET = re.compile(r"^[A-Z]{6}\+")


# --- reading ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TextRun:
    """One run of text on a page: the same font, size and colour all the way along."""

    page: int
    index: int                          # its place among the page's runs, in reading order
    text: str
    bbox: tuple[float, float, float, float]
    origin: tuple[float, float]         # where the baseline starts
    size: float
    color: tuple[float, float, float]   # 0..1
    font: str                           # the font's name, without a subset tag
    bold: bool
    italic: bool
    serif: bool
    mono: bool
    embedded: bool                      # whether the PDF carries the font itself
    subset: bool                        # ... and only the characters the document used
    font_xrefs: tuple[int, ...]         # the PDF's copies of the font (a writer may embed several)

    @property
    def font_label(self) -> str:
        """``Embedded subset of HelveticaNeue-Bold``, as the side panel shows it."""
        if not self.embedded:
            return f"{self.font} (not embedded)"
        return f"Embedded {'subset of ' if self.subset else ''}{self.font}"

    @property
    def hex_color(self) -> str:
        return "#" + "".join(f"{round(channel * 255):02X}" for channel in self.color)


@dataclass(slots=True)
class Edit:
    """New text for one run; what's left as None stays as the run had it."""

    page: int
    index: int
    text: str
    size: float | None = None
    color: tuple[float, float, float] | None = None
    bold: bool | None = None
    italic: bool | None = None
    align: str = LEFT          # which edge of the old run the new text keeps

    def to_dict(self) -> dict:
        return {"page": self.page, "index": self.index, "text": self.text, "size": self.size,
                "color": list(self.color) if self.color else None, "bold": self.bold, "italic": self.italic,
                "align": self.align}

    @classmethod
    def from_dict(cls, data: dict) -> "Edit":
        color = data.get("color")
        return cls(int(data["page"]), int(data["index"]), str(data["text"]), data.get("size"),
                   tuple(color) if color else None, data.get("bold"), data.get("italic"), data.get("align") or LEFT)


def _color(value: int) -> tuple[float, float, float]:
    return ((value >> 16 & 255) / 255, (value >> 8 & 255) / 255, (value & 255) / 255)


def _fonts_on(page: pymupdf.Page) -> dict[str, tuple[tuple[int, ...], bool, bool]]:
    """``font name -> (xrefs, embedded, subset)`` for the fonts the page uses. Word, for one,
    embeds a separate subset of the same font for different parts of a page."""
    fonts: dict[str, tuple[tuple[int, ...], bool, bool]] = {}
    for xref, ext, _kind, basefont, *_rest in page.get_fonts(full=True):
        subset = bool(_SUBSET.match(basefont or ""))
        name = _SUBSET.sub("", basefont or "")
        if not name:
            continue
        xrefs, embedded, was_subset = fonts.get(name, ((), False, False))
        fonts[name] = (xrefs + (xref,), embedded or ext not in ("n/a", ""), was_subset or subset)
    return fonts


def read_runs(doc: pymupdf.Document, page_number: int) -> list[TextRun]:
    """Every run of text on a page, in reading order. Runs of spaces alone are left out."""
    page = doc[page_number]
    fonts = _fonts_on(page)
    runs: list[TextRun] = []
    data = page.get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_PRESERVE_LIGATURES)
    for block in data["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            for span in line["spans"]:
                text = span["text"]
                if not text.strip():
                    continue
                name = _SUBSET.sub("", span["font"])
                xrefs, embedded, subset = fonts.get(name) or next(
                    (info for font, info in fonts.items() if font.replace(" ", "") == name.replace(" ", "")),
                    ((), False, False))
                flags = span["flags"]
                runs.append(TextRun(
                    page=page_number, index=len(runs), text=text, bbox=tuple(span["bbox"]),
                    origin=tuple(span["origin"]), size=round(span["size"], 2), color=_color(span["color"]),
                    font=name, bold=bool(flags & _BOLD) or "bold" in name.lower(),
                    italic=bool(flags & _ITALIC) or any(w in name.lower() for w in ("italic", "oblique")),
                    serif=bool(flags & _SERIF), mono=bool(flags & _MONO),
                    embedded=embedded, subset=subset, font_xrefs=xrefs))
    return runs


# --- choosing a font for the new text --------------------------------------------------


@dataclass(slots=True)
class FontChoice:
    font: pymupdf.Font
    label: str
    same: bool          # the PDF's own font, or the same font from this computer
    note: str = ""      # why another font was needed, for the side panel and messages


def _normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("mt", "").replace("psmt", ""))


def _font_dirs() -> list[Path]:
    if sys.platform == "win32":
        dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
        return dirs
    if sys.platform == "darwin":
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library" / "Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), Path.home() / ".local/share/fonts",
            Path.home() / ".fonts"]


@functools.cache
def _system_fonts() -> dict[str, Path]:
    """``normalised name -> font file`` for the fonts installed on this computer, by file
    name and by the name inside the font. Read once: it takes a moment."""
    found: dict[str, Path] = {}
    for folder in _font_dirs():
        try:
            files = [p for p in folder.rglob("*") if p.suffix.lower() in (".ttf", ".otf", ".ttc")]
        except OSError:
            continue
        for path in files:
            found.setdefault(_normalise(path.stem), path)
            try:
                inner = pymupdf.Font(fontfile=str(path)).name
            except Exception:
                continue
            found.setdefault(_normalise(inner), path)
    return found


# Fonts PDFs name that most computers have under another name.
_ALIASES = {
    "helvetica": "arial", "helveticaneue": "arial", "arialmt": "arial", "timesroman": "timesnewroman",
    "times": "timesnewroman", "courier": "couriernew", "calibri": "calibri", "cambria": "cambria",
}


def _style_suffix(bold: bool, italic: bool) -> list[str]:
    if bold and italic:
        return ["bolditalic", "bi", "boldoblique", "z"]
    if bold:
        return ["bold", "bd", "b"]
    if italic:
        return ["italic", "i", "oblique"]
    return ["", "regular", "roman", "book"]


def _family(name: str) -> str:
    """``HelveticaNeue-BoldItalic`` -> ``helveticaneue``."""
    base = re.split(r"[-,]", name)[0]
    base = re.sub(r"(Bold|Italic|Oblique|Regular|Light|Medium|Semibold|Black)+$", "", base)
    return _normalise(base)


def _system_font(name: str, bold: bool, italic: bool) -> Path | None:
    fonts = _system_fonts()
    family = _family(name)
    candidates = [family] + ([_ALIASES[family]] if family in _ALIASES else [])
    for base in candidates:
        for suffix in _style_suffix(bold, italic):
            path = fonts.get(base + suffix)
            if path is not None:
                return path
    return None


def _covers(font: pymupdf.Font, text: str) -> bool:
    try:
        return all(char.isspace() or font.has_glyph(ord(char)) for char in text)
    except Exception:  # the standard fonts can't even be asked about characters outside Latin-1
        return False


def _embedded_fonts(doc: pymupdf.Document, run: TextRun) -> list[pymupdf.Font]:
    """The PDF's own copies of ``run``'s font that can be trusted to write new text: a copy's
    character map must find every character the run already shows. A subset with a private
    encoding fails that (it would write the wrong letters), as does another part's subset."""
    fonts = []
    for xref in run.font_xrefs if run.embedded else ():
        try:
            _name, ext, _kind, buffer = doc.extract_font(xref)
            if not buffer or ext not in ("ttf", "otf", "cff", "pfa", "pfb"):
                continue
            font = pymupdf.Font(fontbuffer=buffer)
        except Exception:
            continue
        if _covers(font, run.text):
            fonts.append(font)
    return fonts


_STANDARD = {  # PDF's standard fonts, by family and (bold, italic)
    "sans": {(False, False): "helv", (True, False): "hebo", (False, True): "heit", (True, True): "hebi"},
    "serif": {(False, False): "tiro", (True, False): "tibo", (False, True): "tiit", (True, True): "tibi"},
    "mono": {(False, False): "cour", (True, False): "cobo", (False, True): "coit", (True, True): "cobi"},
}


def _standard_font(serif: bool, mono: bool, bold: bool, italic: bool) -> pymupdf.Font:
    family = "mono" if mono else ("serif" if serif else "sans")
    return pymupdf.Font(_STANDARD[family][(bold, italic)])


def choose_font(doc: pymupdf.Document, run: TextRun, text: str, bold: bool | None = None,
                italic: bool | None = None) -> FontChoice:
    """The font new text for ``run`` is written in; see the module's docstring for the order."""
    bold = run.bold if bold is None else bold
    italic = run.italic if italic is None else italic
    restyled = (bold, italic) != (run.bold, run.italic)
    missing: list[str] = []  # characters the PDF's own font lacks, when that is why it isn't used

    if not restyled:
        own = _embedded_fonts(doc, run)
        for font in own:
            if _covers(font, text):
                return FontChoice(font, run.font_label, True)
        if own:
            missing = sorted({c for c in text if not c.isspace() and not any(f.has_glyph(ord(c)) for f in own)})
    installed = _system_font(run.font, bold, italic)
    if installed is not None:
        font = pymupdf.Font(fontfile=str(installed))
        if _covers(font, text):
            # The same typeface from this computer: it looks the same, so it only needs a note
            # when the PDF's copy was usable but lacked a character just typed.
            why = f"the PDF's copy of {run.font} has no {_quote(missing)}" if missing else ""
            return FontChoice(font, f"{font.name} (from this computer)", True, why)
    standard = _standard_font(run.serif or "times" in run.font.lower(), run.mono or "courier" in run.font.lower(),
                              bold, italic)
    if _covers(standard, text):
        return FontChoice(standard, standard.name, False,
                          f"{run.font} isn't available for these characters, so the closest standard font is used")
    for fallback in ("arial", "segoeui", "dejavusans", "notosans", "liberationsans"):
        path = _system_fonts().get(fallback + ("bold" if bold else "")) or _system_fonts().get(fallback)
        if path is not None:
            font = pymupdf.Font(fontfile=str(path))
            if _covers(font, text):
                return FontChoice(font, f"{font.name} (from this computer)", False,
                                  f"{run.font} isn't on this computer for these characters, so the closest one is used")
    raise ConvertXError(f"No font on this computer has every character of “{text}”")


def _quote(chars: list[str]) -> str:
    shown = " ".join(f"“{c}”" for c in chars[:6])
    return shown + (" and more" if len(chars) > 6 else "") if chars else "these characters"


# --- writing ---------------------------------------------------------------------------


def _band(run: TextRun) -> pymupdf.Rect:
    """The strip a run's own characters all cross, and characters on the lines above and
    below don't: from just under the baseline to around the x-height. A redaction removes
    every character it touches, so it must be no bigger than this."""
    x0, _y0, x1, _y1 = run.bbox
    baseline = run.origin[1]
    return pymupdf.Rect(x0 + 0.4, baseline - run.size * 0.55, x1 - 0.4, baseline - run.size * 0.1)


def _layout(font: pymupdf.Font, run: TextRun, edit: Edit, size: float) -> tuple[float, float]:
    """Where the new text's baseline starts, keeping the edge of the old run that ``align``
    names: the left for most text, the right for amounts in a column."""
    width = font.text_length(edit.text, fontsize=size)
    x0, _y0, x1, _y1 = run.bbox
    if edit.align == RIGHT:
        return x1 - width, run.origin[1]
    if edit.align == CENTRE:
        return (x0 + x1) / 2 - width / 2, run.origin[1]
    return run.origin[0], run.origin[1]


def _others_intact(page: pymupdf.Page, before: list[TextRun], edited: set[int]) -> TextRun | None:
    """The first run, other than those being edited, that lost text; None when all are whole."""
    for run in before:
        if run.index in edited:
            continue
        rect = pymupdf.Rect(run.bbox) + (-1, -1, 1, 1)
        # Compared without any spacing: PDFs use no-break and other spaces that extraction
        # may give back differently.
        if "".join(run.text.split()) not in "".join(page.get_textbox(rect).split()):
            return run
    return None


def apply_to_document(doc: pymupdf.Document, edits: Iterable[Edit]) -> list[str]:
    """Make ``edits`` in ``doc`` (in memory), and return a note for each one written in
    another font than its own. Raises ConvertXError when an edit would damage other text."""
    by_page: dict[int, list[Edit]] = {}
    for edit in edits:
        by_page.setdefault(edit.page, []).append(edit)
    notes: list[str] = []
    for page_number, page_edits in sorted(by_page.items()):
        if not 0 <= page_number < len(doc):
            raise ConvertXError(f"The PDF has no page {page_number + 1}")
        page = doc[page_number]
        runs = read_runs(doc, page_number)
        planned = []
        for edit in page_edits:
            if not 0 <= edit.index < len(runs):
                raise ConvertXError(f"Page {page_number + 1} has no text run {edit.index}")
            run = runs[edit.index]
            choice = choose_font(doc, run, edit.text, edit.bold, edit.italic) if edit.text.strip() else None
            planned.append((edit, run, choice))
            page.add_redact_annot(_band(run), fill=False, cross_out=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        damaged = _others_intact(page, runs, {edit.index for edit in page_edits})
        if damaged is not None:
            raise ConvertXError(f"Editing this text would also remove “{damaged.text.strip()[:40]}” next to it on "
                                f"page {page_number + 1}, so nothing was changed.")
        writer = None
        for edit, run, choice in planned:
            if choice is None:  # the text was emptied: taking the old run out is the whole edit
                continue
            size = edit.size or run.size
            color = edit.color or run.color
            point = _layout(choice.font, run, edit, size)
            writer = pymupdf.TextWriter(page.rect, color=color)
            # Word by word, each at its exact place, with no space characters written. A font's
            # one space glyph serves both the space and the no-break space, and the text layer
            # would then copy and search as "Jonathon\xa0Smith"; a gap reads as a plain space.
            for word in re.finditer(r"\S+", edit.text):
                offset = choice.font.text_length(edit.text[:word.start()], fontsize=size)
                writer.append((point[0] + offset, point[1]), word.group(), font=choice.font, fontsize=size)
            writer.write_text(page, color=color)
            if choice.note:
                notes.append(f"Page {page_number + 1}, “{_short(edit.text)}”: written in {choice.label}, because "
                             f"{choice.note}.")
    return notes


def same_file(a: Path, b: Path) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def save_edited(source: Path, target: Path, edits: list[Edit], password: str | None = None,
                replace_original: bool = False) -> list[str]:
    """Write ``source`` with ``edits`` made, as ``target``. Returns the notes of
    :func:`apply_to_document`.

    ``target`` may be ``source`` itself only with ``replace_original``: the original is then
    overwritten by the edited version, which can't be undone. Either way the new PDF is
    written in full first and swapped into place in one step, so a failed save leaves the
    file that was there untouched."""
    if not edits:
        raise ConvertXError("There are no changes to save")
    if same_file(source, target) and not replace_original:
        raise ConvertXError(f"Saving as {target.name} would replace the original: choose another name, "
                            "or say to replace it")
    doc = open_for_editing(source, password)
    try:
        notes = apply_to_document(doc, edits)
        try:
            doc.subset_fonts()  # only the characters used, from each font added
        except Exception:
            pass
        ensure_parent(target)
        part = target.with_name(target.name + ".part")
        try:
            doc.save(part, garbage=3, deflate=True)
            os.replace(part, target)
        except PermissionError as exc:
            part.unlink(missing_ok=True)
            raise ConvertXError(f"{target.name} is open in another program, so it can't be replaced. "
                                "Close it there and save again.") from exc
        except Exception:
            part.unlink(missing_ok=True)
            raise
    finally:
        doc.close()
    return notes


def open_for_editing(source: Path, password: str | None = None) -> pymupdf.Document:
    if source.suffix.lower() != ".pdf":
        raise ConvertXError(f"{source.name} is not a PDF")
    try:
        # Read into memory, not kept open: Windows won't let a file that is open be replaced,
        # and saving over the original must be possible.
        doc = pymupdf.open(stream=Path(source).read_bytes(), filetype="pdf")
    except FileNotFoundError:
        raise ConvertXError(f"File not found: {source}") from None
    except Exception as exc:
        raise ConvertXError(f"{source.name} couldn't be opened as a PDF: {exc}") from exc
    if doc.needs_pass and not (password and doc.authenticate(password)):
        doc.close()
        raise ConvertXError(f"{source.name} is password-protected: unlock it first")
    return doc


# --- find and replace, for the command line ---------------------------------------------


@dataclass(slots=True)
class Replacement:
    find: str
    replace: str
    count: int = 0
    pages: set[int] = field(default_factory=set)


def plan_replacements(doc: pymupdf.Document, pairs: list[tuple[str, str]], page: int | None = None,
                      align: str | None = None) -> tuple[list[Edit], list[Replacement]]:
    """The edits that replace every ``find`` with its ``replace``, run by run. A match must
    lie inside one run: text split across two styles isn't found. ``align`` None keeps each
    run's natural edge (see :func:`default_align`)."""
    reports = [Replacement(find, new) for find, new in pairs]
    edits: list[Edit] = []
    pages = [page] if page is not None else range(len(doc))
    for number in pages:
        if not 0 <= number < len(doc):
            raise ConvertXError(f"The PDF has no page {number + 1} (it has {len(doc)})")
        for run in read_runs(doc, number):
            text = run.text
            for report in reports:
                if report.find and report.find in text:
                    report.count += text.count(report.find)
                    report.pages.add(number + 1)
                    text = text.replace(report.find, report.replace)
            if text != run.text:
                edits.append(Edit(number, run.index, text, align=align or default_align(run.text)))
    return edits, reports


def page_runs(source: Path, password: str | None = None) -> Iterable[TextRun]:
    """Every run in the PDF, page by page, for ``--list``."""
    doc = open_for_editing(source, password)
    try:
        for number in range(len(doc)):
            yield from read_runs(doc, number)
    finally:
        doc.close()


def _short(text: str, limit: int = 32) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
