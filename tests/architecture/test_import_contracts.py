"""Architecture tests: the import-linter contracts must hold."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _lint_imports_script() -> Path:
    candidate = Path(sys.executable).with_name("lint-imports")
    if candidate.exists():
        return candidate
    return candidate.with_suffix(".exe")


def test_import_contracts_are_kept() -> None:
    result = subprocess.run(  # noqa: S603 - fixed argv, trusted interpreter
        [sys.executable, str(_lint_imports_script())],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Contracts: 5 kept, 0 broken." in result.stdout
