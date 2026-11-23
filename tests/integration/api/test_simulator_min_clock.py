"""Simulator scenario ``min_clock`` advancement (A2/T17).

A fresh ``serve --demo --fake`` starts at 2026-12-01 09:00, which is 25 h before
P0001's LIM appointment; cancelling would not need approval. The
``cancelacion_con_aprobacion`` scenario declares ``min_clock`` 11:00 so the demo
route advances the clock before the first message and the approval path is real.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from clinic_whatsapp_agent.adapters.api.app import create_app
from clinic_whatsapp_agent.adapters.api.security import hash_password
from clinic_whatsapp_agent.adapters.clock import DemoClock, FrozenClock
from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber
from clinic_whatsapp_agent.application.demo_scenarios import load_demo_scenarios
from clinic_whatsapp_agent.application.dto import User
from clinic_whatsapp_agent.bootstrap import Container, build_container
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id
from tests.support.builders import clinic_now

pytestmark = pytest.mark.integration

_PASSWORD = "clinic-test-123"
_MESSAGES = (
    "Hola, quiero consultar mis citas",
    "Mi cédula es la de mi registro",
    "Quiero cancelar mi cita",
)


@dataclass
class ClockEnv:
    container: Container
    app: Any

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://testserver",
            timeout=20.0,
        )

    async def play_cancel_flow(self, client: httpx.AsyncClient) -> list[dict[str, Any]]:
        responses: list[dict[str, Any]] = []
        for text in _MESSAGES:
            response = await client.post(
                "/api/v1/channels/simulator/messages",
                json={
                    "phone": "+593 99 000 1001",
                    "name": "María Ortiz",
                    "text": text,
                    "scenario_id": "cancelacion_con_aprobacion",
                },
            )
            assert response.status_code == 200, response.text
            responses.append(response.json())
        return responses


async def _build_env(tmp_path: Path, clock: Any, *, mode: str) -> ClockEnv:
    settings = Settings(
        home=tmp_path / "home",
        clock=mode,
        model_provider="fake",
        embed_provider="fake",
        synthetic_data=True,
    )
    container = await build_container(
        settings,
        clock=clock,
        fake_default_script="free",
        fake_strict=False,
        transcriber=FakeTranscriber(),
    )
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
    app = create_app(
        container,
        static_dir=tmp_path / "missing-ui",
        start_workers=False,
        model_poll_seconds=3600,
    )
    return ClockEnv(container=container, app=app)


async def _login(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"username": "recepcion", "password": _PASSWORD}
    )
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]


def test_scenario_declares_min_clock() -> None:
    scenario = load_demo_scenarios()["cancelacion_con_aprobacion"]
    assert scenario.min_clock == datetime(2026, 12, 1, 11, 0)
    assert scenario.fake_script == "demo_policy"
    assert load_demo_scenarios()["agendar_con_verificacion"].min_clock is None


async def test_demo_clock_advances_to_min_clock_and_cancel_needs_approval(
    tmp_path: Path,
) -> None:
    clock = DemoClock(monotonic=lambda: 0.0)
    env = await _build_env(tmp_path, clock, mode="demo")
    try:
        assert clock.local_now().strftime("%Y-%m-%dT%H:%M") == "2026-12-01T09:00"
        async with env.app.router.lifespan_context(env.app), env.client() as client:
            await _login(client)
            scenarios = await client.get("/api/v1/channels/simulator/scenarios")
            assert scenarios.status_code == 200
            entries = {item["id"]: item for item in scenarios.json()["items"]}
            assert entries["cancelacion_con_aprobacion"]["min_clock"] == "2026-12-01T11:00"
            assert "min_clock" not in entries["agendar_con_verificacion"]
            responses = await env.play_cancel_flow(client)

        assert clock.local_now().strftime("%Y-%m-%dT%H:%M") == "2026-12-01T11:00"
        advanced = await env.container.deps.audit.list(event="clock.advanced", limit=10)
        scenario_events = [
            entry for entry in advanced if entry.details.get("reason") == "scenario_min_clock"
        ]
        assert len(scenario_events) == 1
        assert scenario_events[0].details["scenario_id"] == "cancelacion_con_aprobacion"
        assert scenario_events[0].details["min_clock"] == "2026-12-01T11:00"

        approvals = await env.container.deps.approvals.list(status="pending", limit=10)
        assert len(approvals) == 1
        assert approvals[0].tool == "cancel_appointment"
        assert approvals[0].rule == "cancel_lt_24h"
        assert responses[-1]["status"] == "pending_approval"
        assert responses[-1]["approval"] is not None
    finally:
        await env.container.aclose()


async def test_frozen_clock_is_unchanged_by_min_clock(tmp_path: Path) -> None:
    clock = FrozenClock(clinic_now(hour=12))
    env = await _build_env(tmp_path, clock, mode="frozen")
    try:
        async with env.app.router.lifespan_context(env.app), env.client() as client:
            await _login(client)
            responses = await env.play_cancel_flow(client)

        assert clock.local_now() == clinic_now(hour=12)
        advanced = await env.container.deps.audit.list(event="clock.advanced", limit=10)
        assert not [
            entry for entry in advanced if entry.details.get("reason") == "scenario_min_clock"
        ]
        approvals = await env.container.deps.approvals.list(status="pending", limit=10)
        assert [item.rule for item in approvals] == ["cancel_lt_24h"]
        assert responses[-1]["approval"] is not None
    finally:
        await env.container.aclose()


async def test_min_clock_never_moves_the_clock_backwards(tmp_path: Path) -> None:
    clock = DemoClock(monotonic=lambda: 0.0)
    clock.advance(timedelta(hours=3))  # 12:00, already later than min_clock
    env = await _build_env(tmp_path, clock, mode="demo")
    try:
        async with env.app.router.lifespan_context(env.app), env.client() as client:
            await _login(client)
            await env.play_cancel_flow(client)

        assert clock.local_now().strftime("%Y-%m-%dT%H:%M") == "2026-12-01T12:00"
        advanced = await env.container.deps.audit.list(event="clock.advanced", limit=10)
        assert not [
            entry for entry in advanced if entry.details.get("reason") == "scenario_min_clock"
        ]
    finally:
        await env.container.aclose()
