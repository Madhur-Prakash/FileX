"""`filex compress` and `filex encoders`: the CLI offers every choice the desktop app's
Compress dialog has, and reports what was measured."""

import contextlib
import io
import tempfile
import unittest
from dataclasses import fields
from pathlib import Path

import numpy as np
from PIL import Image

from filex.cli import app, build_parser
from filex.operations import compression_settings
from filex.services.compression.models import (
    Audio, CompressionSettings, Container, Effort, Hardware, ImageFormat, Kind, Mode, VideoCodec)


def settings_for(*argv: str) -> CompressionSettings:
    return compression_settings(build_parser().parse_args(["compress", "photo.jpg", *argv]))


def rejects(*argv: str) -> bool:
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            build_parser().parse_args(["compress", "photo.jpg", *argv])
        except SystemExit:
            return True
    return False


EVERY_OPTION = [
    "--mode", "maximum", "--allow-resize",
    "--format", "webp", "--image-compression", "lossy", "--image-quality", "50", "--effort", "fast",
    "--no-keep-exif", "--no-keep-color-profile", "--no-keep-transparency", "--no-keep-orientation",
    "--video-codec", "hevc", "--container", "mkv", "--crf", "30", "--speed", "slower", "--resolution", "720p",
    "--fps", "30", "--audio", "opus", "--audio-bitrate", "96", "--hardware", "cpu",
    "--no-quality-check", "--min-ssim", "0.9", "--min-vmaf", "85",
]


class CompressFlagTests(unittest.TestCase):
    def test_every_setting_in_the_compress_dialog_has_a_flag(self) -> None:
        # Guards the sync between the app and the CLI: a new dialog setting without a flag fails here.
        default, chosen = CompressionSettings().to_dict(), settings_for(*EVERY_OPTION).to_dict()
        for part in ("image", "video", "check"):
            for name in default[part]:
                self.assertNotEqual(default[part][name], chosen[part][name], f"no flag sets {part}.{name}")

    def test_each_flag_sets_what_the_dialog_would(self) -> None:
        s = settings_for(*EVERY_OPTION)
        self.assertIs(s.mode, Mode.MAXIMUM)
        self.assertEqual((s.image.output_format, s.image.kind, s.image.quality, s.image.effort),
                         (ImageFormat.WEBP, Kind.LOSSY, 50, Effort.FAST))
        self.assertFalse(any((s.image.keep_exif, s.image.keep_icc, s.image.keep_transparency,
                              s.image.keep_orientation, s.image.keep_resolution)))
        self.assertEqual((s.video.codec, s.video.container, s.video.quality, s.video.preset, s.video.height,
                          s.video.fps, s.video.audio, s.video.audio_kbps, s.video.hardware, s.video.allow_resize),
                         (VideoCodec.HEVC, Container.MKV, 30, Effort.MAXIMUM, 720, 30.0, Audio.OPUS, 96,
                          Hardware.CPU, True))
        self.assertEqual((s.check.enabled, s.check.min_ssim, s.check.min_vmaf), (False, 0.9, 85.0))

    def test_no_flags_means_the_dialogs_defaults_at_quality_85(self) -> None:
        s = settings_for()
        self.assertEqual((s.mode, s.custom_quality), (Mode.CUSTOM, 85))
        default = CompressionSettings()
        self.assertEqual((s.image, s.video, s.check), (default.image, default.video, default.check))

    def test_quality_mode_and_target_size(self) -> None:
        self.assertIs(settings_for("--quality", "100").mode, Mode.LOSSLESS)
        self.assertEqual(settings_for("--quality", "60").custom_quality, 60)
        self.assertIs(settings_for("--mode", "high").mode, Mode.HIGH)
        target = settings_for("--target-size", "2.5")
        self.assertEqual((target.mode, target.target_bytes), (Mode.TARGET, int(2.5 * 1024 * 1024)))
        self.assertTrue(rejects("--mode", "high", "--quality", "60"))
        self.assertTrue(rejects("--mode", "high", "--target-size", "2"))

    def test_resolutions(self) -> None:
        self.assertEqual(settings_for("--resolution", "4k").video.height, 2160)
        self.assertEqual(settings_for("--resolution", "1080p").video.height, 1080)
        self.assertEqual(settings_for("--resolution", "1440").video.height, 1440)
        self.assertIsNone(settings_for("--resolution", "original").video.height)

    def test_out_of_range_values_are_refused(self) -> None:
        for argv in (("--crf", "64"), ("--image-quality", "5"), ("--resolution", "100"), ("--fps", "0"),
                     ("--audio-bitrate", "8"), ("--min-ssim", "1.5"), ("--min-vmaf", "100"),
                     ("--target-size", "0"), ("--crf", "high")):
            self.assertTrue(rejects(*argv), argv)

    def test_the_interactive_menu_gets_the_same_defaults(self) -> None:
        from types import SimpleNamespace

        s = compression_settings(SimpleNamespace(command="compress", quality=85, mode="balanced", target_size_mb=None,
                                                 image_format="png", video_codec=None))
        self.assertEqual((s.mode, s.image.output_format), (Mode.BALANCED, ImageFormat.PNG))
        self.assertTrue(s.image.keep_exif and s.check.enabled and s.image.keep_resolution)


class CompressCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._dir.name)

    def tearDown(self) -> None:
        self._dir.cleanup()

    def run_cli(self, *argv: str) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(app(list(argv)), 0)
        return out.getvalue()

    def test_compress_prints_the_measured_result(self) -> None:
        rng = np.random.default_rng(1)
        x = np.linspace(0, 1, 480)[None, :, None] * np.ones((360, 1, 3)) * 200
        source = self.tmp / "photo.jpg"
        Image.fromarray(np.clip(x + rng.normal(0, 6, x.shape), 0, 255).astype(np.uint8)).save(source, quality=98)
        target = self.tmp / "photo small.jpg"
        text = self.run_cli("compress", str(source), "-o", str(target), "--mode", "balanced", "--no-keep-exif")
        self.assertIn("Compressed photo.jpg", text)
        self.assertIn("Quality: SSIM", text)
        self.assertIn(f"File saved to {target}", text)
        self.assertLess(target.stat().st_size, source.stat().st_size)

    def test_the_output_extension_chooses_the_format(self) -> None:
        source = self.tmp / "photo.jpg"
        Image.new("RGB", (64, 48), (200, 80, 60)).save(source, quality=95)
        target = self.tmp / "photo.webp"
        text = self.run_cli("compress", str(source), "-o", str(target))
        self.assertIn(f"File saved to {target}", text)
        with Image.open(target) as image:
            self.assertEqual(image.format, "WEBP")

    def test_encoders_lists_what_compression_can_use(self) -> None:
        text = self.run_cli("encoders")
        for name in ("Image encoders", "OxiPNG", "JPEG XL (cjxl)", "jpegtran", "pngquant", "Video", "ffmpeg"):
            self.assertIn(name, text)
        if "libx264" in text:  # the same automatic values the Compress dialog shows
            self.assertIn("Automatic values", text)
            self.assertIn("CRF 20 / 24 / 28", text)
            self.assertIn("Image quality           90 / 70 / 45", text)

    def test_help_says_what_automatic_gives(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            build_parser().parse_args(["compress", "--help"])
        text = " ".join(out.getvalue().split())
        self.assertIn("H.264 20/24/28, HEVC 22/27/31, AV1 35/43/53, VP9 36/42/49", text)
        self.assertIn("High 90, Balanced 70, Maximum 45", text)
        self.assertIn("High 0.980, Balanced 0.950, Maximum 0.900, Fit under 0.850", text)


if __name__ == "__main__":
    unittest.main()
