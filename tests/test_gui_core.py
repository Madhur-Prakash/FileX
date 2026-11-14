"""The GUI's UI-free core: which options a file gets, output naming, and every job."""

import tempfile
import unittest
import zipfile
from pathlib import Path

import pymupdf
from PIL import Image

from filex.gui import catalog, jobs, paths
from filex.services import image_edit, pdf_edit


def _pdf(path: Path, pages: int = 3, text: str = "Secret account 12345") -> Path:
    doc = pymupdf.open()
    for number in range(1, pages + 1):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), f"Page {number}: {text}", fontsize=14)
    doc.save(path)
    return path


def _image(path: Path, size=(320, 200), color=(200, 80, 40)) -> Path:
    image = Image.new("RGB", size, color)
    if path.suffix == ".jpg":
        exif = Image.Exif()
        exif[0x010F] = "Test Camera"
        image.save(path, exif=exif)
    else:
        image.save(path)
    return path


class CatalogTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def ids(self, files: list[Path], ring: str | None = None) -> list[str]:
        return [a.id for a in catalog.actions_for(files) if ring is None or a.ring == ring]

    def test_pdf_offers_conversions_and_tools(self) -> None:
        pdf = _pdf(self.tmp / "a.pdf")
        self.assertEqual(self.ids([pdf], catalog.CONVERT), ["to:docx", "to:jpg", "to:png", "to:txt"])
        tools = self.ids([pdf], catalog.TOOLS)
        for tool in ("compress", "pages", "split", "watermark", "redact", "metadata", "lock"):
            self.assertIn(tool, tools)

    def test_locked_pdf_offers_unlock(self) -> None:
        pdf = _pdf(self.tmp / "a.pdf")
        locked = self.tmp / "locked.pdf"
        with pymupdf.open(pdf) as doc:
            doc.save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
        tools = self.ids([locked], catalog.TOOLS)
        self.assertIn("unlock", tools)
        self.assertNotIn("lock", tools)

    def test_compress_and_new_background_ask_first(self) -> None:
        jpg = _image(self.tmp / "photo.jpg")
        kinds = {a.id: a.kind for a in catalog.actions_for([jpg])}
        self.assertEqual(kinds["compress"], catalog.PROMPT)
        self.assertEqual(kinds["newbg"], catalog.PROMPT)

    def test_image_never_offers_its_own_format(self) -> None:
        jpg = _image(self.tmp / "photo.jpeg")
        convert = self.ids([jpg], catalog.CONVERT)
        self.assertNotIn("to:jpg", convert)
        self.assertIn("to:png", convert)
        self.assertIn("crop", self.ids([jpg], catalog.TOOLS))

    def test_several_images_combine_and_skip_editors(self) -> None:
        files = [_image(self.tmp / "a.png"), _image(self.tmp / "b.png")]
        ids = self.ids(files)
        self.assertIn("combine:pdf", ids)
        self.assertIn("zip", ids)
        self.assertNotIn("crop", ids)

    def test_several_pdfs_merge(self) -> None:
        files = [_pdf(self.tmp / "a.pdf"), _pdf(self.tmp / "b.pdf")]
        self.assertIn("merge", self.ids(files))
        self.assertNotIn("lock", self.ids(files))

    def test_mixed_files_offer_zip(self) -> None:
        files = [_pdf(self.tmp / "a.pdf"), self.tmp / "notes.txt"]
        files[1].write_text("hi")
        self.assertEqual(self.ids(files), ["zip"])

    def test_a_folder_offers_zip(self) -> None:
        folder = self.tmp / "Reports v1.2"
        folder.mkdir()
        (folder / "notes.txt").write_text("hi")
        self.assertEqual(catalog.file_kind(folder), "folder")
        self.assertEqual(self.ids([folder]), ["zip"])
        self.assertEqual(catalog.describe_selection([folder]), "Reports v1.2")

    def test_a_folder_of_images_offers_a_pdf_and_a_sheet(self) -> None:
        folder = self.tmp / "Album"
        folder.mkdir()
        _image(folder / "a.png")
        _image(folder / "b.jpg")
        ids = self.ids([folder])
        self.assertEqual(ids[0], "folder:pdf")
        self.assertIn("zip", ids)
        self.assertIn("montage", ids)
        self.assertNotIn("folder:merge", ids)

    def test_a_folder_of_pdfs_offers_merge(self) -> None:
        folder = self.tmp / "Invoices"
        folder.mkdir()
        _pdf(folder / "1.pdf", 1)
        _pdf(folder / "2.pdf", 1)
        self.assertEqual(self.ids([folder]), ["zip", "folder:merge"])

    def test_several_folders_can_be_zipped_together_or_each(self) -> None:
        folders = [self.tmp / "one", self.tmp / "two"]
        for folder in folders:
            folder.mkdir()
        self.assertEqual(self.ids(folders), ["zip", "zip:each"])
        self.assertEqual(catalog.describe_selection(folders), "2 folders")

    def test_a_folder_with_files_offers_zip(self) -> None:
        folder = self.tmp / "stuff"
        folder.mkdir()
        files = [folder, _pdf(self.tmp / "a.pdf")]
        self.assertEqual(self.ids(files), ["zip"])
        self.assertEqual(catalog.describe_selection(files), "2 items")

    def test_images_offer_magick(self) -> None:
        jpg = _image(self.tmp / "photo.jpg")
        actions = {a.id: a for a in catalog.actions_for([jpg])}
        self.assertEqual(actions["magick"].kind, catalog.PROMPT)
        self.assertEqual(actions["magick"].available, catalog.has_magick())
        several = [a.id for a in catalog.actions_for([jpg, _image(self.tmp / "b.jpg")])]
        self.assertIn("magick", several)
        self.assertIn("montage", several)

    def test_rings_put_convert_first(self) -> None:
        rings = catalog.rings(catalog.actions_for([_pdf(self.tmp / "a.pdf")]))
        self.assertEqual([ring[0].ring for ring in rings], [catalog.CONVERT, catalog.TOOLS])


