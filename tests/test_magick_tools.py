"""The ImageMagick wrapper: its catalogue, how flags become steps and arguments, and (when
ImageMagick is installed) the effects and sheets themselves."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from filex.cli import build_parser
from filex.exceptions import ConvertXError
from filex.operations import run_operation
from filex.services import magick_tools

HAS_MAGICK = magick_tools.available()


def _image(path: Path, size=(240, 160), color=(200, 80, 40)) -> Path:
    Image.new("RGB", size, color).save(path)
    return path


class CatalogueTests(unittest.TestCase):
    def test_every_effect_builds_arguments_from_its_defaults(self) -> None:
        self.assertGreater(len(magick_tools.EFFECTS), 30)
        self.assertEqual(len(magick_tools.EFFECTS_BY_ID), len(magick_tools.EFFECTS))  # ids are unique
        for effect in magick_tools.EFFECTS:
            args = magick_tools.build_args([magick_tools.make_step(effect.id)])
            self.assertTrue(args, effect.id)
            self.assertTrue(all(isinstance(arg, str) and arg for arg in args), effect.id)

    def test_values_come_in_order_and_keep_defaults_when_left_out(self) -> None:
        self.assertEqual(magick_tools.parse_step("blur", "6"), ("blur", {"radius": 6.0}))
        self.assertEqual(magick_tools.parse_step("blur", None), ("blur", {"radius": 4}))
        self.assertEqual(magick_tools.parse_step("border", "30,black"), ("border", {"size": 30.0, "color": "black"}))
        self.assertEqual(magick_tools.parse_step("border", ",black"), ("border", {"size": 20, "color": "black"}))
        self.assertEqual(magick_tools.parse_step("resize", "50%"), ("resize", {"percent": 50.0}))
        self.assertEqual(magick_tools.parse_step("tint", "rgb(1,2,3),40")[1]["color"], "rgb(1,2,3)")

    def test_bad_values_are_refused_with_a_reason(self) -> None:
        for effect_id, text in (("blur", "lots"), ("blur", "5000"), ("border", "10,@file"), ("flip", "1"),
                                ("crop-ratio", "wide"), ("blur", "1,2"), ("nope", None)):
            with self.assertRaises(ConvertXError, msg=f"{effect_id} {text}"):
                magick_tools.parse_step(effect_id, text)

    def test_steps_become_arguments_in_order(self) -> None:
        steps = [magick_tools.parse_step("grayscale", None), magick_tools.parse_step("blur", "3"),
                 magick_tools.parse_step("raw", "-flop -quality 70")]
        self.assertEqual(magick_tools.build_args(steps),
                         ["-colorspace", "Gray", "-blur", "0x3", "-flop", "-quality", "70"])

    def test_a_preview_scales_what_is_measured_in_pixels(self) -> None:
        steps = [magick_tools.parse_step("blur", "8"), magick_tools.parse_step("sepia", "80")]
        self.assertEqual(magick_tools.build_args(steps, scale=0.5), ["-blur", "0x4", "-sepia-tone", "80%"])

    def test_transparency_moves_a_jpeg_result_to_png(self) -> None:
        shadow = [magick_tools.make_step("shadow")]
        self.assertEqual(magick_tools.output_suffix(Path("a.jpg"), shadow), ".png")
        self.assertEqual(magick_tools.output_suffix(Path("a.webp"), shadow), ".webp")
        self.assertEqual(magick_tools.output_suffix(Path("a.jpg"), [magick_tools.make_step("blur")]), ".jpg")

    def test_folders_give_their_images_in_natural_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "album"
            folder.mkdir()
            for name in ("page 10.png", "page 2.png", "notes.txt"):
                (folder / name).write_bytes(b"x")
            names = [path.name for path in magick_tools.collect_images([folder])]
            self.assertEqual(names, ["page 2.png", "page 10.png"])


class CommandLineTests(unittest.TestCase):
    def test_effect_flags_keep_the_order_they_were_written_in(self) -> None:
        args = build_parser().parse_args(
            ["magick", "photo.jpg", "--blur", "3", "--grayscale", "--border", "20,black", "--swirl", "-90",
             "-o", "out.jpg"])
        self.assertEqual(args.command, "magick")
        self.assertEqual(args.steps, [("blur", "3"), ("grayscale", None), ("border", "20,black"), ("swirl", "-90")])
        self.assertEqual(args.output, "out.jpg")

    def test_every_effect_has_a_flag(self) -> None:
        parser = build_parser()
        for effect in magick_tools.EFFECTS:
            args = parser.parse_args(["magick", "photo.jpg", f"--{effect.id}"])
            self.assertEqual(args.steps, [(effect.id, None)], effect.id)

    def test_no_effect_is_an_error_not_a_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _image(Path(tmp) / "photo.png")
            with self.assertRaises(ConvertXError):
                run_operation(SimpleNamespace(command="magick", input=str(source), output=str(Path(tmp) / "o.png"),
                                              steps=None))


@unittest.skipUnless(HAS_MAGICK, "ImageMagick is not installed")
class MagickTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_effects_write_a_new_file_and_leave_the_original(self) -> None:
        source = _image(self.tmp / "photo 50% [1].jpg")  # a name ImageMagick would read meaning into
        before = source.read_bytes()
        target = self.tmp / "out.jpg"
        magick_tools.apply_effects(source, target, [magick_tools.parse_step("grayscale", None),
                                                    magick_tools.parse_step("border", "10,black")])
        self.assertEqual(source.read_bytes(), before)
        with Image.open(target) as image:
            self.assertEqual(image.size, (260, 180))
            red, green, blue = image.convert("RGB").getpixel((130, 90))
            self.assertLessEqual(max(red, green, blue) - min(red, green, blue), 3)
        self.assertEqual(sorted(path.name for path in self.tmp.iterdir()), ["out.jpg", "photo 50% [1].jpg"])

    def test_the_result_never_replaces_the_original(self) -> None:
        source = _image(self.tmp / "photo.png")
        with self.assertRaises(ConvertXError):
            magick_tools.apply_effects(source, source, [magick_tools.make_step("blur")])

    def test_contact_sheet_row_and_gif(self) -> None:
        images = [_image(self.tmp / f"{n}.png", color=(n * 60, 80, 40)) for n in (1, 2, 3)]
        sheet = self.tmp / "sheet.jpg"
        self.assertEqual(magick_tools.combine_images(images, sheet, layout="grid", columns=3, size=100, gap=0), 3)
        with Image.open(sheet) as image:
            self.assertEqual(image.size, (300, 100))
        row = self.tmp / "row.png"
        magick_tools.combine_images(images, row, layout="row")
        with Image.open(row) as image:
            self.assertEqual(image.size, (720, 160))
        animation = self.tmp / "frames.gif"
        magick_tools.combine_images(images, animation, layout="gif", size=64)
        with Image.open(animation) as image:
            self.assertEqual(getattr(image, "n_frames", 1), 3)


if __name__ == "__main__":
    unittest.main()
