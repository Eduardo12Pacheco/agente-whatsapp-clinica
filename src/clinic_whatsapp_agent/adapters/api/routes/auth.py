"""Authentication routes: login, logout and current session (D24/S55)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from clinic_whatsapp_agent.adapters.api.deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    ApiContext,
    AuthenticatedUser,
    create_session_values,
    get_auth,
    get_context,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import LoginRequest, iso, user_payload
from clinic_whatsapp_agent.adapters.api.security import (
    new_csrf_token,
    new_session_token,
    token_hash,
    verify_password,
)
from clinic_whatsapp_agent.application.dto import AuditEvent, UserSession

__all__ = ["router"]

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client is not None else "local"


def _set_cookies(response: Response, *, token: str, csrf: str, context: ApiContext) -> None:
    settings = context.container.settings
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="strict",
        path="/",
        secure=settings.cookie_secure,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        httponly=False,
        samesite="strict",
        path="/",
        secure=settings.cookie_secure,
    )


@router.post("/auth/login")
async def login(request: Request, payload: LoginRequest) -> JSONResponse:
    """Authenticate an operator and open a server-side session."""
    context = get_context(request)
    client = _client_ip(request)
    retry_after = context.login_limiter.retry_after(client, payload.username)
    if retry_after is not None:
        raise ApiError(
            429,
            "rate_limited",
            "Demasiados intentos. Espere un momento antes de reintentar.",
            headers={"Retry-After": str(retry_after)},
        )
    user = await context.container.users.find_by_username(payload.username)
    if user is None or user.disabled or not verify_password(payload.password, user.password_hash):
        context.login_limiter.record_failure(client, payload.username)
        await context.container.deps.audit.append(
            _audit_event(
                context,
                event="auth.login_failed",
                actor_id=payload.username,
                details={"client": client},
            )
        )
        raise ApiError(401, "invalid_credentials", "Usuario o contraseña incorrectos.")
    context.login_limiter.reset(client, payload.username)
    token = new_session_token()
    csrf = new_csrf_token()
    # Absolute/idle session windows are wall-clock based (see deps.get_auth).
    now = datetime.now(UTC)
    created_at, expires_at = create_session_values(now)
    await context.container.sessions.create(
        UserSession(
            token_hash=token_hash(token),
            user_id=user.id,
            csrf_token=csrf,
            created_at=created_at,
            last_seen_at=created_at,
            expires_at=expires_at,
        )
    )
    await context.container.deps.audit.append(
        _audit_event(context, event="auth.login", actor_id=user.id, details={})
    )
    response = JSONResponse(
        {
            "user": user_payload(user),
            "csrf_token": csrf,
            "demo": context.container.settings.synthetic_data,
        }
    )
    _set_cookies(response, token=token, csrf=csrf, context=context)
    return response


@router.post("/auth/logout", status_code=204)
async def logout(request: Request) -> Response:
    """Delete the current session and clear both cookies."""
    context = get_context(request)
    auth = await get_auth(request)
    await context.container.sessions.delete(auth.session.token_hash)
    await context.container.deps.audit.append(
        _audit_event(context, event="auth.logout", actor_id=auth.user.id, details={})
    )
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@router.get("/auth/me")
async def me(request: Request) -> dict[str, object]:
    """Return the authenticated user, CSRF token and demo flag."""
    context = get_context(request)
    auth: AuthenticatedUser = await get_auth(request)
    return {
        "user": user_payload(auth.user),
        "csrf_token": auth.csrf_token,
        "demo": context.container.settings.synthetic_data,
        "now": iso(context.now()),
        "clock": context.container.settings.clock,
    }


def _audit_event(
    context: ApiContext,
    *,
    event: str,
    actor_id: str,
    details: dict[str, object],
) -> AuditEvent:
    return AuditEvent(
        ts=context.now(),
        actor_type="operator",
        actor_id=actor_id,
        event=event,
        details=details,
    )


__all__ = ["router"]
