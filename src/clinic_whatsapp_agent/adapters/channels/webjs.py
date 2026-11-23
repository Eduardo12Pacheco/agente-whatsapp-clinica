"""Unofficial WhatsApp webjs channel on the Python side (D21/D22/S37/S41).

The Node sidecar owns the browser and WhatsApp session. This adapter only does
signed localhost HTTP: outbound sends, status, link/unlink, plus parsing of the
shared ``clinic.webjs.inbound/v1`` contract into :class:`InboundMessage`.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from clinic_whatsapp_agent.adapters.channels.signing import (
    load_shared_secret,
    sign,
)
from clinic_whatsapp_agent.application.dto import (
    ChannelCapabilities,
    ChannelStatus,
    InboundMessage,
    OutboundMessage,
    SendResult,
)
from clinic_whatsapp_agent.application.ports import Clock
from clinic_whatsapp_agent.application.services.quick_reply import (
    render_quick_replies_text,
)
from clinic_whatsapp_agent.config import Settings

__all__ = [
    "WebjsChannel",
    "WebjsContractError",
    "WebjsInboundPayload",
    "parse_inbound",
    "shared_secret",
]

type InboundKind = Literal["text", "voice", "image", "sticker", "document", "location", "other"]

_HTTP_OK = 200
_HTTP_BAD_REQUEST = 400
_HTTP_SERVER_ERROR = 500
_KIND_BY_TYPE: dict[str, InboundKind] = {
    "text": "text",
    "chat": "text",
    "voice": "voice",
    "ptt": "voice",
    "audio": "voice",
    "image": "image",
    "sticker": "sticker",
    "document": "document",
    "location": "location",
}


class WebjsContractError(ValueError):
    """Raised when a sidecar payload does not satisfy the shared contract."""


class WebjsInboundPayload(BaseModel):
    """Schema ``clinic.webjs.inbound/v1`` (unknown fields are tolerated)."""

    model_config = ConfigDict(extra="ignore")

    event_id: str = Field(min_length=1)
    chat_id: str = Field(min_length=1)
    sender_phone: str | None = None
    push_name: str | None = None
    timestamp: float | int | None = None
    type: str = "text"
    text: str | None = None
    media: dict[str, Any] | None = None
    location: dict[str, Any] | None = None
    received_at: str | None = None


def parse_inbound(raw: Mapping[str, Any]) -> InboundMessage:
    """Validate one contract payload and normalise it for the application."""
    try:
        payload = WebjsInboundPayload.model_validate(raw)
    except Exception as error:  # pydantic.ValidationError
        raise WebjsContractError(f"invalid webjs inbound payload: {error}") from error
    kind = _KIND_BY_TYPE.get(payload.type, "other")
    received_at: datetime | None = None
    if payload.received_at:
        try:
            received_at = datetime.fromisoformat(payload.received_at)
        except ValueError:
            received_at = None
    sender_phone = payload.sender_phone
    return InboundMessage(
        channel="webjs",
        external_chat_id=payload.chat_id,
        external_message_id=payload.event_id,
        sender_id=sender_phone or payload.chat_id,
        sender_phone=sender_phone,
        display_name=payload.push_name,
        kind=kind,
        text=payload.text,
        media=payload.media,
        location=payload.location,
        received_at=received_at,
        raw_ref=payload.event_id,
    )


def shared_secret(settings: Settings) -> str:
    """Resolve the shared HMAC secret (env/file or generated 0600 key)."""
    configured = (
        settings.webjs_shared_secret.get_secret_value()
        if settings.webjs_shared_secret is not None
        else None
    )
    return load_shared_secret(configured=configured, key_path=settings.webjs_hmac_key_path)


class WebjsChannel:
    """Signed HTTP client for the optional ``whatsapp-web.js`` sidecar."""

    name = "webjs"
    capabilities = ChannelCapabilities(
        quick_reply_buttons=False,
        typing_indicator=True,
        max_text=3500,
        template_messages=False,
    )

    def __init__(
        self,
        settings: Settings,
        clock: Clock,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._clock = clock
        self._base_url = settings.webjs_sidecar_url.rstrip("/")
        self._client = client
        self._owns_client = client is None
        self._started = False
        self._status: dict[str, Any] = {
            "state": "stopped",
            "qr_data_url": None,
            "qr_updated_at": None,
            "me": None,
            "since": None,
            "reconnect_attempts": 0,
            "wwebjs_version": None,
            "node": None,
        }

    # ------------------------------------------------------------------ http
    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=self._base_url, timeout=10.0)
        return self._client

    def _headers(
        self, method: str, path_with_query: str, body: bytes, *, idempotency_key: str | None = None
    ) -> dict[str, str]:
        # HMAC freshness is a protocol concern: the Node sidecar validates against
        # wall time, so a demo/frozen business clock must never be used here.
        timestamp = int(time.time())
        signature = sign(shared_secret(self._settings), method, path_with_query, body, timestamp)
        headers = {
            "X-Clinic-Timestamp": str(timestamp),
            "X-Clinic-Signature": f"v1={signature}",
            "Content-Type": "application/json",
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: bytes = b"",
        idempotency_key: str | None = None,
    ) -> httpx.Response:
        client = await self._http()
        headers = self._headers(method, path, body, idempotency_key=idempotency_key)
        url = f"{self._base_url}{path}" if self._owns_client else path
        return await client.request(method, url, content=body, headers=headers)

    # --------------------------------------------------------------- channel
    async def start(self) -> None:
        """Mark the adapter started; the sidecar process is managed elsewhere."""
        self._started = True

    async def stop(self) -> None:
        """Stop the adapter and close an internally owned HTTP client."""
        self._started = False
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    async def send(self, msg: OutboundMessage) -> SendResult:
        """POST ``/v1/messages`` with the numbered quick replies rendered."""
        text = msg.text
        if msg.quick_replies and not self.capabilities.quick_reply_buttons:
            rendered = render_quick_replies_text(tuple(msg.quick_replies))
            text = f"{text}\n{rendered}" if text else rendered
        payload = {"chat_id": msg.external_chat_id, "text": text}
        import json  # noqa: PLC0415 - compact body must match the contract

        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        try:
            response = await self._request(
                "POST", "/v1/messages", body=body, idempotency_key=msg.idempotency_key
            )
        except httpx.HTTPError as error:
            return SendResult(ok=False, detail=f"sidecar_unavailable: {type(error).__name__}")
        if response.status_code == _HTTP_OK:
            data = _json(response)
            return SendResult(
                ok=True,
                external_id=str(data.get("message_id") or ""),
                detail="duplicate" if data.get("duplicate") else "delivered",
            )
        if response.status_code in (409, 429) or response.status_code >= _HTTP_SERVER_ERROR:
            return SendResult(ok=False, detail=_error_detail(response), retryable=True)
        return SendResult(ok=False, detail=_error_detail(response), retryable=False)

    async def status(self) -> ChannelStatus:
        """Refresh from the sidecar when reachable, otherwise return cached state."""
        reachable = await self.refresh()
        state = str(self._status.get("state") or "stopped")
        return ChannelStatus(
            name=self.name,
            state=state,
            detail="sidecar_reachable" if reachable else "sidecar_unreachable",
        )

    async def refresh(self) -> bool:
        """Try to refresh the cached status; return whether the sidecar answered."""
        try:
            response = await self._request("GET", "/v1/status")
        except httpx.HTTPError:
            return False
        if response.status_code != _HTTP_OK:
            return False
        data = _json(response)
        self._merge_status(data)
        return True

    def record_status_event(self, state: str, *, detail: str | None = None) -> None:
        """Apply a signed ``status-events`` push without calling the sidecar."""
        previous = self._status.get("state")
        self._status["state"] = state
        if previous != state:
            self._status["since"] = self._clock.now().isoformat()
        if detail:
            self._status["detail"] = detail

    async def status_payload(self) -> dict[str, Any]:
        """Return the D24 status payload, refreshing from the sidecar if possible."""
        reachable = await self.refresh()
        payload = {
            "enabled": self._settings.webjs_enabled,
            "state": self._status.get("state") or "stopped",
            "qr_data_url": self._status.get("qr_data_url"),
            "qr_updated_at": self._status.get("qr_updated_at"),
            "me": self._status.get("me"),
            "since": self._status.get("since"),
            "reconnect_attempts": self._status.get("reconnect_attempts", 0),
            "sidecar_reachable": reachable,
        }
        return payload

    async def link(self) -> dict[str, Any]:
        """Ask the sidecar to start the client (idempotent)."""
        try:
            response = await self._request("POST", "/v1/link")
        except httpx.HTTPError as error:
            raise WebjsSidecarError(f"sidecar_unavailable: {type(error).__name__}") from error
        data = _json(response)
        if response.status_code >= _HTTP_BAD_REQUEST:
            raise WebjsSidecarError(_error_detail(response), status_code=response.status_code)
        if data:
            self._merge_status(data)
        return data

    async def unlink(self) -> dict[str, Any]:
        """Ask the sidecar to log out and delete the local session."""
        try:
            response = await self._request("POST", "/v1/unlink")
        except httpx.HTTPError as error:
            raise WebjsSidecarError(f"sidecar_unavailable: {type(error).__name__}") from error
        data = _json(response)
        if response.status_code >= _HTTP_BAD_REQUEST:
            raise WebjsSidecarError(_error_detail(response), status_code=response.status_code)
        self.record_status_event("stopped", detail="unlinked")
        return data

    async def health(self) -> bool:
        """Ping the unsigned health endpoint (used by the CLI before linking)."""
        try:
            client = await self._http()
            url = f"{self._base_url}/v1/health" if self._owns_client else "/v1/health"
            response = await client.get(url)
        except httpx.HTTPError:
            return False
        return response.status_code == _HTTP_OK

    def _merge_status(self, data: Mapping[str, Any]) -> None:
        for key in (
            "state",
            "qr_data_url",
            "qr_updated_at",
            "me",
            "since",
            "reconnect_attempts",
            "wwebjs_version",
            "node",
        ):
            if key in data:
                self._status[key] = data[key]


class WebjsSidecarError(RuntimeError):
    """Raised when the sidecar rejects a link/unlink request."""

    def __init__(self, detail: str, *, status_code: int = 0) -> None:
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        value = response.json()
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _error_detail(response: httpx.Response) -> str:
    data = _json(response)
    error = data.get("error")
    if isinstance(error, str):
        return error
    if isinstance(error, dict):
        return str(error.get("code") or error.get("message") or "sidecar_error")
    return f"http_{response.status_code}"
