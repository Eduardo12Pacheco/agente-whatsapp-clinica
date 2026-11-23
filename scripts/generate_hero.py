#!/usr/bin/env python3
"""Generate the project-native hero SVGs used by the READMEs (D32/S81).

The illustration is deliberately drawn with primitives only: a phone frame with
three chat bubbles, a shield with a check (the policy gate) and a five-node
conversation graph. No external fonts, images or URLs are referenced, so the
file renders identically offline in light and dark themes.
"""

# ruff: noqa: E501, RUF001 - long SVG primitive lines and typographic dashes are intentional.

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "assets"

THEMES = {
    "light": {
        "bg": "#F7F8FA",
        "surface": "#FFFFFF",
        "surface_2": "#F1F3F6",
        "border": "#E3E6EB",
        "text": "#14181F",
        "muted": "#5B6472",
        "subtle": "#64707F",
        "accent": "#0F766E",
        "accent_fg": "#FFFFFF",
        "accent_soft": "#E6F4F2",
        "success": "#15803D",
    },
    "dark": {
        "bg": "#0E1116",
        "surface": "#151A21",
        "surface_2": "#1B212A",
        "border": "#262D38",
        "text": "#E8EBF0",
        "muted": "#97A1B0",
        "subtle": "#8A94A5",
        "accent": "#2DD4BF",
        "accent_fg": "#04201D",
        "accent_soft": "#0F2E2B",
        "success": "#4ADE80",
    },
}

_FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"


