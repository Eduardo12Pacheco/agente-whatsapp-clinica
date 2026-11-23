"""Webjs contract parsing, signed sends and status caching (D21/D22)."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from clinic_whatsapp_agent.adapters.channels.signing import sign
from clinic_whatsapp_agent.adapters.channels.webjs import (
    WebjsChannel,
    WebjsContractError,
    WebjsSidecarError,
    parse_inbound,
)
from clinic_whatsapp_agent.adapters.clock import FrozenClock
from clinic_whatsapp_agent.application.dto import OutboundMessage
from clinic_whatsapp_agent.config import Settings
from tests.support.fake_sidecar import FakeSidecarState, create_fake_sidecar

_CONTRACT = Path("contracts/webjs/inbound")
_NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


def _clock() -> FrozenClock:
    return FrozenClock(_NOW)


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        home=tmp_path / "home",
        clock="frozen",
        model_provider="fake",
        embed_provider="fake",
        webjs_enabled=True,
        webjs_shared_secret="test-secret",  # type: ignore[arg-type]  # noqa: S106
    )


def _sidecar_channel(
    tmp_path: Path,
) -> tuple[WebjsChannel, FakeSidecarState, httpx.AsyncClient]:
    clock = _clock()
    state = FakeSidecarState(secret="test-secret", now=lambda: int(time.time()))  # noqa: S106
    transport = httpx.ASGITransport(app=create_fake_sidecar(state))
    client = httpx.AsyncClient(transport=transport, base_url="http://sidecar")
    channel = WebjsChannel(_settings(tmp_path), clock, client=client)
    return channel, state, client


@pytest.mark.parametrize(
    "name",
    ["text", "voice", "image", "sticker", "document", "location", "other", "duplicate"],
)
def test_every_inbound_fixture_parses(name: str) -> None:
    payload = json.loads((_CONTRACT / f"{name}.json").read_text(encoding="utf-8"))
    message = parse_inbound(payload)
    assert message.channel == "webjs"
    assert message.external_chat_id == payload["chat_id"]
    assert message.external_message_id == payload["event_id"]
    assert message.kind in {"text", "voice", "image", "sticker", "document", "location", "other"}
    if payload["type"] == "text":
        assert message.text == payload["text"]


def test_null_sender_phone_falls_back_to_chat_id() -> None:
    payload = json.loads((_CONTRACT / "text.json").read_text(encoding="utf-8"))
    payload["sender_phone"] = None
    message = parse_inbound(payload)
    assert message.sender_phone is None
    assert message.sender_id == payload["chat_id"]


def test_invalid_contract_is_rejected() -> None:
    with pytest.raises(WebjsContractError):
        parse_inbound({"event_id": "", "chat_id": "x"})


async def test_send_renders_numbered_quick_replies_and_is_idempotent(tmp_path: Path) -> None:
    channel, state, client = _sidecar_channel(tmp_path)
    try:
        message = OutboundMessage(
            conversation_id="conv_1",
            channel="webjs",
            external_chat_id="593990001001@c.us",
            text="Recordatorio",
            quick_replies=("Confirmar", "Reprogramar", "Cancelar"),
            idempotency_key="key-1",
        )
        first = await channel.send(message)
        second = await channel.send(message)
        assert first.ok
        assert first.external_id
        assert second.ok
        assert first.detail == "delivered"
        assert second.detail == "duplicate"
        assert len(state.sent) == 1
        assert state.sent[0]["body"]["text"].endswith("1) Confirmar  2) Reprogramar  3) Cancelar")
        assert state.sent[0]["idempotency_key"] == "key-1"
    finally:
        await client.aclose()


async def test_signing_uses_wall_clock_not_the_demo_clock(tmp_path: Path) -> None:
    """A demo business clock must not make signed sidecar traffic stale (D21)."""
    channel, _state, client = _sidecar_channel(tmp_path)
    try:
        assert abs(channel._clock.now().timestamp() - time.time()) > 300
        result = await channel.send(
            OutboundMessage(
                conversation_id="conv_1",
                channel="webjs",
                external_chat_id="593990001001@c.us",
                text="Hola",
                idempotency_key="demo-clock-key",
            )
        )
        assert result.ok, result.detail
    finally:
        await client.aclose()


async def test_send_maps_409_to_a_retryable_failure(tmp_path: Path) -> None:
    channel, state, client = _sidecar_channel(tmp_path)
    state.fail_sends = 1
    try:
        result = await channel.send(
            OutboundMessage(
                conversation_id="conv_1",
                channel="webjs",
                external_chat_id="593990001001@c.us",
                text="Hola",
                idempotency_key="key-1",
            )
        )
        assert result.ok is False
        assert result.retryable is True
        assert result.detail == "not_ready"
    finally:
        await client.aclose()


async def test_status_push_updates_cache_and_link_unlink(tmp_path: Path) -> None:
    channel, state, client = _sidecar_channel(tmp_path)
    try:
        state.state = "qr"
        payload = await channel.status_payload()
        assert payload["state"] == "qr"
        assert payload["qr_data_url"].startswith("data:image/png;base64,")

        await channel.link()
        assert state.link_requests == 1
        assert (await channel.status()).state == "qr"

        await channel.unlink()
        assert state.unlink_requests == 1
        assert (await channel.status()).state == "stopped"
    finally:
        await client.aclose()


async def test_status_push_is_used_when_sidecar_is_unreachable(tmp_path: Path) -> None:
    clock = _clock()

    def _raise(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=_request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(_raise), base_url="http://sidecar")
    channel = WebjsChannel(_settings(tmp_path), clock, client=client)
    try:
        channel.record_status_event("ready", detail="push")
        payload = await channel.status_payload()
        assert payload["state"] == "ready"
        assert payload["sidecar_reachable"] is False
    finally:
        await client.aclose()


def test_signed_path_matches_sidecar_contract() -> None:
    body = b'{"chat_id":"593990000100@c.us","text":"hola"}'
    assert sign("test-secret", "POST", "/v1/messages", body, 1_700_000_000) == (
        "58c10126a3e328dc4f14e1ef2dd8e688293c5bcdf40a6e381273321d93290f2c"
    )


async def test_transport_errors_are_retryable_and_client_ownership(tmp_path: Path) -> None:
    clock = _clock()

    def _offline(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=_request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(_offline), base_url="http://sidecar")
    channel = WebjsChannel(_settings(tmp_path), clock, client=client)
    try:
        result = await channel.send(
            OutboundMessage(
                conversation_id="conv_1",
                channel="webjs",
                external_chat_id="593990001001@c.us",
                text="Hola",
                idempotency_key="key-offline",
            )
        )
        assert result.ok is False
        assert result.retryable is True
        assert "sidecar_unavailable" in (result.detail or "")
        assert await channel.health() is False
        assert await channel.status_payload()
    finally:
        await client.aclose()

    def _bad_request(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"code": "bad"}})

    bad_client = httpx.AsyncClient(
        transport=httpx.MockTransport(_bad_request), base_url="http://sidecar"
    )
    bad = WebjsChannel(_settings(tmp_path), clock, client=bad_client)
    try:
        result = await bad.send(
            OutboundMessage(
                conversation_id="conv_1",
                channel="webjs",
                external_chat_id="593990001001@c.us",
                text="Hola",
                idempotency_key="key-bad",
            )
        )
        assert result.ok is False
        assert result.retryable is False
        assert result.detail == "bad"
        with pytest.raises(WebjsSidecarError):
            await bad.link()
        with pytest.raises(WebjsSidecarError):
            await bad.unlink()
    finally:
        await bad_client.aclose()


async def test_owned_client_is_closed_on_stop(tmp_path: Path) -> None:
    channel = WebjsChannel(_settings(tmp_path), _clock())
    await channel.start()
    assert await channel._http() is not None  # type: ignore[attr-defined]
    await channel.stop()
    assert channel._client is None  # type: ignore[attr-defined]
    await channel.stop()
