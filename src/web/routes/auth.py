"""Login, logout, identity and self-service password routes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ... import messages
from ...auth import AuthError, User
from ...auth.passwords import MAX_PASSWORD_LENGTH
from ...auth.store import MAX_USERNAME_LENGTH
from ..deps import AppContext
from ..security import (
    clear_session_cookie,
    current_session,
    current_user,
    request_is_secure,
    session_token,
    set_session_cookie,
)

LOGOUT_OK = {"ok": True}


def public_user(user: User) -> dict:
    """Return the payload the WebUI may display for an account."""
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "label": user.label,
        "role": user.role,
        "role_label": messages.ROLE_LABELS.get(user.role, user.role),
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "created_at": user.created_at,
        "last_login_at": user.last_login_at,
    }


def _client_host(request: Request) -> str:
    """Return the direct peer address, already proxy-resolved by uvicorn."""
    return request.client.host if request.client else "unknown"


async def _json_body(request: Request, invalid: str) -> dict:
    """Parse a JSON object body or raise `AuthError`."""
    try:
        body = await request.json()
    except Exception as exc:
        raise AuthError(invalid) from exc
    if not isinstance(body, dict):
        raise AuthError(invalid)
    return body


def build_router(ctx: AppContext) -> APIRouter:
    """Build the authentication router."""
    router = APIRouter(prefix="/api/auth")

    @router.post("/login")
    async def login(request: Request, response: Response):
        body = await _json_body(request, messages.AUTH_LOGIN_BODY_INVALID)
        username = str(body.get("username") or "").strip()
        password = str(body.get("password") or "")
        if not username or not password:
            return JSONResponse(
                {"detail": messages.AUTH_CREDENTIALS_INVALID},
                status_code=401,
            )
        client = _client_host(request)
        too_long_name = len(username) > MAX_USERNAME_LENGTH
        # Overlong names cannot be stored as keys; only the source counter
        # applies so a bogus key never reaches the database.
        retry = ctx.login_limiter.retry_after(
            client, "" if too_long_name else username
        )
        if retry:
            return JSONResponse(
                {
                    "detail": messages.AUTH_LOGIN_RATE_LIMITED.format(
                        seconds=retry
                    )
                },
                status_code=429,
                headers={"Retry-After": str(retry)},
            )
        if too_long_name:
            ctx.login_limiter.record_source_failure(client)
            return JSONResponse(
                {"detail": messages.AUTH_CREDENTIALS_INVALID},
                status_code=401,
            )
        if len(password) > MAX_PASSWORD_LENGTH:
            ctx.login_limiter.record_failure(client, username)
            return JSONResponse(
                {"detail": messages.AUTH_CREDENTIALS_INVALID},
                status_code=401,
            )
        try:
            user = ctx.auth.authenticate(username, password)
        except AuthError as exc:
            ctx.login_limiter.record_failure(client, username)
            return JSONResponse({"detail": str(exc)}, status_code=403)
        if user is None:
            ctx.login_limiter.record_failure(client, username)
            return JSONResponse(
                {"detail": messages.AUTH_CREDENTIALS_INVALID},
                status_code=401,
            )

        ctx.login_limiter.reset(client, username)
        ctx.auth.mark_login(user.id)
        token, csrf = ctx.auth.create_session(user.id)
        set_session_cookie(response, token, request_is_secure(request))
        return {"user": public_user(user), "csrf_token": csrf}

    @router.post("/logout")
    async def logout(request: Request, response: Response):
        current_session(request)
        token = session_token(request)
        if token:
            ctx.auth.delete_session(token)
        clear_session_cookie(response)
        return {**LOGOUT_OK, "detail": messages.AUTH_LOGGED_OUT}

    @router.get("/me")
    async def me(request: Request):
        session = current_session(request)
        return {
            "user": public_user(session.user),
            "csrf_token": session.csrf_token,
            "expires_at": session.expires_at,
        }

    @router.post("/password")
    async def change_password(request: Request, response: Response):
        user = current_user(request)
        body = await _json_body(request, messages.AUTH_PASSWORD_BODY_INVALID)
        current = str(body.get("current_password") or "")
        new = str(body.get("new_password") or "")
        if not current or not new:
            raise AuthError(messages.AUTH_PASSWORD_BODY_INVALID)
        updated = ctx.auth.change_password(user.id, current, new)
        token, csrf = ctx.auth.create_session(updated.id)
        set_session_cookie(response, token, request_is_secure(request))
        return {"user": public_user(updated), "csrf_token": csrf}

    return router