class PathsTests(unittest.TestCase):
    def test_results_go_next_to_the_original_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "Page 001.pdf"
            source.touch()
            first = paths.output_path(source, ".jpg", "Cropped")
            self.assertEqual(first, Path(tmp) / "Page 001 Cropped.jpg")
            first.touch()
            self.assertEqual(paths.output_path(source, ".jpg", "Cropped"), Path(tmp) / "Page 001 Cropped (2).jpg")


class JobTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_image_conversions(self) -> None:
        source = _image(self.tmp / "photo.jpg")
        for suffix in (".png", ".webp", ".ico", ".pdf", ".bmp", ".tiff", ".docx"):
            result = jobs.run(f"to:{suffix[1:]}", [source])
            self.assertTrue(result.outputs[0].exists(), suffix)
            self.assertEqual(result.outputs[0].suffix, suffix)

    def test_pdf_to_images_and_text(self) -> None:
        single = _pdf(self.tmp / "one.pdf", pages=1)
        self.assertEqual(jobs.run("to:png", [single]).outputs, [self.tmp / "one.png"])
        many = _pdf(self.tmp / "many.pdf", pages=3)
        pages = jobs.run("to:jpg", [many]).outputs
        self.assertEqual(len(pages), 3)
        self.assertEqual(pages[0].parent.name, "many Pages")
        text = jobs.run("to:txt", [many]).outputs[0].read_text(encoding="utf-8")
        self.assertIn("Page 3: Secret account", text)

    def test_compress_writes_a_tagged_copy(self) -> None:
        source = _image(self.tmp / "photo.png", size=(900, 600))
        result = jobs.run("compress", [source], {"quality": 45})
        self.assertEqual(result.outputs[0].name, "photo Compressed.png")

    def test_a_file_already_under_the_target_is_left_alone(self) -> None:
        source = _pdf(self.tmp / "a.pdf", 2)
        result = jobs.run("compress", [source], {"target_mb": 5})
        self.assertEqual(result.outputs, [])
        self.assertIn("already under 5.0 MB", result.message)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["a.pdf"])

    def test_compressing_again_keeps_no_copy_that_is_not_smaller(self) -> None:
        source = _pdf(self.tmp / "a.pdf", 2)
        first = jobs.run("compress", [source], {"quality": 70})
        again = first.outputs[0] if first.outputs else source
        before = sorted(p.name for p in self.tmp.iterdir())
        result = jobs.run("compress", [again], {"quality": 70})
        self.assertEqual(result.outputs, [])
        self.assertIn("already as small as it gets", result.message)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), before)

    def test_merge_split_lock_unlock_watermark(self) -> None:
        a, b = _pdf(self.tmp / "a.pdf", 2), _pdf(self.tmp / "b.pdf", 3)
        merged = jobs.run("merge", [a, b]).outputs[0]
        self.assertEqual(pdf_edit.page_count(merged), 5)
        parts = jobs.run("split", [merged], {"chunk": 2}).outputs
        self.assertEqual(len(parts), 3)
        locked = jobs.run("lock", [a], {"password": "pw"}).outputs[0]
        self.assertTrue(pdf_edit.is_encrypted(locked))
        with self.assertRaises(jobs.JobError):
            jobs.run("unlock", [locked], {"password": "wrong"})
        with pymupdf.open(locked) as doc:
            self.assertTrue(doc.authenticate("pw"))
            self.assertIn("256-bit AES", doc.metadata["encryption"])  # never the obsolete RC4
        unlocked = jobs.run("unlock", [locked], {"password": "pw"}).outputs[0]
        self.assertFalse(pdf_edit.is_encrypted(unlocked))
        self.assertEqual(pdf_edit.page_count(unlocked), 2)
        marked = jobs.run("watermark", [a], {"text": "DRAFT"}).outputs[0]
        self.assertIn("DRAFT", pdf_edit.extract_text(marked))

    def test_combine_images(self) -> None:
        files = [_image(self.tmp / "a.png"), _image(self.tmp / "b.jpg")]
        pdf = jobs.run("combine:pdf", files).outputs[0]
        self.assertEqual(pdf_edit.page_count(pdf), 2)

    def test_zip_and_extract(self) -> None:
        files = [_image(self.tmp / "a.png"), _pdf(self.tmp / "b.pdf")]
        archive = jobs.run("zip", files).outputs[0]
        self.assertEqual(sorted(zipfile.ZipFile(archive).namelist()), ["a.png", "b.pdf"])
        folder = jobs.run("extract", [archive]).outputs[0]
        self.assertTrue((folder / "b.pdf").exists())

    def _album(self, name: str = "Album v1.2") -> Path:
        album = self.tmp / name
        (album / "inner" / "empty").mkdir(parents=True)
        _image(album / "a.png")
        (album / "inner" / "notes.txt").write_text("hello " * 200, encoding="utf-8")
        return album

    def test_zipping_a_folder_keeps_its_name_and_its_tree(self) -> None:
        album = self._album()
        result = jobs.run("zip", [album])
        archive = result.outputs[0]
        self.assertEqual(archive, self.tmp / "Album v1.2.zip")  # not "Album v1.zip": a folder has no extension
        with zipfile.ZipFile(archive) as packed:
            self.assertEqual(sorted(packed.namelist()),
                             ["Album v1.2/a.png", "Album v1.2/inner/empty/", "Album v1.2/inner/notes.txt"])
            self.assertEqual(packed.getinfo("Album v1.2/a.png").compress_type, zipfile.ZIP_STORED)
            self.assertEqual(packed.getinfo("Album v1.2/inner/notes.txt").compress_type, zipfile.ZIP_DEFLATED)
        self.assertIn("Packed 2 files", result.message)
        folder = jobs.run("extract", [archive]).outputs[0]
        self.assertTrue((folder / "Album v1.2" / "inner" / "empty").is_dir())
        self.assertFalse(list(self.tmp.glob("*.part")))

    def test_a_zip_saved_inside_the_folder_does_not_pack_itself(self) -> None:
        album = self._album()
        paths.output_folder = album
        try:
            archive = jobs.run("zip", [album]).outputs[0]
        finally:
            paths.output_folder = None
        self.assertEqual(archive.parent, album)
        with zipfile.ZipFile(archive) as packed:
            self.assertNotIn(f"Album v1.2/{archive.name}", packed.namelist())

    def test_zip_each_and_folders_with_files(self) -> None:
        one, two = self._album("one"), self._album("two")
        each = jobs.run("zip:each", [one, two]).outputs
        self.assertEqual([path.name for path in each], ["one.zip", "two.zip"])
        mixed = jobs.run("zip", [one, _pdf(self.tmp / "b.pdf")]).outputs[0]
        with zipfile.ZipFile(mixed) as packed:
            self.assertIn("b.pdf", packed.namelist())
            self.assertIn("one/a.png", packed.namelist())

    def test_cancelling_a_zip_leaves_nothing_behind(self) -> None:
        from filex.services.compression.models import CancelToken

        album = self._album()
        token = CancelToken()
        token.cancel()
        result = jobs.run("zip", [album], {"controls": jobs.JobControls(token)})
        self.assertEqual(result.outputs, [])
        self.assertEqual([path.name for path in self.tmp.iterdir()], ["Album v1.2"])

    def test_a_folder_of_images_becomes_one_pdf(self) -> None:
        album = self.tmp / "Scans"
        album.mkdir()
        for name in ("page 10.png", "page 2.png"):
            _image(album / name)
        pdf = jobs.run("folder:pdf", [album]).outputs[0]
        self.assertEqual(pdf, self.tmp / "Scans.pdf")
        self.assertEqual(pdf_edit.page_count(pdf), 2)
        with self.assertRaises(jobs.JobError):
            jobs.run("folder:pdf", [self._album("empty of images") / "inner"])

    def test_the_pdfs_in_a_folder_merge(self) -> None:
        folder = self.tmp / "Invoices"
        folder.mkdir()
        _pdf(folder / "1.pdf", 1)
        _pdf(folder / "2.pdf", 2)
        merged = jobs.run("folder:merge", [folder]).outputs[0]
        self.assertEqual(merged, self.tmp / "Invoices Merged.pdf")
        self.assertEqual(pdf_edit.page_count(merged), 3)

    def test_extract_refuses_paths_outside_the_folder(self) -> None:
        evil = self.tmp / "evil.zip"
        with zipfile.ZipFile(evil, "w") as archive:
            archive.writestr("../escaped.txt", "nope")
        with self.assertRaises(jobs.JobError):
            jobs.run("extract", [evil])
        self.assertFalse((self.tmp / "escaped.txt").exists())

    def test_text_to_pdf_and_docx(self) -> None:
        notes = self.tmp / "notes.txt"
        notes.write_text("line one\n" * 400, encoding="utf-8")
        pdf = jobs.run("to:pdf", [notes]).outputs[0]
        self.assertGreater(pdf_edit.page_count(pdf), 1)
        self.assertTrue(jobs.run("to:docx", [notes]).outputs[0].exists())

    def test_progress_reaches_the_end(self) -> None:
        seen = []
        jobs.run("to:png", [_image(self.tmp / "a.jpg"), _image(self.tmp / "b.jpg")],
                 progress=lambda done, total: seen.append((done, total)))
        self.assertEqual(seen[-1][0], seen[-1][1])


