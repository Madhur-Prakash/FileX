"""Running headers, footers and page numbers for PDF to DOCX conversion.

To pdf2docx, a running header or page number is just more text on the page, so it lands
in the document body as stray paragraphs, and a page number centred under the column
gutter stops two-column pages from being recognised at all. Here they are found by
repetition across pages, removed from a working copy of the PDF before conversion, and
written back into the DOCX as real Word headers and footers, with live PAGE and NUMPAGES
fields in place of the printed numbers.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field

import pymupdf
from docx.enum.text import WD_PARAGRAPH_ALIGNMENT, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

# Running heads are looked for in this share of the page height at the top and bottom.
_ZONE = 0.12
# A line is running if it recurs, at the same height, on at least this share of pages.
_MIN_PAGE_SHARE = 0.3
_Y_TOLERANCE = 3.0
# Thin horizontal drawings at least this share of the page wide are header/footer rules.
_RULE_MIN_WIDTH = 0.3
_RULE_MAX_HEIGHT = 2.0
_NUMBER = re.compile(r"\d+")
# Markers standing in for page-number fields inside header/footer text.
_PAGE, _NUMPAGES = "\x00PAGE\x00", "\x00NUMPAGES\x00"
_FIELD = re.compile(f"({re.escape(_PAGE)}|{re.escape(_NUMPAGES)})")


@dataclass(slots=True)
class _Run:
    text: str
    font: str
    size: float
    bold: bool
    italic: bool
    color: int


@dataclass(slots=True)
class _Segment:
    """One PDF text line of a header or footer; a row may hold several side by side."""

    x0: float
    x1: float
    y0: float
    y1: float
    key: str
    runs: list[_Run]


@dataclass(slots=True)
class _Band:
    """A page's header or footer: rows of segments plus an optional rule."""

    rows: list[list[_Segment]]
    top: float
    bottom: float
    rule: float = 0.0  # rule thickness in points, 0 for none

    @property
    def key(self) -> tuple[str, ...]:
        return tuple(segment.key for row in self.rows for segment in row)


@dataclass(slots=True)
class _Slot:
    """Header or footer content per kind of page; ``None`` means nothing to write."""

    default: _Band | None = None
    even: _Band | None = None
    first: _Band | None = None
    first_differs: bool = False


@dataclass(slots=True)
class RunningHeads:
    header: _Slot = field(default_factory=_Slot)
    footer: _Slot = field(default_factory=_Slot)
    first_page_number: int = 1


def strip_running_heads(doc: pymupdf.Document) -> RunningHeads | None:
    """Find running headers/footers, remove them from ``doc`` and describe them.

    Returns ``None`` when the document has none, leaving ``doc`` untouched.
    """
    if len(doc) < 2:
        return None

    pages = [_text_lines(page) for page in doc]
    heads = RunningHeads()
    header_bands = _find_bands(doc, pages, top=True)
    footer_bands = _find_bands(doc, pages, top=False)
    if not any(header_bands) and not any(footer_bands):
        return None

    heads.header = _choose_slot(header_bands)
    heads.footer = _choose_slot(footer_bands)
    heads.first_page_number = _resolve_numbers(
        [*enumerate(header_bands), *enumerate(footer_bands)], len(doc))

    for page, header, footer in zip(doc, header_bands, footer_bands):
        for band in (header, footer):
            if band is not None:
                rect = pymupdf.Rect(0, band.top - 1, page.rect.width, band.bottom + 1)
                page.add_redact_annot(rect, fill=False)
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
        )
    return heads


