"""Layout fixes hooked into pdf2docx's page analysis.

Columns. pdf2docx decides row by row whether a page is in two columns, and counts a row
as single-column whenever either side's line covers less than a third of its column: the
last line of a paragraph, a short heading, a "[12]" reference label, a display equation.
On documents whose columns share a baseline grid (most papers, reports and newsletters)
that cuts pages into dozens of sections and fuses lines from the left and right columns
into one paragraph. Here the gutter is found once per page instead, and the page is laid
out in horizontal bands: rows with something crossing the gutter are full width, the
rest are two columns. Pages without a clear gutter keep pdf2docx's own detection.

Paragraphs. pdf2docx starts a new paragraph only where a line ends a sentence short of
the margin, so a heading runs into the paragraph below it and list items whose lines
fill the width run together. Its paragraphs are split further at list labels, at a
change of font size, and after a short all-bold line.

Both hook into pdf2docx internals (``RawPage.parse_section`` and
``Lines.split_vertically_by_text``); importing this module fails when those move, and
the caller then converts with pdf2docx's own behaviour.
"""

from __future__ import annotations

import re

from pdf2docx.common.Collection import Collection
from pdf2docx.layout.Column import Column
from pdf2docx.layout.Section import Section
from pdf2docx.page.RawPage import RawPage
from pdf2docx.shape.Shape import Shape
from pdf2docx.text.Char import Char
from pdf2docx.text.Line import Line
from pdf2docx.text.Lines import Lines
from pdf2docx.text.TextSpan import TextSpan

# Where the gutter is searched for, as fractions of the page's working width.
_GUTTER_RANGE = (0.3, 0.7)
# Each column must hold at least this share of the page's text, by line height, and this
# many lines spanning half the column or more (a last page may end with only a few lines
# in its right-hand column)...
_MIN_COLUMN_SHARE = 0.02
_MIN_FULL_LINES = 2
# ...and at least this share of each column's text must sit on lines spanning half the
# column or more, so that label/value forms and glossaries are not read as columns.
_MIN_FULL_LINE_SHARE = 0.25
# A strip counts as clear when no more than this share of the text crosses it beyond the
# least-crossed position: overfull lines and long URLs poke into real gutters.
_CROSS_SLACK = 0.05
# Narrowest clear strip accepted as a gutter, in points.
_MIN_GUTTER_WIDTH = 4.0
# Between clear strips, each point away from the page centre costs this many points of
# width: a gutter beats the gap between "[12]" labels and their text inside a column.
_OFF_CENTRE_COST = 0.25
# Shapes at most this tall are rules: table borders and separators.
_RULE_HEIGHT = 3.0
# Shapes taller than this share of the page are frames or backgrounds.
_DECORATION_HEIGHT = 0.4


# A line starting with one of these begins a list item: bullets (including the Symbol
# and Wingdings private-use ones), "1." / "2)" / "(a)" numbering, "[12]" references.
# Word sets the number apart from the text with a tab, so "2.Impact" counts too.
_LIST_LABEL = re.compile(
    r"^\s*(?:[\u2022\u2023\u2043\u2219\u25aa\u25ab\u25a0\u25a1\u25cf\u25cb\u25e6\u27a2\u2713"
    r"\uf0a7\uf0b7\uf0d8\uf076\uf0fc]|(?:\(?\d{1,3}[.)]|\([a-zA-Z]\)|[a-zA-Z]\)|\[\d{1,4}\])(?:\s|$|(?=[A-Z])))")
# Justified words PyMuPDF split apart are at most this many font sizes from each other
# (two pieces: the tighter limit), and their gaps differ by at most this share.
_MAX_WORD_GAP = 4.0
_MAX_PAIR_GAP = 2.5
_GAP_SPREAD = 0.15
# Font sizes this many points apart do not share a paragraph.
_SIZE_STEP = 1.5
# An all-bold line ending this far short of the paragraph width is a heading.
_HEADING_WIDTH = 0.85


def install() -> None:
    """Route pdf2docx's section detection and paragraph splitting through this module."""
    parse_section = RawPage.parse_section
    if not getattr(parse_section, "filex", False):
        def patched_parse_section(self, **settings):
            sections = _parse_section(self, settings)
            return parse_section(self, **settings) if sections is None else sections

        patched_parse_section.filex = True
        RawPage.parse_section = patched_parse_section

    split = Lines.split_vertically_by_text
    if not getattr(split, "filex", False):
        def patched_split(self, *args, **kwargs):
            return [part for group in split(self, *args, **kwargs) for part in _split_paragraphs(group)]

        patched_split.filex = True
        Lines.split_vertically_by_text = patched_split


