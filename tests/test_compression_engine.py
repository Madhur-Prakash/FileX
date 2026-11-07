"""The compression engine (services.compression): images, videos, sizes, quality, safety.

Cases that need an optional encoder (JPEG XL, jpegtran, pngquant, AVIF, HEIC, an NVIDIA
GPU, libx265, VMAF) skip when it is missing, and the skip reason names what was missing.
"""

import json
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image, ImageCms, ImageOps

from filex.services.compression import encoder_registry, engine, video_engine
from filex.services.compression.models import (Audio, Cancelled, CancelToken, CompressionSettings, Container,
                                               ImageFormat, Kind, Mode, VideoCodec)

CAPS = encoder_registry.capabilities()


def _photo(size=(640, 480), seed=1) -> Image.Image:
    w, h = size
    rng = np.random.default_rng(seed)
    full = np.ones((h, w, 1))
    x = np.linspace(0, 1, w)[None, :, None] * full
    y = np.linspace(0, 1, h)[:, None, None] * full
    base = np.concatenate([x * 200 + 30, y * 180 + 40, (1 - x) * 150 + 60], axis=2)
    return Image.fromarray(np.clip(base + rng.normal(0, 6, (h, w, 3)), 0, 255).astype(np.uint8))


def _graphic(size=(640, 400)) -> Image.Image:
    image = Image.new("RGB", size, (246, 243, 239))
    image.paste((225, 29, 72), (0, 0, size[0], 40))
    for row in range(60, size[1] - 20, 20):
        image.paste((28, 25, 23), (30, row, 30 + (row * 7) % 400, row + 6))
    return image


def _phone_exif() -> tuple[bytes, bytes]:
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways
    exif[0x010F] = "Phone"
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    return exif.tobytes(), icc


class _Files(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._dir.name)
        self.out = self.tmp / "out"
        self.out.mkdir()

    def tearDown(self) -> None:
        self._dir.cleanup()

    def compress(self, source: Path, settings: CompressionSettings | None = None, **kwargs):
        return engine.compress_file(source, settings or CompressionSettings(),
                                    lambda suffix: self.out / f"{source.stem}{suffix}", **kwargs)

    def leftovers(self) -> list[str]:
        return sorted(p.name for p in self.out.iterdir() if p.name.startswith(".filex-"))


# --- images ------------------------------------------------------------------------------------


class ImageFormatsTests(_Files):
    """Every image format the engine takes, at Balanced: a smaller copy in the same format
    (BMP: as PNG or JPEG), decodable, and the original untouched."""

    def check(self, name: str, image: Image.Image, fmt: str, expect_format: str, **save) -> None:
        source = self.tmp / name
        image.save(source, format=fmt, **save)
        before = source.read_bytes()
        result = self.compress(source)
        self.assertEqual(source.read_bytes(), before, "the original was changed")
        self.assertIn(result.status, ("compressed", "kept"), result.message)
        if result.status == "compressed":
            self.assertLess(result.output_size, result.original_size)
            with Image.open(result.output) as reopened:
                reopened.load()
                self.assertEqual(reopened.format, expect_format)
        self.assertEqual(self.leftovers(), [])

    def test_jpeg(self):
        self.check("a.jpg", _photo(), "JPEG", "JPEG", quality=98)

    def test_png(self):
        self.check("a.png", _graphic(), "PNG", "PNG", compress_level=0)

    def test_webp(self):
        self.check("a.webp", _photo(), "WEBP", "WEBP", quality=98)

    def test_tiff(self):
        self.check("a.tiff", _photo(), "TIFF", "TIFF")

    def test_gif(self):
        self.check("a.gif", _graphic(), "GIF", "GIF")

    def test_ico(self):
        self.check("a.ico", _photo((256, 256)), "ICO", "ICO", sizes=[(16, 16), (32, 32), (256, 256)])

    def test_bmp_becomes_a_compressed_format(self):
        source = self.tmp / "scan.bmp"
        _photo().save(source)
        result = self.compress(source)
        self.assertEqual(result.status, "compressed")
        self.assertIn(result.output.suffix, (".jpg", ".png"))
        self.assertTrue(any("BMP has no compression" in note for note in result.notes))

    @unittest.skipUnless(CAPS.avif, "AVIF: this Pillow build can't write AVIF")
    def test_avif(self):
        self.check("a.avif", _photo(), "AVIF", "AVIF", quality=95)

    @unittest.skipUnless(CAPS.heif, "HEIC: pillow-heif is not installed")
    def test_heic(self):
        self.check("a.heic", _photo(), "HEIF", "HEIF", quality=95)


