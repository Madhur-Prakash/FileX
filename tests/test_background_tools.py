from pathlib import Path
import tempfile
import unittest

from PIL import Image

from filex.exceptions import ConvertXError, UnsupportedFormatError
from filex.services.background_tools import change_background, parse_color, remove_background


class BackgroundToolsTests(unittest.TestCase):
    def _make_image(self, path: Path, size=(48, 48), color=(200, 30, 30)) -> None:
        Image.new("RGB", size, color=color).save(path)

    def test_remove_background_produces_transparent_png(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "photo.jpg"
            self._make_image(src)
            dst = base / "photo_nobg.png"
            remove_background(src, dst)
            self.assertTrue(dst.exists())
            with Image.open(dst) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.mode, "RGBA")

    def test_remove_background_rejects_alpha_less_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "photo.jpg"
            self._make_image(src)
            dst = base / "photo_nobg.jpg"
            with self.assertRaises(UnsupportedFormatError):
                remove_background(src, dst)

    def test_change_background_composites_solid_color(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "photo.jpg"
            self._make_image(src)
            dst = base / "photo_bg.png"
            change_background(src, dst, "blue")
            self.assertTrue(dst.exists())
            with Image.open(dst) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.mode, "RGB")

    def test_change_background_accepts_hex_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "photo.jpg"
            self._make_image(src)
            dst = base / "photo_bg.jpg"
            change_background(src, dst, "#ff5733")
            self.assertTrue(dst.exists())
            with Image.open(dst) as img:
                self.assertEqual(img.format, "JPEG")

    def test_change_background_rejects_unrecognized_color(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "photo.jpg"
            self._make_image(src)
            dst = base / "photo_bg.png"
            with self.assertRaises(ConvertXError):
                change_background(src, dst, "notacolor")

    def test_parse_color_supports_names_and_hex(self) -> None:
        self.assertEqual(parse_color("red"), (255, 0, 0))
        self.assertEqual(parse_color("#ff5733"), (255, 87, 51))

    def test_unsupported_source_extension_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "icon.svg"
            src.write_text('<svg xmlns="http://www.w3.org/2000/svg"></svg>')
            dst = base / "icon_nobg.png"
            with self.assertRaises(UnsupportedFormatError):
                remove_background(src, dst)


if __name__ == "__main__":
    unittest.main()
