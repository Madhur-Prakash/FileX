from pathlib import Path
import tempfile
import unittest

from PIL import Image

from filex.exceptions import UnsupportedFormatError
from filex.services.image_tools import convert_image


class ConvertImageTests(unittest.TestCase):
    def _make_image(self, path: Path, mode: str = "RGB", size=(64, 64), color=(255, 0, 0)) -> None:
        Image.new(mode, size, color=color).save(path)

    def _make_svg(self, path: Path, width: int = 100, height: int = 50) -> None:
        path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
            f'<circle cx="{width // 2}" cy="{height // 2}" r="{min(width, height) // 3}" fill="blue"/>'
            f'</svg>'
        )

    def test_jpg_to_png(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "photo.jpg"
            self._make_image(src)
            dst = base / "photo.png"
            convert_image(src, dst)
            self.assertTrue(dst.exists())
            with Image.open(dst) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.size, (64, 64))

    def test_png_with_alpha_to_webp_preserves_alpha(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "logo.png"
            self._make_image(src, mode="RGBA", color=(0, 255, 0, 128))
            dst = base / "logo.webp"
            convert_image(src, dst)
            with Image.open(dst) as img:
                self.assertEqual(img.format, "WEBP")
                self.assertEqual(img.mode, "RGBA")

    def test_png_with_alpha_to_jpg_composites_on_white(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "logo.png"
            self._make_image(src, mode="RGBA", color=(0, 255, 0, 0))  # fully transparent
            dst = base / "logo.jpg"
            convert_image(src, dst)
            with Image.open(dst) as img:
                self.assertEqual(img.format, "JPEG")
                self.assertEqual(img.mode, "RGB")
                pixel = img.getpixel((0, 0))
                self.assertTrue(all(channel > 200 for channel in pixel))

    def test_unsupported_target_extension_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "photo.jpg"
            self._make_image(src)
            with self.assertRaises(UnsupportedFormatError):
                convert_image(src, base / "photo.xyz")
            convert_image(src, base / "photo.gif")  # GIF, ICO, AVIF and HEIC are written as the app writes them
            with Image.open(base / "photo.gif") as made:
                self.assertEqual(made.format, "GIF")

    def test_svg_to_png_default_scale(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "icon.svg"
            self._make_svg(src, width=100, height=50)
            dst = base / "icon.png"
            convert_image(src, dst)
            with Image.open(dst) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.size, (200, 100))  # default svg_scale=2.0
                rgba = img.convert("RGBA")
                self.assertNotEqual(rgba.getpixel((0, 0)), rgba.getpixel((100, 50)))

    def test_svg_to_jpg_custom_scale(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            src = base / "icon.svg"
            self._make_svg(src, width=100, height=50)
            dst = base / "icon.jpg"
            convert_image(src, dst, svg_scale=1.0)
            with Image.open(dst) as img:
                self.assertEqual(img.format, "JPEG")
                self.assertEqual(img.size, (100, 50))


if __name__ == "__main__":
    unittest.main()
