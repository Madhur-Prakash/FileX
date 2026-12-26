"""Editing a PDF's text in place: reading runs, writing fixes in the right font and spot,
keeping everything around them, and refusing what would damage the page."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PIL import Image  # noqa: E402

from filex.cli import build_parser  # noqa: E402
from filex.exceptions import ConvertXError  # noqa: E402
from filex.gui import catalog  # noqa: E402
from filex.gui.editors.pdf_text import PdfTextDialog, page_content_notice  # noqa: E402
from filex.operations import run_operation  # noqa: E402
from filex.services import ocr as ocr_service, pdf_text_edit as pte  # noqa: E402

RED = (0.88, 0.11, 0.28)
_app = QApplication.instance() or QApplication([])


def _invoice(path: Path) -> Path:
    """A heading in white on a red bar, a name, and amounts right-aligned at x=535."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.draw_rect(pymupdf.Rect(40, 40, 555, 90), color=None, fill=RED)
    page.insert_text((60, 74), "INVOICE #1042", fontname="hebo", fontsize=22, color=(1, 1, 1))
    page.insert_text((60, 130), "Bill to", fontsize=10, color=(0.4, 0.4, 0.4))
    page.insert_text((60, 148), "Jonathon Smiht", fontname="hebo", fontsize=12)
    page.insert_text((60, 164), "Smith Coffee Co.", fontsize=12)
    for y, label, amount in ((225, "Design work", "$1,200"), (245, "Hosting", "$90")):
        page.insert_text((60, y), label, fontsize=11)
        page.insert_text((535 - pymupdf.get_text_length(amount, fontsize=11), y), amount, fontsize=11)
    doc.save(path)
    return path


class ReadingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.pdf = _invoice(self.tmp / "invoice.pdf")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def runs(self, path: Path) -> list[pte.TextRun]:
        with pymupdf.open(path) as doc:
            return pte.read_runs(doc, 0)

    def test_runs_carry_their_font_size_and_colour(self) -> None:
        runs = {run.text.strip(): run for run in self.runs(self.pdf)}
        heading = runs["INVOICE #1042"]
        self.assertTrue(heading.bold)
        self.assertEqual(heading.size, 22)
        self.assertEqual(heading.hex_color, "#FFFFFF")
        self.assertEqual(runs["Bill to"].hex_color, "#666666")
        self.assertIn("not embedded", runs["Bill to"].font_label)

    def test_numbers_keep_their_right_edge(self) -> None:
        self.assertEqual(pte.default_align("$1,200"), pte.RIGHT)
        self.assertEqual(pte.default_align("(45.50)"), pte.RIGHT)
        self.assertEqual(pte.default_align("Jonathon Smith"), pte.LEFT)
        self.assertEqual(pte.default_align("Invoice 2087"), pte.LEFT)


class PageContentNoticeTests(unittest.TestCase):
    def test_mixed_page_warns_that_only_pdf_text_is_editable(self) -> None:
        notice = page_content_notice(has_text=True, has_images=True)
        self.assertIn("selectable PDF text can be edited", notice)
        self.assertIn("OCR is read-only", notice)

    def test_image_page_says_image_text_cannot_be_edited(self) -> None:
        notice = page_content_notice(has_text=False, has_images=True)
        self.assertIn("editing text inside the image is not supported", notice)

    def test_text_only_page_has_no_warning(self) -> None:
        self.assertEqual(page_content_notice(has_text=True, has_images=False), "")


