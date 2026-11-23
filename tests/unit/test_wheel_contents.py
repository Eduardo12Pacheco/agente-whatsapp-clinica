"""Wheel and sdist contents for distribution (T21, S77/A2)."""

from __future__ import annotations

import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC_INDEX = ROOT / "src" / "clinic_whatsapp_agent" / "web" / "static" / "index.html"
MAX_WHEEL_BYTES = 15 * 1024 * 1024


def _prerequisites_missing() -> str | None:
    if shutil.which("uv") is None:
        return "uv is not installed"
    if not STATIC_INDEX.is_file():
        return "built UI is missing (run `pnpm --dir ui build`)"
    return None


def _build(tmp_path: Path) -> tuple[Path, Path]:
    result = subprocess.run(  # noqa: S603
        [  # noqa: S607
            "uv",
            "build",
            "--sdist",
            "--wheel",
            "--out-dir",
            str(tmp_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=240,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    wheel = next(tmp_path.glob("*.whl"))
    sdist = next(tmp_path.glob("*.tar.gz"))
    return wheel, sdist


def test_wheel_ships_ui_data_migrations_and_sidecar_sources(tmp_path: Path) -> None:
    if reason := _prerequisites_missing():
        pytest.skip(reason)

    wheel, _ = _build(tmp_path)
    assert wheel.stat().st_size <= MAX_WHEEL_BYTES

    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())

    required = {
        "clinic_whatsapp_agent/web/static/index.html",
        "clinic_whatsapp_agent/sample_data/kb/horarios-y-sedes.md",
        "clinic_whatsapp_agent/sample_data/facts.yaml",
        "clinic_whatsapp_agent/adapters/persistence/migrations/env.py",
        "clinic_whatsapp_agent/adapters/persistence/migrations/versions/0001_initial.py",
        "clinic_whatsapp_agent/sidecar_src/src/main.js",
        "clinic_whatsapp_agent/sidecar_src/package.json",
        "clinic_whatsapp_agent/sidecar_src/package-lock.json",
    }
    assert required <= names
    assert not any("node_modules" in name for name in names)
    assert not any(name.startswith("sidecar_src/test") for name in names)


def test_sdist_ships_ui_output_and_sidecar_sources(tmp_path: Path) -> None:
    if reason := _prerequisites_missing():
        pytest.skip(reason)

    _, sdist = _build(tmp_path)
    with tarfile.open(sdist) as archive:
        names = set(archive.getnames())
    prefix = next(iter(names)).split("/", 1)[0]

    required = {
        f"{prefix}/src/clinic_whatsapp_agent/web/static/index.html",
        f"{prefix}/sidecar/src/main.js",
        f"{prefix}/sidecar/package.json",
        f"{prefix}/sidecar/package-lock.json",
    }
    assert required <= names
