"""Webjs inbound webhook, status push and ToS-gated link flow (T14/D21/D24/S40)."""

from __future__ import annotations

import asyncio
import json
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest

from clinic_whatsapp_agent.adapters.api.app import create_app
from clinic_whatsapp_agent.adapters.api.security import hash_password
from clinic_whatsapp_agent.adapters.channels.signing import sign
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber
from clinic_whatsapp_agent.application.dto import User
from clinic_whatsapp_agent.bootstrap import Container, build_container
from clinic_whatsapp_agent.config import Settings
from clinic_whatsapp_agent.domain.ids import new_id
from clinic_whatsapp_agent.locale.es_EC import MSG
from tests.support.builders import clinic_now
from tests.support.fake_sidecar import FakeSidecarState, create_fake_sidecar

pytestmark = pytest.mark.integration

_SECRET = "test-secret"
_PASSWORD = "clinic-test-123"
_CONTRACT = Path("contracts/webjs/inbound")
_INBOUND = "/api/v1/channels/webjs/inbound"
_STATUS_EVENTS = "/api/v1/channels/webjs/status-events"


@dataclass
class WebjsEnv:
    """Isolated app + fake sidecar with signing helpers."""

    container: Container
    clock: FrozenClock
    app: Any
    sidecar: FakeSidecarState

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://testserver",
            timeout=20.0,
        )

    async def login(self, client: httpx.AsyncClient, username: str) -> None:
        response = await client.post(
            "/api/v1/auth/login", json={"username": username, "password": _PASSWORD}
        )
        assert response.status_code == 200, response.text
        client.headers["X-CSRF-Token"] = response.json()["csrf_token"]

    async def post_signed(
        self,
        client: httpx.AsyncClient,
        path: str,
        payload: dict[str, Any],
        *,
        timestamp_offset: int = 0,
        tamper: bool = False,
    ) -> httpx.Response:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        timestamp = int(time.time()) + timestamp_offset
        signature = sign(_SECRET, "POST", path, body, timestamp)
        sent = body + (b" " if tamper else b"")
        return await client.post(
            path,
            content=sent,
            headers={
                "X-Clinic-Timestamp": str(timestamp),
                "X-Clinic-Signature": f"v1={signature}",
                "Content-Type": "application/json",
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
async def webjs_env(tmp_path: Path) -> Any:
    """App with webjs enabled, an in-process fake sidecar and frozen clock."""
    settings = Settings(
        home=tmp_path / "home",
        clock="frozen",
        model_provider="fake",
        embed_provider="fake",
        synthetic_data=True,
        webjs_enabled=True,
        webjs_shared_secret=_SECRET,  # type: ignore[arg-type]
    )
    clock = FrozenClock(clinic_now(hour=12))
    sidecar = FakeSidecarState(secret=_SECRET, now=lambda: int(time.time()))
    sidecar_client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_fake_sidecar(sidecar)),
        base_url="http://sidecar",
    )
    container = await build_container(
        settings,
        clock=clock,
        fake_default_script="free",
        fake_strict=False,
        transcriber=FakeTranscriber(),
        webjs_client=sidecar_client,
    )
    await _create_users(container, clock)
    app = create_app(
        container,
        static_dir=tmp_path / "missing-ui",
        start_workers=False,
        model_poll_seconds=3600,
    )
    async with app.router.lifespan_context(app):
        yield WebjsEnv(container=container, clock=clock, app=app, sidecar=sidecar)
    await sidecar_client.aclose()
    await container.aclose()


def _fixture(name: str) -> dict[str, Any]:
    return json.loads((_CONTRACT / f"{name}.json").read_text(encoding="utf-8"))


async def test_signature_failures_are_rejected(webjs_env: WebjsEnv) -> None:
    payload = _fixture("text")
    async with webjs_env.client() as client:
        wrong = await client.post(
            _INBOUND,
            content=json.dumps(payload, separators=(",", ":")),
            headers={
                "X-Clinic-Timestamp": str(int(time.time())),
                "X-Clinic-Signature": "v1=deadbeef",
                "Content-Type": "application/json",
            },
        )
        assert wrong.status_code == 401
        stale = await webjs_env.post_signed(client, _INBOUND, payload, timestamp_offset=301)
        assert stale.status_code == 401
        future = await webjs_env.post_signed(client, _INBOUND, payload, timestamp_offset=-301)
        assert future.status_code == 401
        tampered = await webjs_env.post_signed(client, _INBOUND, payload, tamper=True)
        assert tampered.status_code == 401
        accepted = await webjs_env.post_signed(client, _INBOUND, payload)
        assert accepted.status_code == 200, accepted.text


