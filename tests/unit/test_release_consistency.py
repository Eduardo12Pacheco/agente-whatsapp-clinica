"""Version consistency across manifests and the release contract (T22, S80)."""

from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path

import pytest

from clinic_whatsapp_agent import __version__

ROOT = Path(__file__).resolve().parents[2]
CHANGELOG = ROOT / "CHANGELOG.md"
RELEASE = ROOT / ".github" / "workflows" / "release.yml"


def _normalise(version: str) -> str:
    """Map ``0.1.0.dev0`` and ``0.1.0-dev.0`` to the same base version."""
    value = version.strip()
    for suffix in (".dev0", "-dev.0", "-dev0", ".dev.0"):
        if value.endswith(suffix):
            return value[: -len(suffix)]
    return value


def _pyproject_version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _package_version(path: str) -> str:
    return str(json.loads((ROOT / path).read_text(encoding="utf-8"))["version"])


def _top_released_changelog_version() -> str | None:
    for line in CHANGELOG.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^## \[(\d+\.\d+\.\d+)\]", line)
        if match:
            return match.group(1)
        if line.startswith("## [Unreleased]"):
            continue
    return None


def test_all_manifests_share_the_same_base_version() -> None:
    versions = {
        "pyproject": _normalise(_pyproject_version()),
        "__version__": _normalise(__version__),
        "ui/package.json": _normalise(_package_version("ui/package.json")),
        "sidecar/package.json": _normalise(_package_version("sidecar/package.json")),
    }
    assert len(set(versions.values())) == 1, versions


def test_top_released_changelog_entry_matches_when_present() -> None:
    released = _top_released_changelog_version()
    if released is None:
        pytest.skip("CHANGELOG still only has the [Unreleased] section")
    assert released == _normalise(_pyproject_version())


def test_tag_ref_must_match_the_manifest_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_REF_TYPE", "tag")
    monkeypatch.setenv("GITHUB_REF_NAME", "v0.1.0")
    assert _normalise(_pyproject_version()) == _normalise(os.environ["GITHUB_REF_NAME"].lstrip("v"))
    assert _normalise(__version__) == _normalise(os.environ["GITHUB_REF_NAME"].lstrip("v"))


def test_release_workflow_names_the_published_assets() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    for name in (
        "clinic-wa-$VERSION-linux-x64.tar.gz",
        "clinic-wa-$VERSION-macos-arm64.tar.gz",
        "clinic-wa-$VERSION-windows-x64.zip",
        "agente-whatsapp-clinica-compose-",
        "install.sh",
        "install.ps1",
        "SHA256SUMS",
    ):
        assert name in text, name


def test_release_workflow_verifies_the_tag() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    assert "GITHUB_REF_NAME" in text
    assert "pyproject.toml" in text


def test_dependabot_covers_ui_and_compose() -> None:
    dependabot = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert "directory: /ui" in dependabot
    assert "directory: /packaging/compose" in dependabot
