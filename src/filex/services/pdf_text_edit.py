"""Edit the text of a PDF where it stands, in its own font.

A PDF has no paragraphs to retype: it has runs of text, each drawn in one font, size and
colour at one spot. Editing one here means:

1. **Taking the old run out.** A text-only redaction leaves images and drawings in place.
   Every other text run is checked so the edit cannot erase nearby text.
2. **Writing the replacement** at the same baseline, size and colour, using the PDF's own
   embedded font when it has every character. Otherwise FileX uses its bundled FiraGO font
   or PyMuPDF's built-in CJK font, never a font installed on the current computer.
3. **Checking the result before saving.** The text's actual output bounds are checked against
   other text, placed images and the page. The desktop editor can shrink a replacement or wrap
   it onto clear lines below; unsafe overlap or clipping is still refused. Page backgrounds and
   images already behind the original text are preserved.

Fallback fonts are embedded in the resulting PDF, so they render consistently on other
computers. The original is never changed unless replacement is explicitly requested.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import pymupdf

from ..exceptions import ConvertXError
from ..utils import ensure_parent

LEFT, RIGHT, CENTRE = "left", "right", "centre"
KEEP_LINE, SHRINK_TO_FIT, WRAP_IF_CLEAR = "keep", "shrink", "wrap"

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
    layout: str = KEEP_LINE     # keep the line, shrink to its safe width, or wrap into clear space

    def to_dict(self) -> dict:
        return {"page": self.page, "index": self.index, "text": self.text, "size": self.size,
                "color": list(self.color) if self.color else None, "bold": self.bold, "italic": self.italic,
                "align": self.align, "layout": self.layout}

    @classmethod
    def from_dict(cls, data: dict) -> "Edit":
        color = data.get("color")
        return cls(int(data["page"]), int(data["index"]), str(data["text"]), data.get("size"),
                   tuple(color) if color else None, data.get("bold"), data.get("italic"), data.get("align") or LEFT,
                   data.get("layout") or KEEP_LINE)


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
    same: bool          # the PDF's own embedded font
    note: str = ""      # why another font was needed, for the side panel and messages


def _covers(font: pymupdf.Font, text: str) -> bool:
    try:
        return all(char.isspace() or font.has_glyph(ord(char)) for char in text)
    except Exception:  # Some font backends reject unsupported code points.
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


_FIRAGO = {
    (False, False): "figo",
    (True, False): "figbo",
    (False, True): "figit",
    (True, True): "figbi",
}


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

    reason = (f"the PDF's embedded {run.font} font has no {_quote(missing)}" if missing
              else f"the PDF has no usable embedded copy of {run.font}")
    bundled = pymupdf.Font(_FIRAGO[(bold, italic)])
    if _covers(bundled, text):
        return FontChoice(bundled, f"{bundled.name} (bundled with FileX)", False,
                          f"{reason}; using FileX's bundled font")

    cjk = pymupdf.Font("cjk")
    if _covers(cjk, text):
        return FontChoice(cjk, f"{cjk.name} (bundled with PyMuPDF)", False,
                          f"{reason}; using the bundled CJK font")

    missing = sorted({char for char in text if not char.isspace() and
                      not bundled.has_glyph(ord(char)) and not cjk.has_glyph(ord(char))})
    raise ConvertXError(f"No bundled font can write {_quote(missing)} in “{text}”")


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


def _layout(font: pymupdf.Font, run: TextRun, text: str, align: str, size: float) -> tuple[float, float]:
    """Where the new text's baseline starts, keeping the edge of the old run that ``align``
    names: the left for most text, the right for amounts in a column."""
    width = font.text_length(text, fontsize=size)
    x0, _y0, x1, _y1 = run.bbox
    if align == RIGHT:
        return x1 - width, run.origin[1]
    if align == CENTRE:
        return (x0 + x1) / 2 - width / 2, run.origin[1]
    return run.origin[0], run.origin[1]


def _available_width(page: pymupdf.Page, runs: list[TextRun], run: TextRun, align: str) -> float:
    """Horizontal room before nearby text or a separate image, measured at this line."""
    original = pymupdf.Rect(run.bbox)
    anchor_left = run.origin[0]
    anchor_right = original.x1
    left, right = page.rect.x0, page.rect.x1
    center = (original.x0 + original.x1) / 2
    for other in runs:
        if other.index == run.index:
            continue
        bounds = pymupdf.Rect(other.bbox)
        if bounds.y1 <= original.y0 or bounds.y0 >= original.y1:
            continue
        if align == RIGHT and bounds.x1 <= anchor_right:
            left = max(left, bounds.x1 + 1)
        elif align == CENTRE and bounds.x1 <= center:
            left = max(left, bounds.x1 + 1)
        elif align == CENTRE and bounds.x0 >= center:
            right = min(right, bounds.x0 - 1)
        elif align == LEFT and bounds.x0 > anchor_left:
            right = min(right, bounds.x0 - 1)

    for info in page.get_image_info():
        bounds = pymupdf.Rect(info["bbox"])
        if bounds.y1 <= original.y0 or bounds.y0 >= original.y1 or _is_page_background(bounds, page.rect, original):
            continue
        if not _overlaps(bounds, original):
            if align == RIGHT and bounds.x1 <= anchor_right:
                left = max(left, bounds.x1 + 1)
            elif align == CENTRE and bounds.x1 <= center:
                left = max(left, bounds.x1 + 1)
            elif align == CENTRE and bounds.x0 >= center:
                right = min(right, bounds.x0 - 1)
            elif align == LEFT and bounds.x0 > anchor_left:
                right = min(right, bounds.x0 - 1)

    if align == RIGHT:
        return max(0, anchor_right - left)
    if align == CENTRE:
        return max(0, 2 * min(center - left, right - center))
    return max(0, right - anchor_left)


def _wrap_lines(text: str, font: pymupdf.Font, size: float, width: float) -> list[str]:
    lines: list[str] = []
    current: list[str] = []
    for word in text.split():
        candidate = " ".join((*current, word))
        if font.text_length(word, fontsize=size) > width:
            raise ConvertXError("A word is wider than the available line. Reduce its size or edit it shorter.")
        if current and font.text_length(candidate, fontsize=size) > width:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines


def _overlaps(first: pymupdf.Rect, second: pymupdf.Rect) -> bool:
    intersection = first & second
    return not intersection.is_empty and intersection.width > 0.25 and intersection.height > 0.25


def _is_page_background(image: pymupdf.Rect, page: pymupdf.Rect, run: pymupdf.Rect) -> bool:
    """Treat a page-sized image beneath the original run as a background."""
    visible = image & page
    page_area = page.width * page.height
    return page_area > 0 and visible.width * visible.height >= page_area * 0.8 and image.contains(run)


def _image_collision(
    bounds: pymupdf.Rect, original: pymupdf.Rect, image: pymupdf.Rect, page: pymupdf.Rect
) -> bool:
    if not _overlaps(bounds, image):
        return False
    if _is_page_background(image, page, original) or image.contains(bounds) or original.contains(bounds):
        return False

    added = []
    if bounds.x0 < original.x0:
        added.append(pymupdf.Rect(bounds.x0, bounds.y0, min(bounds.x1, original.x0), bounds.y1))
    if bounds.x1 > original.x1:
        added.append(pymupdf.Rect(max(bounds.x0, original.x1), bounds.y0, bounds.x1, bounds.y1))
    if bounds.y0 < original.y0:
        added.append(pymupdf.Rect(bounds.x0, bounds.y0, bounds.x1, min(bounds.y1, original.y0)))
    if bounds.y1 > original.y1:
        added.append(pymupdf.Rect(bounds.x0, max(bounds.y0, original.y1), bounds.x1, bounds.y1))
    return any(_overlaps(part, image) for part in added)


def _written_bounds(
    page: pymupdf.Page, text: str, font: pymupdf.Font, point: tuple[float, float], size: float
) -> pymupdf.Rect:
    """Find the bounds PyMuPDF actually extracted for the newly written text."""
    spans = [
        span
        for block in page.get_text("dict")["blocks"]
        if block.get("type") == 0
        for line in block["lines"]
        for span in line["spans"]
    ]
    expected = "".join(text.split())
    for span in spans:
        if ("".join(span["text"].split()) == expected and
                abs(span["origin"][0] - point[0]) < 0.5 and abs(span["origin"][1] - point[1]) < 0.5):
            return pymupdf.Rect(span["bbox"])

    boxes = []
    for word in re.finditer(r"\S+", text):
        x = point[0] + font.text_length(text[:word.start()], fontsize=size)
        match = next(
            (span for span in spans if span["text"].strip() == word.group() and
             abs(span["origin"][0] - x) < 0.5 and abs(span["origin"][1] - point[1]) < 0.5),
            None,
        )
        if match is None:
            raise ConvertXError("FileX couldn't verify the replacement's layout, so nothing was saved.")
        boxes.append(pymupdf.Rect(match["bbox"]))
    if not boxes:
        raise ConvertXError("FileX couldn't verify the replacement's layout, so nothing was saved.")
    return pymupdf.Rect(min(box.x0 for box in boxes), min(box.y0 for box in boxes),
                        max(box.x1 for box in boxes), max(box.y1 for box in boxes))


def _check_written_layout(
    page: pymupdf.Page,
    page_number: int,
    runs: list[TextRun],
    planned: list["_PlannedEdit"],
) -> None:
    edited = {item.run.index for item in planned}
    page_rect = page.rect
    image_rects = [pymupdf.Rect(info["bbox"]) for info in page.get_image_info()]
    written = []
    for item in planned:
        if item.choice is None:
            continue
        for line, point in zip(item.lines, item.points):
            bounds = _written_bounds(page, line, item.choice.font, point, item.size)
            if not page_rect.contains(bounds):
                raise ConvertXError(f"The replacement “{_short(item.edit.text)}” would run off page "
                                    f"{page_number + 1}. Shorten it or reduce its size.")
            for other in runs:
                if other.index != item.run.index and other.index not in edited and \
                        _overlaps(bounds, pymupdf.Rect(other.bbox)):
                    raise ConvertXError(f"The replacement “{_short(item.edit.text)}” would overlap "
                                        f"“{_short(other.text)}” on page {page_number + 1}. "
                                        "Shorten it or reduce its size, or wrap only when space is clear.")
            original = pymupdf.Rect(item.run.bbox)
            for image in image_rects:
                if _image_collision(bounds, original, image, page_rect):
                    raise ConvertXError(f"The replacement “{_short(item.edit.text)}” would overlap an image "
                                        f"on page {page_number + 1}. Shorten it or reduce its size.")
            written.append((item.edit, bounds))

    for index, (edit, bounds) in enumerate(written):
        for other_edit, other_bounds in written[index + 1:]:
            if _overlaps(bounds, other_bounds):
                raise ConvertXError(f"The replacements “{_short(edit.text)}” and "
                                    f"“{_short(other_edit.text)}” would overlap on page {page_number + 1}. "
                                    "Shorten them or reduce their size.")


@dataclass(slots=True)
class _PlannedEdit:
    edit: Edit
    run: TextRun
    choice: FontChoice | None
    size: float
    lines: list[str]
    points: list[tuple[float, float]]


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
    """Make ``edits`` in ``doc`` (in memory), noting font fallbacks and layout adjustments.

    Refuses edits that damage existing text or create unsafe layout.
    """
    by_page: dict[int, list[Edit]] = {}
    for edit in edits:
        by_page.setdefault(edit.page, []).append(edit)
    notes: list[str] = []
    for page_number, page_edits in sorted(by_page.items()):
        if not 0 <= page_number < len(doc):
            raise ConvertXError(f"The PDF has no page {page_number + 1}")
        page = doc[page_number]
        runs = read_runs(doc, page_number)
        planned: list[_PlannedEdit] = []
        for edit in page_edits:
            if not 0 <= edit.index < len(runs):
                raise ConvertXError(f"Page {page_number + 1} has no text run {edit.index}")
            run = runs[edit.index]
            choice = choose_font(doc, run, edit.text, edit.bold, edit.italic) if edit.text.strip() else None
            size = edit.size or run.size
            lines = [edit.text] if choice else []
            if choice and edit.layout != KEEP_LINE:
                available = _available_width(page, runs, run, edit.align)
                if edit.layout == SHRINK_TO_FIT:
                    width = choice.font.text_length(edit.text, fontsize=size)
                    fitted = size * available / width if width > 0 else size
                    if fitted < 5:
                        raise ConvertXError("This replacement needs text smaller than 5 pt to fit on one line. "
                                            "Choose “Wrap if clear” or edit it shorter.")
                    size = min(size, int(fitted * 10) / 10)
                elif edit.layout == WRAP_IF_CLEAR:
                    lines = _wrap_lines(edit.text, choice.font, size, available)
                else:
                    raise ConvertXError(f"Unknown text layout option: {edit.layout}")
            points = []
            if choice:
                for line_number, line in enumerate(lines):
                    point = _layout(choice.font, run, line, edit.align, size)
                    point = (point[0], point[1] + line_number * size * 1.3)
                    advance = choice.font.text_length(line, fontsize=size)
                    if point[0] < page.rect.x0 or point[0] + advance > page.rect.x1:
                        raise ConvertXError(f"The replacement “{_short(edit.text)}” would run off page "
                                            f"{page_number + 1}. Shorten it or reduce its size.")
                    points.append(point)
            planned.append(_PlannedEdit(edit, run, choice, size, lines, points))

        for item in planned:
            page.add_redact_annot(_band(item.run), fill=False, cross_out=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        damaged = _others_intact(page, runs, {edit.index for edit in page_edits})
        if damaged is not None:
            raise ConvertXError(f"Editing this text would also remove “{damaged.text.strip()[:40]}” next to it on "
                                f"page {page_number + 1}, so nothing was changed.")
        for item in planned:
            if item.choice is None:  # the text was emptied: taking the old run out is the whole edit
                continue
            color = item.edit.color or item.run.color
            writer = pymupdf.TextWriter(page.rect, color=color)
            # Word by word, each at its exact place, with no space characters written. A font's
            # one space glyph serves both the space and the no-break space, and the text layer
            # would then copy and search as "Jonathon\xa0Smith"; a gap reads as a plain space.
            for line, point in zip(item.lines, item.points):
                for word in re.finditer(r"\S+", line):
                    offset = item.choice.font.text_length(line[:word.start()], fontsize=item.size)
                    writer.append((point[0] + offset, point[1]), word.group(), font=item.choice.font,
                                  fontsize=item.size)
            writer.write_text(page, color=color)
            if item.choice.note:
                notes.append(f"Page {page_number + 1}, “{_short(item.edit.text)}”: written in "
                             f"{item.choice.label}, because {item.choice.note}.")
            if item.size < (item.edit.size or item.run.size):
                notes.append(f"Page {page_number + 1}, “{_short(item.edit.text)}”: reduced to "
                             f"{item.size:g} pt to fit.")
            if len(item.lines) > 1:
                notes.append(f"Page {page_number + 1}, “{_short(item.edit.text)}”: wrapped into "
                             f"{len(item.lines)} lines.")
        _check_written_layout(page, page_number, runs, planned)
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
