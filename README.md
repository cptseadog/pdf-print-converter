# PDF Print Converter

Make US Letter print copies from PDF files on Linux. The converter gives the printer one lossless image per page, which can help when a PDF stalls during processing.

## Run with uv

From this repository, run:

```sh
uv run --locked pdf-print-converter notes.pdf
uv run --locked pdf-print-converter --dpi 600 --output-dir print-600 notes.pdf
uv run --locked pdf-print-converter --output-dir print-ready ./chapters
```

The default is **300 dpi** on **US Letter (8.5 × 11 inches)**. Try 600 dpi if fine lines or small notation look soft in a test print. It uses four times as many pixels at the same printed size.

Each input gets a `*_letter_print.pdf` copy in `./print-ready/`, unless you choose another output directory. Pass several files or directories in one command. A directory scan processes its top-level PDFs and skips existing print copies. Existing output files are protected. If a file fails, conversion continues with the rest and the command exits with status 1.

Pages keep their displayed orientation and are centered inside quarter-inch margins. Oversized pages shrink proportionally. Smaller pages keep their size. Print the result using **US Letter** and **Actual size / 100%**.

The conversion runs locally. The print copies contain page images, so text selection, links, and interactive form controls remain available in the source PDFs. Use an unsigned source for documents with digital signatures. Password-protected PDFs need to be unlocked first.

## Test, build, and install

Use Python 3.11 or newer. `uv` can install a suitable Python when needed.

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
uv build --no-sources
uv tool install dist/pdf_print_converter-*-py3-none-any.whl
pdf-print-converter --help
```

`uv build` creates a wheel and a source archive in `dist/`. The GitHub Actions workflow runs the tests on Ubuntu, builds both distributions, and checks the installed command from the wheel.

For a GitHub release, attach the two files from `dist/`. To publish to PyPI, verify the package name is available to your account and run `uv publish` with your publishing credentials.
