"""SSE live stream: message.created delivery and ``Last-Event-ID`` replay (D24)."""

from __future__ import annotations

import asyncio
import json
import socket
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import uvicorn

from tests.integration.api.conftest import ApiEnv

pytestmark = pytest.mark.integration


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as handle:
        handle.bind(("127.0.0.1", 0))
        return int(handle.getsockname()[1])


async def _wait_started(server: uvicorn.Server, seconds: float = 10.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    while not server.started:
        if loop.time() > deadline:
            raise TimeoutError("uvicorn did not start")
        await asyncio.sleep(0.02)


async def _read_until(
    client: httpx.AsyncClient,
    predicate: Callable[[str, dict[str, Any]], bool],
    *,
    last_event_id: str | None = None,
    seconds: float = 15.0,
) -> tuple[str, str, dict[str, Any]]:
    headers = {"Last-Event-ID": last_event_id} if last_event_id else {}

    async def read() -> tuple[str, str, dict[str, Any]]:
        async with client.stream("GET", "/api/v1/events", headers=headers) as response:
            assert response.status_code == 200
            event_id = ""
            event_name = ""
            data_lines: list[str] = []
            async for line in response.aiter_lines():
                if line.startswith("id: "):
                    event_id = line.removeprefix("id: ").strip()
                elif line.startswith("event: "):
                    event_name = line.removeprefix("event: ").strip()
                    data_lines = []
                elif line.startswith("data: "):
                    data_lines.append(line.removeprefix("data: "))
                elif line == "" and event_name and data_lines:
                    payload = json.loads("\n".join(data_lines))
                    if predicate(event_name, payload):
                        return event_id, event_name, payload
                    event_name = ""
                    data_lines = []
        raise AssertionError("stream ended before the expected event")

    return await asyncio.wait_for(read(), timeout=seconds)


async def test_sse_delivers_and_replays(api_env: ApiEnv) -> None:
    port = _free_port()
    config = uvicorn.Config(
        api_env.app,
        host="127.0.0.1",
        port=port,
        log_level="error",
        lifespan="off",
        access_log=False,
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    serving = asyncio.create_task(server.serve())
    try:
        await _wait_started(server)
        base = f"http://127.0.0.1:{port}"
        async with httpx.AsyncClient(base_url=base, timeout=20.0) as client:
            login = await client.post(
                "/api/v1/auth/login",
                json={"username": "recepcion", "password": "clinic-test-123"},
            )
            assert login.status_code == 200
            csrf = login.json()["csrf_token"]
            client.headers["X-CSRF-Token"] = csrf

            pending = asyncio.create_task(
                _read_until(client, lambda name, _payload: name == "message.created")
            )
            await asyncio.sleep(0.3)
            posted = await client.post(
                "/api/v1/channels/simulator/messages",
                json={
                    "phone": "+593 99 000 1010",
                    "name": "SSE Test",
                    "text": "Hola",
                    "scenario_id": "free",
                    "client_message_id": "sse-message-1",
                },
            )
            assert posted.status_code == 200, posted.text
            event_id, event_name, payload = await pending
            assert event_name == "message.created"
            assert payload["conversation_id"].startswith("conv_")
            assert event_id.isdigit()

            replayed = await _read_until(
                client,
                lambda name, body: (
                    name == "message.created"
                    and body["conversation_id"] == payload["conversation_id"]
                ),
                last_event_id=str(int(event_id) - 1),
            )
            assert replayed[0] == event_id
    finally:
        server.should_exit = True
        await asyncio.wait_for(serving, timeout=10)
