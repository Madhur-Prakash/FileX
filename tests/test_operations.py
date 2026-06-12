from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from PIL import Image
from pypdf import PdfWriter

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


if __name__ == "__main__":
    unittest.main()
