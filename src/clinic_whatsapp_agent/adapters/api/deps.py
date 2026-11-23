"""FastAPI dependencies: request context, sessions, roles, CSRF and login limits."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import Request

from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.security import (
    constant_time_equal,
    token_hash,
)
from clinic_whatsapp_agent.application.dto import User, UserSession
from clinic_whatsapp_agent.bootstrap import Container

__all__ = [
    "CSRF_COOKIE",
    "CSRF_HEADER",
    "SESSION_COOKIE",
    "ApiContext",
    "AuthenticatedUser",
    "LoginRateLimiter",
    "Role",
    "check_csrf",
    "get_auth",
    "get_context",
    "require_roles",
]

Role = Literal["recepcion", "clinician", "admin"]
ALL_ROLES: tuple[Role, ...] = ("recepcion", "clinician", "admin")

SESSION_COOKIE = "clinic_session"
CSRF_COOKIE = "clinic_csrf"
CSRF_HEADER = "X-CSRF-Token"
_SESSION_IDLE = timedelta(hours=8)
_SESSION_ABSOLUTE = timedelta(hours=24)
_LOGIN_WINDOW_S = 60.0
_LOGIN_MAX_FAILURES = 5


@dataclass
class AuthenticatedUser:
    """The caller resolved from the session cookie plus CSRF token."""

    user: User
    session: UserSession
    token: str
    csrf_token: str

    @property
    def role(self) -> Role:
        return self.user.role  # type: ignore[return-value]


class LoginRateLimiter:
    """In-memory 5-failures-per-minute limiter keyed by client ip + username."""

    def __init__(self) -> None:
        self._failures: dict[tuple[str, str], deque[float]] = {}

    def retry_after(self, client: str, username: str, *, now: float | None = None) -> int | None:
        moment = time.monotonic() if now is None else now
        key = (client, username.casefold())
        window = self._failures.get(key)
        if not window:
            return None
        while window and moment - window[0] >= _LOGIN_WINDOW_S:
            window.popleft()
        if not window:
            self._failures.pop(key, None)
            return None
        if len(window) < _LOGIN_MAX_FAILURES:
            return None
        return max(1, int(_LOGIN_WINDOW_S - (moment - window[0])) + 1)

    def record_failure(self, client: str, username: str) -> None:
        key = (client, username.casefold())
        self._failures.setdefault(key, deque()).append(time.monotonic())

    def reset(self, client: str, username: str) -> None:
        self._failures.pop((client, username.casefold()), None)


@dataclass
class ApiContext:
    """Per-process API state shared by every route."""

    container: Container
    login_limiter: LoginRateLimiter = field(default_factory=LoginRateLimiter)
    eval_tasks: set[Any] = field(default_factory=set)
    model_health: dict[str, Any] = field(default_factory=dict)
    started_at: datetime | None = None

    @property
    def clock(self) -> Any:
        return self.container.clock

    def now(self) -> datetime:
        return self.container.clock.now()

    async def settings_values(self) -> dict[str, Any]:
        """Return persisted overrides merged with the live settings."""
        overrides = await self.container.settings_store.get_all()
        settings = self.container.settings
        return {
            "provider": str(overrides.get("model_provider", settings.model_provider)),
            "chat_model": str(overrides.get("chat_model", settings.chat_model)),
            "embed_provider": str(overrides.get("embed_provider", settings.embed_provider)),
            "embed_model": str(overrides.get("embed_model", settings.embed_model)),
            "ollama_url": str(overrides.get("ollama_url", settings.ollama_url)),
            "openai_model": str(overrides.get("openai_model", settings.openai_model)),
        }


def get_context(request: Request) -> ApiContext:
    """Return the API context stored on ``app.state``."""
    context = getattr(request.app.state, "api_context", None)
    if not isinstance(context, ApiContext):
        raise ApiError(503, "not_ready", "La aplicación todavía no está lista.")
    return context


def _session_cookie(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE)


async def get_auth(request: Request) -> AuthenticatedUser:
    """Resolve and slide the server-side session, raising 401 when invalid."""
    context = get_context(request)
    token = _session_cookie(request)
    if not token:
        raise ApiError(401, "unauthenticated", "Inicie sesión para continuar.")
    session = await context.container.sessions.get(token_hash(token))
    if session is None:
        raise ApiError(401, "unauthenticated", "La sesión no es válida.")
    # Session security uses wall time: the demo/frozen business clock may jump
    # by days (Ajustes > Reloj) and must not expire the operator's session.
    now = datetime.now(UTC)
    idle = now - session.last_seen_at
    if now >= session.expires_at or idle > _SESSION_IDLE:
        await context.container.sessions.delete(session.token_hash)
        raise ApiError(401, "session_expired", "La sesión expiró; vuelva a iniciar sesión.")
    user = await context.container.users.get(session.user_id)
    if user is None or user.disabled:
        await context.container.sessions.delete(session.token_hash)
        raise ApiError(401, "unauthenticated", "La cuenta no está disponible.")
    updated = UserSession(
        token_hash=session.token_hash,
        user_id=session.user_id,
        csrf_token=session.csrf_token,
        created_at=session.created_at,
        last_seen_at=now,
        expires_at=min(session.created_at + _SESSION_ABSOLUTE, session.expires_at),
    )
    await context.container.sessions.update(updated)
    return AuthenticatedUser(
        user=user,
        session=updated,
        token=token,
        csrf_token=updated.csrf_token,
    )


def require_roles(*roles: Role) -> Any:
    """Build a dependency that allows only the given roles (403 otherwise)."""

    async def _dependency(request: Request) -> AuthenticatedUser:
        auth = await get_auth(request)
        if auth.role not in roles:
            raise ApiError(
                403,
                "forbidden",
                "Su rol no tiene permiso para esta acción.",
                details={"required_roles": list(roles)},
            )
        return auth

    return _dependency


def check_csrf(request: Request) -> None:
    """Validate the double-submit CSRF token for one unsafe request."""
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not constant_time_equal(cookie, header):
        raise ApiError(403, "csrf_failed", "Falta el token CSRF o no coincide.")


def create_session_values(now: datetime) -> tuple[datetime, datetime]:
    """Return ``(created_at, expires_at)`` for a new absolute 24 h session."""
    return now, now + _SESSION_ABSOLUTE


def session_idle() -> timedelta:
    """Expose the idle window for tests."""
    return _SESSION_IDLE
