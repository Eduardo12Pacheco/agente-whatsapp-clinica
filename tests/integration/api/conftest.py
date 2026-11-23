"""Shared fixtures for the REST API integration tests (T13)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from clinic_whatsapp_agent.adapters.api.app import create_app
from clinic_whatsapp_agent.adapters.api.security import hash_password
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber
from clinic_whatsapp_agent.application.dto import User
from clinic_whatsapp_agent.bootstrap import Container, build_container
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id
from tests.support.builders import clinic_now

__all__ = ["ApiEnv", "api_env"]

_PASSWORD = "clinic-test-123"


@dataclass
class ApiEnv:
    """One isolated app, container and fake clock for API tests."""

    container: Container
    clock: FrozenClock
    app: Any
    base_url: str = "http://testserver"

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url=self.base_url,
            timeout=20.0,
        )

    async def login(
        self, client: httpx.AsyncClient, username: str, password: str = _PASSWORD
    ) -> str:
        response = await client.post(
            "/api/v1/auth/login", json={"username": username, "password": password}
        )
        assert response.status_code == 200, response.text
        csrf = response.json()["csrf_token"]
        client.headers["X-CSRF-Token"] = csrf
        return csrf

    async def role_client(self, role: str) -> httpx.AsyncClient:
        client = self.client()
        await self.login(client, role)
        return client

    async def send(
        self,
        text: str | None,
        *,
        phone: str = "+593 99 000 1001",
        scenario_id: str | None = None,
        client_message_id: str | None = None,
        attachment: dict[str, str] | None = None,
        quick_reply: str | None = None,
    ) -> httpx.Response:
        async with self.client() as client:
            await self.login(client, "recepcion")
            return await client.post(
                "/api/v1/channels/simulator/messages",
                json={
                    "phone": phone,
                    "name": "Paciente de prueba",
                    "text": text,
                    "attachment": attachment,
                    "quick_reply": quick_reply,
                    "scenario_id": scenario_id,
                    "client_message_id": client_message_id,
                },
            )


async def _create_users(container: Container, clock: FrozenClock) -> None:
    now = clock.now()
    for index, role in enumerate(("recepcion", "clinician", "admin")):
        await container.users.create(
            User(
                id=new_id(f"usr{index}", now, random.Random(index)),
                username=role,
                password_hash=hash_password(_PASSWORD),
                role=role,
                created_at=now,
            )
        )


@pytest.fixture
async def api_env(tmp_path: Path) -> Any:
    """Build a fully wired app with the fake model and a frozen demo clock."""
    settings = Settings(
        home=tmp_path / "home",
        clock="frozen",
        model_provider="fake",
        embed_provider="fake",
        synthetic_data=True,
    )
    clock = FrozenClock(clinic_now(hour=12))
    container = await build_container(
        settings,
        clock=clock,
        fake_default_script="free",
        fake_strict=False,
        transcriber=FakeTranscriber(),
    )
    await _create_users(container, clock)
    app = create_app(
        container,
        static_dir=tmp_path / "missing-ui",
        start_workers=False,
        model_poll_seconds=3600,
    )
    async with app.router.lifespan_context(app):
        yield ApiEnv(container=container, clock=clock, app=app)
    await container.aclose()


def fixture_now() -> datetime:
    """Expose the frozen demo instant for tests."""
    return clinic_now(hour=12)
