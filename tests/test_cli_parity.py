"""The desktop app and the command line offer the same things: every option on the wheel has a
command, conversions offer the same formats and make the same files, and every command is in
the docs. Then each command the app's editors and tools gained in 2.6 is tried on real files."""

import argparse
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from filex.cli import _SUBCOMMANDS, build_parser  # noqa: E402
from filex.exceptions import ConvertXError  # noqa: E402
from filex.gui import catalog, jobs  # noqa: E402
from filex.gui import paths as gui_paths  # noqa: E402
from filex.operations import run_operation  # noqa: E402
from filex.services.kinds import targets_for  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# Each option of the wheel, and the command that does the same on the command line.
WHEEL_TO_CLI = {
    "compress": "compress", "edittext": "pdf-edit", "pages": "pages", "split": "split", "watermark": "watermark",
    "redact": "redact", "metadata": "metadata", "lock": "lock", "unlock": "unlock", "crop": "crop", "edit": "edit",
    "annotate": "annotate", "addbg": "add-bg", "removebg": "remove-bg", "newbg": "change-bg", "magick": "magick",
    "upscale": "upscale", "mute": "mute", "extract": "unzip", "merge": "merge", "combine:pdf": "image-to-pdf",
    "combine:docx": "image-to-docx", "montage": "montage", "zip": "zip", "zip:each": "zip",
    "folder:pdf": "image-to-pdf", "folder:merge": "merge",
}
HAS_FFMPEG = shutil.which("ffmpeg") is not None


def _commands() -> dict[str, argparse.ArgumentParser]:
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return dict(sub.choices)


class ParityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        gui_paths.output_folder = None

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _samples(self) -> list[list[Path]]:
        names = ["a.pdf", "a.jpg", "a.png", "a.svg", "a.docx", "a.doc", "a.xlsx", "a.pptx", "a.mp4", "a.mov",
                 "a.mp3", "a.zip", "a.txt", "a.md", "b.pdf", "b.jpg"]
        for name in names:
            (self.dir / name).write_bytes(b"x")
        folder = self.dir / "F"
        folder.mkdir()
        for name in ("1.pdf", "2.pdf", "1.jpg", "2.jpg"):
            (folder / name).write_bytes(b"x")
        groups = [[self.dir / n] for n in names]
        groups += [[self.dir / "a.pdf", self.dir / "b.pdf"], [self.dir / "a.jpg", self.dir / "b.jpg"],
                   [self.dir / "a.pdf", self.dir / "a.jpg"], [folder], [folder, folder]]
        return groups

    def test_every_wheel_option_has_a_command(self) -> None:
        commands = _commands()
        for files in self._samples():
            for action in catalog.actions_for(files):
                if action.id.startswith("to:"):
                    continue  # conversions: next test
                self.assertIn(action.id, WHEEL_TO_CLI, f"{action.id} on the wheel has no command")
                self.assertIn(WHEEL_TO_CLI[action.id], commands)

    def test_conversions_offer_the_same_formats(self) -> None:
        for files in self._samples():
            if len(files) != 1 or files[0].is_dir():
                continue
            wheel = {a.id[3:] for a in catalog.actions_for(files) if a.id.startswith("to:")}
            self.assertEqual(wheel, {t.lstrip(".") for t in targets_for(files[0])}, files[0].name)

    def test_every_command_is_known_and_documented(self) -> None:
        commands = _commands()
        self.assertEqual(set(commands), _SUBCOMMANDS, "_SUBCOMMANDS is out of date")
        docs = (ROOT / "docs" / "CLI.md").read_text(encoding="utf-8") + (ROOT / "README.md").read_text(encoding="utf-8")
        seen = set()
        for name, parser in commands.items():
            if id(parser) in seen:
                continue
            seen.add(id(parser))
            self.assertIn(f"filex {name}", docs, f"filex {name} isn't in the docs")
            for action in parser._actions:
                for flag in action.option_strings:
                    if flag.startswith("--") and flag != "--help" and not flag.startswith("--no-keep"):
                        self.assertIn(flag, docs + (ROOT / "docs" / "COMPRESSION.md").read_text(encoding="utf-8"),
                                      f"filex {name} {flag} isn't in the docs")

    def test_app_and_command_line_make_the_same_file(self) -> None:
        note = self.dir / "note.txt"
        note.write_text("Hello\nsecond line\n", encoding="utf-8")
        app = jobs.run("to:pdf", [note]).outputs[0]
        cli = run_operation(SimpleNamespace(command="convert", input=str(note), output=str(self.dir / "cli.pdf"), to=None))
        with pymupdf.open(app) as a, pymupdf.open(cli.output_paths[0]) as b:
            self.assertEqual(a[0].get_text(), b[0].get_text())
        image = self.dir / "pic.png"
        Image.new("RGB", (64, 48), "red").save(image)
        app = jobs.run("to:webp", [image]).outputs[0]
        cli = run_operation(SimpleNamespace(command="convert", input=str(image), output=None, to="webp")).output_paths[0]
        self.assertEqual(app.read_bytes(), Path(cli).read_bytes())
        Path(cli).unlink()

    @unittest.skipUnless(HAS_FFMPEG, "needs ffmpeg")
    def test_video_and_audio(self) -> None:
        import subprocess

        clip = self.dir / "clip.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10", "-f", "lavfi",
                        "-i", "sine=frequency=440", "-t", "1", "-shortest", str(clip)], check=True)
        for to in ("gif", "mp3"):
            out = run_operation(SimpleNamespace(command="convert", input=str(clip), output=str(self.dir / f"c.{to}"),
                                                to=None)).output_paths[0]
            self.assertGreater(out.stat().st_size, 0)
        with self.assertRaises(ConvertXError):  # an MP4 must be told what to become
            run_operation(SimpleNamespace(command="convert", input=str(clip), output=None, to=None))
        muted = run_operation(SimpleNamespace(command="mute", input=str(clip), output=str(self.dir / "m.mp4"))).output_paths[0]
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", str(muted)], capture_output=True, text=True).stdout
        self.assertNotIn("codec_type=audio", probe)
        self.assertIn("codec_type=video", probe)


class EditCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        doc = pymupdf.open()
        for text in ("one", "two", "three", "four"):
            doc.new_page().insert_text((72, 72), f"{text} secret 12345")
        doc.set_metadata({"title": "Old", "author": "Someone"})
        self.pdf = self.dir / "doc.pdf"
        doc.save(self.pdf)
        self.jpg = self.dir / "pic.jpg"
        image = Image.new("RGB", (400, 200), (40, 120, 200))
        ImageDraw.Draw(image).rectangle((50, 50, 150, 150), fill=(250, 200, 50))
        image.save(self.jpg)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_cli(self, *argv: str):
        args = build_parser().parse_args(list(argv))
        return run_operation(args)

    def _texts(self, path: Path) -> list[str]:
        with pymupdf.open(path) as doc:
            return [page.get_text().split()[0] for page in doc]

    def test_pages(self) -> None:
        out = self.dir / "o.pdf"
        self.run_cli("pages", str(self.pdf), "--order", "3,1", "--rotate", "2:90", "--delete", "4", "-o", str(out))
        self.assertEqual(self._texts(out), ["three", "one", "two"])
        with pymupdf.open(out) as doc:
            self.assertEqual([page.rotation for page in doc], [0, 0, 90])
        self.run_cli("pg", str(self.pdf), "--extract", "4,1-2", "-o", str(out))
        self.assertEqual(self._texts(out), ["four", "one", "two"])
        listing = self.run_cli("pages", str(self.pdf), "--list")
        self.assertEqual(listing.output_paths, [])
        self.assertIn("4 pages", listing.message)
        for bad in (["--delete", "1-4"], ["--order", "1,1"], ["--extract", "9"], ["--rotate", "1:45"]):
            with self.assertRaises(ConvertXError):
                self.run_cli("pages", str(self.pdf), *bad, "-o", str(out))

    def test_watermark_metadata_redact(self) -> None:
        marked = self.run_cli("watermark", str(self.pdf), "--text", "DRAFT", "-o", str(self.dir / "w.pdf")).output_paths[0]
        with pymupdf.open(marked) as doc:
            self.assertIn("DRAFT", doc[0].get_text())
        shown = self.run_cli("metadata", str(self.pdf))
        self.assertIn("Old", shown.message)
        edited = self.run_cli("meta", str(self.pdf), "--title", "New", "-o", str(self.dir / "e.pdf")).output_paths[0]
        with pymupdf.open(edited) as doc:
            self.assertEqual((doc.metadata["title"], doc.metadata["author"]), ("New", "Someone"))
        redacted = self.run_cli("redact", str(self.pdf), "--text", "12345", "--box", "1:0,0,100%,30",
                                "-o", str(self.dir / "r.pdf")).output_paths[0]
        with pymupdf.open(redacted) as doc:
            self.assertNotIn("12345", "".join(page.get_text() for page in doc))
        with self.assertRaises(ConvertXError):
            self.run_cli("redact", str(self.pdf), "--text", "not there")
        clean = self.run_cli("metadata", str(self.jpg), "--strip", "-o", str(self.dir / "c.jpg")).output_paths[0]
        self.assertTrue(clean.exists())

    def test_image_editors(self) -> None:
        out = self.dir / "x.png"
        self.run_cli("crop", str(self.jpg), "--ratio", "1:1", "-o", str(out))
        self.assertEqual(Image.open(out).size, (200, 200))
        self.run_cli("crop", str(self.jpg), "--box", "50,50,25%,50%", "-o", str(out))
        self.assertEqual(Image.open(out).size, (100, 100))
        self.run_cli("edit", str(self.jpg), "--rotate", "90", "--grayscale", "--width", "100", "-o", str(out))
        with Image.open(out) as made:
            self.assertEqual(made.size, (100, 200))
            r, g, b = made.convert("RGB").getpixel((50, 100))
            self.assertTrue(r == g == b)
        self.run_cli("redact", str(self.jpg), "--box", "50,50,100,100", "-o", str(out))
        self.assertEqual(Image.open(out).convert("RGB").getpixel((100, 100)), (0, 0, 0))
        self.run_cli("annotate", str(self.jpg), "--rect", "10,10,50,50", "--color", "#ff0000", "--width", "4",
                     "--text", "200,150,Hi", "-o", str(out))
        self.assertEqual(Image.open(out).convert("RGB").getpixel((10, 30)), (255, 0, 0))
        framed = self.run_cli("add-bg", str(self.jpg), "--solid", "white", "--padding", "20", "--radius", "0",
                              "--shadow", "0", "--ratio", "1:1", "-o", str(out)).output_paths[0]
        with Image.open(framed) as made:
            self.assertEqual(made.size, (440, 440))
            self.assertEqual(made.convert("RGB").getpixel((5, 5)), (255, 255, 255))
        for bad in (["crop", str(self.jpg)], ["edit", str(self.jpg)], ["annotate", str(self.jpg)],
                    ["add-bg", str(self.jpg), "--solid", "white", "--gradient", "2"]):
            with self.assertRaises(ConvertXError):
                self.run_cli(*bad)

    def test_image_to_docx_and_convert_targets(self) -> None:
        from docx import Document

        out = self.run_cli("itd", str(self.jpg), str(self.jpg), "-o", str(self.dir / "two.docx")).output_paths[0]
        self.assertEqual(len(Document(str(out)).inline_shapes), 2)
        for to in ("ico", "avif", "docx", "pdf"):
            made = self.run_cli("convert", str(self.jpg), "--to", to, "-o", str(self.dir / f"p.{to}")).output_paths[0]
            self.assertGreater(made.stat().st_size, 0)
        with self.assertRaises(ConvertXError):  # -o and --to must agree
            self.run_cli("convert", str(self.jpg), "--to", "png", "-o", str(self.dir / "p.gif"))
        pages = self.run_cli("pdf-to-image", str(self.pdf), "--format", "jpg", "-o", str(self.dir / "jpgs"))
        self.assertEqual([p.suffix for p in pages.output_paths], [".jpg"] * 4)


if __name__ == "__main__":
    unittest.main()
