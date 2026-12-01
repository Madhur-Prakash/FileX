"""Upscaling photos and videos: the size rules (1080p by default, 4K at most), both methods,
the command line, the wheel, and Real-ESRGAN when it is installed."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from filex.cli import build_parser
from filex.exceptions import ConvertXError
from filex.gui import catalog, jobs
from filex.operations import run_operation
from filex.services import upscale as up
from filex.services.compression.encoder_registry import capabilities

AI_HERE = up.ai_available()
FFMPEG = capabilities().ffmpeg


def _photo(path: Path, size=(320, 180)) -> Path:
    image = Image.new("RGB", size, (200, 80, 40))
    image.paste((30, 90, 200), (size[0] // 4, size[1] // 4, size[0] // 2, size[1] // 2))
    image.save(path)
    return path


def _clip(path: Path, size="320x180", seconds=1, rotation=0) -> Path:
    """A test clip whose sound ends a little before its picture, as often happens."""
    plain = path.with_name(path.stem + "-plain.mp4") if rotation else path
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=duration={seconds}:size={size}:rate=12",
                    "-f", "lavfi", "-i", f"sine=duration={seconds - 0.03}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(plain)], check=True, capture_output=True)
    if rotation:  # how phones record: landscape pixels and a note to turn them upright
        subprocess.run([FFMPEG, "-v", "error", "-y", "-display_rotation", str(rotation), "-i", str(plain), "-c", "copy",
                        str(path)], check=True, capture_output=True)
    return path


def _frames(path: Path) -> tuple[int, int, int]:
    """``(width, height, frames)`` of the first video stream."""
    out = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-count_frames", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height,nb_read_frames", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip().split(",")
    return int(out[0]), int(out[1]), int(out[2])


class SizeTests(unittest.TestCase):
    def test_1080p_is_the_default_and_4k_the_ceiling(self) -> None:
        settings = up.UpscaleSettings()
        self.assertEqual((settings.target, settings.scale), (1080, None))
        self.assertEqual(up.plan_size(1280, 720, settings)[:2], (1920, 1080))
        four_k = up.UpscaleSettings(target=2160)
        self.assertEqual(up.plan_size(1920, 1080, four_k)[:2], (3840, 2160))
        width, height, _factor, note = up.plan_size(1920, 1080, up.UpscaleSettings(scale=4, target=None))
        self.assertEqual((width, height), (3840, 2160))  # 4x would be 8K: it stops at 4K
        self.assertIn("4K", note)

    def test_a_target_past_the_method_goes_as_far_as_it_can(self) -> None:
        width, height, factor, note = up.plan_size(426, 240, up.UpscaleSettings(method=up.AI))
        self.assertEqual(factor, 4.0)
        self.assertEqual((width, height), (1704, 960))
        self.assertIn("up to 4×", note)
        self.assertEqual(up.plan_size(426, 240, up.UpscaleSettings(method=up.STANDARD))[:2], (1917, 1080))

    def test_nothing_to_do_is_said_plainly(self) -> None:
        with self.assertRaises(ConvertXError):
            up.plan_size(1920, 1080, up.UpscaleSettings())  # already 1080p
        with self.assertRaises(ConvertXError):
            up.plan_size(3840, 2160, up.UpscaleSettings(scale=2, target=None))  # already 4K
        with self.assertRaises(ConvertXError):
            up.plan_size(100, 100, up.UpscaleSettings(method=up.AI, scale=6, target=None))

    def test_video_sizes_are_even(self) -> None:
        width, height, _factor, _note = up.plan_size(333, 187, up.UpscaleSettings(), video=True)
        self.assertEqual((width % 2, height % 2), (0, 0))

    def test_sizes_are_read_from_text(self) -> None:
        self.assertEqual(up.parse_size("2x"), (2.0, None))
        self.assertEqual(up.parse_size("3"), (3.0, None))
        self.assertEqual(up.parse_size("4k"), (None, 2160))
        self.assertEqual(up.parse_size("1440p"), (None, 1440))
        with self.assertRaises(ConvertXError):
            up.parse_size("huge")

    def test_photo_models_always_run_at_4x(self) -> None:
        self.assertEqual(up.ai_scale_for(2, "realesrgan-x4plus"), 4)
        self.assertEqual(up.ai_scale_for(2, "realesr-animevideov3"), 2)
        self.assertEqual(up.ai_scale_for(2.5, "realesr-animevideov3"), 3)


class StandardTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_photo_keeps_its_format_and_transparency(self) -> None:
        source = self.tmp / "logo.png"
        image = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
        image.paste((255, 0, 0, 255), (50, 25, 150, 75))
        image.save(source)
        result = up.upscale(source, self.tmp / "big.png", up.UpscaleSettings(method=up.STANDARD, scale=3, target=None))
        with Image.open(result.output) as made:
            self.assertEqual((made.size, made.mode), ((600, 300), "RGBA"))
            self.assertEqual(made.getpixel((0, 0))[3], 0)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["big.png", "logo.png"])

    def test_the_wheel_job_saves_beside_the_original(self) -> None:
        source = _photo(self.tmp / "photo.jpg")
        result = jobs.run("upscale", [source], {"settings": {"method": "standard"}})
        self.assertEqual(result.outputs, [self.tmp / "photo Upscaled.jpg"])
        with Image.open(result.outputs[0]) as made:
            self.assertEqual(made.size, (1920, 1080))

    @unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
    def test_a_video_keeps_its_frames_and_sound(self) -> None:
        source = _clip(self.tmp / "clip.mp4")
        result = up.upscale(source, self.tmp / "big.mp4", up.UpscaleSettings(method=up.STANDARD, scale=2, target=None))
        probe = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
                                "stream=codec_type,width,height", "-of", "csv=p=0", str(result.output)],
                               capture_output=True, text=True).stdout
        self.assertIn("video,640,360", probe)
        self.assertIn("audio", probe)

    def test_command_line(self) -> None:
        args = build_parser().parse_args(["up", "photo.jpg", "--to", "4k", "--method", "standard", "--model", "anime"])
        self.assertEqual((args.command, args.to, args.method, args.model), ("upscale", "4k", "standard", "anime"))
        with self.assertRaises(SystemExit):
            build_parser().parse_args(["upscale", "photo.jpg", "--to", "4k", "--scale", "2"])
        source = _photo(self.tmp / "photo.png")
        result = run_operation(SimpleNamespace(command="upscale", input=str(source), output=str(self.tmp / "o.png"),
                                               method="standard", to="720p", scale=None, model="photo"))
        with Image.open(result.output_paths[0]) as made:
            self.assertEqual(made.size, (1280, 720))
        with self.assertRaisesRegex(ConvertXError, "is a photo, not a video"):  # what it is must match the file
            run_operation(SimpleNamespace(command="upscale", input=str(source), output=str(self.tmp / "v.png"),
                                          method="standard", to="720p", scale=None, model="video"))
        with self.assertRaises(ConvertXError):  # a document can't be upscaled
            (self.tmp / "notes.txt").write_text("hi")
            run_operation(SimpleNamespace(command="upscale", input=str(self.tmp / "notes.txt"), output=None,
                                          method="standard", to=None, scale=None, model="photo"))

    def test_the_wheel_offers_upscale_for_photos_and_videos(self) -> None:
        for name in ("a.jpg", "clip.mp4"):
            action = next(a for a in catalog.actions_for([Path(name)]) if a.id == "upscale")
            self.assertEqual((action.ring, action.kind), (catalog.TOOLS, catalog.PROMPT))


@unittest.skipUnless(AI_HERE, "Real-ESRGAN is not installed")
class AITests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_a_photo(self) -> None:
        source = _photo(self.tmp / "small.jpg", (160, 90))
        result = up.upscale(source, self.tmp / "big.jpg", up.UpscaleSettings(method=up.AI, model=up.ANIME, scale=2,
                                                                                target=None))
        with Image.open(result.output) as made:
            self.assertEqual(made.size, (320, 180))

    @unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
    def test_a_video_with_the_fast_model(self) -> None:
        source = _clip(self.tmp / "clip.mp4", "160x90", 1)
        seen = []
        result = up.upscale(source, self.tmp / "big.mp4", up.UpscaleSettings(method=up.AI, model=up.ANIME, scale=2,
                                                                                target=None),
                            progress=lambda done, total: seen.append((done, total)))
        self.assertEqual(_frames(result.output), (320, 180, _frames(source)[2]))  # every frame, though the sound is shorter
        self.assertEqual(seen[-1][0], seen[-1][1])
        self.assertEqual(list(self.tmp.glob("*.part*")), [])

    @unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
    def test_the_photo_model_makes_the_size_asked_for_directly(self) -> None:
        # 2x with a 4x-only model: frames are shrunk first, so the model makes 320x180 itself
        source = _clip(self.tmp / "clip.mp4", "160x90", 1)
        result = up.upscale(source, self.tmp / "big.mp4", up.UpscaleSettings(method=up.AI, model=up.PHOTO, scale=2,
                                                                                target=None))
        self.assertEqual(_frames(result.output), (320, 180, _frames(source)[2]))

    @unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
    def test_a_phone_video_comes_out_upright(self) -> None:
        source = _clip(self.tmp / "phone.mov", "320x180", 1, rotation=90)
        result = up.upscale(source, self.tmp / "big.mov", up.UpscaleSettings(method=up.AI, model=up.ANIME, scale=2,
                                                                                target=None))
        self.assertEqual(_frames(result.output)[:2], (360, 640))  # portrait, as it shows


if __name__ == "__main__":
    unittest.main()
