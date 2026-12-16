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
from ...core import ownership
from ..deps import AppContext
from ..security import current_user, require_admin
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


def _assignable_user(user: User) -> dict:
    """Return the minimal account fields used by the assignment picker."""
    return {
        "username": user.username,
        "label": user.label,
        "role": user.role,
        "role_label": messages.ROLE_LABELS.get(user.role, user.role),
    }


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

    @router.get("/directory")
    async def user_directory(request: Request):
        """Return minimal account labels for rendering historical records."""
        current_user(request)
        users = ctx.auth.list_users()
        return {
            "users": [
                {
                    "username": user.username,
                    "label": user.label,
                    "is_active": user.is_active,
                }
                for user in users
            ]
        }

    @router.get("/assignable")
    async def list_assignable_users(request: Request, card_id: str = ""):
        actor = current_user(request)
        if card_id:
            meta = ctx.store.get(card_id)
            if not ownership.can_assign_cooperator(
                meta, actor.username, actor.role
            ):
                raise AuthForbidden(messages.COOPERATOR_FORBIDDEN)
        if card_id or actor.role in {ROLE_SU, ROLE_ADMIN}:
            users = [user for user in ctx.auth.list_users() if user.is_active]
        else:
            users = [actor]
        return {"users": [_assignable_user(user) for user in users]}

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
