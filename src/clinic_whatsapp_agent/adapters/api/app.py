"""FastAPI application factory for the REST + SSE API and the served SPA (D24)."""

from __future__ import annotations

import asyncio
import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from starlette.middleware.base import BaseHTTPMiddleware

from clinic_whatsapp_agent import __version__
from clinic_whatsapp_agent.adapters.api.deps import CSRF_COOKIE, CSRF_HEADER, ApiContext
from clinic_whatsapp_agent.adapters.api.errors import json_error
from clinic_whatsapp_agent.adapters.api.routes import (
    agenda,
    approvals,
    audit,
    auth,
    channels,
    conversations,
    health,
    knowledge,
    patients,
    reminders,
    traces,
    users,
    webjs,
)
from clinic_whatsapp_agent.adapters.api.routes import (
    eval as eval_routes,
)
from clinic_whatsapp_agent.adapters.api.routes import (
    settings as settings_routes,
)
from clinic_whatsapp_agent.adapters.api.schemas import iso
from clinic_whatsapp_agent.bootstrap import Container
from clinic_whatsapp_agent.domain.policy.redaction import redact_pii

__all__ = ["create_app", "default_static_dir"]

_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_CSRF_EXEMPT = frozenset({"/api/v1/auth/login"})
_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'"
)
_SECURITY_HEADERS = {
    "Content-Security-Policy": _CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
_UI_MISSING = "UI no construida. Ejecute: clinic-wa ui build"


def default_static_dir() -> Path:
    """Return the packaged ``web/static`` directory (whether or not it exists)."""
    from importlib.resources import files  # noqa: PLC0415

    return Path(str(files("clinic_whatsapp_agent").joinpath("web/static")))


def _wants_json(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return "application/json" in accept


class _LocalSecurityMiddleware(BaseHTTPMiddleware):
    """CSRF + Origin enforcement and security headers (D24/S55)."""

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        path = request.url.path
        if path.startswith("/api/v1") and request.method in _UNSAFE_METHODS:
            origin = request.headers.get("origin")
            host = request.headers.get("host", "")
            if origin:
                from urllib.parse import urlparse  # noqa: PLC0415

                if urlparse(origin).netloc != host:
                    return _with_headers(
                        json_error(403, "origin_mismatch", "El origen de la solicitud no coincide.")
                    )
            is_webhook = path in {
                "/api/v1/channels/webjs/inbound",
                "/api/v1/channels/webjs/status-events",
            }
            if path not in _CSRF_EXEMPT and not is_webhook:
                cookie = request.cookies.get(CSRF_COOKIE)
                header = request.headers.get(CSRF_HEADER)
                if not cookie or not header or cookie != header:
                    return _with_headers(
                        json_error(403, "csrf_failed", "Falta el token CSRF o no coincide.")
                    )
        response = await call_next(request)
        return _with_headers(response)


def _with_headers(response: Any) -> Any:
    for key, value in _SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


def _register_routers(app: FastAPI) -> None:
    prefix = "/api/v1"
    for module in (
        health,
        auth,
        conversations,
        channels,
        approvals,
        patients,
        agenda,
        audit,
        traces,
        eval_routes,
        settings_routes,
        knowledge,
        reminders,
        users,
        webjs,
    ):
        app.include_router(module.router, prefix=prefix)


def create_app(
    container: Container | None,
    *,
    static_dir: Path | None = None,
    start_workers: bool = True,
    model_poll_seconds: float = 30.0,
) -> FastAPI:
    """Build the API application; ``container=None`` is schema-only (OpenAPI export)."""
    root = Path(static_dir) if static_dir is not None else default_static_dir()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if container is None:
            yield
            return
        context = ApiContext(container=container, started_at=container.clock.now())
        app.state.api_context = context
        await _apply_persisted_settings(context)
        if start_workers:
            await container.reminder_scheduler.start()
            await container.approval_expiry_worker.start()
            await container.outbox_worker.start()
        monitor = asyncio.create_task(
            _model_status_loop(context, interval_s=model_poll_seconds),
            name="clinic-wa-model-status",
        )
        try:
            yield
        finally:
            monitor.cancel()
            with suppress(asyncio.CancelledError):
                await monitor
            if start_workers:
                await container.outbox_worker.stop()
                await container.reminder_scheduler.stop()
                await container.approval_expiry_worker.stop()

    app = FastAPI(
        title="Clínica Dental Ceibo — API de recepción",
        description=(
            "API local del asistente de WhatsApp y de la consola de recepción. "
            "Clínica ficticia con datos sintéticos."
        ),
        version=__version__,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(_LocalSecurityMiddleware)
    _install_exception_handlers(app)
    _register_routers(app)
    _register_sse(app, container)
    _register_spa(app, root)
    return app


def _install_exception_handlers(app: FastAPI) -> None:
    from clinic_whatsapp_agent.adapters.api.errors import install_error_handlers  # noqa: PLC0415

    install_error_handlers(app)

    @app.exception_handler(Exception)
    async def _unexpected(_request: Request, error: Exception) -> JSONResponse:
        # Never leak a path, key or PII through an unhandled exception.
        return json_error(
            500,
            "internal_error",
            "Ocurrió un error interno. Intente de nuevo.",
            details={"type": type(error).__name__},
        )


def _register_sse(app: FastAPI, container: Container | None) -> None:
    from fastapi import Depends  # noqa: PLC0415

    from clinic_whatsapp_agent.adapters.api.deps import AuthenticatedUser, get_auth  # noqa: PLC0415
    from clinic_whatsapp_agent.adapters.api.sse import event_stream  # noqa: PLC0415

    @app.get("/api/v1/events", tags=["events"])
    async def events(
        request: Request,
        _auth: AuthenticatedUser = Depends(get_auth),
    ) -> StreamingResponse:
        """Stream live events with ``Last-Event-ID`` replay and 15 s heartbeats."""
        if container is None:
            return StreamingResponse(iter(()), media_type="text/event-stream")
        raw = request.headers.get("last-event-id") or request.query_params.get("last_event_id")
        last_id = None
        if raw:
            try:
                last_id = int(raw)
            except ValueError:
                last_id = None
        return StreamingResponse(
            event_stream(container.events, last_id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )


def _register_spa(app: FastAPI, root: Path) -> None:
    resolved_root = root.resolve() if root.exists() else root

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str, request: Request) -> Any:  # noqa: PLR0911
        if full_path.startswith("api/"):
            return json_error(404, "not_found", "No se encontró el recurso solicitado.")
        index = resolved_root / "index.html"
        if not index.is_file():
            if _wants_json(request):
                return json_error(503, "ui_not_built", _UI_MISSING)
            return HTMLResponse(
                "<!doctype html><html lang='es'><meta charset='utf-8'>"
                "<title>clinic-wa</title><body><main>"
                f"<h1>Consola no disponible</h1><p>{_UI_MISSING}</p>"
                "</main></body></html>",
                status_code=503,
            )
        if full_path:
            candidate = (resolved_root / full_path).resolve()
            try:
                candidate.relative_to(resolved_root)
            except ValueError:
                return json_error(404, "not_found", "No se encontró el recurso solicitado.")
            if candidate.is_file():
                media_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
                return FileResponse(candidate, media_type=media_type)
            if "." in Path(full_path).name:
                return json_error(404, "not_found", "No se encontró el recurso solicitado.")
        return FileResponse(index, media_type="text/html")


async def _apply_persisted_settings(context: ApiContext) -> None:
    """Apply model overrides saved from Ajustes before accepting traffic."""
    try:
        overrides = await context.container.settings_store.get_all()
    except Exception:
        return
    allowed = {
        "model_provider",
        "chat_model",
        "embed_provider",
        "embed_model",
        "ollama_url",
        "openai_model",
    }
    values = {key: value for key, value in overrides.items() if key in allowed}
    if not values:
        return
    settings = context.container.settings
    current = {
        "model_provider": settings.model_provider,
        "chat_model": settings.chat_model,
        "embed_provider": settings.embed_provider,
        "embed_model": settings.embed_model,
        "ollama_url": settings.ollama_url,
        "openai_model": settings.openai_model,
    }
    if values == {key: current[key] for key in values}:
        return
    for key, value in values.items():
        setattr(settings, key, value)
    try:
        embedder = None
        if any(key in values for key in ("embed_provider", "embed_model", "ollama_url")):
            from clinic_whatsapp_agent.bootstrap import build_embedder  # noqa: PLC0415

            embedder = build_embedder(settings)
        await context.container.swap_model(embedder=embedder)
    except Exception:
        # A bad persisted provider must not prevent the console from starting;
        # Ajustes shows the health error and the operator can fix it there.
        return


async def _model_status_loop(context: ApiContext, *, interval_s: float) -> None:
    while True:
        try:
            health = await context.container.deps.chat_model.health()
            info = context.container.deps.chat_model.describe()
            context.model_health = {
                "ok": health.ok,
                "provider": health.provider,
                "model": health.model,
                "reachable": health.reachable,
                "model_present": health.model_present,
                "detail": redact_pii(health.detail) if health.detail else None,
            }
            await context.container.events.publish(
                "model.status",
                {
                    "ok": health.ok,
                    "provider": info.provider,
                    "model": info.model,
                    "at": iso(context.now()),
                },
            )
        except Exception as error:  # pragma: no cover - defensive monitor
            context.model_health = {"ok": False, "detail": type(error).__name__}
        await asyncio.sleep(interval_s)
