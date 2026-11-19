"""Session cookies, request guards and login throttling.

The middleware in `src.web.app` uses these helpers to resolve the current
account on every request, so route modules only have to ask for a `User`
dependency instead of re-parsing cookies.
"""

from __future__ import annotations

import secrets
import threading
import time

from fastapi import Request
from fastapi.responses import Response

from .. import config, messages
from ..auth import (
    AuthForbidden,
    AuthStore,
    AuthUnauthorized,
    SessionInfo,
    User,
)
from ..auth.permissions import ROLE_ADMIN, ROLE_SU

SESSION_ATTR = "auth_session"
USER_ATTR = "auth_user"

PUBLIC_PATHS = frozenset({"/login"})
PUBLIC_PREFIXES = ("/static/",)
PUBLIC_API_PATHS = frozenset({"/api/auth/login"})
PASSWORD_CHANGE_ALLOWED = frozenset(
    {"/api/auth/me", "/api/auth/password", "/api/auth/logout"}
)
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def is_public_path(path: str) -> bool:
    """Return whether a path is reachable without a session.

    Args:
        path: Request path from the ASGI scope.

    Returns:
        ``True`` for the login page, static assets and the login API.
    """
    if path in PUBLIC_PATHS or path in PUBLIC_API_PATHS:
        return True
    return any(path.startswith(prefix) for prefix in PUBLIC_PREFIXES)


def request_is_secure(request: Request) -> bool:
    """Return whether the request arrived over HTTPS.

    Reverse proxies usually forward `X-Forwarded-Proto`; uvicorn only trusts
    the header when `--proxy-headers` is enabled, which is the default.
    """
    if request.url.scheme == "https":
        return True
    forwarded = request.headers.get("x-forwarded-proto", "")
    return forwarded.split(",")[0].strip().lower() == "https"


def session_token(request: Request) -> str:
    """Return the raw session token from the request cookie."""
    return request.cookies.get(config.APP_CONFIG.auth.cookie_name, "")


def resolve_session(request: Request, store: AuthStore) -> SessionInfo | None:
    """Load the session named by the request cookie.

    Args:
        request: Incoming request.
        store: Account store that owns the sessions.

    Returns:
        The session payload, or ``None`` when the cookie is missing or stale.
    """
    token = session_token(request)
    if not token:
        return None
    return store.get_session(token)


def current_user(request: Request) -> User:
    """Return the signed-in account or raise `AuthUnauthorized`.

    Raises:
        AuthUnauthorized: If the request has no valid session.
    """
    user = getattr(request.state, USER_ATTR, None)
    if user is None:
        raise AuthUnauthorized(messages.AUTH_SESSION_INVALID)
    return user


def current_session(request: Request) -> SessionInfo:
    """Return the signed-in session or raise `AuthUnauthorized`.

    Raises:
        AuthUnauthorized: If the request has no valid session.
    """
    session = getattr(request.state, SESSION_ATTR, None)
    if session is None:
        raise AuthUnauthorized(messages.AUTH_SESSION_INVALID)
    return session


def require_admin(request: Request) -> User:
    """Return the signed-in account after checking the admin role.

    Raises:
        AuthForbidden: If the account is a normal user.
    """
    user = current_user(request)
    if user.role not in {ROLE_SU, ROLE_ADMIN}:
        raise AuthForbidden(messages.AUTH_FORBIDDEN)
    return user


def require_su(request: Request) -> User:
    """Return the signed-in account after checking the `su` role.

    Raises:
        AuthForbidden: If the account is not `su`.
    """
    user = current_user(request)
    if user.role != ROLE_SU:
        raise AuthForbidden(messages.AUTH_FORBIDDEN)
    return user


def csrf_matches(request: Request, session: SessionInfo) -> bool:
    """Compare the `X-CSRF-Token` header with the stored session token."""
    header = request.headers.get("x-csrf-token", "")
    if not header:
        return False
    return secrets.compare_digest(header, session.csrf_token)


def set_session_cookie(response: Response, token: str, secure: bool) -> None:
    """Attach the session cookie with hardened defaults.

    Args:
        response: Response that should carry the cookie.
        token: Raw session token.
        secure: Whether to mark the cookie `Secure`.
    """
    settings = config.APP_CONFIG.auth
    response.set_cookie(
        settings.cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def clear_session_cookie(response: Response) -> None:
    """Expire the session cookie on the client."""
    response.delete_cookie(
        config.APP_CONFIG.auth.cookie_name,
        path="/",
        httponly=True,
        samesite="lax",
    )


class LoginLimiter:
    """In-memory failure counter for login attempts.

    One uvicorn worker is a documented requirement, so no shared backend is
    needed. Keys combine the client address and the submitted username to slow
    down both password guessing and account enumeration.
    """

    def __init__(self, limit: int = 5, window_seconds: int = 300) -> None:
        """Create a limiter with a fixed window.

        Args:
            limit: Failed attempts allowed per window.
            window_seconds: Length of the window in seconds.
        """
        self.limit = max(1, int(limit))
        self.window_seconds = max(1, int(window_seconds))
        self._lock = threading.Lock()
        self._failures: dict[str, tuple[int, float]] = {}

    def blocked_for(self, key: str) -> int:
        """Return remaining lockout seconds, or 0 when an attempt is allowed."""
        now = time.monotonic()
        with self._lock:
            failures, reset_at = self._failures.get(key, (0, 0.0))
            if failures < self.limit:
                return 0
            if reset_at <= now:
                self._failures.pop(key, None)
                return 0
            return max(1, int(reset_at - now) + 1)

    def record_failure(self, key: str) -> None:
        """Count one failed attempt and start a window when needed."""
        now = time.monotonic()
        with self._lock:
            failures, reset_at = self._failures.get(key, (0, 0.0))
            if reset_at <= now:
                failures, reset_at = 0, now + self.window_seconds
            self._failures[key] = (failures + 1, reset_at)
            if len(self._failures) > 1000:
                self._drop_expired(now)

    def reset(self, key: str) -> None:
        """Forget failures for a key after a successful login."""
        with self._lock:
            self._failures.pop(key, None)

    def _drop_expired(self, now: float) -> None:
        """Remove expired entries so memory stays bounded."""
        expired = [
            key
            for key, (_, reset_at) in self._failures.items()
            if reset_at <= now
        ]
        for key in expired:
            self._failures.pop(key, None)