class ImageEditTests(unittest.TestCase):
    def test_background_ratio_and_padding(self) -> None:
        image = Image.new("RGB", (200, 100), "red")
        framed = image_edit.add_background(image, image_edit.Background(), padding=20, radius=10, shadow=8, ratio=(1, 1))
        self.assertEqual(framed.size, (240, 240))
        self.assertEqual(framed.getpixel((120, 120))[:3], (255, 0, 0))

    def test_adjust_rotates_and_resizes(self) -> None:
        image = Image.new("RGB", (200, 100), "blue")
        turned = image_edit.adjust(image, image_edit.Adjustments(quarter_turns=1))
        self.assertEqual(turned.size, (100, 200))
        resized = image_edit.adjust(image, image_edit.Adjustments(size=(50, 25)))
        self.assertEqual(resized.size, (50, 25))

    def test_redact_blacks_out(self) -> None:
        image = Image.new("RGB", (100, 100), "white")
        result = image_edit.redact(image, [(10, 10, 50, 50)])
        self.assertEqual(result.getpixel((30, 30)), (0, 0, 0))
        self.assertEqual(result.getpixel((80, 80)), (255, 255, 255))

    def test_strip_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _image(Path(tmp) / "photo.jpg")
            self.assertTrue(image_edit.has_metadata(source))
            clean = Path(tmp) / "clean.jpg"
            image_edit.strip_metadata(source, clean)
            self.assertFalse(image_edit.has_metadata(clean))


class PdfEditTests(unittest.TestCase):
    def test_organize_reorders_rotates_and_drops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _pdf(Path(tmp) / "a.pdf", 3)
            target = Path(tmp) / "b.pdf"
            pdf_edit.organize(source, target, [pdf_edit.PageEdit(2, 90), pdf_edit.PageEdit(0)])
            with pymupdf.open(target) as doc:
                self.assertEqual(len(doc), 2)
                self.assertIn("Page 3", doc[0].get_text())
                self.assertEqual(doc[0].rotation, 90)

    def test_redaction_removes_the_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _pdf(Path(tmp) / "a.pdf", 1)
            target = Path(tmp) / "b.pdf"
            pdf_edit.redact(source, target, {0: [(60, 80, 560, 110)]})
            self.assertNotIn("Secret", pdf_edit.extract_text(target))

    def test_metadata_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = _pdf(Path(tmp) / "a.pdf", 1)
            target = Path(tmp) / "b.pdf"
            pdf_edit.write_metadata(source, target, {"title": "Report", "author": "Madhur"})
            self.assertEqual(pdf_edit.read_metadata(target)["title"], "Report")


if __name__ == "__main__":
    unittest.main()
