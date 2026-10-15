import tempfile
import unittest
from pathlib import Path

import pymupdf
from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn

from filex.services.docx_flow import reflow
from filex.services.pdf_to_word import pdf_to_docx

LEFT = "Alpha left column text keeps running here with plenty of words to wrap. "
RIGHT = "Beta right column text keeps running here with plenty of words to wrap. "


def _two_column_pdf(path: Path, pages: int = 2) -> None:
    """Pages with a running header, a centred page number and two justified columns."""
    doc = pymupdf.open()
    for number in range(1, pages + 1):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 40), "Running Title of the Paper", fontsize=8)
        page.insert_text((294, 815), str(number), fontsize=8)
        # The right column's paragraphs end in short lines level with full left-hand lines:
        # the rows pdf2docx on its own reads as single-column.
        for x0, paragraph in ((50, LEFT * 4), (305, RIGHT * 3 + "Beta ends.")):
            text = "\n".join(paragraph for _ in range(6))
            written = page.insert_textbox(pymupdf.Rect(x0, 60, x0 + 240, 790), text, fontsize=10,
                                          align=pymupdf.TEXT_ALIGN_JUSTIFY)
            assert written >= 0, "column text does not fit its box"
    doc.save(path)


def _convert(source: Path) -> Document:
    output = source.with_suffix(".docx")
    pdf_to_docx(source, output)
    return Document(str(output))


class PdfToWordLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_two_columns_stay_columns_and_never_merge(self) -> None:
        pdf = self.tmp / "paper.pdf"
        _two_column_pdf(pdf)
        result = _convert(pdf)

        columns = [s._sectPr.find(qn("w:cols")) for s in result.sections]
        self.assertTrue(any(c is not None and c.get(qn("w:num")) == "2" for c in columns))
        self.assertLessEqual(len(result.sections), 2)
        self.assertEqual(len(result.tables), 0)
        texts = [p.text for p in result.paragraphs if p.text.strip()]
        self.assertFalse([t for t in texts if "Alpha" in t and "Beta" in t], "left and right columns merged")
        first_alpha = next(i for i, t in enumerate(texts) if "Alpha" in t)
        first_beta = next(i for i, t in enumerate(texts) if "Beta" in t)
        self.assertLess(first_alpha, first_beta)

    def test_running_header_and_page_number_become_header_and_footer(self) -> None:
        pdf = self.tmp / "paper.pdf"
        _two_column_pdf(pdf, pages=3)
        result = _convert(pdf)

        body = "\n".join(p.text for p in result.paragraphs)
        self.assertNotIn("Running Title", body)
        section = result.sections[0]
        self.assertIn("Running Title of the Paper", "\n".join(p.text for p in section.header.paragraphs))
        footer = section.footer._element.xml
        self.assertIn('w:instr="PAGE"', footer)

    def test_soft_hyphens_become_optional_hyphens(self) -> None:
        # Base-14 PDF fonts print U+00AD as a plain hyphen, so start from the DOCX side.
        document = Document()
        document.add_paragraph("A hyphen­ated word stays one word.")
        reflow(document, [])

        body = document.element.body
        self.assertFalse(any("­" in (t.text or "") for t in body.iter(qn("w:t"))))
        self.assertEqual(len(body.findall(f".//{qn('w:softHyphen')}")), 1)
        self.assertIn("hyphenated", document.paragraphs[0].text)

    def test_short_pages_keep_their_page_breaks(self) -> None:
        pdf = self.tmp / "slides.pdf"
        doc = pymupdf.open()
        for number in range(1, 4):
            page = doc.new_page(width=960, height=540)
            page.insert_text((60, 90), f"Slide {number} title", fontsize=30)
            page.insert_text((90, 160), f"Point for slide {number}.", fontsize=20)
        doc.save(pdf)
        result = _convert(pdf)

        new_pages = [s for s in result.sections if s.start_type == WD_SECTION.NEW_PAGE]
        self.assertEqual(len(new_pages), 3)


if __name__ == "__main__":
    unittest.main()
