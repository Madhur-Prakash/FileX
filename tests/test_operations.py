from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
import zipfile

from PIL import Image
from pypdf import PdfWriter

from filex.exceptions import ConvertXError, UnsupportedFormatError
from filex.operations import run_operation


class OperationTests(unittest.TestCase):
    def _make_pdf(self, path: Path) -> None:
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        with path.open("wb") as stream:
            writer.write(stream)

    def _make_image(self, path: Path) -> None:
        image = Image.new("RGB", (64, 64), color="white")
        image.save(path)

    def test_a_folder_stands_for_the_files_inside_it(self) -> None:
        from pypdf import PdfReader

        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            invoices = base / "Invoices v1.2"
            invoices.mkdir()
            for name in ("10.pdf", "2.pdf"):
                self._make_pdf(invoices / name)
            (invoices / "notes.txt").write_text("not a PDF")
            merged = run_operation(SimpleNamespace(command="merge", inputs=[str(invoices)], output=str(base / "all.pdf")))
            self.assertEqual(len(PdfReader(str(merged.output_paths[0])).pages), 2)

            album = base / "Album"
            album.mkdir()
            for name in ("page 10.png", "page 2.png"):
                self._make_image(album / name)
            result = run_operation(SimpleNamespace(command="image-to-pdf", inputs=[str(album)], output=str(base / "album.pdf")))
            self.assertEqual(len(PdfReader(str(result.output_paths[0])).pages), 2)

            empty = base / "empty"
            empty.mkdir()
            with self.assertRaises(ConvertXError):
                run_operation(SimpleNamespace(command="merge", inputs=[str(empty)], output=str(base / "none.pdf")))

    def test_zip_one_archive_or_one_each(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            for name in ("one", "two"):
                (base / name / "inner").mkdir(parents=True)
                (base / name / "inner" / "notes.txt").write_text(name)
            together = run_operation(SimpleNamespace(command="zip", inputs=[str(base / "one"), str(base / "two")],
                                                     output=str(base / "both.zip")))
            with zipfile.ZipFile(together.output_paths[0]) as archive:
                self.assertEqual(sorted(archive.namelist()), ["one/inner/notes.txt", "two/inner/notes.txt"])

            out = base / "zips"
            each = run_operation(SimpleNamespace(command="zip", inputs=[str(base / "one"), str(base / "two")],
                                                 output=str(out), each=True))
            self.assertEqual([path.name for path in each.output_paths], ["one.zip", "two.zip"])
            self.assertTrue(all(path.parent == out and path.exists() for path in each.output_paths))

            unpacked = run_operation(SimpleNamespace(command="unzip", input=str(out / "one.zip"),
                                                     output_dir=str(base / "unpacked")))
            self.assertTrue((unpacked.output_paths[0] / "one" / "inner" / "notes.txt").exists())

    def test_merge_and_split_and_compress(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            pdf1 = base / "one.pdf"
            pdf2 = base / "two.pdf"
            self._make_pdf(pdf1)
            self._make_pdf(pdf2)

            multi_page_pdf = base / "three_pages.pdf"
            writer = PdfWriter()
            for _ in range(3):
                writer.add_blank_page(width=72, height=72)
            with multi_page_pdf.open("wb") as stream:
                writer.write(stream)

            merge_result = run_operation(SimpleNamespace(command="merge", inputs=[str(pdf1), str(pdf2)], output=str(base / "merged.pdf")))
            self.assertTrue(merge_result.output_paths[0].exists())

            split_result = run_operation(SimpleNamespace(command="split", input=str(pdf1), output_dir=str(base / "split")))
            self.assertGreaterEqual(len(split_result.output_paths), 1)
            self.assertTrue(split_result.output_paths[0].exists())

            chunked_split_result = run_operation(SimpleNamespace(command="split", input=str(multi_page_pdf), output_dir=str(base / "split_chunks"), chunk=2))
            self.assertEqual(len(chunked_split_result.output_paths), 2)
            self.assertTrue(chunked_split_result.output_paths[0].exists())
            self.assertTrue(chunked_split_result.output_paths[1].exists())

            compress_result = run_operation(SimpleNamespace(command="compress", input=str(pdf1), output=str(base / "compressed.pdf")))
            self.assertTrue(compress_result.output_paths[0].exists())

    def test_compress_zip_repacks_and_shrinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            archive = base / "bundle.zip"
            inner_pdf = base / "inner.pdf"
            self._make_pdf(inner_pdf)
            notes = "hello world\n" * 2000

            with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as bundle:
                bundle.writestr("notes/readme.txt", notes)
                bundle.write(inner_pdf, "docs/inner.pdf")
                bundle.writestr("empty/", b"")

            output = base / "bundle_compressed.zip"
            result = run_operation(SimpleNamespace(command="compress", input=str(archive), output=str(output)))

            self.assertTrue(result.output_paths[0].exists())
            self.assertLess(output.stat().st_size, archive.stat().st_size)
            with zipfile.ZipFile(output) as repacked:
                self.assertIsNone(repacked.testzip())
                self.assertEqual(repacked.read("notes/readme.txt").decode(), notes)
                self.assertEqual(
                    [item.filename for item in repacked.infolist()],
                    ["notes/readme.txt", "docs/inner.pdf", "empty/"],
                )

    def test_compress_zip_rejects_encrypted_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            archive = base / "locked.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("secret.txt", "s" * 500)

            # zipfile cannot write encrypted entries - set the "encrypted" flag by hand
            raw = bytearray(archive.read_bytes())
            raw[raw.find(b"PK\x01\x02") + 8] |= 0x01
            archive.write_bytes(bytes(raw))

            with self.assertRaises(ConvertXError):
                run_operation(SimpleNamespace(command="compress", input=str(archive), output=str(base / "out.zip")))

    def test_image_to_pdf_and_pdf_to_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            image_path = base / "image.jpg"
            self._make_image(image_path)

            image_result = run_operation(SimpleNamespace(command="image-to-pdf", inputs=[str(image_path)], output=str(base / "images.pdf")))
            self.assertTrue(image_result.output_paths[0].exists())

            pdf_path = base / "source.pdf"
            self._make_pdf(pdf_path)
            render_result = run_operation(SimpleNamespace(command="pdf-to-image", input=str(pdf_path), output_dir=str(base / "rendered")))
            self.assertGreaterEqual(len(render_result.output_paths), 1)
            self.assertTrue(render_result.output_paths[0].exists())

    def test_img_convert_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            image_path = base / "photo.jpg"
            self._make_image(image_path)

            result = run_operation(SimpleNamespace(
                command="img-convert",
                input=str(image_path),
                output=str(base / "photo.png"),
                scale=2.0,
            ))
            self.assertTrue(result.output_paths[0].exists())
            with Image.open(result.output_paths[0]) as img:
                self.assertEqual(img.format, "PNG")

    def test_convert_image_to_image_via_generic_convert(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            image_path = base / "photo.jpg"
            self._make_image(image_path)

            result = run_operation(SimpleNamespace(command="convert", input=str(image_path), output=str(base / "photo.png")))
            self.assertTrue(result.output_paths[0].exists())
            with Image.open(result.output_paths[0]) as img:
                self.assertEqual(img.format, "PNG")

    def test_convert_svg_to_png_via_generic_convert(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            svg_path = base / "icon.svg"
            svg_path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="red"/></svg>')

            result = run_operation(SimpleNamespace(command="convert", input=str(svg_path), output=str(base / "icon.png")))
            self.assertTrue(result.output_paths[0].exists())
            with Image.open(result.output_paths[0]) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.size, (80, 80))

    def test_convert_svg_without_output_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            svg_path = base / "icon.svg"
            svg_path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>')

            with self.assertRaises(UnsupportedFormatError):
                run_operation(SimpleNamespace(command="convert", input=str(svg_path), output=None))

    def test_remove_bg_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            image_path = base / "photo.jpg"
            self._make_image(image_path)

            result = run_operation(SimpleNamespace(command="remove-bg", input=str(image_path), output=str(base / "photo_nobg.png")))
            self.assertTrue(result.output_paths[0].exists())
            with Image.open(result.output_paths[0]) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.mode, "RGBA")

    def test_change_bg_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            image_path = base / "photo.jpg"
            self._make_image(image_path)

            result = run_operation(SimpleNamespace(command="change-bg", input=str(image_path), output=str(base / "photo_bg.png"), color="#00ff00"))
            self.assertTrue(result.output_paths[0].exists())
            with Image.open(result.output_paths[0]) as img:
                self.assertEqual(img.format, "PNG")
                self.assertEqual(img.mode, "RGB")

    def test_favicon_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            image_path = base / "logo.png"
            self._make_image(image_path)

            result = run_operation(SimpleNamespace(command="favicon", input=str(image_path), output=str(base / "favicon.ico"), sizes="16,32"))
            self.assertTrue(result.output_paths[0].exists())
            with Image.open(result.output_paths[0]) as img:
                self.assertEqual(img.info.get("sizes"), {(16, 16), (32, 32)})


if __name__ == "__main__":
    unittest.main()
