"""SQLite storage for accounts and server-side sessions.

Only password hashes and session-token hashes are stored; plain-text
passwords and raw tokens never reach the database. Accounts are soft
deleted so historical card marks keep referring to an existing username.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .. import config, messages
from ..core.time import now_iso
from .errors import AuthConflict, AuthError, AuthForbidden, AuthNotFound
from .passwords import burn_password_check, hash_password, verify_password
from .permissions import ROLE_SU, ROLES, is_role

USERNAME_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
MAX_USERNAME_LENGTH = 32
MAX_DISPLAY_NAME = 64
SCHEMA_VERSION = 2
LOGIN_FAILURE_LIMIT = 10000
LOGIN_FAILURE_RETENTION_SECONDS = 7 * 24 * 3600

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'user',
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_login_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf_token TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS login_failures (
    scope TEXT NOT NULL,
    client TEXT NOT NULL DEFAULT '',
    username TEXT NOT NULL DEFAULT '',
    failures INTEGER NOT NULL,
    window_started_at REAL NOT NULL,
    locked_until REAL NOT NULL,
    PRIMARY KEY (scope, client, username)
);
CREATE INDEX IF NOT EXISTS idx_login_failures_username
    ON login_failures(scope, username);
CREATE INDEX IF NOT EXISTS idx_login_failures_client
    ON login_failures(scope, client);
CREATE INDEX IF NOT EXISTS idx_login_failures_window
    ON login_failures(window_started_at);
"""


@dataclass(frozen=True)
class User:
    """A public account record without the password hash.

    Attributes:
        id: Database identifier.
        username: Immutable login name, also used as the marks key.
        display_name: Optional human-readable name shown in the UI.
        role: One of `su`, `admin` or `user`.
        is_active: Whether the account may sign in.
        must_change_password: Whether the next login must change the password.
        created_at: Creation timestamp.
        updated_at: Last modification timestamp.
        last_login_at: Last successful sign-in timestamp.
    """

    id: int
    username: str
    display_name: str
    role: str
    is_active: bool
    must_change_password: bool
    created_at: str
    updated_at: str
    last_login_at: str

    @property
    def label(self) -> str:
        """Return the display name with a role-aware login-name fallback."""
        if self.display_name:
            return self.display_name
        if self.role == ROLE_SU:
            return messages.ROLE_LABELS[ROLE_SU]
        return self.username


@dataclass(frozen=True)
class SessionInfo:
    """A validated server-side session.

    Attributes:
        user: Account the session belongs to.
        csrf_token: Token the client must echo on mutating requests.
        expires_at: Expiry timestamp.
    """

    user: User
    csrf_token: str
    expires_at: str


@dataclass(frozen=True)
class LoginFailure:
    """One persisted login-throttle counter.

    Attributes:
        scope: `pair`, `account` or `ip`.
        client: Source address; empty for the `account` scope.
        username: Normalized login name; empty for the `ip` scope.
        failures: Failed attempts inside the current window.
        window_started_at: Unix seconds when the window opened.
        locked_until: Unix seconds until which logins are rejected.
    """

    scope: str
    client: str
    username: str
    failures: int
    window_started_at: float
    locked_until: float


