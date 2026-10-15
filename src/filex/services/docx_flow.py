"""Turn pdf2docx's page-by-page layout into text that flows like a Word document.

pdf2docx pins every PDF page and every column in place with section breaks: a page break
before each page, a column break before each right-hand column. Word's text never takes
exactly the room the PDF's did, so as soon as a column runs one line long the overflow
pushes the next column onto a fresh page, and every page after it shifts. Paragraphs the
PDF split across a column or page also stay split, mid-sentence.

This pass keeps a break only where the layout really changes (one column to two, a new
page size, a page that ends short of the bottom) and lets Word flow the text everywhere
else, rejoining paragraphs the PDF split along the way.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass, field

from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

_SENTENCE_END = tuple(".!?:;")
# A heading is at most this long, and set this many half-points larger than its text.
_HEADING_LENGTH = 150
_HEADING_STEP = 3
_CLOSERS = "\"'”’)]"
# A rejoined paragraph gets no space after these: hyphenated words, wrapped URLs.
_NO_SPACE_AFTER = ("-", "\u2010", "\u00ad", "/")
# Page sizes within this many twips (1/20 pt) of each other count as the same.
_SIZE_TOLERANCE = 20
# Paragraphs (caption lines) that may come before a table opening a section.
_CAPTION_LINES = 3
# A list label ("[12]", "3)", "•") before the first tab is at most this long, and the
# wrapped lines after it at least _FULL_LINE characters each.
_LABEL_LENGTH = 8
_FULL_LINE = 20
# Symbol fonts, and the private-use range Word maps their glyphs into.
_SYMBOL_FONTS = ("symbol", "wingdings", "webdings", "zapfdingbats", "zapf dingbats", "dingbats")
_SYMBOL_CODES = (0xF000, 0xF0FF)
# A list label run straight into its text: "[100]C. Shi", "3)The cost".
_FUSED_LABEL = re.compile(r"^(\[\d{1,4}\]|\(?\d{1,3}[.)])(?=[A-Z])")


@dataclass(slots=True)
class _Section:
    blocks: list = field(default_factory=list)  # w:p / w:tbl children, carrier excluded
    carrier: object = None                       # w:p holding the sectPr; None for the last
    sect_pr: object = None


def reflow(document, full_pages: list[bool]) -> None:
    """Remove the section breaks that only pin text in place, then fix up the joins.

    ``full_pages[i]`` says whether PDF page ``i`` is filled to the bottom, so that its
    text runs on to the next page rather than ending there on purpose.
    """
    sections = _sections(document.element.body)
    joins = []

    # The empty section pdf2docx opens each page with carries the page break forward;
    # an empty column carries nothing.
    index = 0
    while index < len(sections) - 1:
        section = sections[index]
        if section.blocks or _has_text(section.carrier):
            index += 1
        elif section.sect_pr.start_type == WD_SECTION.NEW_COLUMN:
            section.carrier.getparent().remove(section.carrier)
            del sections[index]
        else:
            _fold(sections, index)

    # Right-hand columns run on from the left-hand ones.
    index = 1
    while index < len(sections):
        if sections[index].sect_pr.start_type == WD_SECTION.NEW_COLUMN:
            joins.append(_fold(sections, index - 1))
        else:
            index += 1

    # A full page runs on into the next one. With the same columns the two just merge;
    # where the columns change, the page break becomes a continuous break, so a line or
    # two of overflow settles above the new layout instead of filling a page of its own.
    page_starts = [i for i, section in enumerate(sections)
                   if i and section.sect_pr.start_type == WD_SECTION.NEW_PAGE]
    if len(page_starts) == len(full_pages) - 1:
        for page, index in reversed(list(enumerate(page_starts))):
            before, after = sections[index - 1].sect_pr, sections[index].sect_pr
            if not full_pages[page] or not _same_page_size(before, after):
                continue
            if _columns(before) == _columns(after):
                joins.append(_fold(sections, index - 1))
            else:
                after.start_type = WD_SECTION.CONTINUOUS
                _keep_opening_table_together(sections[index].blocks)

    absorbed: dict = {}  # paragraph -> the paragraph it was joined onto
    for before, after in joins:
        while before in absorbed:
            before = absorbed[before]
        if _join_paragraphs(before, after):
            absorbed[after] = before
    _join_split_paragraphs(document.element.body)
    _keep_headings_with_next(document.element.body)
    _hang_tabbed_lines(document.element.body)
    _separate_list_labels(document.element.body)
    _drop_symbol_fonts(document.element.body)
    _mark_soft_hyphens(document.element.body)
    _collapse_break_paragraphs(document.element.body)


def _sections(body) -> list[_Section]:
    sections, current = [], _Section()
    for child in body.iterchildren():
        if child.tag == qn("w:sectPr"):
            current.sect_pr = child
            sections.append(current)
            current = _Section()
        elif child.tag == qn("w:p") and child.pPr is not None and child.pPr.sectPr is not None:
            current.carrier, current.sect_pr = child, child.pPr.sectPr
            sections.append(current)
            current = _Section()
        elif child.tag in (qn("w:p"), qn("w:tbl")):
            current.blocks.append(child)
    return sections


def _fold(sections: list[_Section], index: int) -> tuple:
    """Merge section ``index`` into the next one, keeping how it started.

    Returns the blocks on either side of the removed break.
    """
    section, following = sections[index], sections[index + 1]
    following.sect_pr.start_type = section.sect_pr.start_type
    if section.carrier is not None:
        if _has_text(section.carrier):
            section.carrier.pPr.remove(section.sect_pr)
            section.blocks.append(section.carrier)
        else:
            section.carrier.getparent().remove(section.carrier)
    join = (section.blocks[-1] if section.blocks else None,
            following.blocks[0] if following.blocks else None)
    following.blocks[:0] = section.blocks
    del sections[index]
    return join


def _same_page_size(first, second) -> bool:
    def size(sect_pr):
        page = sect_pr.find(qn("w:pgSz"))
        return tuple(int(page.get(qn(f"w:{edge}"), 0)) for edge in ("w", "h")) if page is not None else (0, 0)

    return all(abs(a - b) <= _SIZE_TOLERANCE for a, b in zip(size(first), size(second)))


def _columns(sect_pr) -> int:
    cols = sect_pr.find(qn("w:cols"))
    return int(cols.get(qn("w:num"), 1)) if cols is not None else 1


def _keep_opening_table_together(blocks: list) -> None:
    """Keep a section's opening caption and table on one page.

    Without a page break in front, a page that comes out a little short in Word would
    otherwise pull the caption and first rows up to its foot and strand them there.
    """
    opening = blocks[:_CAPTION_LINES + 1]
    tables = [i for i, block in enumerate(opening) if block.tag == qn("w:tbl")]
    if not tables:
        return
    for block in opening[:tables[0]]:
        block.get_or_add_pPr().keepNext_val = True
    rows = opening[tables[0]].findall(qn("w:tr"))
    for row in rows[:-1]:
        for paragraph in row.iter(qn("w:p")):
            paragraph.get_or_add_pPr().keepNext_val = True


def _join_split_paragraphs(body) -> None:
    """Rejoin neighbouring paragraphs pdf2docx split mid-sentence within a page.

    The same test as at column and page breaks, plus matching font sizes where the two
    meet, so a heading or caption is never run into the text below it.
    """
    paragraph = body.find(qn("w:p"))
    while paragraph is not None:
        following = paragraph.getnext()
        if (following is not None and following.tag == qn("w:p")
                and paragraph.find(f"{qn('w:pPr')}/{qn('w:sectPr')}") is None
                and _run_size(paragraph, last=True) == _run_size(following, last=False)
                and _join_paragraphs(paragraph, following)):
            continue  # try the next one onto the same paragraph
        paragraph = following


def _keep_headings_with_next(body) -> None:
    """Keep heading-like paragraphs on the same page or column as the text they head.

    pdf2docx sets no keep-with-next, and once text reflows a heading can otherwise end
    up alone at the foot of a column.
    """
    for paragraph in body.iterchildren(qn("w:p")):
        following = paragraph.getnext()
        text = _text(paragraph).strip()
        if (following is None or following.tag != qn("w:p") or not text or len(text) > _HEADING_LENGTH
                or text.endswith(".") or not _text(following).strip()):
            continue
        runs = [run for run in paragraph.iter(qn("w:r")) if _text(run).strip()]
        bold = all(run.rPr is not None and run.rPr.b is not None and run.rPr.b.val is not False for run in runs)
        size, next_size = _run_size(paragraph, last=False), _run_size(following, last=False)
        if bold or (size and next_size and size - next_size >= _HEADING_STEP):
            paragraph.get_or_add_pPr().keepNext_val = True


def _run_size(paragraph, *, last: bool) -> int | None:
    """Font size, in half-points, of the paragraph's first or last run with text."""
    runs = [run for run in paragraph.iter(qn("w:r")) if _text(run).strip()]
    if not runs:
        return None
    size = runs[-1 if last else 0].find(f"{qn('w:rPr')}/{qn('w:sz')}")
    return int(size.get(qn("w:val"))) if size is not None else None