async def test_hmac_freshness_uses_wall_clock_not_the_business_clock(
    webjs_env: WebjsEnv,
) -> None:
    """The demo clock is days away from wall time; signatures must still pass."""
    assert abs(webjs_env.clock.now().timestamp() - time.time()) > 300
    async with webjs_env.client() as client:
        response = await webjs_env.post_signed(client, _INBOUND, _fixture("text"))
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "name",
    ["text", "voice", "image", "sticker", "document", "location", "other", "duplicate"],
)
async def test_every_inbound_fixture_parses(webjs_env: WebjsEnv, name: str) -> None:
    async with webjs_env.client() as client:
        response = await webjs_env.post_signed(client, _INBOUND, _fixture(name))
    assert response.status_code == 200, response.text
    assert response.json()["accepted"] is True


async def test_duplicate_event_is_idempotent(webjs_env: WebjsEnv) -> None:
    payload = _fixture("duplicate")
    async with webjs_env.client() as client:
        first = await webjs_env.post_signed(client, _INBOUND, payload)
        second = await webjs_env.post_signed(client, _INBOUND, payload)
    assert first.status_code == 200
    assert first.json()["duplicate"] is False
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    conversation_id = first.json()["conversation_id"]
    messages = await webjs_env.container.deps.conversations.list_messages(conversation_id)
    assert len([message for message in messages if message.direction == "in"]) == 1


async def test_voice_reaches_transcriber_and_image_gets_media_reply(
    webjs_env: WebjsEnv,
) -> None:
    async with webjs_env.client() as client:
        voice = await webjs_env.post_signed(client, _INBOUND, _fixture("voice"))
        image = await webjs_env.post_signed(client, _INBOUND, _fixture("image"))
    assert voice.status_code == 200, voice.text
    assert image.status_code == 200, image.text
    conversation_id = voice.json()["conversation_id"]
    messages = await webjs_env.container.deps.conversations.list_messages(conversation_id)
    inbound_bodies = [message.body for message in messages if message.direction == "in"]
    assert any("sábados" in body for body in inbound_bodies)
    outbound_bodies = [message.body for message in messages if message.direction == "out"]
    assert any(MSG.media_unsupported in body for body in outbound_bodies)


