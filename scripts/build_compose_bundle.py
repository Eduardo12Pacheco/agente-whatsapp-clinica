"""Build ``agente-whatsapp-clinica-compose-<version>.zip`` for a release (T22/S79).

The archive is self-contained: the wheel is placed next to the app Dockerfile
and the sidecar sources are copied without ``node_modules`` or tests, so
``docker compose up --build`` works from the extracted directory. ``.env.example``
is rewritten for the bundle layout (``SIDECAR_BUILD_CONTEXT=./sidecar``).
"""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_DIR = ROOT / "packaging" / "compose"
SIDECAR_DIR = ROOT / "sidecar"
SIDECAR_FILES = ("Dockerfile", "package.json", "package-lock.json", "README.md")
BUNDLE_DIR = "agente-whatsapp-clinica-compose"
BUNDLE_ENV_CONTEXT = "SIDECAR_BUILD_CONTEXT=./sidecar"


def _env_example() -> str:
    text = (COMPOSE_DIR / ".env.example").read_text(encoding="utf-8")
    return text.replace("SIDECAR_BUILD_CONTEXT=../../sidecar", BUNDLE_ENV_CONTEXT)


def build_bundle(wheel: Path, out: Path) -> Path:
    """Write the Compose release zip and return its path."""
    if not wheel.is_file():
        raise FileNotFoundError(f"wheel not found: {wheel}")
    out.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(COMPOSE_DIR / "docker-compose.yml", f"{BUNDLE_DIR}/docker-compose.yml")
        archive.write(COMPOSE_DIR / "compose-init.sh", f"{BUNDLE_DIR}/compose-init.sh")
        archive.write(COMPOSE_DIR / "app" / "Dockerfile", f"{BUNDLE_DIR}/app/Dockerfile")
        archive.write(wheel, f"{BUNDLE_DIR}/app/{wheel.name}")
        for name in SIDECAR_FILES:
            archive.write(SIDECAR_DIR / name, f"{BUNDLE_DIR}/sidecar/{name}")
        for path in sorted((SIDECAR_DIR / "src").rglob("*")):
            if path.is_file():
                archive.write(
                    path,
                    f"{BUNDLE_DIR}/sidecar/src/{path.relative_to(SIDECAR_DIR / 'src')}",
                )
        archive.writestr(f"{BUNDLE_DIR}/.env.example", _env_example())
        archive.write(COMPOSE_DIR / "README.txt", f"{BUNDLE_DIR}/README.txt")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True, help="Built project wheel.")
    parser.add_argument("--out", type=Path, required=True, help="Destination zip path.")
    args = parser.parse_args()
    print(build_bundle(args.wheel, args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