def _parse_section(raw_page, settings: dict) -> list | None:
    """Lay out a page around its gutter; ``None`` leaves it to pdf2docx."""
    x0, y0, x1, _ = raw_page.working_bbox
    lines = [block for block in raw_page.blocks if isinstance(block, Line)]
    strip = _find_gutter(lines, x0, x1)
    _join_justified_fragments(raw_page, None if strip is None else (strip[0] + strip[1]) / 2)
    if strip is None:
        return None
    gutter = (strip[0] + strip[1]) / 2

    elements = list(raw_page.blocks) + list(raw_page.shapes)
    page_height = raw_page.bbox[3] - raw_page.bbox[1]
    if any(isinstance(e, Shape) and _height(e) > _DECORATION_HEIGHT * page_height for e in elements):
        return None

    rows = Collection(elements).group_by_rows()
    full_width = [_crosses(row, strip) for row in rows]
    rules = [full and all(isinstance(e, Shape) and _height(e) <= _RULE_HEIGHT for e in row)
             for full, row in zip(full_width, rows)]

    # Between two consecutive full-width rules sits a table when anything inside spans
    # the gutter or most rows hold three or more cells: keep it whole, full width.
    rule_rows = [index for index, rule in enumerate(rules) if rule]
    for above, below in zip(rule_rows, rule_rows[1:]):
        inside = range(above + 1, below)
        if inside and (any(full_width[i] for i in inside)
                       or 2 * sum(len(rows[i]) >= 3 for i in inside) >= len(inside)):
            full_width[above + 1:below] = [True] * len(inside)

    bands = _group_bands(zip(full_width, rows))
    # A two-column band too short or one-sided to be real columns joins its neighbours.
    min_height = settings["min_section_height"]
    merged = _group_bands((full or not _splits(band, gutter, min_height), band) for full, band in bands)

    sections, y_ref = [], y0
    for full, band in merged:
        if full:
            section = RawPage._create_section(1, Collection(band), (x0, x1), y_ref)
        else:
            section = _two_column_section(band, x0, x1, gutter, y_ref)
        sections.append(section)
        y_ref = max(column.bbox[3] for column in section)
    return sections


def _find_gutter(lines: list, left: float, right: float) -> tuple[float, float] | None:
    """The clear vertical strip between two text columns, if the page has one."""
    spans = [(line.bbox[0], line.bbox[2], _height(line)) for line in lines]
    total = sum(height for _, _, height in spans)
    if not total:
        return None

    width = right - left
    positions = [left + width * _GUTTER_RANGE[0] + step
                 for step in range(int(width * (_GUTTER_RANGE[1] - _GUTTER_RANGE[0])) + 1)]
    crossing = dict(zip(positions, (sum(h for a, b, h in spans if a < x < b) for x in positions)))
    least = min(crossing.values())

    # Stretches of positions that (almost) nothing crosses; the widest, nearest the
    # centre, holds the gutter.
    runs = [run for run in _runs(x for x in positions if crossing[x] <= least + _CROSS_SLACK * total)
            if run[1] - run[0] >= _MIN_GUTTER_WIDTH]
    if not runs:
        return None
    centre = (left + right) / 2
    start, end = max(runs, key=lambda run: run[1] - run[0] - _OFF_CENTRE_COST * abs((run[0] + run[1]) / 2 - centre))

    # Within it, the gutter is the stretch the fewest lines cross: a short last column
    # leaves almost its whole width clear too.
    deepest = min(crossing[x] for x in positions if start <= x <= end)
    start, end = max(_runs(x for x in positions if start <= x <= end and crossing[x] <= deepest + 0.01 * total),
                     key=lambda run: run[1] - run[0])
    gutter = (start + end) / 2

    for side, column_width in (
        ([s for s in spans if s[1] <= gutter], gutter - left),
        ([s for s in spans if s[0] >= gutter], right - gutter),
    ):
        side_height = sum(height for _, _, height in side)
        if side_height < _MIN_COLUMN_SHARE * total:
            return None
        full_lines = [h for a, b, h in side if b - a >= column_width / 2]
        if len(full_lines) < _MIN_FULL_LINES or sum(full_lines) < _MIN_FULL_LINE_SHARE * side_height:
            return None
    return start, end


def _runs(positions) -> list[tuple[float, float]]:
    """Group ascending 1pt-spaced positions into (first, last) runs of neighbours."""
    runs: list[tuple[float, float]] = []
    for x in positions:
        if runs and x - runs[-1][1] <= 1.5:
            runs[-1] = (runs[-1][0], x)
        else:
            runs.append((x, x))
    return runs


def _two_column_section(elements: list, x0: float, x1: float, gutter: float, y_ref: float):
    left = Collection([e for e in elements if _centre(e) < gutter])
    right = Collection([e for e in elements if _centre(e) >= gutter])
    top = min(left.bbox[1], right.bbox[1])

    column_1 = Column().update_bbox((x0, top, gutter, left.bbox[3]))
    column_1.add_elements(left)
    column_2 = Column().update_bbox((gutter, top, x1, right.bbox[3]))
    column_2.add_elements(right)

    section = Section(space=0, columns=[column_1, column_2])
    section.before_space = round(top - y_ref, 1)
    return section


def _group_bands(rows) -> list[tuple[bool, list]]:
    """Join consecutive (full_width, elements) rows of the same kind into bands."""
    bands: list[tuple[bool, list]] = []
    for full, elements in rows:
        if bands and bands[-1][0] == full:
            bands[-1][1].extend(elements)
        else:
            bands.append((full, list(elements)))
    return bands


