"""In-repo fake Node sidecar for tests and e2e (D21/T14).

Implements the sidecar's ``/v1/*`` HTTP surface with HMAC verification and
deterministic state. It is intentionally tiny: tests can mount it with
``httpx.ASGITransport`` for speed, while e2e can run it on port 21032.
"""

from __future__ import annotations

import argparse
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from clinic_whatsapp_agent.adapters.channels.signing import verify as verify_signature

__all__ = ["FakeSidecarState", "create_fake_sidecar", "main"]


@dataclass
class FakeSidecarState:
    """Mutable state exposed to assertions."""

    secret: str = "test-secret"
    now: Callable[[], int] = field(default_factory=lambda: lambda: int(time.time()))
    state: str = "starting"
    qr_data_url: str | None = "data:image/png;base64,cXItZmFrZQ=="
    link_requests: int = 0
    unlink_requests: int = 0
    fail_sends: int = 0
    sent: list[dict[str, Any]] = field(default_factory=list)
    _seen_keys: dict[str, str] = field(default_factory=dict)

    def status_payload(self) -> dict[str, Any]:
        """Return the D21 status shape."""
        return {
            "state": self.state,
            "qr_data_url": self.qr_data_url,
            "qr_updated_at": None,
            "me": None,
            "since": None,
            "reconnect_attempts": 0,
            "wwebjs_version": "1.34.8",
            "node": "v24.0.0",
        }


def create_fake_sidecar(state: FakeSidecarState | None = None) -> FastAPI:
    """Build the fake sidecar app with signed endpoints."""
    shared = state or FakeSidecarState()
    app = FastAPI(title="clinic-wa fake sidecar")
    app.state.fake_sidecar = shared

    async def signed(request: Request) -> None:
        body = await request.body()
        timestamp = request.headers.get("x-clinic-timestamp")
        signature = request.headers.get("x-clinic-signature")
        query = request.url.query
        path = request.url.path + (f"?{query}" if query else "")
        if not timestamp or not signature:
            raise HTTPException(status_code=401, detail="invalid_signature")
        valid = verify_signature(
            shared.secret,
            request.method,
            path,
            body,
            timestamp,
            signature,
            now=shared.now(),
        )
        if not valid:
            raise HTTPException(status_code=401, detail="invalid_signature")

    @app.get("/v1/health")
    async def health() -> dict[str, bool]:
        """Unsigned liveness probe."""
        return {"ok": True}

    @app.get("/v1/status")
    async def status(_: None = Depends(signed)) -> dict[str, Any]:
        """Signed status snapshot."""
        return shared.status_payload()

    @app.post("/v1/link")
    async def link(_: None = Depends(signed)) -> dict[str, Any]:
        """Record a link request and enter the QR state."""
        shared.link_requests += 1
        shared.state = "qr"
        return shared.status_payload()

    @app.post("/v1/unlink")
    async def unlink(_: None = Depends(signed)) -> dict[str, Any]:
        """Record an unlink request and stop."""
        shared.unlink_requests += 1
        shared.state = "stopped"
        return {"state": "stopped"}

    @app.post("/v1/messages")
    async def messages(request: Request, _: None = Depends(signed)) -> JSONResponse:
        """Send one message; ``fail_sends`` forces retryable 409 responses."""
        import json  # noqa: PLC0415 - raw body is the signed artifact

        body = json.loads((await request.body()) or b"{}")
        key = request.headers.get("idempotency-key") or ""
        if shared.fail_sends > 0:
            shared.fail_sends -= 1
            return JSONResponse(status_code=409, content={"error": "not_ready"})
        duplicate = key in shared._seen_keys
        message_id = shared._seen_keys.get(key) or f"wamid-{len(shared.sent) + 1}"
        if not duplicate:
            shared._seen_keys[key] = message_id
            shared.sent.append({"body": body, "idempotency_key": key})
        return JSONResponse(
            status_code=200,
            content={
                "message_id": message_id,
                "sent_at": shared.now(),
                "duplicate": duplicate,
            },
        )

    @app.get("/v1/_debug/sent")
    async def debug_sent(_: None = Depends(signed)) -> dict[str, Any]:
        """Expose sent messages to tests (the real sidecar does not ship this)."""
        return {"items": shared.sent, "link_requests": shared.link_requests}

    return app


def main(argv: list[str] | None = None) -> None:
    """Run the fake sidecar (used by e2e on 127.0.0.1:21032)."""
    import uvicorn  # noqa: PLC0415

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=21032)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--secret", default="test-secret")
    args = parser.parse_args(argv)
    uvicorn.run(
        create_fake_sidecar(FakeSidecarState(secret=args.secret)), host=args.host, port=args.port
    )


if __name__ == "__main__":  # pragma: no cover - manual/e2e entry point
    main()
