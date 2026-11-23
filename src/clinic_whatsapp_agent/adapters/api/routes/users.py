"""Local operator account administration routes (D24, admin only)."""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

from fastapi import APIRouter, Depends, Request

from clinic_whatsapp_agent.adapters.api.deps import (
    AuthenticatedUser,
    get_context,
    require_roles,
)
from clinic_whatsapp_agent.adapters.api.errors import ApiError
from clinic_whatsapp_agent.adapters.api.schemas import (
    UserCreateRequest,
    UserPatchRequest,
    user_payload,
)
from clinic_whatsapp_agent.adapters.api.security import hash_password
from clinic_whatsapp_agent.application.dto import AuditEvent, User
from clinic_whatsapp_agent.domain.ids import new_id

__all__ = ["router"]

router = APIRouter(tags=["users"])
_admin = require_roles("admin")
_ID_RNG = random.Random()  # noqa: S311 - process-seeded identifiers, never secrets


async def _audit(request: Request, auth: AuthenticatedUser, action: str, user: User) -> None:
    context = get_context(request)
    await context.container.deps.audit.append(
        AuditEvent(
            ts=context.now(),
            actor_type="operator",
            actor_id=auth.user.id,
            event="settings.changed",
            target=user.id,
            details={"resource": "user", "action": action, "username": user.username},
        )
    )


@router.get("/users")
async def list_users(
    request: Request,
    _auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """List local accounts (never password hashes)."""
    context = get_context(request)
    rows = await context.container.users.list()
    return {"items": [user_payload(item) for item in rows], "next_cursor": None}


@router.post("/users")
async def create_user(
    request: Request,
    payload: UserCreateRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Create one local operator account with an argon2id hash."""
    context = get_context(request)
    existing = await context.container.users.find_by_username(payload.username)
    if existing is not None:
        raise ApiError(409, "username_taken", "Ese nombre de usuario ya existe.")
    now = context.now()
    user = User(
        id=new_id("usr", now, _ID_RNG),
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        disabled=False,
        created_at=now,
    )
    saved = await context.container.users.create(user)
    await _audit(request, auth, "created", saved)
    return user_payload(saved)


@router.patch("/users/{user_id}")
async def update_user(
    request: Request,
    user_id: str,
    payload: UserPatchRequest,
    auth: AuthenticatedUser = Depends(_admin),
) -> dict[str, Any]:
    """Change a user's role, disabled flag or password."""
    context = get_context(request)
    user = await context.container.users.get(user_id)
    if user is None:
        raise ApiError(404, "not_found", "No se encontró el usuario.")
    if payload.role is not None:
        user = replace(user, role=payload.role)
    if payload.disabled is not None:
        user = replace(user, disabled=payload.disabled)
    if payload.password is not None:
        user = replace(user, password_hash=hash_password(payload.password))
    saved = await context.container.users.update(user)
    await _audit(request, auth, "updated", saved)
    return user_payload(saved)
