from pathlib import Path
import tempfile
import unittest

from PIL import Image

from filex.exceptions import ConvertXError, UnsupportedFormatError
from filex.services.favicon_tools import generate_favicon


class FaviconToolsTests(unittest.TestCase):
    def _make_image(self, path: Path, size=(200, 200), color=(0, 150, 255)) -> None:
        Image.new("RGB", size, color=color).save(path)

    def _make_svg(self, path: Path, size: int = 64) -> None:
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}">'
            f'<circle cx="{size // 2}" cy="{size // 2}" r="{size // 3}" fill="purple"/>'
            f'</svg>'
        )

    def test_generate_favicon_default_sizes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "logo.png"
            self._make_image(src)
            dst = base / "favicon.ico"
            generate_favicon(src, dst)
            self.assertTrue(dst.exists())
            with Image.open(dst) as img:
                self.assertEqual(img.info.get("sizes"), {(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)})

    def test_generate_favicon_custom_sizes_string(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "logo.png"
            self._make_image(src)
            dst = base / "favicon.ico"
            generate_favicon(src, dst, sizes="16,32")
            with Image.open(dst) as img:
                self.assertEqual(img.info.get("sizes"), {(16, 16), (32, 32)})

    def test_generate_favicon_from_jpg_normalizes_to_png_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "logo.jpg"
            self._make_image(src)
            dst = base / "favicon.ico"
            generate_favicon(src, dst, sizes=[16])
            self.assertTrue(dst.exists())
            # the intermediate PNG normalization file must not be left behind
            leftovers = list(base.glob("_*favicon_source.png"))
            self.assertEqual(leftovers, [])

    def test_generate_favicon_from_svg(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "icon.svg"
            self._make_svg(src)
            dst = base / "favicon.ico"
            generate_favicon(src, dst, sizes=[32])
            with Image.open(dst) as img:
                self.assertEqual(img.info.get("sizes"), {(32, 32)})

    def test_unsupported_source_extension_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "doc.pdf"
            src.write_bytes(b"%PDF-1.4\n")
            dst = base / "favicon.ico"
            with self.assertRaises(UnsupportedFormatError):
                generate_favicon(src, dst)

    def test_invalid_sizes_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "logo.png"
            self._make_image(src)
            dst = base / "favicon.ico"
            with self.assertRaises(ConvertXError):
                generate_favicon(src, dst, sizes="not,a,number")


if __name__ == "__main__":
    unittest.main()
