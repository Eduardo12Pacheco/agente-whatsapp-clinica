#!/usr/bin/env python3
"""Generate the three committed sample PDFs from the Markdown sources (D18).

Usage:
    python scripts/build_sample_pdfs.py            # write the bundled PDFs
    python scripts/build_sample_pdfs.py --out DIR  # write to another directory
    python scripts/build_sample_pdfs.py --check    # fail if regeneration differs

The output is deterministic (``reportlab`` ``invariant=1`` plus the built-in
Helvetica font that covers Spanish accents), so running the command twice and
comparing bytes proves the committed files are reproducible.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DATA = ROOT / "src" / "clinic_whatsapp_agent" / "sample_data"
SOURCES = {
    "lista-de-precios": SAMPLE_DATA / "pdf_src" / "lista-de-precios.md",
    "guia-de-seguros": SAMPLE_DATA / "pdf_src" / "guia-de-seguros.md",
    "cuidados-post-extraccion": SAMPLE_DATA / "pdf_src" / "cuidados-post-extraccion.md",
}

_PAGE_WIDTH, _PAGE_HEIGHT = letter
_MARGIN = 72
_LINE_WIDTH = 88
_LEADING = 15
_PAGE_BOTTOM = 72


def _plain_lines(markdown: str) -> list[str]:
    lines: list[str] = []
    for raw in markdown.splitlines():
        stripped = raw.strip()
        if stripped.startswith("|"):
            stripped = " | ".join(part.strip() for part in stripped.strip("|").split("|"))
            if set(stripped.replace("|", "").replace("-", "").strip()) == set():
                continue
        stripped = stripped.lstrip("#").strip()
        stripped = stripped.replace("**", "").replace("`", "")
        wrapped = textwrap.wrap(stripped, width=_LINE_WIDTH) if stripped else [""]
        lines.extend(wrapped)
    return lines


def render_pdf(source: Path, target: Path) -> None:
    """Render one Markdown source to a deterministic letter-size PDF."""
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = _plain_lines(source.read_text(encoding="utf-8"))
    document = canvas.Canvas(str(target), pagesize=letter, invariant=1)
    document.setTitle(source.stem.replace("-", " ").title())
    document.setAuthor("Clinica Dental Ceibo")
    document.setSubject("Documento de demostracion con datos sinteticos")
    document.setCreator("clinic-wa sample data builder")
    y = _PAGE_HEIGHT - _MARGIN
    for index, line in enumerate(lines):
        if y <= _PAGE_BOTTOM:
            document.showPage()
            y = _PAGE_HEIGHT - _MARGIN
        font = "Helvetica-Bold" if index == 0 and line else "Helvetica"
        document.setFont(font, 11 if font == "Helvetica-Bold" else 10)
        document.drawString(_MARGIN, y, line)
        y -= _LEADING
    document.save()


def build_all(out_dir: Path) -> list[Path]:
    """Build every sample PDF into ``out_dir`` and return the written paths."""
    written: list[Path] = []
    for name, source in SOURCES.items():
        target = out_dir / f"{name}.pdf"
        render_pdf(source, target)
        written.append(target)
    return written


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=SAMPLE_DATA / "pdf",
        help="Output directory (default: bundled sample_data/pdf).",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the committed PDFs are byte-identical after regeneration.",
    )
    args = parser.parse_args(argv)
    out_dir: Path = args.out
    if args.check:
        import tempfile  # noqa: PLC0415 - only needed by --check

        with tempfile.TemporaryDirectory() as temporary:
            generated = build_all(Path(temporary))
            failures = 0
            for path in generated:
                committed = SAMPLE_DATA / "pdf" / path.name
                if not committed.exists() or committed.read_bytes() != path.read_bytes():
                    print(f"DIFF {committed.relative_to(ROOT)}", file=sys.stderr)
                    failures += 1
            if failures:
                return 1
        print("PDFs are reproducible")
        return 0
    build_all(out_dir)
    print(f"Wrote {len(SOURCES)} PDFs to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