class _RecordingGraph:
    """Record graph invocation order while delegating to the real graph."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.order: list[str] = []

    async def ainvoke(self, state: Any, **kwargs: Any) -> Any:
        self.order.append(str(state.get("user_text") or ""))
        await asyncio.sleep(0.01)
        return await self.inner.ainvoke(state, **kwargs)

    async def aget_state(self, config: Any) -> Any:
        return await self.inner.aget_state(config)

    async def aupdate_state(self, config: Any, values: Any, **kwargs: Any) -> Any:
        return await self.inner.aupdate_state(config, values, **kwargs)


async def test_per_chat_ordering_and_two_chats(webjs_env: WebjsEnv) -> None:
    first = _fixture("text")
    first["event_id"] = "order-1"
    first["text"] = "Primer mensaje"
    second = _fixture("text")
    second["event_id"] = "order-2"
    second["text"] = "Segundo mensaje"
    recorder = _RecordingGraph(webjs_env.container.conversation_service.graph)
    webjs_env.container.conversation_service._graph = recorder
    async with webjs_env.client() as client:
        first_task = asyncio.create_task(webjs_env.post_signed(client, _INBOUND, first))
        await asyncio.sleep(0)
        second_task = asyncio.create_task(webjs_env.post_signed(client, _INBOUND, second))
        one, two = await asyncio.gather(first_task, second_task)
        assert one.status_code == 200
        assert two.status_code == 200
        assert recorder.order == ["Primer mensaje", "Segundo mensaje"]
        conversation_id = one.json()["conversation_id"]
        messages = await webjs_env.container.deps.conversations.list_messages(conversation_id)
        inbound = [message.body for message in messages if message.direction == "in"]
        assert inbound[-2:] == ["Primer mensaje", "Segundo mensaje"]

        other = _fixture("text")
        other["event_id"] = "chat-2-1"
        other["chat_id"] = "593990001002@c.us"
        other["sender_phone"] = "+593990001002"
        parallel = await asyncio.gather(
            webjs_env.post_signed(client, _INBOUND, other),
            webjs_env.post_signed(
                client,
                _INBOUND,
                {
                    **first,
                    "event_id": "chat-3-1",
                    "chat_id": "593990001003@c.us",
                    "sender_phone": "+593990001003",
                },
            ),
        )
    assert [response.status_code for response in parallel] == [200, 200]
    assert parallel[0].json()["conversation_id"] != parallel[1].json()["conversation_id"]


async def test_status_push_updates_the_status_endpoint(webjs_env: WebjsEnv) -> None:
    channel = webjs_env.container.channels.get("webjs")
    assert channel is not None

    def _offline(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=_request)

    channel._client = httpx.AsyncClient(  # type: ignore[attr-defined]
        transport=httpx.MockTransport(_offline), base_url="http://sidecar"
    )
    async with webjs_env.client() as client:
        pushed = await webjs_env.post_signed(
            client, _STATUS_EVENTS, {"state": "ready", "detail": "authenticated"}
        )
        assert pushed.status_code == 204
        await webjs_env.login(client, "recepcion")
        status = await client.get("/api/v1/channels/webjs/status")
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["state"] == "ready"
    assert body["enabled"] is True
    assert body["sidecar_reachable"] is False


async def test_link_requires_the_tos_acknowledgement_and_audits(
    webjs_env: WebjsEnv,
) -> None:
    async with webjs_env.client() as client:
        await webjs_env.login(client, "admin")
        denied = await client.post(
            "/api/v1/channels/webjs/link",
            json={"acknowledge_tos_risk": False, "text_version": MSG.webjs_risk_version},
        )
        assert denied.status_code == 400
        assert denied.json()["error"]["code"] == "tos_ack_required"
        events = [entry.event for entry in await webjs_env.container.deps.audit.list(limit=50)]
        assert "channel.webjs.link_requested" not in events

        accepted = await client.post(
            "/api/v1/channels/webjs/link",
            json={"acknowledge_tos_risk": True, "text_version": MSG.webjs_risk_version},
        )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["state"] == "qr"
    assert webjs_env.sidecar.link_requests == 1
    events = [entry.event for entry in await webjs_env.container.deps.audit.list(limit=50)]
    assert "channel.webjs.link_requested" in events
    assert "channel.webjs.linked" in events


async def test_invalid_contract_missing_signature_and_oversized_body(webjs_env: WebjsEnv) -> None:
    async with webjs_env.client() as client:
        missing = await client.post(_INBOUND, content=b"{}")
        assert missing.status_code == 401
        assert missing.json()["error"]["code"] == "invalid_signature"

        bad = await webjs_env.post_signed(client, _INBOUND, {"event_id": "x"})
        assert bad.status_code == 400
        assert bad.json()["error"]["code"] == "invalid_contract"

        not_object = await webjs_env.post_signed(client, _INBOUND, [])  # type: ignore[arg-type]
        assert not_object.status_code == 400

        no_received_at = _fixture("text")
        no_received_at.pop("received_at")
        accepted = await webjs_env.post_signed(client, _INBOUND, no_received_at)
        assert accepted.status_code == 200

        body = b"x" * (3 * 1024 * 1024 + 1)
        timestamp = int(time.time())
        signature = sign(_SECRET, "POST", _INBOUND, body, timestamp)
        oversized = await client.post(
            _INBOUND,
            content=body,
            headers={
                "X-Clinic-Timestamp": str(timestamp),
                "X-Clinic-Signature": f"v1={signature}",
            },
        )
        assert oversized.status_code == 413


async def test_status_and_link_routes_without_a_webjs_channel(webjs_env: WebjsEnv) -> None:
    webjs_env.container.channels._channels.pop("webjs")  # type: ignore[attr-defined]
    async with webjs_env.client() as client:
        await webjs_env.login(client, "admin")
        status = await client.get("/api/v1/channels/webjs/status")
        assert status.status_code == 200
        assert status.json()["state"] == "unavailable"
        link = await client.post(
            "/api/v1/channels/webjs/link",
            json={"acknowledge_tos_risk": True, "text_version": MSG.webjs_risk_version},
        )
        assert link.status_code == 503
        unlink = await client.post("/api/v1/channels/webjs/unlink")
        assert unlink.status_code == 503


async def test_unlink_success_and_sidecar_failures(webjs_env: WebjsEnv) -> None:
    async with webjs_env.client() as client:
        await webjs_env.login(client, "admin")
        unlinked = await client.post("/api/v1/channels/webjs/unlink")
        assert unlinked.status_code == 200
        assert unlinked.json()["state"] == "stopped"
        events = [entry.event for entry in await webjs_env.container.deps.audit.list(limit=50)]
        assert "channel.webjs.unlinked" in events

        channel = webjs_env.container.channels.get("webjs")
        assert channel is not None

        def _offline(_request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("offline", request=_request)

        channel._client = httpx.AsyncClient(  # type: ignore[attr-defined]
            transport=httpx.MockTransport(_offline), base_url="http://sidecar"
        )
        linked = await client.post(
            "/api/v1/channels/webjs/link",
            json={"acknowledge_tos_risk": True, "text_version": MSG.webjs_risk_version},
        )
        assert linked.status_code == 503
        broken = await client.post("/api/v1/channels/webjs/unlink")
        assert broken.status_code == 503
