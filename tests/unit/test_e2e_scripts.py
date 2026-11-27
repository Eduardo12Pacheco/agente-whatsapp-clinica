"""Default e2e stays read-only: capture specs are opt-in (T26)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_PACKAGE = ROOT / "ui" / "package.json"
E2E_DIR = ROOT / "ui" / "e2e"
MAKEFILE = ROOT / "Makefile"


def _ui_scripts() -> dict[str, str]:
    data = json.loads(UI_PACKAGE.read_text(encoding="utf-8"))
    return dict(data["scripts"])


def test_default_e2e_run_excludes_capture_specs() -> None:
    """The default suite must not overwrite tracked files under docs/assets."""
    script = _ui_scripts()["e2e"]
    assert "--grep-invert @capture" in script


def test_capture_specs_have_an_explicit_script() -> None:
    script = _ui_scripts().get("capture", "")
    assert "@capture" in script
    assert "--grep-invert" not in script


def test_only_the_capture_spec_is_tagged_capture() -> None:
    tagged = {
        path.name
        for path in E2E_DIR.glob("*.spec.ts")
        if "@capture" in path.read_text(encoding="utf-8")
    }
    assert tagged == {"capture.spec.ts"}


def test_media_target_uses_the_explicit_capture_script() -> None:
    makefile = MAKEFILE.read_text(encoding="utf-8")
    media = makefile.split("\nmedia:\n", 1)[1].split("\n\n", 1)[0]
    assert "pnpm --dir ui capture" in media
    assert "--grep @capture" not in media
