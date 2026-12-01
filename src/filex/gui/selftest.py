"""``FileX.exe --self-test REPORT``: check an installation without showing anything.

Runs the core jobs on generated sample files in a temporary folder, tries the optional
parts that are present (ffmpeg, Tesseract, Office, background removal, ImageMagick), and writes a
PASS / FAIL / SKIP line for each to REPORT. Exits 1 if anything that should work failed.
"""

from __future__ import annotations

import subprocess
import tempfile
import time
import traceback
import zipfile
from pathlib import Path
from typing import Callable

_MARKS = {True: "PASS", False: "FAIL", None: "SKIP"}


def _samples(folder: Path) -> dict[str, Path]:
    import pymupdf
    from docx import Document
    from PIL import Image, ImageDraw

    pdf = folder / "sample.pdf"
    doc = pymupdf.open()
    for number in (1, 2):
        page = doc.new_page()
        page.insert_text((72, 90), f"FileX self-test page {number}", fontsize=18)
        page.insert_text((72, 130), "Confidential account 12345", fontsize=12)
    doc.save(pdf)
    photo = folder / "photo.jpg"
    image = Image.new("RGB", (640, 420), "#f4602c")
    draw = ImageDraw.Draw(image)
    draw.ellipse((220, 110, 420, 310), fill="white")
    draw.text((30, 30), "FILEX SELF TEST", fill="black")
    exif = Image.Exif()
    exif[0x010F] = "Self-test camera"
    image.save(photo, exif=exif)
    text_image = folder / "words.png"
    words = Image.new("RGB", (900, 160), "white")
    ImageDraw.Draw(words).text((20, 40), "HELLO FILEX", fill="black", font_size=72)
    words.save(text_image)
    notes = folder / "notes.txt"
    notes.write_text("FileX self-test\n" * 50, encoding="utf-8")
    word = folder / "letter.docx"
    document = Document()
    document.add_paragraph("FileX self-test letter")
    document.save(str(word))
    return {"pdf": pdf, "photo": photo, "words": text_image, "notes": notes, "word": word}