def _join_paragraphs(before, after) -> bool:
    """Rejoin a paragraph the PDF split across a column or page, mid-sentence."""
    if before is None or after is None or before.tag != qn("w:p") or after.tag != qn("w:p"):
        return False
    head, tail = _text(before).rstrip(" "), _text(after).lstrip()
    if not head or not tail or head.rstrip(_CLOSERS).endswith(_SENTENCE_END) or not tail[0].islower():
        return False
    if not head.endswith(_NO_SPACE_AFTER) and not _text(before).endswith(" "):
        runs = before.findall(qn("w:r"))
        space = OxmlElement("w:r")
        if runs and runs[-1].rPr is not None:
            space.append(deepcopy(runs[-1].rPr))
        text = OxmlElement("w:t")
        text.text = " "
        text.set(qn("xml:space"), "preserve")
        space.append(text)
        before.append(space)
    for child in list(after):
        if child.tag != qn("w:pPr"):
            before.append(child)
    after.getparent().remove(after)
    return True


def _hang_tabbed_lines(body) -> None:
    """Give label-and-tab paragraphs (reference lists, numbered items) a real hanging indent.

    pdf2docx lines wrapped lines up under the text after a "[12]" label by putting a tab
    before each of them, which only holds while Word wraps exactly where the PDF did: a
    tab that lands mid-line jumps to the next default stop and leaves a wide gap. Here
    the paragraph gets a hanging indent instead and those tabs become plain spaces.
    """
    for paragraph in body.iter(qn("w:p")):
        properties = paragraph.pPr
        stops = properties.findall(f"{qn('w:tabs')}/{qn('w:tab')}") if properties is not None else []
        indent = properties.find(qn("w:ind")) if properties is not None else None
        left = int(indent.get(qn("w:left"), "0")) if indent is not None else 0
        if len(stops) != 1 or int(stops[0].get(qn("w:pos"))) <= left or (indent is not None and any(
                int(indent.get(qn(f"w:{side}"), "0")) for side in ("firstLine", "hanging"))):
            continue
        if paragraph.find(f".//{qn('w:br')}") is not None:
            continue
        tabs, segments, text = [], [], []
        for node in paragraph.iter(qn("w:t"), qn("w:tab")):
            if node.tag == qn("w:t"):
                text.append(node.text or "")
            elif node.getparent().tag == qn("w:r"):
                tabs.append(node)
                segments.append("".join(text))
                text = []
        if len(tabs) < 2 or len(segments[0].strip()) > _LABEL_LENGTH:
            continue
        if any(len(segment.strip()) < _FULL_LINE for segment in segments[1:]):
            continue

        # The tab stop is where the text starts; the label hangs back to the old indent.
        position = int(stops[0].get(qn("w:pos")))
        indent = indent if indent is not None else properties.get_or_add_ind()
        indent.set(qn("w:left"), str(position))
        indent.set(qn("w:hanging"), str(position - left))
        indent.attrib.pop(qn("w:firstLine"), None)
        for tab, before in zip(tabs[1:], segments[1:]):
            if before.endswith((" ", *_NO_SPACE_AFTER)):
                tab.getparent().remove(tab)
            else:
                space = OxmlElement("w:t")
                space.text = " "
                space.set(qn("xml:space"), "preserve")
                tab.addprevious(space)
                tab.getparent().remove(tab)