def write_running_heads(document, heads: RunningHeads) -> None:
    """Add the headers and footers found by ``strip_running_heads`` to a DOCX."""
    sections = document.sections
    first = sections[0]

    if heads.header.even is not None or heads.footer.even is not None:
        document.settings.odd_and_even_pages_header_footer = True
    if heads.header.first_differs or heads.footer.first_differs:
        first.different_first_page_header_footer = True

    for slot, parts in (
        (heads.header, (first.header, first.even_page_header, first.first_page_header)),
        (heads.footer, (first.footer, first.even_page_footer, first.first_page_footer)),
    ):
        default, even, first_page = parts
        _write_band(default, slot.default, first)
        if document.settings.odd_and_even_pages_header_footer:
            _write_band(even, slot.even or slot.default, first)
        if first.different_first_page_header_footer:
            _write_band(first_page, slot.first if slot.first_differs else slot.default, first)

    header_top = _top_of(heads.header)
    footer_bottom = _bottom_of(heads.footer)
    for section in sections:
        if header_top is not None:
            section.header_distance = Pt(header_top)
        if footer_bottom is not None:
            section.footer_distance = Pt(section.page_height.pt - footer_bottom)
    if heads.first_page_number != 1:
        page_numbering = OxmlElement("w:pgNumType")
        page_numbering.set(qn("w:start"), str(heads.first_page_number))
        first._sectPr.append(page_numbering)


# --- detection ---------------------------------------------------------------------


def _text_lines(page: pymupdf.Page) -> list[_Segment]:
    segments = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [span for span in line["spans"] if span["text"]]
            text = "".join(span["text"] for span in spans).strip()
            if not text:
                continue
            x0, y0, x1, y1 = line["bbox"]
            runs = [
                _Run(
                    text=span["text"],
                    font=span["font"],
                    size=span["size"],
                    bold=bool(span["flags"] & pymupdf.TEXT_FONT_BOLD) or "bold" in span["font"].lower(),
                    italic=bool(span["flags"] & pymupdf.TEXT_FONT_ITALIC)
                    or any(style in span["font"].lower() for style in ("italic", "oblique")),
                    color=span["color"],
                )
                for span in spans
            ]
            segments.append(_Segment(x0, x1, y0, y1, _NUMBER.sub("#", text), runs))
    return segments


def _find_bands(doc: pymupdf.Document, pages: list[list[_Segment]], *, top: bool) -> list[_Band | None]:
    """Each page's running header (``top``) or footer, or ``None`` where it has none."""
    zone_lines = []
    for page, lines in zip(doc, pages):
        limit = page.rect.height * _ZONE
        zone_lines.append([
            line for line in lines
            if (line.y1 <= limit if top else line.y0 >= page.rect.height - limit)
        ])

    # Lines whose text (numbers aside) recurs at a steady height on enough pages.
    positions: dict[str, list[float]] = {}
    for lines in zone_lines:
        for line in lines:
            positions.setdefault(line.key, []).append(line.y0)
    needed = max(2, math.ceil(_MIN_PAGE_SHARE * len(pages)))
    running = set()
    for key, ys in positions.items():
        middle = statistics.median(ys)
        if sum(abs(y - middle) <= _Y_TOLERANCE for y in ys) >= needed:
            running.add((key, middle))

    bands: list[_Band | None] = []
    for page, lines, page_lines in zip(doc, zone_lines, pages):
        heads = [line for line in lines
                 if any(line.key == key and abs(line.y0 - y) <= _Y_TOLERANCE for key, y in running)]
        # Recurring is not enough ("[12]" reference labels can share a baseline on several
        # pages): a running line must also stand clear of all the body text.
        while True:
            ids = {id(line) for line in heads}
            body = [line for line in page_lines if id(line) not in ids]
            clear = [line for line in heads if _clear_of(line, body, top=top)]
            if len(clear) == len(heads):
                break
            heads = clear
        bands.append(_band(page, heads, body, top=top))
    return bands


def _clear_of(line: _Segment, body: list[_Segment], *, top: bool) -> bool:
    """Whether ``line`` sits beyond all body text (above it for a header), a gap apart."""
    gap = 0.8 * (line.y1 - line.y0)
    if top:
        return all(other.y0 - line.y1 >= gap for other in body)
    return all(line.y0 - other.y1 >= gap for other in body)


