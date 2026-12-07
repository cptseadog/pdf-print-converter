import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pypdfium2 as pdfium
from reportlab.lib.colors import black, blue, green, red, white
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.pdfgen.canvas import Canvas


def make_pdf(path, pages):
    canvas = Canvas(str(path))
    for (width, height), color in pages:
        canvas.setPageSize((width, height))
        canvas.setFillColor(color)
        canvas.rect(0, 0, width, height, stroke=0, fill=1)
        canvas.showPage()
    canvas.save()


def image_pixels(page):
    images = list(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]))
    if len(images) != 1:
        raise AssertionError(f"Expected one image, got {len(images)}")
    return images[0].get_px_size()


class ConverterTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.cwd = Path(temporary.name)
        self.output = self.cwd / "print-ready"

    def convert(self, *arguments, success=True):
        result = subprocess.run(
            [sys.executable, "-m", "pdf_print_converter", *map(str, arguments)],
            cwd=self.cwd, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result

    def test_default_letter_geometry_color_and_order(self):
        source = self.cwd / "my notes.pdf"
        make_pdf(source, [(letter, red), (landscape(A4), blue), ((144, 216), green)])
        original = source.read_bytes()

        self.convert(source)

        self.assertEqual(source.read_bytes(), original)
        path = self.output / "my notes_letter_print.pdf"
        expected = [
            (letter, (255, 0, 0)),
            (landscape(letter), (0, 0, 255)),
            (letter, (0, 128, 0)),
        ]
        with pdfium.PdfDocument(path) as document:
            self.assertEqual(len(document), len(expected))
            for index, (paper, color) in enumerate(expected):
                with self.subTest(index=index), closing(document[index]) as page:
                    self.assertEqual(page.get_size(), paper)
                    self.assertFalse(page.get_textpage().get_text_range())
                    self.assertTrue(all(size > 0 for size in image_pixels(page)))
                    with closing(page.render()) as bitmap:
                        image = bitmap.to_pil().convert("RGB")
                    width, height = image.size
                    self.assertEqual(image.getpixel((width // 2, height // 2)), color)
                    self.assertEqual(image.getpixel((16, height // 2)), (255, 255, 255))
                    if index == 2:
                        self.assertEqual(image.getpixel((width // 2 - 73, height // 2)),
                                         (255, 255, 255))
                        self.assertEqual(image.getpixel((width // 2 - 71, height // 2)), color)

    def test_select_600_dpi(self):
        source = self.cwd / "small.pdf"
        make_pdf(source, [((144, 216), black)])
        self.convert(source)
        sharper = self.cwd / "high resolution"
        self.convert("--dpi", "600", "--output-dir", sharper, source)

        for output, expected in [(self.output, (600, 900)), (sharper, (1200, 1800))]:
            with pdfium.PdfDocument(output / "small_letter_print.pdf") as document:
                with closing(document[0]) as page:
                    self.assertEqual(page.get_size(), letter)
                    actual = image_pixels(page)
                    # PDFium rounds up fractional pixels.
                    self.assertTrue(all(value in (size, size + 1)
                                        for value, size in zip(actual, expected)), actual)

    def test_form_value_is_visible_in_static_copy(self):
        source = self.cwd / "form.pdf"
        canvas = Canvas(str(source), pagesize=letter)
        canvas.drawString(72, 730, "Example form")
        canvas.acroForm.textfield(
            name="name", value="Filled value", x=72, y=500, width=144, height=28,
            borderWidth=0, fillColor=white, textColor=black, fontSize=14,
            annotationFlags="print",
        )
        canvas.showPage()
        canvas.save()

        self.convert(source)

        with pdfium.PdfDocument(self.output / "form_letter_print.pdf") as document:
            with closing(document[0]) as page:
                with closing(page.render()) as bitmap:
                    # Between the inset-adjusted label and the lower page margin.
                    field = bitmap.to_pil().convert("L").crop((88, 275, 210, 297))
                    self.assertLess(field.getextrema()[0], 128)

    def test_batch_continues_and_cleans_up_after_bad_pdf(self):
        make_pdf(self.cwd / "chapter.PDF", [((72, 72), black)])
        make_pdf(self.cwd / "old_letter_print.pdf", [((72, 72), black)])
        (self.cwd / "broken.pdf").write_text("This is not a PDF.", encoding="utf-8")
        (self.cwd / "skip.txt").touch()

        result = self.convert(self.cwd, success=False)

        self.assertIn("broken.pdf", result.stderr)
        self.assertEqual(sorted(path.name for path in self.output.iterdir()),
                         ["chapter_letter_print.pdf"])

    def test_existing_output_is_preserved(self):
        source = self.cwd / "chapter.pdf"
        make_pdf(source, [((72, 72), black)])
        self.output.mkdir()
        target = self.output / "chapter_letter_print.pdf"
        target.write_bytes(b"previous output")

        result = self.convert(source, success=False)

        self.assertIn("output already exists", result.stderr)
        self.assertEqual(target.read_bytes(), b"previous output")

    def test_sources_with_the_same_stem_are_reported(self):
        first = self.cwd / "first"
        second = self.cwd / "second"
        first.mkdir()
        second.mkdir()
        for directory in (first, second):
            make_pdf(directory / "chapter.pdf", [((72, 72), black)])

        result = self.convert(first, second, success=False)

        self.assertIn("multiple inputs map to", result.stderr)
        self.assertFalse((self.output / "chapter_letter_print.pdf").exists())
