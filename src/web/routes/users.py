"""User-management routes for administrators and the `su` account."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Request

from ... import messages
from ...auth import (
    ROLE_ADMIN,
    ROLE_SU,
    ROLE_USER,
    AuthError,
    AuthForbidden,
    AuthNotFound,
    User,
    can_manage_target,
)
from ...auth.permissions import is_role
from ..deps import AppContext
from ..security import require_admin
from .auth import public_user

TEMP_PASSWORD_BYTES = 12


def _temporary_password() -> str:
    """Return a random one-time password that satisfies the length rule."""
    return secrets.token_urlsafe(TEMP_PASSWORD_BYTES)


async def _json_body(request: Request) -> dict:
    """Parse a JSON object body or raise `AuthError`."""
    try:
        body = await request.json()
    except Exception as exc:
        raise AuthError(messages.AUTH_USER_BODY_INVALID) from exc
    if not isinstance(body, dict):
        raise AuthError(messages.AUTH_USER_BODY_INVALID)
    return body


def _target(ctx: AppContext, user_id: int) -> User:
    """Load an account or raise `AuthNotFound`."""
    try:
        return ctx.auth.get_user(int(user_id))
    except (ValueError, AuthNotFound) as exc:
        raise AuthNotFound(messages.AUTH_USER_NOT_FOUND) from exc


def _guard(actor: User, target: User) -> None:
    """Reject changes the actor's role does not allow.

    Args:
        actor: Signed-in account performing the change.
        target: Account being changed.

    Raises:
        AuthForbidden: If the actor may not manage the target.
    """
    if not can_manage_target(actor.role, target.role):
        raise AuthForbidden(messages.AUTH_FORBIDDEN)


def build_router(ctx: AppContext) -> APIRouter:
    """Build the user-management router."""
    router = APIRouter(prefix="/api/users")

    @router.get("")
    async def list_users(request: Request):
        require_admin(request)
        users = ctx.auth.list_users()
        return {
            "users": [public_user(user) for user in users],
            "roles": [ROLE_SU, ROLE_ADMIN, ROLE_USER],
            "total": len(users),
        }

    @router.post("")
    async def create_user(request: Request):
        actor = require_admin(request)
        body = await _json_body(request)
        username = str(body.get("username") or "").strip()
        display_name = str(body.get("display_name") or "").strip()
        role = str(body.get("role") or ROLE_USER).strip()
        if not is_role(role):
            raise AuthError(messages.AUTH_ROLE_INVALID.format(role=role))
        if role != ROLE_USER and actor.role != ROLE_SU:
            raise AuthForbidden(messages.AUTH_FORBIDDEN)
        password = _temporary_password()
        user = ctx.auth.create_user(
            username,
            password,
            role=role,
            display_name=display_name,
            must_change_password=True,
        )
        return {
            "user": public_user(user),
            "temporary_password": password,
        }

    @router.patch("/{user_id}")
    async def update_user(user_id: int, request: Request):
        actor = require_admin(request)
        target = _target(ctx, user_id)
        _guard(actor, target)
        body = await _json_body(request)
        allowed = {"display_name", "is_active"}
        unknown = set(body) - allowed
        if unknown or not (set(body) & allowed):
            raise AuthError(messages.AUTH_USER_BODY_INVALID)
        if "display_name" in body:
            display = body.get("display_name")
            if not isinstance(display, str):
                raise AuthError(messages.AUTH_USER_BODY_INVALID)
            ctx.auth.update_display_name(target.id, display)
        if "is_active" in body:
            active = body.get("is_active")
            if not isinstance(active, bool):
                raise AuthError(messages.AUTH_USER_BODY_INVALID)
            ctx.auth.set_active(target.id, active)
        return {"user": public_user(_target(ctx, target.id))}

    @router.delete("/{user_id}")
    async def delete_user(user_id: int, request: Request):
        actor = require_admin(request)
        target = _target(ctx, user_id)
        _guard(actor, target)
        ctx.auth.delete_user(target.id)
        return {
            "user": public_user(_target(ctx, target.id)),
            "detail": messages.AUTH_USER_DELETED.format(
                username=target.username
            ),
        }

    @router.post("/{user_id}/reset-password")
    async def reset_password(user_id: int, request: Request):
        actor = require_admin(request)
        target = _target(ctx, user_id)
        _guard(actor, target)
        password = _temporary_password()
        user = ctx.auth.set_password(target.id, password, must_change=True)
        return {
            "user": public_user(user),
            "temporary_password": password,
        }

    @router.post("/{user_id}/role")
    async def change_role(user_id: int, request: Request):
        actor = require_admin(request)
        target = _target(ctx, user_id)
        _guard(actor, target)
        if actor.role != ROLE_SU:
            raise AuthForbidden(messages.AUTH_FORBIDDEN)
        body = await _json_body(request)
        role = str(body.get("role") or "").strip()
        if not is_role(role):
            raise AuthError(messages.AUTH_ROLE_INVALID.format(role=role))
        user = ctx.auth.set_role(target.id, role)
        return {"user": public_user(user)}

    return router