def _splits(elements: list, gutter: float, min_height: float) -> bool:
    """Whether a band has content on both sides of the gutter and is tall enough for columns."""
    has_both_sides = len({_centre(e) < gutter for e in elements}) == 2
    height = max(e.bbox[3] for e in elements) - min(e.bbox[1] for e in elements)
    return has_both_sides and height >= min_height


def _crosses(row, strip: tuple[float, float]) -> bool:
    """Whether anything in the row spans the whole gutter strip."""
    return any(e.bbox[0] < strip[0] and e.bbox[2] > strip[1] for e in row)


def _centre(element) -> float:
    return (element.bbox[0] + element.bbox[2]) / 2


def _height(element) -> float:
    return element.bbox[3] - element.bbox[1]


def _split_paragraphs(lines) -> list:
    """Split one of pdf2docx's paragraphs at list labels, size changes and headings."""
    rows = lines.group_by_physical_rows()
    if len(rows) < 2:
        return [lines]
    for row in rows:
        row.sort_in_line_order()
    rows.sort(key=lambda row: row.bbox[1])
    width = max(row[-1].bbox[2] - row[0].bbox[0] for row in rows)

    parts, current, previous = [], Lines(), None
    for row in rows:
        if previous is not None and _starts_paragraph(row, previous, width):
            parts.append(current)
            current = Lines()
        current.extend(row)
        previous = row
    parts.append(current)
    return parts


def _starts_paragraph(row, previous, width: float) -> bool:
    if _LIST_LABEL.match(row[0].text):
        return True
    spans, previous_spans = _text_spans(row), _text_spans(previous)
    if not spans or not previous_spans:
        return False
    if abs(_main_size(spans) - _main_size(previous_spans)) >= _SIZE_STEP:
        return True
    previous_width = previous[-1].bbox[2] - previous[0].bbox[0]
    return (all(map(_is_bold, previous_spans)) and not all(map(_is_bold, spans))
            and previous_width <= _HEADING_WIDTH * width)


def _text_spans(row) -> list:
    return [span for line in row for span in line.spans if isinstance(span, TextSpan) and span.text.strip()]


def _main_size(spans: list) -> float:
    """Font size of the span with the most text."""
    return max(spans, key=lambda span: len(span.text.strip())).size


def _is_bold(span) -> bool:
    return bool(span.flags & 2**4) or "bold" in span.font.lower()


def _join_justified_fragments(raw_page, gutter: float | None) -> None:
    """Stitch justified lines that PyMuPDF split at their widest word gaps back together.

    Word positions every word of a justified line on its own, and in a narrow column the
    gaps grow wide enough for PyMuPDF to break the line into pieces; pdf2docx then takes
    the aligned pieces of neighbouring lines for a borderless table. A row is rejoined
    when its pieces share a font size, sit evenly spaced (justification spreads space
    evenly, table columns do not) and run to the column's right edge.
    """
    lines = [block for block in raw_page.blocks if isinstance(block, Line)]
    sides = [lines] if gutter is None else [[line for line in lines if _centre(line) < gutter],
                                            [line for line in lines if _centre(line) >= gutter]]
    absorbed = set()
    for side in sides:
        if not side:
            continue
        right_edge = max(line.bbox[2] for line in side)
        for row in Collection(side).group_by_physical_rows():
            pieces = sorted(row, key=lambda line: line.bbox[0])
            if len(pieces) < 2 or not _justified_pieces(pieces, right_edge):
                continue
            first = pieces[0]
            for piece in pieces[1:]:
                _end_with_space(first)
                first.add(list(piece.spans))
                first.union_bbox(piece)
                absorbed.add(id(piece))
    if absorbed:
        raw_page.blocks.reset([block for block in raw_page.blocks if id(block) not in absorbed])


def _justified_pieces(pieces: list, right_edge: float) -> bool:
    if any(not isinstance(span, TextSpan) for piece in pieces for span in piece.spans):
        return False
    if _LIST_LABEL.match(pieces[0].text):
        return False
    spans = [span for piece in pieces for span in piece.spans if span.text.strip()]
    if not spans or max(span.size for span in spans) - min(span.size for span in spans) > 0.1:
        return False
    size = spans[0].size
    gaps = [after.bbox[0] - before.bbox[2] for before, after in zip(pieces, pieces[1:])]
    limit = (_MAX_PAIR_GAP if len(pieces) == 2 else _MAX_WORD_GAP) * size
    return (0 < min(gaps) and max(gaps) <= limit
            and max(gaps) - min(gaps) <= max(0.5, _GAP_SPREAD * min(gaps))
            and abs(pieces[-1].bbox[2] - right_edge) <= 1.5)


def _end_with_space(line) -> None:
    """Add the word space PyMuPDF stripped from the end of a piece."""
    span = next((span for span in reversed(line.spans) if isinstance(span, TextSpan)), None)
    if span is not None and span.chars and span.chars[-1].c != " ":
        x0, y0, x1, y1 = span.chars[-1].bbox
        span.chars.append(Char({"c": " ", "bbox": (x1, y0, x1, y1)}))

