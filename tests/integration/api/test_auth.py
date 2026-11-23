"""Authentication, session and login rate-limit tests (S55/D24)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


async def test_health_and_ready_are_public(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        health = await client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        ready = await client.get("/api/v1/ready")
        assert ready.status_code == 200
        payload = ready.json()
        assert payload["ready"] is True
        assert payload["checks"]["db"] is True
        assert payload["checks"]["model"] is True


async def test_login_me_logout(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        login = await client.post(
            "/api/v1/auth/login", json={"username": "admin", "password": "clinic-test-123"}
        )
        assert login.status_code == 200
        body = login.json()
        assert body["user"]["username"] == "admin"
        assert body["user"]["role"] == "admin"
        assert body["csrf_token"]
        set_cookie = login.headers.get("set-cookie", "")
        assert "clinic_session=" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=strict" in set_cookie
        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["user"]["role"] == "admin"
        csrf = me.json()["csrf_token"]
        client.headers["X-CSRF-Token"] = csrf
        logout = await client.post("/api/v1/auth/logout")
        assert logout.status_code == 204
        after = await client.get("/api/v1/auth/me")
        assert after.status_code == 401
        assert after.json()["error"]["code"] == "unauthenticated"


async def test_demo_clock_advance_does_not_expire_operator_sessions(api_env: ApiEnv) -> None:
    """Auth sessions use wall time; a demo-clock jump must not log operators out."""
    async with api_env.client() as client:
        await api_env.login(client, "admin")
        api_env.clock.advance(timedelta(hours=24))
        me = await client.get("/api/v1/auth/me")
        assert me.status_code == 200, me.text
        assert me.json()["user"]["role"] == "admin"


async def test_wrong_password_and_rate_limit(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        for attempt in range(5):
            response = await client.post(
                "/api/v1/auth/login",
                json={"username": "admin", "password": "wrong-password"},
            )
            assert response.status_code == 401, attempt
            assert response.json()["error"]["code"] == "invalid_credentials"
        limited = await client.post(
            "/api/v1/auth/login", json={"username": "admin", "password": "wrong-password"}
        )
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "rate_limited"
        assert int(limited.headers["retry-after"]) >= 1


async def test_missing_and_wrong_csrf(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "admin")
        csrf = client.headers.pop("X-CSRF-Token")
        missing = await client.post("/api/v1/conversations/does-not-exist/read")
        assert missing.status_code == 403
        assert missing.json()["error"]["code"] == "csrf_failed"
        client.headers["X-CSRF-Token"] = "wrong"
        wrong = await client.post("/api/v1/conversations/does-not-exist/read")
        assert wrong.status_code == 403
        client.headers["X-CSRF-Token"] = csrf


async def test_origin_mismatch(api_env: ApiEnv) -> None:
    async with api_env.client() as client:
        await api_env.login(client, "admin")
        response = await client.post(
            "/api/v1/conversations/does-not-exist/read",
            headers={"Origin": "http://evil.example"},
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "origin_mismatch"


async def test_csrf_required_on_every_unsafe_route(api_env: ApiEnv) -> None:
    schema = api_env.app.openapi()
    async with api_env.client() as client:
        await api_env.login(client, "admin")
        cookie = client.cookies.get("clinic_csrf")
        assert cookie
        client.headers.pop("X-CSRF-Token", None)
        checked = 0
        hmac_paths = {
            "/api/v1/channels/webjs/inbound",
            "/api/v1/channels/webjs/status-events",
        }
        for path, operations in schema["paths"].items():
            if path.startswith("/api/v1/auth/login") or path in hmac_paths:
                continue
            for method in operations:
                if method.upper() not in {"POST", "PUT", "PATCH", "DELETE"}:
                    continue
                concrete = path
                for placeholder in (
                    "conversation_id",
                    "approval_id",
                    "patient_id",
                    "run_id",
                    "user_id",
                    "report_id",
                    "appointment_id",
                ):
                    concrete = concrete.replace("{" + placeholder + "}", "x")
                response = await client.request(method.upper(), concrete, json={})
                assert response.status_code == 403, (
                    f"{method.upper()} {concrete} accepted a request without CSRF: "
                    f"{response.status_code} {response.text}"
                )
                assert response.json()["error"]["code"] == "csrf_failed"
                checked += 1
        assert checked >= 20
