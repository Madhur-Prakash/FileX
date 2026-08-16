import tempfile
import unittest
from pathlib import Path

from filex.cli import build_parser
from filex.converter import registry
from filex.converters import load_builtin_converters
from filex.discovery import discover_input
from filex.output import default_output_path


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

    def test_discover_input_recognizes_svg(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            input_path = Path(tmpdir) / "icon.svg"
            input_path.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>')
            discovered = discover_input(input_path)
            self.assertEqual(discovered.input_format, "svg")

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

    def test_parser_img_convert_alias(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["imgc", "icon.svg", "-o", "icon.png"])
        self.assertEqual(args.command, "img-convert")
        self.assertEqual(args.scale, 2.0)

    def test_parser_remove_bg_alias(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["rbg", "photo.jpg", "-o", "photo.png"])
        self.assertEqual(args.command, "remove-bg")

    def test_parser_change_bg_alias(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["cbg", "photo.jpg", "-o", "photo.png", "--color", "red"])
        self.assertEqual(args.command, "change-bg")
        self.assertEqual(args.color, "red")

    def test_parser_favicon_alias_and_default_sizes(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["fav", "logo.png", "-o", "favicon.ico"])
        self.assertEqual(args.command, "favicon")
        self.assertEqual(args.sizes, "16,32,48,64,256")

    def test_parser_favicon_custom_sizes(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["favicon", "logo.png", "-o", "favicon.ico", "--sizes", "16,32"])
        self.assertEqual(args.sizes, "16,32")


if __name__ == "__main__":
    unittest.main()
