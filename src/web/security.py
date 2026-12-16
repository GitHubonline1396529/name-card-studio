"""Session cookies, request guards and login throttling.

The middleware in `src.web.app` uses these helpers to resolve the current
account on every request, so route modules only have to ask for a `User`
dependency instead of re-parsing cookies.
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass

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
from ..auth.store import LoginFailure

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

    uvicorn rewrites `request.url.scheme` from `X-Forwarded-Proto` only when
    the direct peer is listed in `web.trusted_proxies`. Reading the header
    here again would let any client claim HTTPS, so the scheme is the only
    source of truth.
    """
    return request.url.scheme == "https"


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


@dataclass(frozen=True)
class _Policy:
    """One throttle dimension.

    Attributes:
        limit: Failed attempts that trigger a lockout.
        window_seconds: Length of the counting window.
        lock_seconds: How long logins stay blocked.
    """

    limit: int
    window_seconds: int
    lock_seconds: int


@dataclass(frozen=True)
class _Counter:
    """Mutable-in-spirit throttle state for one scope."""

    failures: int = 0
    window_started_at: float = 0.0
    locked_until: float = 0.0


def _advance(counter: _Counter, policy: _Policy, now: float) -> _Counter:
    """Return the counter after one more failed attempt.

    An expired lock starts a fresh window, and an expired window drops the
    old failures, so a lockout never accumulates forever.

    Args:
        counter: Current state, possibly from an earlier window.
        policy: Threshold and durations of this scope.
        now: Unix seconds.

    Returns:
        The next state; `locked_until` is set when the limit is reached.
    """
    if counter.locked_until > now:
        return counter
    if counter.locked_until > 0.0:
        counter = _Counter()
    if now - counter.window_started_at >= policy.window_seconds:
        counter = _Counter(window_started_at=now)
    failures = counter.failures + 1
    locked_until = 0.0
    if failures >= policy.limit:
        locked_until = now + policy.lock_seconds
    return _Counter(failures, counter.window_started_at, locked_until)


def _remaining(counter: LoginFailure, now: float) -> int:
    """Return whole seconds left on a lock, or 0 when it has expired."""
    if counter.locked_until <= now:
        return 0
    return max(1, int(counter.locked_until - now) + 1)


class LoginLimiter:
    """Persistent failure counters for login attempts.

    Three scopes are evaluated on every attempt and the longest remaining
    lock wins:

    - `pair`: client address and submitted login name.
    - `account`: submitted login name across every address.
    - `ip`: client address across every login name.

    State lives in `data/auth.db` so it survives restarts and the local
    `user unlock` command can clear it while the WebUI keeps running. A
    successful sign-in clears all three records for that client and name.
    """

    def __init__(self, settings: config.AuthConfig, store: AuthStore) -> None:
        """Create a limiter that reads and writes the shared database.

        Args:
            settings: Thresholds and durations from `auth.login_*`.
            store: Account store that owns `login_failures`.
        """
        self.store = store
        self._policies = {
            "pair": _Policy(
                max(1, int(settings.login_pair_limit)),
                max(1, int(settings.login_pair_window_seconds)),
                max(1, int(settings.login_pair_lock_seconds)),
            ),
            "account": _Policy(
                max(1, int(settings.login_account_limit)),
                max(1, int(settings.login_account_window_seconds)),
                max(1, int(settings.login_account_lock_seconds)),
            ),
            "ip": _Policy(
                max(1, int(settings.login_ip_limit)),
                max(1, int(settings.login_ip_window_seconds)),
                max(1, int(settings.login_ip_lock_seconds)),
            ),
        }
        self._lock = threading.Lock()

    def retry_after(self, client: str, username: str = "") -> int:
        """Return the longest remaining lock in seconds, or 0 when allowed.

        Args:
            client: Direct peer address, already resolved through the proxy
                trust list.
            username: Submitted login name; empty checks the source scope
                only.
        """
        now = time.time()
        keys = self._keys(client, username)
        states = self.store.get_login_failures(
            [(scope, *key) for scope, key in keys.items()]
        )
        remaining = 0
        for state in states.values():
            remaining = max(remaining, _remaining(state, now))
        return remaining

    def record_failure(self, client: str, username: str) -> None:
        """Count one failed attempt against all three scopes."""
        with self._lock:
            self._record(client, username, scopes=("pair", "account", "ip"))

    def record_source_failure(self, client: str) -> None:
        """Count only the source scope, for unbounded login names.

        Args:
            client: Direct peer address.
        """
        with self._lock:
            self._record(client, "", scopes=("ip",))

    def reset(self, client: str, username: str) -> None:
        """Forget the failed attempts of a successful sign-in."""
        self.store.reset_login_failures(client, username)

    def _record(
        self, client: str, username: str, scopes: tuple[str, ...]
    ) -> None:
        """Advance the selected scopes and persist them in one transaction."""
        now = time.time()
        keys = self._keys(client, username)
        selected = tuple(scope for scope in scopes if scope in keys)
        states = self.store.get_login_failures(
            [(scope, *keys[scope]) for scope in selected]
        )
        saved: list[LoginFailure] = []
        for scope in selected:
            key_client, key_name = keys[scope]
            current = states.get(scope) or LoginFailure(
                scope, key_client, key_name, 0, 0.0, 0.0
            )
            next_state = _advance(
                _Counter(
                    current.failures,
                    current.window_started_at,
                    current.locked_until,
                ),
                self._policies[scope],
                now,
            )
            saved.append(
                LoginFailure(
                    scope,
                    key_client,
                    key_name,
                    next_state.failures,
                    next_state.window_started_at,
                    next_state.locked_until,
                )
            )
        self.store.save_login_failures(saved)

    def _keys(self, client: str, username: str) -> dict[str, tuple[str, str]]:
        """Map each scope to its `(client, username)` database key."""
        name = (username or "").strip().lower()
        keys: dict[str, tuple[str, str]] = {"ip": (client, "")}
        if name:
            keys["pair"] = (client, name)
            keys["account"] = ("", name)
        return keys
