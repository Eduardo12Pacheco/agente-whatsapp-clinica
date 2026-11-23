"""GitHub Actions workflows: pinned actions, jobs, permissions (T22, S80/D31)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"
RELEASE = WORKFLOWS / "release.yml"

EXACT_TAG = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?@v\d+\.\d+\.\d+$")
ALLOWED_ACTIONS = {
    "actions/checkout@v7.0.1",
    "actions/setup-python@v7.1.0",
    "actions/setup-node@v7.1.0",
    "astral-sh/setup-uv@v10.4.0",
    "pnpm/action-setup@v6.1.1",
    "actions/upload-artifact@v7.0.2",
    "actions/download-artifact@v8.0.2",
    "gitleaks/gitleaks-action@v3.0.0",
    "orhun/git-cliff-action@v4.9.1",
    "docker/setup-buildx-action@v4.4.1",
}


def _load(path: Path) -> dict[str, Any]:
    # PyYAML parses the bare key ``on`` as boolean True (YAML 1.1).
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _triggers(workflow: dict[str, Any]) -> Any:
    return workflow.get("on", workflow.get(True))


def _walk_uses(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "uses" and isinstance(item, str):
                found.append(item)
            found.extend(_walk_uses(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_walk_uses(item))
    return found


def test_both_workflows_parse_and_have_pinned_actions() -> None:
    for path in (CI, RELEASE):
        workflow = _load(path)
        assert isinstance(workflow, dict)
        assert _triggers(workflow) is not None
        uses = _walk_uses(workflow)
        assert uses, f"{path} has no actions"
        for action in uses:
            assert EXACT_TAG.match(action), f"{action} is not an exact version tag"
            assert action in ALLOWED_ACTIONS, f"{action} is not in the D31 pin list"


def test_permissions_are_read_only_except_the_release_job() -> None:
    for path in (CI, RELEASE):
        workflow = _load(path)
        assert workflow["permissions"] == {"contents": "read"}
        for job_id, job in workflow["jobs"].items():
            permissions = job.get("permissions", {})
            if permissions.get("contents") == "write":
                assert path == RELEASE
                assert job_id == "release"


def test_ci_jobs_cover_the_quality_gates() -> None:
    workflow = _load(CI)
    jobs = workflow["jobs"]
    required = {
        "python-lint",
        "python-tests",
        "sidecar",
        "ui",
        "e2e",
        "docker",
        "security",
        "eval-gate",
        "package-smoke",
    }
    assert required <= set(jobs)

    matrix = jobs["python-tests"]["strategy"]["matrix"]
    entries = matrix["include"] if "include" in matrix else [{"os": os} for os in matrix["os"]]
    operating_systems = {entry["os"] for entry in entries}
    assert {"ubuntu-latest", "windows-latest", "macos-latest"} <= operating_systems

    security = str(jobs["security"])
    assert "pnpm --dir ui audit --prod --audit-level high" in security
    assert "npm --prefix sidecar audit --omit=dev --audit-level=critical" in security

    e2e = str(jobs["e2e"])
    assert "playwright install --with-deps chromium" in e2e
    assert "pnpm --dir ui e2e" in e2e

    docker = str(jobs["docker"])
    assert "packaging/compose/docker-compose.yml config" in docker
    assert "pytest -m docker" in docker

    eval_gate = str(jobs["eval-gate"])
    assert "clinic-wa eval --model fake --gate" in eval_gate

    package_smoke = str(jobs["package-smoke"])
    assert "smoke_bundle.py" in package_smoke


def test_release_workflow_builds_and_publishes_every_asset() -> None:
    workflow = _load(RELEASE)
    triggers = _triggers(workflow)
    assert "v*" in str(triggers)
    jobs = workflow["jobs"]
    assert {
        "verify",
        "build-ui",
        "build-wheel",
        "build-binaries",
        "installer-smoke",
        "compose-bundle",
        "release",
    } <= set(jobs)

    binaries = jobs["build-binaries"]
    matrix = str(binaries["strategy"]["matrix"])
    for target in ("linux-x64", "macos-arm64", "windows-x64"):
        assert target in matrix

    release = jobs["release"]
    text = str(release)
    assert release["needs"]
    assert "gh release create" in text
    assert "SHA256SUMS" in text
    assert "install.sh" in text
    assert "install.ps1" in text
    assert "git-cliff-action@v4.9.1" in text
    assert "compose-bundle" in str(release["needs"])
    assert "installer-smoke" in str(release["needs"])


def test_workflows_do_not_force_history_or_run_untrusted_code() -> None:
    for path in (CI, RELEASE):
        text = path.read_text(encoding="utf-8")
        assert "--force" not in text
        assert "pull_request_target" not in text
        assert "git push" not in text


@pytest.mark.parametrize("path", [CI, RELEASE])
def test_workflow_has_concurrency(path: Path) -> None:
    workflow = _load(path)
    assert "concurrency" in workflow
    assert workflow["concurrency"]["group"]
