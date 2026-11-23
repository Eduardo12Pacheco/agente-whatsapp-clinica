"""Generate the project-native SVG assets committed to the UI (T16/D29).

The logo mark is three lanceolate leaflets rotated about a common base point on
a 32x32 viewBox and painted with ``currentColor`` so the accent token drives it.
"""

from __future__ import annotations

from pathlib import Path

LOGO_MARK = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" fill="currentColor"
  role="img" aria-hidden="true">
  <path d="M16 28V12" stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none" />
  <ellipse cx="9.5" cy="13" rx="4" ry="9.5" transform="rotate(-35 9.5 13)" />
  <ellipse cx="16" cy="9.5" rx="4" ry="9.5" />
  <ellipse cx="22.5" cy="13" rx="4" ry="9.5" transform="rotate(35 22.5 13)" />
</svg>
"""


def repo_root() -> Path:
    """Repository root from this script's location."""
    return Path(__file__).resolve().parents[1]


def write_assets(root: Path | None = None) -> list[Path]:
    """Write every generated asset and return the written paths."""
    base = root or repo_root()
    assets = base / "ui" / "src" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    logo = assets / "logo-mark.svg"
    logo.write_text(LOGO_MARK, encoding="utf-8")
    return [logo]


def main() -> None:
    """Write the assets and report their paths."""
    for path in write_assets():
        print(path)


if __name__ == "__main__":
    main()