def _separate_list_labels(body) -> None:
    """Put back the gap between a list label and its text.

    When the PDF sets the label a few points from the text with no space character in
    between, pdf2docx joins the two: "[100]C. Shi". A hanging-indent paragraph gets a tab
    (so the text lines up with the lines below), anything else a space.
    """
    for paragraph in body.iter(qn("w:p")):
        match = _FUSED_LABEL.match(_text(paragraph))
        if match is None:
            continue
        indent = paragraph.find(f"{qn('w:pPr')}/{qn('w:ind')}")
        hanging = indent is not None and int(indent.get(qn("w:hanging"), "0")) > 0

        # Split the text node in which the label ends.
        offset = match.end()
        for node in paragraph.iter(qn("w:t")):
            if offset <= len(node.text or ""):
                break
            offset -= len(node.text or "")
        label, rest = node.text[:offset], node.text[offset:]
        node.set(qn("xml:space"), "preserve")
        if not hanging:
            node.text = f"{label} {rest}"
            continue
        node.text = label
        node.addnext(OxmlElement("w:tab"))
        if rest:
            piece = OxmlElement("w:t")
            piece.text = rest
            piece.set(qn("xml:space"), "preserve")
            node.getnext().addnext(piece)


def _drop_symbol_fonts(body) -> None:
    """Take symbol fonts off ordinary characters.

    pdf2docx keeps the PDF's font on a bullet, but in Word "Symbol" and "Wingdings" only
    draw their private-use code points, so a real "•" set in them shows as a box.
    """
    for run in body.iter(qn("w:r")):
        fonts = run.find(f"{qn('w:rPr')}/{qn('w:rFonts')}")
        if fonts is None or not (fonts.get(qn("w:ascii")) or "").lower().startswith(_SYMBOL_FONTS):
            continue
        text = "".join(node.text or "" for node in run.iter(qn("w:t")))
        if text and not any(_SYMBOL_CODES[0] <= ord(char) <= _SYMBOL_CODES[1] for char in text):
            fonts.getparent().remove(fonts)


