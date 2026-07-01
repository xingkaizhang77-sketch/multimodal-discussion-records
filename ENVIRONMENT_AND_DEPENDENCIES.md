# Environment And Dependencies

## Required

- Python 3.9 or newer.
- No required third-party Python packages for the core text workflow.

Core commands such as `doctor`, `inventory`, `extract` for text/Markdown/LaTeX,
`semantic-distill`, `prepare-note`, `handoff`, and the quality gates use the
Python standard library.

## Optional Python Packages

Install optional packages when the input set needs richer extraction:

```bash
python3 -m pip install -r requirements-optional.txt
```

Optional packages:

- `pypdf`: PDF text extraction fallback.
- `Pillow`: image metadata probing.
- `faster-whisper`: local ASR for audio/video when explicitly enabled.

## Optional System Tools

The CLI detects these tools in `doctor`:

- `pdftotext`, `pdfinfo`: PDF extraction and metadata via Poppler.
- `ffmpeg`, `ffprobe`: audio/video probing and conversion.
- `tesseract`: local OCR when enabled.
- `latexmk`, `xelatex`, `pdflatex`: final PDF rendering.
- `kpsewhich`: TeX package detection.

For formal diagrams, the TeX installation should include:

- `tikz-feynman`
- `feynmp-auto`

## Remote Services

Remote ASR, OCR, and VLM services are off by default. The bundled scripts are
local-first and do not call remote services unless the user explicitly requests
an external workflow outside this package.

## Runtime Outputs

Generated work should normally stay outside the skill directory, for example:

```text
discussion_work/<slug>/
```

The repository `.gitignore` excludes common generated output directories and
rendered build products.
