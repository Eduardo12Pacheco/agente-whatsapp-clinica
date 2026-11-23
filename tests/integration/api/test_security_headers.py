"""Security headers are present on API and static responses (D24/D34)."""

from __future__ import annotations

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration

_CSP = "default-src 'self'"


def _assert_headers(response: object) -> None:
    headers = response.headers  # type: ignore[attr-defined]
    assert headers["content-security-policy"].startswith(_CSP)
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"


async def test_headers_on_every_response(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        _assert_headers(await client.get("/api/v1/health"))
        _assert_headers(await client.get("/api/v1/auth/me"))  # 401 still carries them
        _assert_headers(
            await client.post(
                "/api/v1/auth/login",
                json={"username": "recepcion", "password": "clinic-test-123"},
            )
        )
        _assert_headers(await client.get("/"))  # 503 UI-not-built page
        _assert_headers(await client.get("/", headers={"Accept": "application/json"}))