def _band(page: pymupdf.Page, heads: list[_Segment], body: list[_Segment], *, top: bool) -> _Band | None:
    """Turn a page's running lines into a band."""
    if not heads:
        return None
    band_top = min(line.y0 for line in heads)
    band_bottom = max(line.y1 for line in heads)
    if top:
        edge = min((line.y0 for line in body), default=page.rect.height)
    else:
        edge = max((line.y1 for line in body), default=0.0)

    # A rule between the band and the body: under a header, over a footer.
    rule = 0.0
    for drawing in page.get_drawings():
        r = drawing["rect"]
        if r.height > _RULE_MAX_HEIGHT or r.width < _RULE_MIN_WIDTH * page.rect.width:
            continue
        if (band_bottom - 1 <= r.y0 and r.y1 < edge) if top else (edge < r.y0 and r.y1 <= band_top + 1):
            rule = max(drawing.get("width") or r.height or 0.5, 0.25)
            band_top, band_bottom = min(band_top, r.y0), max(band_bottom, r.y1)

    rows: list[list[_Segment]] = []
    for line in sorted(heads, key=lambda line: (line.y0, line.x0)):
        if rows and line.y0 < rows[-1][0].y1 - 1:
            rows[-1].append(line)
        else:
            rows.append([line])
    return _Band(rows=rows, top=band_top, bottom=band_bottom, rule=rule)


def _choose_slot(bands: list[_Band | None]) -> _Slot:
    """Pick default, even-page and first-page content from each page's band."""
    later = list(enumerate(bands))[1:]
    if not any(band for _, band in later):
        return _Slot()

    def most_common(pairs):
        counts = Counter(band.key for _, band in pairs if band is not None)
        if not counts:
            return None
        key = counts.most_common(1)[0][0]
        return next(band for _, band in pairs if band is not None and band.key == key)

    # Index 0 is page 1, so odd indexes are even-numbered pages.
    odd = most_common([(i, band) for i, band in later if i % 2 == 0])
    even = most_common([(i, band) for i, band in later if i % 2 == 1])
    if odd is None or even is None or odd.key == even.key:
        slot = _Slot(default=most_common(later))
    else:
        slot = _Slot(default=odd, even=even)

    first = bands[0]
    if first is None or first.key != slot.default.key:
        slot.first, slot.first_differs = first, True
    return slot


def _resolve_numbers(bands: list[tuple[int, _Band | None]], page_count: int) -> int:
    """Swap printed page numbers for field markers; return the first page's number.

    ``bands`` pairs each band with its zero-based page index. A number counts as the page
    number when it rises by one per page on every page that shows it, and as the page
    count when it equals the number of pages throughout.
    """
    by_key: dict[str, list[tuple[int, _Segment]]] = {}
    for page, band in bands:
        if band is None:
            continue
        for row in band.rows:
            for segment in row:
                by_key.setdefault(segment.key, []).append((page, segment))

    first_number = 1
    for occurrences in by_key.values():
        numbers = [[int(n) for n in _NUMBER.findall("".join(r.text for r in s.runs))] for _, s in occurrences]
        if not numbers[0] or any(len(found) != len(numbers[0]) for found in numbers):
            continue
        kinds = []
        for position in range(len(numbers[0])):
            values = [found[position] for found in numbers]
            offsets = {value - page for value, (page, _) in zip(values, occurrences)}
            if len(occurrences) > 1 and len(offsets) == 1:
                kinds.append(_PAGE)
                first_number = offsets.pop()
            elif len(occurrences) > 1 and set(values) == {page_count}:
                kinds.append(_NUMPAGES)
            else:
                kinds.append(None)
        for _, segment in occurrences:
            _mark_numbers(segment, kinds)
    return first_number


def _mark_numbers(segment: _Segment, kinds: list[str | None]) -> None:
    position = 0

    def replace(match: re.Match) -> str:
        nonlocal position
        kind = kinds[position] if position < len(kinds) else None
        position += 1
        return kind or match.group()

    for run in segment.runs:
        run.text = _NUMBER.sub(replace, run.text)


def _top_of(slot: _Slot) -> float | None:
    bands = [band for band in (slot.default, slot.even, slot.first) if band is not None]
    return min((band.top for band in bands), default=None)


def _bottom_of(slot: _Slot) -> float | None:
    bands = [band for band in (slot.default, slot.even, slot.first) if band is not None]
    return max((band.bottom for band in bands), default=None)


# --- writing -------------------------------------------------------------------------