def render_hero(theme: str) -> str:
    """Return one theme's SVG as a deterministic string."""
    colors = THEMES[theme]
    c = colors
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="320" viewBox="0 0 1280 320" role="img" aria-labelledby="hero-title-{theme}">
  <title id="hero-title-{theme}">Ceibo Dental — Recepción WhatsApp con controles verificables</title>
  <rect width="1280" height="320" fill="{c["bg"]}"/>
  <rect x="0" y="0" width="1280" height="4" fill="{c["accent"]}"/>

  <g transform="translate(64 64)">
    <path d="M32 56V24" stroke="{c["accent"]}" stroke-width="4" stroke-linecap="round" fill="none"/>
    <ellipse cx="19" cy="26" rx="8" ry="19" transform="rotate(-35 19 26)" fill="{c["accent"]}"/>
    <ellipse cx="32" cy="19" rx="8" ry="19" fill="{c["accent"]}"/>
    <ellipse cx="45" cy="26" rx="8" ry="19" transform="rotate(35 45 26)" fill="{c["accent"]}"/>
  </g>
  <text x="148" y="104" font-family="{_FONT}" font-size="32" font-weight="650" fill="{c["text"]}">Ceibo Dental</text>
  <text x="148" y="136" font-family="{_FONT}" font-size="18" fill="{c["muted"]}">Recepción WhatsApp para pacientes</text>
  <text x="64" y="190" font-family="{_FONT}" font-size="15" fill="{c["subtle"]}">LangGraph · RAG local · Políticas como código</text>

  <g font-family="{_FONT}" font-size="13" font-weight="600">
    <rect x="64" y="216" width="176" height="30" rx="999" fill="{c["accent_soft"]}"/>
    <text x="152" y="236" text-anchor="middle" fill="{c["accent"]}">Aprobaciones humanas</text>
    <rect x="252" y="216" width="176" height="30" rx="999" fill="{c["surface"]}" stroke="{c["border"]}"/>
    <text x="340" y="236" text-anchor="middle" fill="{c["muted"]}">Auditoría encadenada</text>
    <rect x="440" y="216" width="142" height="30" rx="999" fill="{c["surface"]}" stroke="{c["border"]}"/>
    <text x="511" y="236" text-anchor="middle" fill="{c["muted"]}">Datos P0–P4</text>
  </g>

  <g stroke="{c["border"]}" stroke-width="2" fill="none">
    <path d="M660 188 L720 126 L780 188 L840 126 L900 188"/>
    <path d="M660 188 L780 188 M720 126 L840 126"/>
  </g>
  <g>
    <circle cx="660" cy="188" r="10" fill="{c["surface"]}" stroke="{c["accent"]}" stroke-width="3"/>
    <circle cx="720" cy="126" r="10" fill="{c["surface"]}" stroke="{c["accent"]}" stroke-width="3"/>
    <circle cx="780" cy="188" r="10" fill="{c["surface"]}" stroke="{c["accent"]}" stroke-width="3"/>
    <circle cx="840" cy="126" r="10" fill="{c["surface"]}" stroke="{c["accent"]}" stroke-width="3"/>
    <circle cx="900" cy="188" r="10" fill="{c["accent"]}"/>
  </g>
  <text x="660" y="90" font-family="{_FONT}" font-size="13" fill="{c["subtle"]}">grafo de conversación</text>

  <g transform="translate(932 216)">
    <path d="M35 0 70 13v24c0 22-15 36-35 43-20-7-35-21-35-43V13z" fill="{c["accent_soft"]}" stroke="{c["accent"]}" stroke-width="3"/>
    <path d="m21 38 10 11 20-23" fill="none" stroke="{c["accent"]}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="35" y="86" text-anchor="middle" font-family="{_FONT}" font-size="12" fill="{c["subtle"]}">policy gate</text>
  </g>

  <g>
    <rect x="1032" y="26" width="198" height="268" rx="24" fill="{c["surface"]}" stroke="{c["border"]}" stroke-width="2"/>
    <rect x="1048" y="42" width="166" height="36" rx="10" fill="{c["surface_2"]}"/>
    <circle cx="1068" cy="60" r="8" fill="{c["accent"]}"/>
    <text x="1084" y="65" font-family="{_FONT}" font-size="12" font-weight="600" fill="{c["text"]}">Ceibo Dental</text>
    <circle cx="1198" cy="60" r="6" fill="{c["success"]}"/>

    <rect x="1048" y="98" width="112" height="34" rx="10" fill="{c["surface_2"]}"/>
    <text x="1060" y="119" font-family="{_FONT}" font-size="11" fill="{c["muted"]}">Hola, ¿precios?</text>
    <rect x="1126" y="146" width="88" height="32" rx="10" fill="{c["accent_soft"]}"/>
    <text x="1136" y="166" font-family="{_FONT}" font-size="11" fill="{c["accent"]}">Limpieza · $40</text>
    <rect x="1048" y="192" width="126" height="44" rx="10" fill="{c["surface_2"]}"/>
    <text x="1060" y="211" font-family="{_FONT}" font-size="11" fill="{c["muted"]}">¿Agenda el martes</text>
    <text x="1060" y="226" font-family="{_FONT}" font-size="11" fill="{c["muted"]}">a las 10:00?</text>

    <rect x="1048" y="252" width="166" height="30" rx="999" fill="{c["accent"]}"/>
    <text x="1131" y="271" text-anchor="middle" font-family="{_FONT}" font-size="11" font-weight="600" fill="{c["accent_fg"]}">Verificado · P0002</text>
  </g>
</svg>
"""


def write_assets() -> list[Path]:
    """Write both hero SVGs and return their paths."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for theme in THEMES:
        path = OUTPUT / f"hero-{theme}.svg"
        path.write_text(render_hero(theme), encoding="utf-8")
        written.append(path)
    return written


def check_assets() -> bool:
    """Return whether both committed SVGs equal the generated output."""
    return all(
        (OUTPUT / f"hero-{theme}.svg").exists()
        and (OUTPUT / f"hero-{theme}.svg").read_text(encoding="utf-8") == render_hero(theme)
        for theme in THEMES
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail when the SVGs drifted.")
    args = parser.parse_args(argv)
    if args.check:
        if check_assets():
            sys.stdout.write("hero SVGs are up to date\n")
            return 0
        sys.stderr.write("hero SVGs are stale; run scripts/generate_hero.py\n")
        return 1
    for path in write_assets():
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