class ImageEncoderTests(_Files):
    def test_explicit_formats_convert_and_say_so(self):
        source = self.tmp / "a.jpg"
        _photo().save(source, quality=98)
        for fmt, suffix, needed in ((ImageFormat.WEBP, ".webp", True), (ImageFormat.PNG, ".png", True),
                                    (ImageFormat.AVIF, ".avif", CAPS.avif)):
            if not needed:
                continue
            settings = CompressionSettings()
            settings.image.output_format = fmt
            result = self.compress(source, settings)
            self.assertEqual(result.status, "compressed", result.message)
            self.assertEqual(result.output.suffix, suffix)
            self.assertTrue(any("Converted from JPEG" in note for note in result.notes))

    def test_png_lossless_is_pixel_exact(self):
        source = self.tmp / "a.png"
        image = _graphic()
        image.save(source, compress_level=0)
        result = self.compress(source, CompressionSettings(mode=Mode.LOSSLESS))
        self.assertEqual(result.status, "compressed")
        self.assertEqual(result.codec, "OxiPNG" if CAPS.oxipng else "Pillow")
        with Image.open(source) as a, Image.open(result.output) as b:
            self.assertTrue(np.array_equal(np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB"))))

    def test_png_keeps_soft_transparency_exactly(self):
        image = _photo().convert("RGBA")
        image.putalpha(Image.fromarray(np.tile(np.linspace(0, 255, 640).astype(np.uint8), (480, 1))))
        source = self.tmp / "logo.png"
        image.save(source, compress_level=0)
        result = self.compress(source)
        with Image.open(source) as a, Image.open(result.output or source) as b:
            if CAPS.pngquant:
                # pngquant makes palettes with transparency, so it may reduce these; the
                # transparency gradient must survive, and the quality check must have passed
                self.assertTrue(result.quality.get("ssim", 0) >= CompressionSettings().min_ssim())
                alpha = np.asarray(b.convert("RGBA"))[..., 3].astype(int)
                self.assertLess(np.abs(alpha - np.asarray(a)[..., 3].astype(int)).mean(), 4)
            else:  # FileX's own palette can't hold soft transparency, so it stays lossless
                self.assertEqual(b.mode, "RGBA")
                self.assertTrue(np.array_equal(np.asarray(a), np.asarray(b)))

    def test_jpeg_with_transparency_is_explained(self):
        image = _graphic().convert("RGBA")
        image.putalpha(128)
        source = self.tmp / "a.png"
        image.save(source)
        settings = CompressionSettings()
        settings.image.output_format = ImageFormat.JPEG
        result = self.compress(source, settings)
        self.assertEqual(result.status, "failed")
        self.assertIn("transparency", result.message)
        settings.image.keep_transparency = False  # then it is flattened on white
        self.assertEqual(self.compress(source, settings).status, "compressed")

    def test_animated_gif_and_webp_keep_every_frame(self):
        frames = [_photo((160, 120), seed=n) for n in range(4)]
        source = self.tmp / "anim.gif"
        frames[0].save(source, save_all=True, append_images=frames[1:], duration=100, loop=0)
        settings = CompressionSettings()
        settings.image.output_format = ImageFormat.WEBP
        result = self.compress(source, settings)
        self.assertEqual(result.status, "compressed")
        with Image.open(result.output) as image:
            self.assertEqual(image.n_frames, 4)
        settings.image.output_format = ImageFormat.JPEG
        result = self.compress(source, settings)
        self.assertEqual(result.status, "failed")
        self.assertIn("animation", result.message)

    @unittest.skipUnless(CAPS.jxl and CAPS.djxl, "JPEG XL: cjxl and djxl (libjxl) are not installed")
    def test_jpeg_xl_lossless_round_trip(self):
        source = self.tmp / "a.png"
        _graphic().save(source)
        settings = CompressionSettings(mode=Mode.LOSSLESS)
        settings.image.output_format = ImageFormat.JXL
        result = self.compress(source, settings)
        self.assertEqual(result.status, "compressed", result.message)
        decoded = self.tmp / "back.png"
        subprocess.run([CAPS.djxl, str(result.output), str(decoded)], check=True, capture_output=True)
        with Image.open(source) as a, Image.open(decoded) as b:
            self.assertTrue(np.array_equal(np.asarray(a.convert("RGB")), np.asarray(b.convert("RGB"))))

    @unittest.skipUnless(CAPS.jpegtran, "Lossless JPEG: jpegtran (libjpeg-turbo) is not installed")
    def test_jpeg_lossless_by_jpegtran(self):
        source = self.tmp / "a.jpg"
        _photo().save(source, quality=95, optimize=False)
        result = self.compress(source, CompressionSettings(mode=Mode.LOSSLESS))
        self.assertIn(result.status, ("compressed", "kept"))
        if result.output:
            with Image.open(source) as a, Image.open(result.output) as b:
                self.assertTrue(np.array_equal(np.asarray(a), np.asarray(b)))

    def test_jpeg_lossless_without_jpegtran_keeps_the_original(self):
        source = self.tmp / "a.jpg"
        _photo().save(source, quality=95)
        caps = replace(CAPS, jpegtran=None)
        result = engine.compress_file(source, CompressionSettings(mode=Mode.LOSSLESS),
                                      lambda suffix: self.out / f"a{suffix}", caps=caps)
        self.assertEqual(result.status, "kept")
        self.assertIn("jpegtran", result.message)
        self.assertEqual(list(self.out.iterdir()), [])

    @unittest.skipUnless(CAPS.pngquant, "pngquant is not installed (FileX's own palette is used instead)")
    def test_pngquant_palette(self):
        source = self.tmp / "a.png"
        _photo().save(source)
        result = self.compress(source)
        self.assertEqual(result.status, "compressed")
        self.assertIn("pngquant", result.codec)


class ImageMetadataTests(_Files):
    def test_exif_orientation_and_colour_profile_survive(self):
        exif, icc = _phone_exif()
        source = self.tmp / "IMG_0001.jpg"
        _photo().save(source, quality=98, exif=exif, icc_profile=icc)
        result = self.compress(source)
        self.assertTrue(result.metadata_kept)
        with Image.open(result.output) as image:
            self.assertEqual(image.getexif()[0x0112], 6)  # JPEG viewers turn it, as for the original
            self.assertEqual(image.info.get("icc_profile"), icc)
            self.assertEqual(ImageOps.exif_transpose(image).size, (480, 640))

    def test_formats_without_a_reliable_flag_get_upright_pixels(self):
        exif, icc = _phone_exif()
        source = self.tmp / "IMG_0002.jpg"
        _photo().save(source, quality=98, exif=exif, icc_profile=icc)
        settings = CompressionSettings()
        settings.image.output_format = ImageFormat.PNG
        result = self.compress(source, settings)
        with Image.open(result.output) as image:
            self.assertEqual(image.size, (480, 640))  # turned in the pixels
            self.assertEqual(int(image.getexif().get(0x0112, 1)), 1)

    def test_metadata_can_be_left_out(self):
        exif, icc = _phone_exif()
        source = self.tmp / "IMG_0003.jpg"
        _photo().save(source, quality=98, exif=exif, icc_profile=icc)
        settings = CompressionSettings()
        settings.image.keep_exif = settings.image.keep_icc = False
        result = self.compress(source, settings)
        with Image.open(result.output) as image:
            self.assertNotIn(0x010F, image.getexif())
            self.assertIsNone(image.info.get("icc_profile"))
            self.assertEqual(image.size, (480, 640))  # the turn moved into the pixels, not lost


class ImageSizeAndQualityTests(_Files):
    def test_fit_under_a_size(self):
        source = self.tmp / "a.jpg"
        _photo((1200, 900)).save(source, quality=98)
        target = source.stat().st_size // 4
        result = self.compress(source, CompressionSettings(mode=Mode.TARGET, target_bytes=target))
        self.assertEqual(result.status, "compressed", result.message)
        self.assertLessEqual(result.output.stat().st_size, target)  # measured on disk
        self.assertTrue(result.target_met)

    def test_an_impossible_size_is_explained(self):
        source = self.tmp / "a.jpg"
        _photo((1200, 900)).save(source, quality=98)
        result = self.compress(source, CompressionSettings(mode=Mode.TARGET, target_bytes=2_000))
        self.assertEqual(result.status, "failed")
        self.assertIn("Couldn't get under", result.message)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_fit_under_may_scale_down_when_allowed(self):
        source = self.tmp / "a.jpg"
        _photo((1200, 900)).save(source, quality=98)
        settings = CompressionSettings(mode=Mode.TARGET, target_bytes=3_000)
        settings.image.keep_resolution = False
        settings.check.min_ssim = 0.6  # this is about scaling, not the quality limit
        result = self.compress(source, settings)
        self.assertEqual(result.status, "compressed", result.message)
        self.assertLessEqual(result.output_size, 3_000)
        with Image.open(result.output) as image:
            self.assertLess(image.width, 1200)

    def test_quality_check_raises_quality_until_it_passes(self):
        source = self.tmp / "a.jpg"
        _photo().save(source, quality=98)
        settings = CompressionSettings(mode=Mode.CUSTOM, custom_quality=20)
        settings.check.min_ssim = 0.97
        result = self.compress(source, settings)
        self.assertIn("ssim", result.quality)
        self.assertTrue(result.quality["ssim"] >= 0.97 or any("quality limit" in n for n in result.notes))

    def test_a_copy_that_is_not_smaller_is_not_kept(self):
        source = self.tmp / "graphic.png"
        _graphic().save(source, compress_level=0)
        once = self.compress(source)  # as small as FileX gets it
        self.assertEqual(once.status, "compressed")
        again_dir = self.tmp / "again"
        again_dir.mkdir()
        result = engine.compress_file(once.output, CompressionSettings(), lambda suffix: again_dir / f"x{suffix}")
        self.assertEqual(result.status, "kept")
        self.assertIsNone(result.output)
        self.assertEqual(list(again_dir.iterdir()), [])

    def test_a_broken_file_fails_cleanly(self):
        source = self.tmp / "broken.jpg"
        source.write_bytes(b"\xff\xd8\xff not really a jpeg")
        result = self.compress(source)
        self.assertEqual(result.status, "failed")
        self.assertEqual(list(self.out.iterdir()), [])


# --- videos -------------------------------------------------------------------------------------


def _ffmpeg_has(*encoders: str) -> bool:
    return bool(CAPS.ffmpeg) and all(CAPS.has(e) for e in encoders)


def _clip(path: Path, codec: str, extra: list[str] = (), seconds: float = 2, size: str = "640x360",
          rotate: int | None = None) -> Path:
    """A test clip with audio; ``rotate`` adds a rotation flag the way phones do (the
    pixels stay as recorded, a display matrix says how to turn them)."""
    plain = path.with_name("plain " + path.name) if rotate is not None else path
    subprocess.run([CAPS.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=duration={seconds}:size={size}:rate=30", "-f", "lavfi", "-i", f"sine=duration={seconds}",
                    "-c:v", codec, *extra, "-c:a", "aac", "-b:a", "96k", str(plain)], check=True, capture_output=True)
    if rotate is not None:
        subprocess.run([CAPS.ffmpeg, "-v", "error", "-y", "-display_rotation", str(rotate), "-i", str(plain), "-c", "copy",
                        str(path)], check=True, capture_output=True)
        plain.unlink()
    return path


def _streams(path: Path) -> list[dict]:
    out = subprocess.run([CAPS.ffprobe, "-v", "error", "-print_format", "json", "-show_streams", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"]


@unittest.skipUnless(_ffmpeg_has("libx264") and CAPS.ffprobe, "Videos: ffmpeg with libx264 and ffprobe are needed")
class VideoTests(_Files):
    def test_probe_reads_codec_size_rotation_and_audio(self):
        source = _clip(self.tmp / "a.mp4", "libx264", ["-b:v", "2M"], rotate=90)
        info = video_engine.probe(source, CAPS)
        self.assertEqual(info.codec, "h264")
        self.assertEqual((info.width, info.height), (640, 360))
        self.assertEqual(info.display_size, (360, 640))
        self.assertEqual([a.codec for a in info.audio], ["aac"])
        self.assertAlmostEqual(info.duration, 2, delta=0.2)

    def test_h264_stays_h264_and_keeps_its_audio_stream(self):
        source = _clip(self.tmp / "clip.mp4", "libx264", ["-b:v", "4M"])
        result = self.compress(source)
        self.assertEqual(result.status, "compressed", result.message)
        streams = _streams(result.output)
        self.assertEqual([s["codec_name"] for s in streams if s["codec_type"] == "video"], ["h264"])
        audio = [s for s in streams if s["codec_type"] == "audio"]
        self.assertEqual(audio[0]["codec_name"], "aac")  # copied, as compatible
        self.assertAlmostEqual(int(audio[0]["bit_rate"]), 96_000, delta=20_000)

    def test_rotation_is_applied_so_it_plays_upright(self):
        source = _clip(self.tmp / "portrait.mp4", "libx264", ["-b:v", "4M"], rotate=90)
        result = self.compress(source)
        video = next(s for s in _streams(result.output) if s["codec_type"] == "video")
        rotation = next((int(float(d.get("rotation", 0))) for d in video.get("side_data_list", [])), 0)
        width, height = (video["height"], video["width"]) if rotation % 180 else (video["width"], video["height"])
        self.assertEqual((width, height), (360, 640))

    @unittest.skipUnless(_ffmpeg_has("libx265"), "HEVC: this ffmpeg has no libx265")
    def test_iphone_hevc_stays_10_bit_hevc_for_apple(self):
        source = _clip(self.tmp / "IMG_0001.mov", "libx265", ["-pix_fmt", "yuv420p10le", "-b:v", "6M", "-tag:v", "hvc1",
                                                                "-x265-params", "log-level=error"], rotate=90)
        result = self.compress(source)
        self.assertEqual(result.status, "compressed", result.message)
        self.assertEqual(result.output.suffix, ".mov")
        video = next(s for s in _streams(result.output) if s["codec_type"] == "video")
        self.assertEqual((video["codec_name"], video["codec_tag_string"], video["pix_fmt"]),
                         ("hevc", "hvc1", "yuv420p10le"))

    def test_a_target_size_is_measured_and_met(self):
        source = _clip(self.tmp / "clip.mp4", "libx264", ["-b:v", "6M"], seconds=3)
        target = 500_000
        result = self.compress(source, CompressionSettings(mode=Mode.TARGET, target_bytes=target))
        self.assertEqual(result.status, "compressed", result.message)
        self.assertLessEqual(result.output.stat().st_size, target)
        self.assertTrue(result.target_met)

    def test_an_impossible_target_is_explained(self):
        source = _clip(self.tmp / "clip.mp4", "libx264", ["-b:v", "6M"], seconds=3)
        # the audio (3 s at 96 kbps) fits in 60 KB; 640x360 video doesn't, at acceptable quality
        result = self.compress(source, CompressionSettings(mode=Mode.TARGET, target_bytes=60_000))
        self.assertEqual(result.status, "failed")
        self.assertIn("too small", result.message)
        self.assertIn("needs about", result.message)
        self.assertEqual(self.leftovers(), [])

    def test_quality_is_measured(self):
        source = _clip(self.tmp / "clip.mp4", "libx264", ["-b:v", "4M"])
        result = self.compress(source)
        self.assertIn("ssim", result.quality)
        if CAPS.vmaf:
            self.assertIn("vmaf", result.quality)
            self.assertGreater(result.quality["vmaf"], 80)

    def test_lossless_copies_the_stream_and_keeps_the_original(self):
        source = _clip(self.tmp / "clip.mp4", "libx264", ["-b:v", "2M"])
        result = self.compress(source, CompressionSettings(mode=Mode.LOSSLESS))
        self.assertEqual(result.status, "kept")
        self.assertEqual(result.codec, "Copied (not re-encoded)")

    def test_remove_audio_and_change_container(self):
        source = _clip(self.tmp / "clip.mp4", "libx264", ["-b:v", "4M"])
        settings = CompressionSettings()
        settings.video.audio = Audio.REMOVE
        settings.video.container = Container.MKV
        result = self.compress(source, settings)
        self.assertEqual(result.output.suffix, ".mkv")
        self.assertEqual([s for s in _streams(result.output) if s["codec_type"] == "audio"], [])

    @unittest.skipUnless(_ffmpeg_has("libx265"), "Hardware fallback: needs libx265 to fall back to")
    def test_a_failing_gpu_encoder_falls_back_to_the_cpu(self):
        source = _clip(self.tmp / "clip.mp4", "libx265", ["-b:v", "4M", "-x265-params", "log-level=error"])
        caps = replace(CAPS, video_encoders=CAPS.video_encoders | {"hevc_nvenc"},
                       gpu_encoders=CAPS.gpu_encoders | {"hevc_nvenc"})
        real_run = video_engine._run

        def gpu_breaks(cmd, *args, **kwargs):
            if "hevc_nvenc" in cmd:
                raise RuntimeError("ffmpeg stopped: no CUDA-capable device")
            return real_run(cmd, *args, **kwargs)

        settings = CompressionSettings()
        settings.video.hardware = settings.video.hardware.__class__("nvidia")
        with mock.patch.object(video_engine, "_run", gpu_breaks):
            result = engine.compress_file(source, settings, lambda s: self.out / f"clip{s}", caps=caps)
        self.assertEqual(result.status, "compressed", result.message)
        self.assertIn("x265", result.codec)
        self.assertTrue(any("NVIDIA encoder failed" in note for note in result.notes))

    @unittest.skipUnless(CAPS.gpu_encoders, "NVENC: no working NVIDIA encoder on this machine")
    def test_nvidia_encoder(self):
        source = _clip(self.tmp / "clip.mp4", "libx264", ["-b:v", "4M"])
        settings = CompressionSettings()
        settings.video.hardware = settings.video.hardware.__class__("nvidia")
        result = self.compress(source, settings)
        self.assertEqual(result.status, "compressed", result.message)
        self.assertIn("NVIDIA", result.codec)

    def test_cancelling_stops_ffmpeg_and_cleans_up(self):
        source = _clip(self.tmp / "long.mp4", "libx264", ["-b:v", "4M"], seconds=8, size="1280x720")
        token = CancelToken()

        def status(text: str) -> None:
            if "Encoding" in text:
                token.cancel()

        with self.assertRaises(Cancelled):
            self.compress(source, status=status, cancel=token)
        self.assertEqual([p.name for p in self.out.iterdir()], [])  # no half-written file left

    def test_an_unreadable_video_fails_cleanly(self):
        source = self.tmp / "broken.mp4"
        source.write_bytes(b"\x00\x00\x00\x18ftypmp42 nothing else")
        result = self.compress(source)
        self.assertEqual(result.status, "failed")
        self.assertEqual(list(self.out.iterdir()), [])


# --- settings, calibration, detection, batches ------------------------------------------------------


class SettingsAndRegistryTests(unittest.TestCase):
    def test_settings_survive_storage_and_ignore_rubbish(self):
        settings = CompressionSettings(mode=Mode.CUSTOM, custom_quality=55)
        settings.image.output_format = ImageFormat.AVIF
        settings.image.kind = Kind.LOSSY
        settings.video.codec = VideoCodec.HEVC
        settings.video.height = 720
        settings.check.min_vmaf = 88.0
        again = CompressionSettings.from_dict(json.loads(json.dumps(settings.to_dict())))
        self.assertEqual(again, settings)
        broken = CompressionSettings.from_dict({"mode": "nonsense", "image": {"quality": "high", "effort": "warp"},
                                                "video": {"height": None}})
        self.assertEqual(broken.mode, Mode.BALANCED)
        self.assertIsNone(broken.image.quality)

    def test_old_quality_numbers_still_work(self):
        self.assertEqual(CompressionSettings.from_quality(100).mode, Mode.LOSSLESS)
        legacy = CompressionSettings.from_quality(45)
        self.assertEqual((legacy.mode, legacy.custom_quality), (Mode.CUSTOM, 45))

    def test_each_codec_has_its_own_calibrated_scale(self):
        for encoder in video_engine.ENCODERS:
            values = [video_engine.crf_for(encoder, q) for q in (100, 90, 70, 45, 10)]
            self.assertEqual(values, sorted(values), encoder.name)  # better quality, lower CRF
            self.assertEqual(values[1:4], list(encoder.anchors), encoder.name)
            self.assertLessEqual(values[-1], encoder.top)
        x264 = video_engine._BY_NAME["libx264"]
        aom = video_engine._BY_NAME["libaom-av1"]
        self.assertNotEqual(video_engine.crf_for(x264, 70), video_engine.crf_for(aom, 70))

    def test_no_ffmpeg_is_reported_not_raised(self):
        with mock.patch("filex.services.video_tools.resolve_ffmpeg_path", return_value=None):
            caps = encoder_registry.refresh()
        try:
            self.assertIsNone(caps.ffmpeg)
            self.assertFalse(caps.has("libx264"))
            self.assertTrue(any("ffmpeg was not found" in note for note in caps.notes))
        finally:
            encoder_registry.refresh()

    def test_listed_gpu_encoders_are_not_trusted_untried(self):
        self.assertTrue(CAPS.gpu_encoders <= CAPS.video_encoders)
        fake = replace(CAPS, video_encoders=CAPS.video_encoders | {"av1_nvenc"}, gpu_encoders=frozenset())
        self.assertFalse(fake.has("av1_nvenc"))


class BatchTests(_Files):
    def test_a_batch_reports_every_file_and_the_total_from_disk(self):
        photo = self.tmp / "a.jpg"
        _photo().save(photo, quality=98)
        graphic = self.tmp / "b.png"
        _graphic().save(graphic, compress_level=0)
        broken = self.tmp / "c.jpg"
        broken.write_bytes(b"nope")
        results = engine.compress_files([photo, graphic, broken], CompressionSettings(),
                                        lambda source, suffix: self.out / f"{source.stem}{suffix}")
        self.assertEqual([r.status for r in results], ["compressed", "compressed", "failed"])
        on_disk = sum(p.stat().st_size for p in self.out.iterdir())
        self.assertEqual(on_disk, sum(r.output_size for r in results if r.output_size))
        self.assertIn("Compressed 2 files", engine.summary(results))
        self.assertIn("1 failed", engine.summary(results))

    def test_cancel_marks_the_rest_cancelled(self):
        files = []
        for n in range(3):
            path = self.tmp / f"{n}.jpg"
            _photo(seed=n).save(path, quality=98)
            files.append(path)
        token = CancelToken()
        token.cancel()
        results = engine.compress_files(files, CompressionSettings(), lambda s, suffix: self.out / f"{s.stem}{suffix}",
                                        cancel=token)
        self.assertEqual([r.status for r in results], ["cancelled"] * 3)
        self.assertEqual(list(self.out.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
