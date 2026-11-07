import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageOps

from filex.gui import catalog
from filex.services.image_edit import avif_supported, heif_supported
from filex.services.image_tools import compress_image
from filex.services.video_tools import (
    _find_ffmpeg,
    _has_encoder,
    _probe_video_codec,
    compress_video,
)


def _photo(size=(480, 360), seed=1) -> Image.Image:
    """Something photo-like: smooth gradients with grain, which lossy formats shrink well."""
    w, h = size
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, w)[None, :, None]
    y = np.linspace(0, 1, h)[:, None, None]
    full = np.ones((h, w, 1))
    base = np.concatenate([(x * 200 + 30) * full, (y * 180 + 40) * full, ((1 - x) * 150 + 60) * full], axis=2)
    return Image.fromarray(np.clip(base + rng.normal(0, 6, (h, w, 3)), 0, 255).astype(np.uint8))


def _screenshot(size=(640, 400)) -> Image.Image:
    """Something screenshot-like: flat panels, lines of 'text' and one gradient bar."""
    w, h = size
    a = np.full((h, w, 3), 246, np.uint8)
    a[:40] = (225, 29, 72)
    a[60:380, 20:300] = (255, 255, 255)
    for row in range(80, 360, 18):
        a[row:row + 6, 40:40 + (row * 7) % 220] = (28, 25, 23)
    a[60:100, 320:620] = np.linspace((225, 29, 72), (249, 115, 84), 300).astype(np.uint8)[None]
    return Image.fromarray(a)


def _phone_metadata():
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways: show rotated 90 degrees
    exif[0x010F] = "Phone"
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    return exif, icc


class ImageCompressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._dir.name)

    def tearDown(self) -> None:
        self._dir.cleanup()

    def test_jpeg_keeps_rotation_exif_and_colour_profile(self) -> None:
        exif, icc = _phone_metadata()
        source = self.tmp / "phone.jpg"
        _photo().save(source, quality=98, exif=exif, icc_profile=icc)
        target = self.tmp / "phone small.jpg"
        compress_image(source, target, quality=60)
        self.assertLess(target.stat().st_size, source.stat().st_size)
        with Image.open(target) as image:
            self.assertEqual(image.getexif()[0x0112], 6)
            self.assertEqual(image.getexif()[0x010F], "Phone")
            self.assertEqual(image.info.get("icc_profile"), icc)

    def test_webp_keeps_exif(self) -> None:
        exif, icc = _phone_metadata()
        source = self.tmp / "photo.webp"
        _photo().save(source, quality=98, exif=exif, icc_profile=icc)
        target = self.tmp / "photo small.webp"
        compress_image(source, target, quality=50)
        with Image.open(target) as image:
            self.assertEqual(image.getexif()[0x0112], 6)
            self.assertEqual(image.info.get("icc_profile"), icc)

    def test_png_high_quality_is_lossless(self) -> None:
        source = self.tmp / "shot.png"
        _screenshot().save(source, compress_level=1)
        target = self.tmp / "shot small.png"
        compress_image(source, target, quality=85)
        with Image.open(source) as a, Image.open(target) as b:
            # 2.0: OxiPNG may store it as a palette when it has under 256 colours, losslessly
            self.assertTrue(np.array_equal(np.asarray(a), np.asarray(b.convert("RGB"))))

    def test_png_balanced_reduces_colours_and_still_looks_the_same(self) -> None:
        image = _photo()
        image.paste((246, 246, 246), (0, 0, 120, 360))  # a flat panel beside the photo
        source = self.tmp / "photo.png"
        image.save(source)
        lossless = self.tmp / "lossless.png"
        balanced = self.tmp / "balanced.png"
        compress_image(source, lossless, quality=85)
        compress_image(source, balanced, quality=70)
        self.assertLess(balanced.stat().st_size, lossless.stat().st_size * 0.7)
        with Image.open(source) as a, Image.open(balanced) as b:
            self.assertEqual(b.mode, "P")
            diff = np.abs(np.asarray(a, np.int16) - np.asarray(b.convert("RGB"), np.int16))
            self.assertLess(float(diff.mean()), 6.0)
            self.assertEqual(b.convert("RGB").getpixel((60, 200)), (246, 246, 246))  # flat areas stay exact

    def test_png_balanced_is_never_bigger_than_high_quality(self) -> None:
        source = self.tmp / "shot.png"
        _screenshot().save(source)
        lossless = self.tmp / "lossless.png"
        balanced = self.tmp / "balanced.png"
        compress_image(source, lossless, quality=85)
        compress_image(source, balanced, quality=70)
        self.assertLessEqual(balanced.stat().st_size, lossless.stat().st_size)

    def test_png_with_soft_transparency_stays_lossless(self) -> None:
        image = _screenshot().convert("RGBA")
        alpha = np.tile(np.linspace(0, 255, image.width).astype(np.uint8), (image.height, 1))
        image.putalpha(Image.fromarray(alpha))
        source = self.tmp / "logo.png"
        image.save(source, compress_level=1)
        target = self.tmp / "logo small.png"
        compress_image(source, target, quality=70)
        with Image.open(source) as a, Image.open(target) as b:
            self.assertEqual(b.mode, "RGBA")
            self.assertTrue(np.array_equal(np.asarray(a), np.asarray(b)))

    def test_png_with_hard_transparency_keeps_it(self) -> None:
        image = _screenshot().convert("RGBA")
        alpha = np.full((image.height, image.width), 255, np.uint8)
        alpha[:, :100] = 0
        image.putalpha(Image.fromarray(alpha))
        source = self.tmp / "cutout.png"
        image.save(source)
        target = self.tmp / "cutout small.png"
        compress_image(source, target, quality=70)
        with Image.open(target) as b:
            rgba = b.convert("RGBA")
            self.assertEqual(rgba.getpixel((50, 200))[3], 0)
            self.assertEqual(rgba.getpixel((400, 200))[3], 255)

    def test_animated_webp_and_png_keep_every_frame(self) -> None:
        frames = [_photo(seed=n) for n in range(3)]
        for suffix in (".webp", ".png"):
            source = self.tmp / f"anim{suffix}"
            frames[0].save(source, save_all=True, append_images=frames[1:], duration=100, loop=0, quality=98)
            target = self.tmp / f"anim small{suffix}"
            compress_image(source, target, quality=50)
            with Image.open(target) as image:
                self.assertEqual(getattr(image, "n_frames", 1), 3, suffix)

    @unittest.skipUnless(heif_supported(), "needs pillow-heif")
    def test_heic_compresses_and_shows_the_same_way(self) -> None:
        exif, _ = _phone_metadata()
        source = self.tmp / "IMG_0001.heic"
        _photo().save(source, format="HEIF", quality=95, exif=exif.tobytes())
        target = self.tmp / "IMG_0001 small.heic"
        compress_image(source, target, quality=45)
        self.assertLess(target.stat().st_size, source.stat().st_size)
        # pillow-heif applies the rotation when decoding, so both open upright
        with Image.open(source) as a, Image.open(target) as b:
            self.assertEqual(ImageOps.exif_transpose(a).size, ImageOps.exif_transpose(b).size)
            self.assertEqual(b.getexif()[0x010F], "Phone")

    @unittest.skipUnless(avif_supported(), "needs AVIF support in Pillow")
    def test_avif_compresses(self) -> None:
        source = self.tmp / "photo.avif"
        _photo().save(source, format="AVIF", quality=95)
        target = self.tmp / "photo small.avif"
        compress_image(source, target, quality=45)
        self.assertLess(target.stat().st_size, source.stat().st_size)


