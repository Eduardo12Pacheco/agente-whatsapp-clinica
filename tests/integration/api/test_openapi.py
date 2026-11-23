"""Committed OpenAPI drift test and export command (D24/S55)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from clinic_whatsapp_agent.adapters.api.app import create_app
from clinic_whatsapp_agent.adapters.cli.export import export_app, render_openapi
from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration

_DOC = Path("docs/openapi.json")


def _read_committed() -> dict[str, object]:
    assert _DOC.is_file(), "run `clinic-wa export openapi` before committing"
    return json.loads(_DOC.read_text(encoding="utf-8"))


async def test_openapi_matches_committed_document(api_env: ApiEnv) -> None:
    live = await _async_openapi(api_env)
    assert _read_committed() == live


async def _async_openapi(api_env: ApiEnv) -> dict[str, object]:
    async with api_env.client() as client:
        response = await client.get("/api/v1/openapi.json")
        assert response.status_code == 200
        return response.json()


async def test_schema_only_app_has_same_paths() -> None:
    app = create_app(None)
    schema = app.openapi()
    paths = schema["paths"]
    for path in (
        "/api/v1/health",
        "/api/v1/auth/login",
        "/api/v1/conversations",
        "/api/v1/channels/simulator/messages",
        "/api/v1/approvals",
        "/api/v1/patients",
        "/api/v1/agenda",
        "/api/v1/audit",
        "/api/v1/traces",
        "/api/v1/eval/scenarios",
        "/api/v1/settings",
        "/api/v1/knowledge/search",
        "/api/v1/reminders",
        "/api/v1/users",
        "/api/v1/clock",
        "/api/v1/policy",
        "/api/v1/events",
    ):
        assert path in paths, path


def test_export_openapi_check(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"
    runner = CliRunner()
    written = runner.invoke(export_app, ["openapi", "--path", str(target)])
    assert written.exit_code == 0, written.output
    checked = runner.invoke(export_app, ["openapi", "--path", str(target), "--check"])
    assert checked.exit_code == 0, checked.output
    target.write_text("{}", encoding="utf-8")
    broken = runner.invoke(export_app, ["openapi", "--path", str(target), "--check"])
    assert broken.exit_code == 1
    assert json.loads(render_openapi())["openapi"].startswith("3.")