class AuthStore:
    """Persist accounts and sessions in one SQLite database."""

    def __init__(self, path: Path | None = None) -> None:
        """Open the database, creating the schema on first use.

        Args:
            path: Database file; defaults to `config.AUTH_DB_PATH`.
        """
        self.path = Path(path or config.AUTH_DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as conn:
            conn.executescript(_SCHEMA)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def _connection(
        self, immediate: bool = False
    ) -> Iterator[sqlite3.Connection]:
        """Yield a connection inside a commit-or-rollback transaction.

        Args:
            immediate: Take the write lock up front so a read-modify-write
                sequence cannot interleave with another process.
        """
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            if immediate:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ------------------------------------------------------------ 查询
    def has_su(self) -> bool:
        """Return whether the `su` account has been initialized."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM users WHERE role = ? LIMIT 1", (ROLE_SU,)
            ).fetchone()
        return row is not None

    def count_users(self) -> int:
        """Return the number of accounts, including disabled ones."""
        with self._connection() as conn:
            row = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()
        return int(row["total"])

    def get_user(self, user_id: int) -> User:
        """Return one account by database identifier.

        Args:
            user_id: Database identifier.

        Returns:
            The matching account.

        Raises:
            AuthNotFound: If no account has that identifier.
        """
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        if row is None:
            raise AuthNotFound(messages.AUTH_USER_NOT_FOUND)
        return _user(row)

    def get_user_by_username(self, username: str) -> User:
        """Return one account by login name.

        Args:
            username: Login name, matched case-insensitively.

        Returns:
            The matching account.

        Raises:
            AuthNotFound: If no account has that login name.
        """
        row = self._fetch_user_row(username)
        if row is None:
            raise AuthNotFound(messages.AUTH_USER_NOT_FOUND)
        return _user(row)

    def list_users(self) -> list[User]:
        """Return every account ordered by creation time."""
        with self._connection() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
        return [_user(row) for row in rows]

    def label_map(self) -> dict[str, str]:
        """Return login-name to display-label mappings for all accounts.

        Returns:
            A mapping for every account, including disabled ones, used to
            render historical ownership and marks.
        """
        return {user.username: user.label for user in self.list_users()}

    # ------------------------------------------------------------ 账号
    def create_user(
        self,
        username: str,
        password: str,
        role: str = "user",
        display_name: str = "",
        must_change_password: bool = True,
    ) -> User:
        """Create an account with a hashed password.

        Args:
            username: Immutable login name.
            password: Initial plain-text password.
            role: `su`, `admin` or `user`.
            display_name: Optional human-readable name.
            must_change_password: Force a password change on first login.

        Returns:
            The created account.

        Raises:
            AuthError: If the username, role or display name is invalid.
            AuthConflict: If the username is taken or `su` already exists.
        """
        name = (username or "").strip()
        if not USERNAME_RE.match(name):
            raise AuthError(messages.AUTH_USERNAME_INVALID)
        if not is_role(role):
            raise AuthError(messages.AUTH_ROLE_INVALID.format(role=role))
        display = (display_name or "").strip()
        if len(display) > MAX_DISPLAY_NAME:
            raise AuthError(
                messages.AUTH_DISPLAY_NAME_TOO_LONG.format(
                    length=MAX_DISPLAY_NAME
                )
            )
        encoded = hash_password(password)
        stamp = now_iso()
        with self._connection() as conn:
            if role == ROLE_SU:
                existing = conn.execute(
                    "SELECT 1 FROM users WHERE role = ? LIMIT 1", (ROLE_SU,)
                ).fetchone()
                if existing is not None:
                    raise AuthConflict(messages.AUTH_SU_EXISTS)
            try:
                cursor = conn.execute(
                    "INSERT INTO users (username, display_name, role,"
                    " password_hash, is_active, must_change_password,"
                    " created_at, updated_at, last_login_at)"
                    " VALUES (?, ?, ?, ?, 1, ?, ?, ?, '')",
                    (
                        name,
                        display,
                        role,
                        encoded,
                        int(must_change_password),
                        stamp,
                        stamp,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise AuthConflict(
                    messages.AUTH_USERNAME_TAKEN.format(username=name)
                ) from exc
            user_id = int(cursor.lastrowid or 0)
        return self.get_user(user_id)

    def authenticate(self, username: str, password: str) -> User | None:
        """Check a login name and password.

        Args:
            username: Login name, matched case-insensitively.
            password: Plain-text password.

        Returns:
            The account on success, or ``None`` when the credentials do not
            match.

        Raises:
            AuthError: If the credentials are valid but the account is
                disabled.
        """
        row = self._fetch_user_row(username)
        if row is None:
            burn_password_check(password)
            return None
        if not verify_password(password, row["password_hash"]):
            return None
        if not bool(row["is_active"]):
            raise AuthError(messages.AUTH_USER_DISABLED)
        return _user(row)

    def mark_login(self, user_id: int) -> None:
        """Record a successful sign-in timestamp."""
        stamp = now_iso()
        with self._connection() as conn:
            conn.execute(
                "UPDATE users SET last_login_at = ? WHERE id = ?",
                (stamp, user_id),
            )

    def update_display_name(self, user_id: int, display_name: str) -> User:
        """Change an account's display name.

        Args:
            user_id: Account to update.
            display_name: New display name, possibly empty.

        Returns:
            The updated account.

        Raises:
            AuthError: If the display name is too long.
            AuthNotFound: If the account does not exist.
        """
        display = (display_name or "").strip()
        if len(display) > MAX_DISPLAY_NAME:
            raise AuthError(
                messages.AUTH_DISPLAY_NAME_TOO_LONG.format(
                    length=MAX_DISPLAY_NAME
                )
            )
        self.get_user(user_id)
        with self._connection() as conn:
            conn.execute(
                "UPDATE users SET display_name = ?, updated_at = ?"
                " WHERE id = ?",
                (display, now_iso(), user_id),
            )
        return self.get_user(user_id)

    def set_password(
        self, user_id: int, password: str, must_change: bool = False
    ) -> User:
        """Replace a password and revoke every session of that account.

        Args:
            user_id: Account to update.
            password: New plain-text password.
            must_change: Force another change on next login.

        Returns:
            The updated account.

        Raises:
            AuthNotFound: If the account does not exist.
            AuthError: If the password is invalid.
        """
        self.get_user(user_id)
        encoded = hash_password(password)
        with self._connection() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, must_change_password = ?,"
                " updated_at = ? WHERE id = ?",
                (encoded, int(must_change), now_iso(), user_id),
            )
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        return self.get_user(user_id)

    def change_password(
        self, user_id: int, current_password: str, new_password: str
    ) -> User:
        """Replace a password after checking the current one.

        Args:
            user_id: Account to update.
            current_password: Existing password supplied by the user.
            new_password: New plain-text password.

        Returns:
            The updated account.

        Raises:
            AuthError: If the current password is wrong or the new one is
                invalid.
            AuthNotFound: If the account does not exist.
        """
        row = self._fetch_user_row_by_id(user_id)
        if row is None:
            raise AuthNotFound(messages.AUTH_USER_NOT_FOUND)
        if not verify_password(current_password, row["password_hash"]):
            raise AuthError(messages.AUTH_CURRENT_PASSWORD_INVALID)
        return self.set_password(user_id, new_password)

    def set_role(self, user_id: int, role: str) -> User:
        """Change an account's role, protecting the `su` account.

        Args:
            user_id: Account to update.
            role: New role.

        Returns:
            The updated account.

        Raises:
            AuthError: If the role is unknown.
            AuthForbidden: If the target is `su`.
            AuthNotFound: If the account does not exist.
        """
        if not is_role(role):
            raise AuthError(messages.AUTH_ROLE_INVALID.format(role=role))
        user = self.get_user(user_id)
        if user.role == ROLE_SU:
            raise AuthForbidden(messages.AUTH_SU_PROTECTED)
        with self._connection() as conn:
            conn.execute(
                "UPDATE users SET role = ?, updated_at = ? WHERE id = ?",
                (role, now_iso(), user_id),
            )
        return self.get_user(user_id)

    def set_active(self, user_id: int, active: bool) -> User:
        """Enable or disable an account, revoking sessions when disabled.

        Args:
            user_id: Account to update.
            active: New enabled state.

        Returns:
            The updated account.

        Raises:
            AuthForbidden: If the target is `su`.
            AuthNotFound: If the account does not exist.
        """
        user = self.get_user(user_id)
        if user.role == ROLE_SU:
            raise AuthForbidden(messages.AUTH_SU_PROTECTED)
        with self._connection() as conn:
            conn.execute(
                "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                (int(active), now_iso(), user_id),
            )
            if not active:
                conn.execute(
                    "DELETE FROM sessions WHERE user_id = ?", (user_id,)
                )
        return self.get_user(user_id)

    def delete_user(self, user_id: int) -> None:
        """Soft-delete an account so historical marks keep resolving.

        Args:
            user_id: Account to delete.

        Raises:
            AuthForbidden: If the target is `su`.
            AuthNotFound: If the account does not exist.
        """
        self.set_active(user_id, False)

    # ------------------------------------------------------------ 会话
    def create_session(
        self, user_id: int, ttl_seconds: int | None = None
    ) -> tuple[str, str]:
        """Create a server-side session for an account.

        Args:
            user_id: Account that signs in.
            ttl_seconds: Session lifetime; defaults to the configured value.

        Returns:
            A pair of raw session token and CSRF token. Only hashes are
            persisted.

        Raises:
            AuthNotFound: If the account does not exist.
            AuthError: If the account is disabled.
        """
        user = self.get_user(user_id)
        if not user.is_active:
            raise AuthError(messages.AUTH_USER_DISABLED)
        if ttl_seconds is None:
            ttl = config.APP_CONFIG.auth.session_ttl_hours * 3600
        else:
            ttl = ttl_seconds
        now = datetime.now().astimezone()
        expires = now + timedelta(seconds=max(0, int(ttl)))
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        stamp = now.isoformat(timespec="seconds")
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, csrf_token,"
                " created_at, last_seen_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    _hash_token(token),
                    user_id,
                    csrf,
                    stamp,
                    stamp,
                    expires.isoformat(timespec="seconds"),
                ),
            )
        return token, csrf

    def get_session(self, token: str) -> SessionInfo | None:
        """Validate a raw session token.

        Expired sessions are deleted on access. Disabled accounts lose their
        sessions immediately.

        Args:
            token: Raw token from the client cookie.

        Returns:
            The session payload, or ``None`` when it is unknown or expired.
        """
        if not token:
            return None
        token_hash = _hash_token(token)
        with self._connection() as conn:
            row = conn.execute(
                "SELECT s.token_hash, s.csrf_token, s.expires_at, u.*"
                " FROM sessions s JOIN users u ON u.id = s.user_id"
                " WHERE s.token_hash = ?",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            if not _is_future(row["expires_at"]) or not bool(row["is_active"]):
                conn.execute(
                    "DELETE FROM sessions WHERE token_hash = ?",
                    (token_hash,),
                )
                return None
            conn.execute(
                "UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?",
                (now_iso(), token_hash),
            )
        return SessionInfo(
            user=_user(row),
            csrf_token=str(row["csrf_token"]),
            expires_at=str(row["expires_at"]),
        )

    def delete_session(self, token: str) -> None:
        """Delete one session, ignoring unknown tokens."""
        if not token:
            return
        with self._connection() as conn:
            conn.execute(
                "DELETE FROM sessions WHERE token_hash = ?",
                (_hash_token(token),),
            )

    def delete_user_sessions(self, user_id: int) -> None:
        """Delete every session belonging to an account."""
        with self._connection() as conn:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    def purge_expired_sessions(self) -> int:
        """Delete expired sessions and return how many were removed."""
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT token_hash, expires_at FROM sessions"
            ).fetchall()
            expired = [
                str(row["token_hash"])
                for row in rows
                if not _is_future(str(row["expires_at"]))
            ]
            conn.executemany(
                "DELETE FROM sessions WHERE token_hash = ?",
                [(token,) for token in expired],
            )
        return len(expired)

    # ------------------------------------------------------------ 登录限流
    def get_login_failures(
        self, keys: list[tuple[str, str, str]]
    ) -> dict[str, LoginFailure]:
        """Read throttle counters for several scope keys at once.

        Args:
            keys: `(scope, client, username)` tuples; missing rows are
                omitted from the result.

        Returns:
            A mapping from scope to the stored counter.
        """
        if not keys:
            return {}
        clauses = " OR ".join(
            "(scope = ? AND client = ? AND username = ?)" for _ in keys
        )
        params: list[str] = []
        for scope, client, username in keys:
            params.extend(
                (scope, (client or "").strip(), _normalize_username(username))
            )
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT scope, client, username, failures,"
                f" window_started_at, locked_until FROM login_failures"
                f" WHERE {clauses}",
                params,
            ).fetchall()
        return {str(row["scope"]): _login_failure(row) for row in rows}

    def save_login_failures(self, states: list[LoginFailure]) -> None:
        """Insert or update throttle counters and keep the table bounded.

        Args:
            states: Counters to persist. All of them are written in one
                immediate transaction so a parallel CLI unlock cannot
                interleave between the read and the write.
        """
        if not states:
            return
        now = time.time()
        with self._connection(immediate=True) as conn:
            conn.executemany(
                "INSERT INTO login_failures (scope, client, username,"
                " failures, window_started_at, locked_until)"
                " VALUES (?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(scope, client, username) DO UPDATE SET"
                " failures = excluded.failures,"
                " window_started_at = excluded.window_started_at,"
                " locked_until = excluded.locked_until",
                [
                    (
                        state.scope,
                        state.client,
                        state.username,
                        int(state.failures),
                        float(state.window_started_at),
                        float(state.locked_until),
                    )
                    for state in states
                ],
            )
            self._trim_login_failures(conn, now)

    def reset_login_failures(self, client: str, username: str) -> int:
        """Clear the three counters a successful sign-in has just passed.

        Args:
            client: Source address of the successful request.
            username: Normalized login name that signed in.

        Returns:
            Number of deleted rows.
        """
        name = _normalize_username(username)
        with self._connection(immediate=True) as conn:
            cursor = conn.execute(
                "DELETE FROM login_failures WHERE"
                " (scope = 'pair' AND client = ? AND username = ?)"
                " OR (scope = 'account' AND username = ?)"
                " OR (scope = 'ip' AND client = ?)",
                (client, name, name, client),
            )
        return int(cursor.rowcount or 0)

    def delete_login_failures_by_username(self, username: str) -> int:
        """Delete the account row and every address pair of one login name."""
        name = _normalize_username(username)
        with self._connection(immediate=True) as conn:
            cursor = conn.execute(
                "DELETE FROM login_failures WHERE"
                " (scope = 'account' AND username = ?)"
                " OR (scope = 'pair' AND username = ?)",
                (name, name),
            )
        return int(cursor.rowcount or 0)

    def delete_login_failures_by_client(self, client: str) -> int:
        """Delete the source row and every address pair of one client."""
        value = (client or "").strip()
        with self._connection(immediate=True) as conn:
            cursor = conn.execute(
                "DELETE FROM login_failures WHERE"
                " (scope = 'ip' AND client = ?)"
                " OR (scope = 'pair' AND client = ?)",
                (value, value),
            )
        return int(cursor.rowcount or 0)

    def delete_all_login_failures(self) -> int:
        """Delete every stored login counter."""
        with self._connection(immediate=True) as conn:
            cursor = conn.execute("DELETE FROM login_failures")
        return int(cursor.rowcount or 0)

    def purge_expired_login_failures(self, now: float | None = None) -> int:
        """Delete counters whose lock and counting window are long gone.

        Args:
            now: Unix seconds used for the comparison; defaults to the
                current system clock.

        Returns:
            Number of deleted rows.
        """
        moment = time.time() if now is None else float(now)
        with self._connection(immediate=True) as conn:
            cursor = conn.execute(
                "DELETE FROM login_failures"
                " WHERE locked_until <= ? AND window_started_at <= ?",
                (moment, moment - LOGIN_FAILURE_RETENTION_SECONDS),
            )
        return int(cursor.rowcount or 0)

    def count_login_failures(self) -> int:
        """Return how many throttle rows are stored."""
        with self._connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total FROM login_failures"
            ).fetchone()
        return int(row["total"])

    def _trim_login_failures(
        self, conn: sqlite3.Connection, now: float
    ) -> None:
        """Drop stale rows, then evict the oldest scopes beyond the cap."""
        conn.execute(
            "DELETE FROM login_failures"
            " WHERE locked_until <= ? AND window_started_at <= ?",
            (now, now - LOGIN_FAILURE_RETENTION_SECONDS),
        )
        total = int(
            conn.execute(
                "SELECT COUNT(*) AS total FROM login_failures"
            ).fetchone()["total"]
        )
        excess = total - LOGIN_FAILURE_LIMIT
        if excess <= 0:
            return
        for scope in ("ip", "pair", "account"):
            if excess <= 0:
                break
            rows = conn.execute(
                "SELECT client, username FROM login_failures"
                " WHERE scope = ? ORDER BY window_started_at LIMIT ?",
                (scope, excess),
            ).fetchall()
            conn.executemany(
                "DELETE FROM login_failures"
                " WHERE scope = ? AND client = ? AND username = ?",
                [
                    (scope, str(row["client"]), str(row["username"]))
                    for row in rows
                ],
            )
            excess -= len(rows)

    # ------------------------------------------------------------ 内部
    def _fetch_user_row(self, username: str) -> sqlite3.Row | None:
        """Return a user row by normalized login name."""
        name = (username or "").strip().lower()
        if not name:
            return None
        with self._connection() as conn:
            return conn.execute(
                "SELECT * FROM users WHERE username = ?", (name,)
            ).fetchone()

    def _fetch_user_row_by_id(self, user_id: int) -> sqlite3.Row | None:
        """Return a user row by identifier."""
        with self._connection() as conn:
            return conn.execute(
                "SELECT * FROM users WHERE id = ?", (user_id,)
            ).fetchone()


def _user(row: sqlite3.Row) -> User:
    """Build a `User` from a database row."""
    return User(
        id=int(row["id"]),
        username=str(row["username"]),
        display_name=str(row["display_name"]),
        role=str(row["role"]),
        is_active=bool(row["is_active"]),
        must_change_password=bool(row["must_change_password"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        last_login_at=str(row["last_login_at"]),
    )


def _hash_token(token: str) -> str:
    """Return the SHA-256 hex digest stored for a session token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _login_failure(row: sqlite3.Row) -> LoginFailure:
    """Build a `LoginFailure` from a database row."""
    return LoginFailure(
        scope=str(row["scope"]),
        client=str(row["client"]),
        username=str(row["username"]),
        failures=int(row["failures"]),
        window_started_at=float(row["window_started_at"]),
        locked_until=float(row["locked_until"]),
    )


def _normalize_username(username: str) -> str:
    """Return the lower-case login name used in throttle keys."""
    return (username or "").strip().lower()


def _is_future(stamp: str) -> bool:
    """Return whether an ISO timestamp is still in the future."""
    try:
        moment = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    return moment > datetime.now().astimezone()


__all__ = [
    "LOGIN_FAILURE_LIMIT",
    "LOGIN_FAILURE_RETENTION_SECONDS",
    "MAX_USERNAME_LENGTH",
    "ROLES",
    "SCHEMA_VERSION",
    "AuthStore",
    "LoginFailure",
    "SessionInfo",
    "User",
]
