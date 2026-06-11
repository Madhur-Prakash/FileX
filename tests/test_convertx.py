import tempfile
import unittest
from pathlib import Path

from convertx.cli import build_parser
from convertx.converter import registry
from convertx.converters import load_builtin_converters
from convertx.discovery import discover_input
from convertx.output import default_output_path


class ConvertXTests(unittest.TestCase):
    def test_default_output_path_uses_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cwd = Path.cwd()
            try:
                target = Path(tmpdir)
                input_path = target / "report.pdf"
                input_path.touch()
                self.assertEqual(default_output_path(input_path), cwd / "report.docx")
            finally:
                pass

    def test_discover_input_recognizes_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "report.pdf"
            input_path.touch()
            discovered = discover_input(input_path)
            self.assertEqual(discovered.input_format, "pdf")

    def test_builtin_converter_registers(self) -> None:
        load_builtin_converters()
        converter_cls = registry.get("pdf", "docx")
        self.assertEqual(converter_cls.input_format, "pdf")
        self.assertEqual(converter_cls.output_format, "docx")

    def test_default_output_for_pdf_uses_docx_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "report.pdf"
            input_path.touch()
            self.assertEqual(default_output_path(input_path), Path.cwd() / "report.docx")

    def test_parser_aliases_map_to_canonical_commands(self) -> None:
        parser = build_parser()
        self.assertEqual(parser.parse_args(["pti", "input.pdf"]).command, "pdf-to-image")
        self.assertEqual(parser.parse_args(["itp", "image.jpg"]).command, "image-to-pdf")
        self.assertEqual(parser.parse_args(["c", "input.pdf"]).command, "convert")
        self.assertEqual(parser.parse_args(["m", "a.pdf", "b.pdf"]).command, "merge")


if __name__ == "__main__":
    unittest.main()
