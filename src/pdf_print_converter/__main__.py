"""Command-line entry point for converting PDFs to US Letter."""

import argparse
from collections import Counter
from contextlib import closing
import math
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import pypdfium2 as pdfium
from PIL import ImageChops
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


MARGIN = 18  # One quarter inch in PDF points.
OUTPUT_SUFFIX = "_letter_print.pdf"


def render_document(source, stream, dpi):
    with pdfium.PdfDocument(source) as document:
        if len(document) == 0:
            raise ValueError("PDF contains no pages")
        if pdfium.raw.FPDF_GetSignatureCount(document) > 0:
            raise ValueError("signed PDF requires an unsigned copy")
        document.init_forms()

        pdf = Canvas(stream, pagesize=letter, pageCompression=1, pdfVersion=(1, 4))
        pdf.setTitle(f"{source.stem} - US Letter print copy")

        for index, page in enumerate(document, start=1):
            with closing(page):
                width, height = page.get_size()
                if not all(math.isfinite(size) and size > 0 for size in (width, height)):
                    raise ValueError(f"page {index} has invalid dimensions")
                paper_width, paper_height = landscape(letter) if width > height else letter
                fit = min(1, (paper_width - 2 * MARGIN) / width,
                          (paper_height - 2 * MARGIN) / height)
                draw_width, draw_height = width * fit, height * fit

                with closing(page.render(
                    scale=fit * dpi / 72,
                    draw_annots=True,
                    extra_flags=pdfium.raw.FPDF_PRINTING,
                )) as bitmap:
                    image = bitmap.to_pil().convert("RGB")

                red, green, blue = image.split()
                if not (ImageChops.difference(red, green).getbbox()
                        or ImageChops.difference(red, blue).getbbox()):
                    image = red

                pdf.setPageSize((paper_width, paper_height))
                pdf.drawImage(
                    ImageReader(image),
                    (paper_width - draw_width) / 2,
                    (paper_height - draw_height) / 2,
                    width=draw_width,
                    height=draw_height,
                )
                pdf.showPage()
        pdf.save()


def write_print_copy(source, target, dpi):
    if target.exists():
        raise FileExistsError(f"output already exists: {target}")

    with NamedTemporaryFile(
        mode="w+b", dir=target.parent, prefix=".pdf-print-", suffix=".tmp", delete=False
    ) as stream:
        temporary = Path(stream.name)

    try:
        with temporary.open("wb") as stream:
            render_document(source, stream, dpi)
        # Linking in the same directory publishes only a complete file and never overwrites.
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def find_pdfs(path):
    if path.is_dir():
        return [
            entry for entry in sorted(path.iterdir())
            if entry.suffix.lower() == ".pdf"
            and not entry.name.lower().endswith(OUTPUT_SUFFIX)
            and entry.is_file()
        ]
    if path.is_file() and path.suffix.lower() == ".pdf":
        return [path]
    return []


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Flatten PDFs into print copies on US Letter paper."
    )
    parser.add_argument("inputs", nargs="+", type=Path, metavar="PDF_OR_DIR",
                        help="PDF files or directories of PDF files")
    parser.add_argument("--dpi", type=int, choices=(300, 600), default=300,
                        help="raster resolution (default: 300)")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("print-ready"),
                        help="destination directory (default: ./print-ready)")
    args = parser.parse_args(argv)

    failed = False
    sources = {}
    for path in args.inputs:
        try:
            matches = find_pdfs(path)
            if not matches:
                raise ValueError("no input PDFs found")
            for source in matches:
                sources.setdefault(source.resolve(strict=True), source)
        except (OSError, ValueError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            failed = True

    jobs = [
        (source, args.output_dir / f"{source.stem}{OUTPUT_SUFFIX}")
        for source in sources.values()
    ]
    counts = Counter(target for _, target in jobs)
    for source, target in jobs:
        try:
            if counts[target] > 1:
                raise ValueError(f"multiple inputs map to {target}; use separate output directories")
            target.parent.mkdir(parents=True, exist_ok=True)
            write_print_copy(source, target, args.dpi)
        except (OSError, ValueError, pdfium.PdfiumError) as error:
            print(f"{source}: {error}", file=sys.stderr)
            failed = True
        else:
            print(target)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