class CompressOnTheWheelTests(unittest.TestCase):
    def ids(self, names: list[str]) -> set[str]:
        return {action.id for action in catalog.actions_for([Path(name) for name in names])}

    def test_offered_for_formats_it_can_compress(self) -> None:
        for name in ("a.jpg", "a.png", "a.webp", "a.heic", "a.avif", "a.tiff"):
            self.assertIn("compress", self.ids([name]), name)
        self.assertIn("compress", self.ids(["a.jpg", "b.png"]))

    def test_offered_for_gif_ico_and_bmp_too(self) -> None:
        # 2.0: the compression engine re-encodes GIFs (FFmpeg palettes), stores icons as
        # optimised PNG entries, and saves BMPs as PNG or JPEG
        for name in ("a.gif", "a.ico", "a.bmp"):
            self.assertIn("compress", self.ids([name]), name)
        self.assertIn("compress", self.ids(["a.jpg", "b.gif"]))
        self.assertIn("compress", self.ids(["a.jpg", "b.ico", "c.pdf"]))


def _ffmpeg_with(*encoders: str) -> bool:
    try:
        ffmpeg = _find_ffmpeg()
    except FileNotFoundError:
        return False
    return all(_has_encoder(ffmpeg, name) for name in encoders)


@unittest.skipUnless(_ffmpeg_with("libx264", "libx265"), "needs ffmpeg with libx264 and libx265")
class VideoCompressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._dir.name)
        self.ffmpeg = _find_ffmpeg()

    def tearDown(self) -> None:
        self._dir.cleanup()

    def clip(self, name: str, codec: str) -> Path:
        path = self.tmp / name
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=duration=2:size=640x360:rate=30",
                        "-f", "lavfi", "-i", "sine=duration=2", "-c:v", codec, "-b:v", "3M", "-c:a", "aac", str(path)],
                       check=True, capture_output=True)
        return path

    def test_hevc_stays_hevc_and_plays_on_apple_devices(self) -> None:
        source = self.clip("IMG_0001.mov", "libx265")
        target = self.tmp / "IMG_0001 small.mov"
        compress_video(source, target, quality=70)
        self.assertEqual(_probe_video_codec(target, self.ffmpeg), "hevc")
        info = subprocess.run([self.ffmpeg, "-hide_banner", "-i", str(target)], capture_output=True, text=True,
                              check=False).stderr
        self.assertIn("hvc1", info)
        self.assertLess(target.stat().st_size, source.stat().st_size)

    def test_h264_stays_h264(self) -> None:
        source = self.clip("clip.mp4", "libx264")
        target = self.tmp / "clip small.mp4"
        compress_video(source, target, quality=70)
        self.assertEqual(_probe_video_codec(target, self.ffmpeg), "h264")
        self.assertLess(target.stat().st_size, source.stat().st_size)


if __name__ == "__main__":
    unittest.main()
