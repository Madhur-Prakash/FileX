"""Presentations to PDF and images: the checks, the command line and the wheel. The
conversion itself needs Microsoft PowerPoint or LibreOffice and a real deck, so these tests
stop short of it: they cover everything FileX decides before handing the deck over."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from filex.cli import build_parser
from filex.discovery import discover_input
from filex.exceptions import ConvertXError, UnsupportedFormatError
from filex.gui import catalog
from filex.operations import run_operation
from filex.services import presentation_tools


class PresentationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.deck = self.tmp / "Quarterly review.pptx"
        self.deck.write_bytes(b"not really a deck")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_every_presentation_format_is_recognised(self) -> None:
        for suffix in (".pptx", ".ppt", ".pptm", ".ppsx", ".pps", ".potx", ".odp"):
            path = self.tmp / f"deck{suffix}"
            path.write_bytes(b"x")
            self.assertEqual(discover_input(path).input_format, "pptx", suffix)
            self.assertEqual(catalog.file_kind(path), "presentation", suffix)

    def test_the_wheel_offers_pdf_and_slide_images(self) -> None:
        actions = catalog.actions_for([self.deck])
        self.assertEqual([a.id for a in actions], ["to:pdf", "to:jpg", "to:png"])
        for action in actions:
            self.assertEqual(action.available, catalog.has_office("PowerPoint"))
            if not action.available:
                self.assertIn("PowerPoint or LibreOffice", action.reason)
        several = catalog.actions_for([self.deck, self.tmp / "other.ppt"])
        self.assertIn("to:pdf", [a.id for a in several])
        self.assertEqual(catalog.describe_selection([self.deck, self.tmp / "b.pptx"]), "2 presentations")

    def test_wrong_inputs_and_outputs_are_refused_before_any_conversion(self) -> None:
        with self.assertRaises(UnsupportedFormatError):
            presentation_tools.presentation_to_pdf(self.tmp / "notes.docx", self.tmp / "out.pdf")
        with self.assertRaises(ConvertXError):
            presentation_tools.presentation_to_pdf(self.tmp / "missing.pptx", self.tmp / "out.pdf")
        with self.assertRaises(UnsupportedFormatError):
            presentation_tools.presentation_to_pdf(self.deck, self.tmp / "out.docx")
        with self.assertRaises(UnsupportedFormatError):
            presentation_tools.presentation_to_images(self.deck, self.tmp / "slides", ".gif")
        with self.assertRaises(ConvertXError):
            presentation_tools.presentation_to_images(self.deck, self.tmp / "slides", ".png", dpi=5000)
        self.assertFalse((self.tmp / "slides").exists())

    def test_convert_sends_slide_images_to_their_own_command(self) -> None:
        with self.assertRaises(UnsupportedFormatError) as caught:
            run_operation(SimpleNamespace(command="convert", input=str(self.deck), output=str(self.tmp / "deck.png")))
        self.assertIn("ppt-to-image", str(caught.exception))

    def test_command_line(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["ppt-to-pdf", "deck.pptx", "-o", "deck.pdf"])
        self.assertEqual((args.command, args.output), ("ppt-to-pdf", "deck.pdf"))
        args = parser.parse_args(["ppti", "deck.ppt"])
        self.assertEqual((args.command, args.format, args.dpi, args.output_dir), ("ppt-to-image", "png", 150, None))
        args = parser.parse_args(["ppt-to-image", "deck.pptx", "--format", "jpg", "--dpi", "300", "-o", "out"])
        self.assertEqual((args.format, args.dpi, args.output_dir), ("jpg", 300, "out"))
        with self.assertRaises(SystemExit):
            parser.parse_args(["ppt-to-image", "deck.pptx", "--dpi", "9000"])


if __name__ == "__main__":
    unittest.main()