def _mark_soft_hyphens(body) -> None:
    """Turn U+00AD into Word's optional hyphen.

    Some PDF producers (Typst, InDesign) mark line-end hyphenation with soft hyphens.
    As plain characters Word prints them mid-line; as optional hyphens Word breaks lines
    at exactly the PDF's hyphenation points, so the text keeps fitting the same space.
    """
    for text in list(body.iter(qn("w:t"))):
        if not text.text or "\u00ad" not in text.text:
            continue
        first, *rest = text.text.split("\u00ad")
        text.text = first
        text.set(qn("xml:space"), "preserve")
        anchor = text
        for part in rest:
            anchor.addnext(OxmlElement("w:softHyphen"))
            anchor = anchor.getnext()
            if part:
                piece = OxmlElement("w:t")
                piece.text = part
                piece.set(qn("xml:space"), "preserve")
                anchor.addnext(piece)
                anchor = piece


def _collapse_break_paragraphs(body) -> None:
    """Shrink the empty paragraphs that hold the remaining section breaks to a hairline.

    Left in the template's Normal style they take 11pt text plus 10pt spacing, about
    25pt each, at the foot of a column or the top of a page.
    """
    for paragraph in body.iter(qn("w:p")):
        properties = paragraph.pPr
        if properties is None or properties.sectPr is None or properties.spacing is not None or _has_text(paragraph):
            continue
        spacing = properties.get_or_add_spacing()
        for name, value in (("before", "0"), ("after", "0"), ("line", "20"), ("lineRule", "exact")):
            spacing.set(qn(f"w:{name}"), value)
        if properties.find(qn("w:rPr")) is None:
            mark = OxmlElement("w:rPr")  # paragraph mark formatting sits just before sectPr
            mark.get_or_add_sz().val = Pt(1)
            properties.sectPr.addprevious(mark)


def _text(paragraph) -> str:
    return "".join(text.text or "" for text in paragraph.iter(qn("w:t")))


def _has_text(paragraph) -> bool:
    return paragraph is not None and bool(_text(paragraph).strip())