class PdfTextDialogLayoutTests(unittest.TestCase):
    def test_format_chips_fit_the_editor_panel_without_clipping(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            source = _invoice(Path(folder) / "invoice.pdf")
            dialog = PdfTextDialog(source, None)
            dialog.details.show()
            dialog.show()
            _app.processEvents()
            try:
                for label, button in dialog.layout_choice.buttons.items():
                    with self.subTest(label=label):
                        self.assertGreaterEqual(button.width(), button.sizeHint().width())
            finally:
                dialog.close()


class EditingTests(ReadingTests):
    def edit(self, *pairs: tuple[str, str], **kw) -> tuple[Path, list[str]]:
        target = self.tmp / "out.pdf"
        with pymupdf.open(self.pdf) as doc:
            edits, reports = pte.plan_replacements(doc, list(pairs), **kw)
        self.assertTrue(all(report.count for report in reports), reports)
        return target, pte.save_edited(self.pdf, target, edits)

    def test_a_fix_replaces_the_text_and_keeps_everything_else(self) -> None:
        target, _ = self.edit(("Smiht", "Smith"), ("1042", "1043"))
        texts = [run.text.strip() for run in self.runs(target)]
        self.assertIn("Jonathon Smith", texts)
        self.assertIn("INVOICE #1043", texts)
        self.assertNotIn("Jonathon Smiht", texts)
        for kept in ("Bill to", "Smith Coffee Co.", "Design work", "$1,200", "Hosting", "$90"):
            self.assertIn(kept, texts)
        fixed = next(run for run in self.runs(target) if run.text.strip() == "Jonathon Smith")
        self.assertTrue(fixed.bold)
        self.assertEqual(fixed.size, 12)
        self.assertAlmostEqual(fixed.origin[0], 60, delta=0.5)

    def test_the_background_under_edited_text_survives(self) -> None:
        target, _ = self.edit(("1042", "1043"))
        with pymupdf.open(target) as doc:
            pixel = doc[0].get_pixmap(clip=pymupdf.Rect(45, 45, 50, 50), alpha=False).pixel(2, 2)
        self.assertEqual(pixel, tuple(round(c * 255) for c in RED))

    def test_a_longer_amount_stays_lined_up_in_its_column(self) -> None:
        target, _ = self.edit(("$1,200", "$12,500"))
        amount = next(run for run in self.runs(target) if run.text.strip() == "$12,500")
        self.assertAlmostEqual(amount.bbox[2], 535, delta=0.6)

    def test_a_long_replacement_that_overlaps_other_text_is_refused(self) -> None:
        crowded = self.tmp / "neighbor.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=300, height=200)
        page.insert_text((40, 100), "Heading", fontname="hebo", fontsize=12)
        page.insert_text((100, 100), "2025", fontname="hebo", fontsize=12)
        doc.save(crowded)
        with pymupdf.open(crowded) as doc:
            index = next(run.index for run in pte.read_runs(doc, 0) if run.text == "Heading")
        target = self.tmp / "overlap.pdf"
        with self.assertRaisesRegex(ConvertXError, "overlap"):
            pte.save_edited(crowded, target, [pte.Edit(0, index, "Heading for this entire department")])
        self.assertFalse(target.exists())

    def test_shrink_to_fit_uses_the_gap_before_nearby_text(self) -> None:
        crowded = self.tmp / "fit.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=260, height=180)
        page.insert_text((40, 100), "Heading", fontsize=12)
        page.insert_text((130, 100), "2025", fontsize=12)
        doc.save(crowded)
        with pymupdf.open(crowded) as doc:
            runs = pte.read_runs(doc, 0)
        target = self.tmp / "fitted.pdf"
        pte.save_edited(crowded, target, [
            pte.Edit(0, runs[0].index, "Heading for department", layout=pte.SHRINK_TO_FIT)
        ])
        with pymupdf.open(target) as doc:
            fitted = next(run for run in pte.read_runs(doc, 0) if run.text == "Heading for department")
            neighbor = next(run for run in pte.read_runs(doc, 0) if run.text == "2025")
        self.assertLess(fitted.size, 12)
        self.assertLessEqual(fitted.bbox[2], neighbor.bbox[0])

    def test_wrap_if_clear_uses_available_lines_below_the_original(self) -> None:
        source = self.tmp / "wrap.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=260, height=200)
        page.insert_text((40, 100), "Heading", fontsize=12)
        page.insert_text((130, 100), "2025", fontsize=12)
        doc.save(source)
        with pymupdf.open(source) as doc:
            run = pte.read_runs(doc, 0)[0]
        target = self.tmp / "wrapped.pdf"
        pte.save_edited(source, target, [
            pte.Edit(0, run.index, "A longer heading with more words", layout=pte.WRAP_IF_CLEAR)
        ])
        with pymupdf.open(target) as doc:
            replacement = [run for run in pte.read_runs(doc, 0) if run.text != "2025"]
        self.assertGreaterEqual(len(replacement), 2)
        self.assertEqual(" ".join(run.text.strip() for run in replacement), "A longer heading with more words")

    def test_wrap_if_clear_refuses_to_cover_text_below(self) -> None:
        source = self.tmp / "wrap-crowded.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=260, height=200)
        page.insert_text((40, 100), "Heading", fontsize=12)
        page.insert_text((130, 100), "2025", fontsize=12)
        page.insert_text((40, 116), "Reserved", fontsize=12)
        doc.save(source)
        with pymupdf.open(source) as doc:
            run = next(run for run in pte.read_runs(doc, 0) if run.text == "Heading")
        target = self.tmp / "wrapped-crowded.pdf"
        with self.assertRaisesRegex(ConvertXError, "overlap"):
            pte.save_edited(source, target, [
                pte.Edit(0, run.index, "A longer heading with more words", layout=pte.WRAP_IF_CLEAR)
            ])
        self.assertFalse(target.exists())

    def test_ocr_page_text_returns_copyable_text_without_editing_pdf_content(self) -> None:
        source = self.tmp / "scan.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=160, height=100)
        doc.save(source)
        with pymupdf.open(source) as doc, \
                patch.object(ocr_service, "resolve_tesseract_path", return_value=(Path("tesseract.exe"), "test")), \
                patch.object(ocr_service, "configure_tesseract"), \
                patch.object(ocr_service, "available_tesseract_languages", return_value=["eng"]), \
                patch("pytesseract.image_to_string", return_value="Recognized scan text\n"):
            self.assertEqual(ocr_service.ocr_page_text(doc[0]), "Recognized scan text")
            self.assertEqual(doc[0].get_text(), "")

    def test_two_replacements_that_overlap_each_other_are_refused(self) -> None:
        crowded = self.tmp / "two-edits.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=300, height=200)
        page.insert_text((40, 100), "First", fontsize=12)
        page.insert_text((90, 100), "Second", fontsize=12)
        doc.save(crowded)
        with pymupdf.open(crowded) as doc:
            runs = pte.read_runs(doc, 0)
        target = self.tmp / "two-edits-overlap.pdf"
        edits = [pte.Edit(0, runs[0].index, "First replacement"),
                 pte.Edit(0, runs[1].index, "Second replacement")]
        with self.assertRaisesRegex(ConvertXError, "would overlap"):
            pte.save_edited(crowded, target, edits)
        self.assertFalse(target.exists())

    def test_a_replacement_that_runs_off_the_page_is_refused(self) -> None:
        crowded = self.tmp / "edge.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=200, height=200)
        page.insert_text((160, 100), "Name", fontsize=12)
        doc.save(crowded)
        with pymupdf.open(crowded) as doc:
            index = pte.read_runs(doc, 0)[0].index
        target = self.tmp / "off-page.pdf"
        with self.assertRaisesRegex(ConvertXError, "off page"):
            pte.save_edited(crowded, target, [pte.Edit(0, index, "A much longer name")])
        self.assertFalse(target.exists())

    def test_a_replacement_that_runs_into_an_image_is_refused(self) -> None:
        mixed = self.tmp / "mixed.pdf"
        picture = self.tmp / "picture.png"
        Image.new("RGB", (80, 60), (30, 80, 180)).save(picture)
        doc = pymupdf.open()
        page = doc.new_page(width=300, height=180)
        page.insert_image(pymupdf.Rect(95, 80, 175, 140), filename=str(picture))
        page.insert_text((40, 110), "Name", fontsize=12)
        doc.save(mixed)
        with pymupdf.open(mixed) as doc:
            index = pte.read_runs(doc, 0)[0].index
        target = self.tmp / "image-overlap.pdf"
        with self.assertRaisesRegex(ConvertXError, "overlap an image"):
            pte.save_edited(mixed, target, [pte.Edit(0, index, "Name and a longer description")])
        self.assertFalse(target.exists())

    def test_text_over_a_full_page_background_image_can_be_edited(self) -> None:
        mixed = self.tmp / "background.pdf"
        picture = self.tmp / "background.png"
        Image.new("RGB", (200, 200), (30, 80, 180)).save(picture)
        doc = pymupdf.open()
        page = doc.new_page(width=200, height=200)
        page.insert_image(page.rect, filename=str(picture))
        page.insert_text((40, 100), "Name", fontsize=12)
        doc.save(mixed)
        with pymupdf.open(mixed) as doc:
            index = pte.read_runs(doc, 0)[0].index
        target = self.tmp / "background-edited.pdf"
        pte.save_edited(mixed, target, [pte.Edit(0, index, "Name fixed")])
        with pymupdf.open(target) as doc:
            self.assertIn("Name fixed", [run.text.strip() for run in pte.read_runs(doc, 0)])
            pixel = doc[0].get_pixmap(clip=pymupdf.Rect(180, 180, 185, 185), alpha=False).pixel(2, 2)
        self.assertEqual(pixel, (30, 80, 180))

    def test_unicode_fallback_is_bundled_and_embedded_in_the_output(self) -> None:
        unicode_pdf = self.tmp / "unicode.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((60, 100), "Name", fontname="hebo", fontsize=12)
        doc.save(unicode_pdf)
        with pymupdf.open(unicode_pdf) as doc:
            run = pte.read_runs(doc, 0)[0]
            choice = pte.choose_font(doc, run, "Name₹")
        self.assertIn("FiraGO", choice.label)
        self.assertTrue(choice.font.has_glyph(ord("₹")))

        target = self.tmp / "unicode-edited.pdf"
        pte.save_edited(unicode_pdf, target, [pte.Edit(0, run.index, "Name₹")])
        with pymupdf.open(target) as doc:
            self.assertIn("Name₹", [run.text.strip() for run in pte.read_runs(doc, 0)])
            self.assertTrue(any("FiraGO" in font[3] and font[1] != "n/a" for font in doc[0].get_fonts()))

    def test_cjk_fallback_is_available_without_a_system_font(self) -> None:
        with pymupdf.open(self.pdf) as doc:
            run = next(run for run in pte.read_runs(doc, 0) if run.text == "Jonathon Smiht")
            choice = pte.choose_font(doc, run, "中文")
        self.assertIn("Droid Sans Fallback", choice.label)
        self.assertTrue(choice.font.has_glyph(ord("中")))
        target = self.tmp / "cjk-edited.pdf"
        pte.save_edited(self.pdf, target, [pte.Edit(0, run.index, "中文")])
        with pymupdf.open(target) as doc:
            self.assertIn("中文", [run.text.strip() for run in pte.read_runs(doc, 0)])
            self.assertTrue(any("Droid" in font[3] and font[1] != "n/a" for font in doc[0].get_fonts()))

    def test_emptying_a_run_removes_it(self) -> None:
        target = self.tmp / "out.pdf"
        index = next(run.index for run in self.runs(self.pdf) if run.text.strip() == "Hosting")
        pte.save_edited(self.pdf, target, [pte.Edit(0, index, "")])
        texts = [run.text.strip() for run in self.runs(target)]
        self.assertNotIn("Hosting", texts)
        self.assertIn("$90", texts)

    def test_an_edit_that_would_damage_other_text_is_refused(self) -> None:
        crowded = self.tmp / "crowded.pdf"
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((60, 100), "OVERLAP", fontsize=14)
        page.insert_text((62, 101), "SHADOW", fontsize=14, color=(0.5, 0.5, 0.5))
        doc.save(crowded)
        with pymupdf.open(crowded) as doc:
            index = next(run.index for run in pte.read_runs(doc, 0) if run.text == "OVERLAP")
        with self.assertRaises(ConvertXError):
            pte.save_edited(crowded, self.tmp / "out.pdf", [pte.Edit(0, index, "CHANGED")])
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.startswith("out")], [])

    def test_the_original_is_never_replaced_or_changed(self) -> None:
        before = self.pdf.read_bytes()
        with self.assertRaises(ConvertXError):
            pte.save_edited(self.pdf, self.pdf, [pte.Edit(0, 0, "x")])
        with self.assertRaises(ConvertXError):
            pte.save_edited(self.pdf, self.tmp / "out.pdf", [])
        self.edit(("Smiht", "Smith"))
        self.assertEqual(self.pdf.read_bytes(), before)

    def test_the_original_can_be_replaced_when_asked(self) -> None:
        with pymupdf.open(self.pdf) as doc:
            edits, _ = pte.plan_replacements(doc, [("Smiht", "Smith")])
        pte.save_edited(self.pdf, self.pdf, edits, replace_original=True)
        texts = [run.text.strip() for run in self.runs(self.pdf)]
        self.assertIn("Jonathon Smith", texts)
        self.assertIn("Smith Coffee Co.", texts)
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["invoice.pdf"])  # no .part left behind

    def test_command_line_in_place(self) -> None:
        with self.assertRaises(ConvertXError):  # -o naming the original needs --in-place
            run_operation(SimpleNamespace(command="pdf-edit", input=str(self.pdf), replace=[["Smiht", "Smith"]],
                                          output=str(self.pdf)))
        with self.assertRaises(ConvertXError):  # one or the other
            run_operation(SimpleNamespace(command="pdf-edit", input=str(self.pdf), replace=[["Smiht", "Smith"]],
                                          output=str(self.tmp / "x.pdf"), in_place=True))
        args = build_parser().parse_args(["pe", str(self.pdf), "--replace", "Smiht", "Smith", "--in-place"])
        result = run_operation(args)
        self.assertEqual(result.output_paths, [self.pdf.resolve()])
        self.assertIn("Jonathon Smith", [run.text.strip() for run in self.runs(self.pdf)])

    def test_a_locked_pdf_must_be_unlocked_first(self) -> None:
        locked = self.tmp / "locked.pdf"
        with pymupdf.open(self.pdf) as doc:
            doc.save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
        with self.assertRaises(ConvertXError):
            pte.open_for_editing(locked)
        self.assertNotIn("edittext", [a.id for a in catalog.actions_for([locked]) if a.available])

    def test_command_line(self) -> None:
        args = build_parser().parse_args(["pe", str(self.pdf), "--replace", "Smiht", "Smith",
                                          "--replace", "$90", "$95", "--page", "1", "-o", str(self.tmp / "cli.pdf")])
        self.assertEqual(args.replace, [["Smiht", "Smith"], ["$90", "$95"]])
        result = run_operation(args)
        texts = [run.text.strip() for run in self.runs(result.output_paths[0])]
        self.assertIn("Jonathon Smith", texts)
        self.assertIn("$95", texts)
        self.assertIn('"Smiht" -> "Smith": 1 time', result.message)
        with self.assertRaises(ConvertXError):
            run_operation(SimpleNamespace(command="pdf-edit", input=str(self.pdf), replace=[["nowhere", "x"]],
                                          output=str(self.tmp / "none.pdf")))
        with self.assertRaises(ConvertXError):
            run_operation(SimpleNamespace(command="pdf-edit", input=str(self.pdf), replace=None, output=None))

    def test_the_wheel_offers_edit_text_for_a_pdf(self) -> None:
        action = next(a for a in catalog.actions_for([self.pdf]) if a.id == "edittext")
        self.assertEqual((action.ring, action.kind, action.available), (catalog.TOOLS, catalog.EDITOR, True))


if __name__ == "__main__":
    unittest.main()