def _checks(files: dict[str, Path], folder: Path) -> list[tuple[str, Callable[[], str | None], bool]]:
    """(name, check, required). A check returns a short detail, or None to skip."""
    from ..services import image_edit, pdf_edit
    from . import catalog, jobs

    pdf, photo = files["pdf"], files["photo"]

    def run(action: str, sources: list[Path], options: dict | None = None) -> str:
        result = jobs.run(action, sources, options)
        missing = [p for p in result.outputs if not p.exists()]
        if missing:
            raise AssertionError(f"{missing[0].name} was not written")
        return result.message

    def pdf_to_word() -> str:
        message = run("to:docx", [pdf])
        from docx import Document

        document = Document(str(folder / "sample.docx"))
        body = "\n".join(p.text for p in document.paragraphs)
        header = "\n".join(p.text for p in document.sections[0].header.paragraphs)
        assert "Confidential account" in body, "the converted document is missing its text"
        # The line repeated at the top of both pages is a running header, and moves there.
        assert "self-test page" in header, "the running header was not rebuilt"
        return message + ", with its running header"

    def redaction() -> str:
        target = folder / "redacted.pdf"
        pdf_edit.redact(pdf, target, {0: [(60, 110, 400, 140)]})
        assert "12345" not in pdf_edit.extract_text(target).split("page 2")[0], "text under the box survived"
        return "text under the box removed"

    def editors() -> str:
        image = image_edit.open_image(photo)
        framed = image_edit.add_background(image, image_edit.Background(), 40, 20, 10, (1, 1))
        assert framed.width == framed.height
        image_edit.adjust(image, image_edit.Adjustments(quarter_turns=1, brightness=20))
        image_edit.redact(image, [(0, 0, 100, 100)], "pixelate")
        image_edit.strip_metadata(photo, folder / "clean.jpg")
        assert not image_edit.has_metadata(folder / "clean.jpg")
        return "crop, background, adjust, redact and metadata helpers"

    def zip_round_trip() -> str:
        archive = jobs.run("zip", [pdf, photo]).outputs[0]
        assert len(zipfile.ZipFile(archive).namelist()) == 2
        return run("extract", [archive])

    def zip_folder() -> str:
        album = folder / "Album v1.2"
        (album / "inner" / "empty").mkdir(parents=True)
        (album / "a.txt").write_text("FileX", encoding="utf-8")
        (album / "inner" / "b.txt").write_text("FileX", encoding="utf-8")
        result = jobs.run("zip", [album])
        assert result.outputs[0].name == "Album v1.2.zip", f"named {result.outputs[0].name}"
        names = sorted(zipfile.ZipFile(result.outputs[0]).namelist())
        assert names == ["Album v1.2/a.txt", "Album v1.2/inner/b.txt", "Album v1.2/inner/empty/"], f"held {names}"
        offered = [action.id for action in catalog.actions_for([album])]
        assert "zip" in offered, "the wheel offers a folder no ZIP"
        return result.message

    def upscale_standard() -> str:
        message = run("upscale", [photo], {"settings": {"method": "standard", "scale": 2}})
        from PIL import Image

        with Image.open(folder / "photo Upscaled.jpg") as image:
            assert image.size == (1280, 840), f"made {image.size}"
        return message

    def upscale_ai() -> str | None:
        from ..services.upscale import ai_available

        if not ai_available():
            return None
        return run("upscale", [files["words"]], {"settings": {"method": "ai", "model": "anime", "scale": 2}})

    def magick() -> str | None:
        if not catalog.has_magick():
            return None
        made = run("magick", [photo], {"steps": [["grayscale", {}], ["blur", {"radius": 3}], ["border", {}]]})
        sheet = run("montage", [photo, files["words"]], {"layout": "grid", "labels": True})
        return f"{made}; {sheet}"

    def edit_text() -> str:
        import pymupdf

        from ..services import pdf_text_edit as pte

        target = folder / "edited.pdf"
        with pymupdf.open(pdf) as doc:
            edits, _ = pte.plan_replacements(doc, [("12345", "67890")])
        assert edits, "the sample's account number wasn't found"
        pte.save_edited(pdf, target, edits)
        text = pdf_edit.extract_text(target)
        assert "67890" in text and "12345" not in text, "the text wasn't replaced"
        assert "self-test page 1" in text, "the edit damaged the text around it"
        return "replaced in place, the text around it kept"

    def lock_unlock() -> str:
        locked = jobs.run("lock", [pdf], {"password": "pw"}).outputs[0]
        assert pdf_edit.is_encrypted(locked)
        return run("unlock", [locked], {"password": "pw"})

    def video() -> str | None:
        if not catalog.has_ffmpeg():
            return None
        from ..services.video_tools import _find_ffmpeg
        from ..utils import NO_WINDOW

        clip = folder / "clip.mp4"
        subprocess.run([_find_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=320x180:rate=15",
                        "-f", "lavfi", "-i", "sine=duration=1", "-shortest", str(clip)],
                       check=True, capture_output=True, creationflags=NO_WINDOW)
        return f"{run('to:gif', [clip])}; {run('to:mp3', [clip])}"

    def ocr() -> str | None:
        if not catalog.has_tesseract():
            return None
        run("to:txt", [files["words"]])
        text = (folder / "words.txt").read_text(encoding="utf-8")
        assert "FILEX" in text.upper(), f"read {text.strip()!r}"
        return "read the sample text"

    def office() -> str | None:
        if not catalog.has_office("Word"):
            return None
        return run("to:pdf", [files["word"]])

    def remove_background() -> str | None:
        if not catalog.has_rembg():
            return None
        from rembg.sessions.u2net import U2netSession

        try:
            present = U2netSession.resolve_existing("u2net.onnx") is not None
        except AttributeError:  # older rembg keeps its models flat in ~/.u2net
            present = (Path(U2netSession.u2net_home()) / "u2net.onnx").exists()
        if not present:
            return None  # downloads on first use; not part of an offline check
        return f"{run('removebg', [photo])}; {run('newbg', [photo], {'color': '#ffffff'})}"

    return [
        ("PDF to Word (layout kept)", pdf_to_word, True),
        ("PDF to JPG / PNG pages", lambda: f"{run('to:png', [pdf])}; {run('to:jpg', [pdf])}", True),
        ("PDF to text", lambda: run("to:txt", [pdf]), True),
        ("Image formats (PNG, WEBP, TIFF, BMP, ICO)",
         lambda: "; ".join(run(f"to:{s}", [photo]) for s in ("png", "webp", "tiff", "bmp", "ico")), True),
        ("HEIC", lambda: run("to:heic", [photo]) if image_edit.heif_supported() else None, True),
        ("AVIF", lambda: run("to:avif", [photo]) if image_edit.avif_supported() else None, True),
        ("Image to PDF and Word", lambda: f"{run('to:pdf', [photo])}; {run('to:docx', [photo])}", True),
        ("Combine images", lambda: run("combine:pdf", [photo, files["words"]]), True),
        ("Compress (level and target size)",
         lambda: f"{run('compress', [pdf], {'quality': 70})}; {run('compress', [photo], {'target_mb': 0.02})}", True),
        ("Merge and split PDFs", lambda: f"{run('merge', [pdf, pdf])}; {run('split', [pdf], {'chunk': 1})}", True),
        ("Lock and unlock", lock_unlock, True),
        ("Watermark", lambda: run("watermark", [pdf], {"text": "DRAFT"}), True),
        ("Redact PDF", redaction, True),
        ("Edit PDF text", edit_text, True),
        ("Editor helpers", editors, True),
        ("ZIP and extract", zip_round_trip, True),
        ("ZIP a folder", zip_folder, True),
        ("Text to PDF and Word", lambda: f"{run('to:pdf', [files['notes']])}; {run('to:docx', [files['notes']])}", True),
        ("Word to text", lambda: run("to:txt", [files["word"]]), True),
        ("Video and audio (ffmpeg)", video, False),
        ("Text from images (Tesseract OCR)", ocr, False),
        ("Word to PDF (Office or LibreOffice)", office, False),
        ("Remove background", remove_background, False),
        ("Magick effects and sheets (ImageMagick)", magick, False),
        ("Upscale (standard)", upscale_standard, True),
        ("Upscale with AI (Real-ESRGAN)", upscale_ai, False),
    ]


def run_self_test(report: Path) -> int:
    lines = ["FileX self-test", "=" * 15]
    failed = False
    with tempfile.TemporaryDirectory(prefix="filex-selftest-") as tmp:
        folder = Path(tmp)
        try:
            files = _samples(folder)
            checks = _checks(files, folder)
        except Exception:
            lines.append("FAIL  could not prepare the samples")
            lines.append(traceback.format_exc())
            checks, failed = [], True
        for name, check, required in checks:
            started = time.perf_counter()
            try:
                detail = check()
                ok = None if detail is None else True
            except Exception as exc:
                detail, ok = f"{exc.__class__.__name__}: {exc}", False
            failed |= ok is False
            note = "" if ok is not None or required else " (not installed)"
            lines.append(f"{_MARKS[ok]}  {name}{note}  [{time.perf_counter() - started:.1f}s]")
            if detail:
                lines.append(f"      {detail}")
    lines.append("")
    lines.append("Result: " + ("some checks FAILED" if failed else "everything that is installed works"))
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0
