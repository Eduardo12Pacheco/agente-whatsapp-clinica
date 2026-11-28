#!/usr/bin/env python3
"""Generate ``docs/THIRD_PARTY.md`` from the lockfiles and the asset inventory (S82).

Python versions come from ``uv.lock`` and licenses from the installed distribution
metadata; the UI list comes from ``pnpm licenses list --prod --json`` and the
sidecar list from its committed ``package-lock.json`` (production tree only, which
keeps the check offline and deterministic). Models, fonts and generated media are
declared explicitly with their source, license and checksum.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "THIRD_PARTY.md"

# Packages that are optional, platform-specific or only present in the build or
# voice dependency groups, and therefore absent from the dev-only environment that
# regenerates this document; their licenses come from the upstream projects.
FALLBACK_LICENSES: dict[str, str] = {
    "altgraph": "MIT",
    "av": "BSD-3-Clause (FFmpeg inside is LGPL/GPL)",
    "colorama": "BSD-3-Clause",
    "ctranslate2": "MIT",
    "faster-whisper": "MIT",
    "flatbuffers": "Apache-2.0",
    "fsspec": "BSD-3-Clause",
    "hf-xet": "Apache-2.0",
    "httpx2-jsfetch": "MIT",
    "huggingface-hub": "Apache-2.0",
    "jiter": "MIT",
    "langchain-openai": "MIT",
    "macholib": "MIT",
    "numpy": "BSD-3-Clause",
    "onnxruntime": "MIT",
    "openai": "Apache-2.0",
    "pefile": "MIT",
    "protobuf": "BSD-3-Clause",
    "pyinstaller-hooks-contrib": "Apache-2.0",
    "pywin32-ctypes": "BSD-3-Clause",
    "regex": "Apache-2.0 AND CNRI-Python",
    "setuptools": "MIT",
    "tiktoken": "MIT",
    "tokenizers": "Apache-2.0",
    "tqdm": "MPL-2.0 AND MIT",
    "tzdata": "Apache-2.0",
}

LICENSE_OVERRIDES: dict[str, str] = {
    "clinic-whatsapp-agent": "MIT",
    "pyinstaller": "GPL-2.0-or-later WITH Bootloader-exception",
    # The wheel ships a full MIT licence text in ``License``; keep the short
    # identifier so the document is identical with and without that metadata.
    "tiktoken": "MIT",
}

CLASSIFIER_LICENSES: dict[str, str] = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: BSD License": "BSD",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: GNU General Public License v2 (GPLv2)": "GPL-2.0-or-later",
    "License :: OSI Approved :: GNU General Public License v3 (GPLv3)": "GPL-3.0-or-later",
    "License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-or-later",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
}

SIDECAR_LICENSE_FALLBACK = {
    "async": "MIT",
    "fluent-ffmpeg": "MIT",
}

UI_LICENSE_SKIP = "pnpm/Node no disponible"


def _cell(value: object) -> str:
    text = str(value).replace("|", "\\|").replace("\n", " ")
    return re.sub(r"\s+", " ", text).strip()


def _table(headers: tuple[str, ...], rows: list[tuple[object, ...]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    lines.extend("| " + " | ".join(_cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def _python_license(name: str) -> str:
    if name in LICENSE_OVERRIDES:
        return LICENSE_OVERRIDES[name]
    try:
        package = metadata.metadata(name)
    except metadata.PackageNotFoundError:
        return FALLBACK_LICENSES.get(name, "—")
    expression = package.get("License-Expression")
    if expression:
        return expression
    for classifier in package.get_all("Classifier") or []:
        if classifier in CLASSIFIER_LICENSES:
            return CLASSIFIER_LICENSES[classifier]
    declared = re.sub(r"\s+", " ", (package.get("License") or "")).strip()
    if declared and declared.upper() not in {"UNKNOWN", "NONE"}:
        return declared[:100]
    return FALLBACK_LICENSES.get(name, "—")


def _python_rows() -> list[tuple[object, ...]]:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    rows: dict[str, tuple[object, ...]] = {}
    for package in lock["package"]:
        name = str(package["name"])
        rows[name] = (name, str(package["version"]), _python_license(name))
    return [rows[name] for name in sorted(rows)]


def _ui_rows() -> list[tuple[object, ...]] | None:
    if not (ROOT / "ui" / "node_modules").is_dir():
        return None
    pnpm = shutil.which("pnpm")
    if pnpm is None:
        return None
    try:
        completed = subprocess.run(  # noqa: S603 - fixed tool and argument list
            [pnpm, "--dir", "ui", "licenses", "list", "--prod", "--json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    payload: dict[str, list[dict[str, Any]]] = json.loads(completed.stdout)
    rows: list[tuple[object, ...]] = []
    for license_name, packages in payload.items():
        for package in packages:
            versions = ", ".join(str(version) for version in package.get("versions", []))
            licence = package.get("license") or license_name
            rows.append((package.get("name", "?"), versions, licence))
    return sorted(rows, key=lambda row: str(row[0]).casefold())


def _sidecar_rows() -> list[tuple[object, ...]]:
    payload = json.loads((ROOT / "sidecar" / "package-lock.json").read_text(encoding="utf-8"))
    rows: list[tuple[object, ...]] = []
    for path, package in payload.get("packages", {}).items():
        if not path.startswith("node_modules/") or package.get("dev") or not package.get("version"):
            continue
        parts = path.removeprefix("node_modules/").split("node_modules/")
        display = " > ".join(parts)
        name = parts[-1]
        license_name = (
            package.get("license")
            or SIDECAR_LICENSE_FALLBACK.get(name)
            or SIDECAR_LICENSE_FALLBACK.get(display)
            or "—"
        )
        rows.append((display, str(package["version"]), license_name))
    return sorted(rows, key=lambda row: str(row[0]).casefold())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _asset_rows() -> list[tuple[object, ...]]:
    rows: list[tuple[object, ...]] = []
    assets = ROOT / "docs" / "assets"
    for relative in ("hero-light.svg", "hero-dark.svg", "demo.gif"):
        path = assets / relative
        rows.append(
            (
                f"`docs/assets/{relative}`",
                "asset propio (generado)",
                "MIT",
                _sha256(path) if path.exists() else "no generado",
            )
        )
    for path in sorted((assets / "screenshots").glob("*.png")):
        rows.append(
            (
                f"`docs/assets/screenshots/{path.name}`",
                "captura Playwright",
                "MIT",
                _sha256(path),
            )
        )
    for path in sorted((ROOT / "src/clinic_whatsapp_agent/sample_data/pdf").glob("*.pdf")):
        rows.append(
            (
                f"`sample_data/pdf/{path.name}`",
                "PDF sintético generado",
                "MIT",
                _sha256(path),
            )
        )
    return rows


def render_third_party() -> str:
    """Render the complete notices document."""
    ui_rows = _ui_rows() or [("—", "—", UI_LICENSE_SKIP)]
    lines = [
        "# Third-party notices",
        "",
        "Generado por `scripts/generate_third_party.py`; no editar a mano. El código propio",
        "es MIT (ver `LICENSE`). Este documento se produce sin red: las versiones de Python",
        "salen de `uv.lock`, las de la UI de `pnpm licenses list --prod` y las del sidecar de",
        "`sidecar/package-lock.json` (solo el árbol de producción).",
        "",
        "> Clínica ficticia con datos sintéticos — demostración de portafolio.",
        "",
        "## Componentes con licencias especiales",
        "",
        "- **PyInstaller** (`6.22.3`) usa GPLv2-or-later con la *bootloader exception*: los",
        "  binarios resultantes pueden distribuirse con la licencia del proyecto (MIT). Solo",
        "  interviene en la construcción de los bundles; no se importa en tiempo de ejecución.",
        "- **FFmpeg**, empaquetado dentro de `av`/`faster-whisper` en la extra opcional `[voice]`,",
        "  puede incluir componentes LGPL/GPL. La extra `[voice]` no forma parte de los bundles",
        "  PyInstaller; se instala aparte y su licencia queda sujeta a la distribución de FFmpeg.",
        "- **Chromium** (Puppeteer o el paquete del sistema dentro del sidecar Docker) es",
        "  BSD-3-Clause junto con licencias de terceros. No se empaqueta en el wheel ni en los",
        "  bundles; solo lo usa el canal no oficial `webjs` cuando se activa.",
        "",
        "## Dependencias Python (runtime, extras y tooling)",
        "",
        _table(("Paquete", "Versión", "Licencia"), _python_rows()),
        "",
        "## Dependencias JavaScript de la consola (producción)",
        "",
        _table(("Paquete", "Versión", "Licencia"), ui_rows),
        "",
        "## Dependencias JavaScript del sidecar (producción)",
        "",
        _table(("Paquete", "Versión", "Licencia"), _sidecar_rows()),
        "",
        "## Modelos, fuentes y medios generados",
        "",
        _table(
            ("Recurso", "Versión / revisión", "Licencia", "SHA-256 / digest"),
            [
                (
                    "`qwen2.5:7b-instruct` (Ollama)",
                    "tag `7b-instruct` (4 683 073 952 B)",
                    "Apache-2.0",
                    "`845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`",
                ),
                (
                    "`bge-m3` (Ollama)",
                    "tag `latest` (1 157 671 200 B)",
                    "MIT",
                    "`7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab`",
                ),
                (
                    "`Systran/faster-whisper-small`",
                    "revisión `536b0662742c02347bc0e980a01041f333bce120`",
                    "MIT",
                    "`3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671`",
                ),
                ("Inter Variable (`@fontsource-variable/inter`)", "5.3.0", "OFL-1.1", "—"),
                ("JetBrains Mono (`@fontsource/jetbrains-mono`)", "5.3.0", "OFL-1.1", "—"),
                (
                    "Chromium (Puppeteer 24.38.0 o sistema)",
                    "según distribución",
                    "BSD-3-Clause",
                    "—",
                ),
                (
                    "PyInstaller bootloader",
                    "6.22.3",
                    "GPL-2.0-or-later WITH Bootloader-exception",
                    "—",
                ),
                ("FFmpeg (dentro de `av`)", "av 15.1.0", "LGPL/GPL según build", "—"),
            ],
        ),
        "",
        "Orígenes: modelos de `https://ollama.com/library/qwen2.5` y `https://ollama.com/library/bge-m3`;",
        "Whisper de `https://huggingface.co/Systran/faster-whisper-small`; fuentes de npm",
        "(`@fontsource-variable/inter`, `@fontsource/jetbrains-mono`); Chromium de",
        "`https://www.chromium.org/Home/`; PyInstaller de `https://pyinstaller.org/`; FFmpeg de",
        "`https://ffmpeg.org/`.",
        "",
        "## Medios y datos del repositorio",
        "",
        _table(("Archivo", "Origen", "Licencia", "SHA-256"), _asset_rows()),
        "",
        "Los datos de pacientes, citas y registros clínicos son sintéticos y se generan con",
        "`clinic-wa seed` a partir de la semilla `20261122`; no contienen datos personales reales.",
        "",
    ]
    return "\n".join(lines)


def check(path: Path = OUTPUT) -> bool:
    """Return whether the committed document equals the generated one."""
    if not path.exists():
        return False
    return path.read_text(encoding="utf-8") == render_third_party()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail when the document drifted.")
    parser.add_argument("--out", type=Path, default=OUTPUT, help="Target Markdown file.")
    args = parser.parse_args(argv)
    if args.check and _ui_rows() is None:
        sys.stdout.write("THIRD_PARTY check skipped: ui/node_modules or pnpm is unavailable\n")
        return 0
    if args.check:
        if check(args.out):
            sys.stdout.write("third-party notices are up to date\n")
            return 0
        sys.stderr.write("third-party notices are stale; run scripts/generate_third_party.py\n")
        return 1
    if _ui_rows() is None:
        sys.stderr.write("ui/node_modules or pnpm is required to generate the UI inventory\n")
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_third_party(), encoding="utf-8")
    sys.stdout.write(f"wrote {args.out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
