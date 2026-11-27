"""The 85 % coverage target is enforced by the configuration, not only by CI (T26)."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github" / "workflows" / "ci.yml"


def test_coverage_threshold_is_enforced_in_config_and_ci() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["tool"]["coverage"]["report"]["fail_under"] == 85
    assert "--cov-fail-under=85" in CI.read_text(encoding="utf-8")
