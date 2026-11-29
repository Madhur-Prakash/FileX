"""Editing a PDF's text in place: reading runs, writing fixes in the right font and spot,
keeping everything around them, and refusing what would damage the page."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import pymupdf

from filex.cli import build_parser
from filex.exceptions import ConvertXError
from filex.gui import catalog
from filex.operations import run_operation
from filex.services import pdf_text_edit as pte

RED = (0.88, 0.11, 0.28)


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