def _write_band(part, band: _Band | None, section) -> None:
    part.is_linked_to_previous = False
    if band is None:
        return
    paragraphs = []
    for index, row in enumerate(band.rows):
        paragraph = part.paragraphs[0] if index == 0 else part.add_paragraph()
        _write_row(paragraph, row, section)
        paragraphs.append(paragraph)
    if band.rule:
        header = part._element.tag == qn("w:hdr")
        _add_border(paragraphs[-1] if header else paragraphs[0], "bottom" if header else "top", band.rule)


def _write_row(paragraph, row: list[_Segment], section) -> None:
    fmt = paragraph.paragraph_format
    fmt.space_before = fmt.space_after = Pt(0)
    # The Header/Footer styles bring their own centre and right tab stops for Letter
    # paper; clear them so text lands on the stops set from the PDF.
    for stop in paragraph.style.paragraph_format.tab_stops:
        fmt.tab_stops.add_tab_stop(stop.position, WD_TAB_ALIGNMENT.CLEAR)
    page_width = section.page_width.pt
    left = section.left_margin.pt
    width = page_width - left - section.right_margin.pt
    if len(row) == 1:
        segment = row[0]
        centre = (segment.x0 + segment.x1) / 2
        if abs(centre - page_width / 2) <= 0.08 * page_width:
            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        elif segment.x0 > page_width / 2:
            paragraph.alignment = WD_PARAGRAPH_ALIGNMENT.RIGHT
        _write_runs(paragraph, segment.runs)
        return

    for index, segment in enumerate(sorted(row, key=lambda s: s.x0)):
        centre = (segment.x0 + segment.x1) / 2
        if segment.x1 >= left + width - 0.05 * page_width:
            stop = (WD_TAB_ALIGNMENT.RIGHT, width)
        elif abs(centre - page_width / 2) <= 0.08 * page_width:
            stop = (WD_TAB_ALIGNMENT.CENTER, width / 2)
        elif index == 0 and segment.x0 - left < 0.05 * page_width:
            stop = None
        else:
            stop = (WD_TAB_ALIGNMENT.LEFT, max(segment.x0 - left, 0.0))
        if stop is not None:
            fmt.tab_stops.add_tab_stop(Pt(stop[1]), stop[0])
            paragraph.add_run("\t")
        _write_runs(paragraph, segment.runs)


def _write_runs(paragraph, runs: list[_Run]) -> None:
    for run in runs:
        for piece in _FIELD.split(run.text):
            if not piece:
                continue
            if piece in (_PAGE, _NUMPAGES):
                field = OxmlElement("w:fldSimple")
                field.set(qn("w:instr"), "PAGE" if piece == _PAGE else "NUMPAGES")
                placeholder = paragraph.add_run("1")
                _style(placeholder, run)
                field.append(placeholder._r)
                paragraph._p.append(field)
            else:
                _style(paragraph.add_run(piece), run)


def _style(docx_run, run: _Run) -> None:
    font = docx_run.font
    font.name = _font_family(run.font)
    font.size = Pt(round(run.size * 2) / 2)
    font.bold = run.bold
    font.italic = run.italic
    if run.color:
        font.color.rgb = RGBColor.from_string(f"{run.color:06X}")


def _font_family(postscript_name: str) -> str:
    """'TimesNewRomanPS-ItalicMT' -> 'Times New Roman', 'Arial-BoldMT' -> 'Arial'."""
    name = postscript_name.split("+")[-1]
    name = re.split(r"[-,]", name)[0]
    name = re.sub(r"(PSMT|PS|MT)$", "", name)
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name) or postscript_name


def _add_border(paragraph, side: str, thickness: float) -> None:
    borders = OxmlElement("w:pBdr")
    edge = OxmlElement(f"w:{side}")
    edge.set(qn("w:val"), "single")
    edge.set(qn("w:sz"), str(max(2, round(thickness * 8))))  # eighths of a point
    edge.set(qn("w:space"), "1")
    edge.set(qn("w:color"), "auto")
    borders.append(edge)
    paragraph._p.get_or_add_pPr().append(borders)
