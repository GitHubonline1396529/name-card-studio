"""Tests for password hashing, account storage and role permissions."""

from __future__ import annotations

import time

import pytest

from src.auth import (
    AuthConflict,
    AuthError,
    AuthForbidden,
    AuthStore,
    can_access_settings,
    can_change_roles,
    can_edit_providers,
    can_manage_target,
    can_manage_users,
    hash_password,
    verify_password,
)
from src.auth.permissions import ROLE_ADMIN, ROLE_SU, ROLE_USER
from src.auth.store import (
    LOGIN_FAILURE_LIMIT,
    LOGIN_FAILURE_RETENTION_SECONDS,
    LoginFailure,
)


@pytest.fixture
def auth_store(isolated_config) -> AuthStore:
    """Return a store backed by the temporary data directory."""
    return AuthStore()


def test_password_roundtrip() -> None:
    """A hashed password verifies only with the original input."""
    encoded = hash_password("correct horse")
    assert encoded.startswith("scrypt$")
    assert verify_password("correct horse", encoded)
    assert not verify_password("wrong horse", encoded)


def test_password_rejects_short_and_long() -> None:
    """Passwords outside the accepted range are rejected."""
    with pytest.raises(AuthError):
        hash_password("short")
    with pytest.raises(AuthError):
        hash_password("x" * 257)


def test_password_rejects_corrupt_hash() -> None:
    """Malformed stored hashes fail closed instead of raising."""
    assert not verify_password("anything", "")
    assert not verify_password("anything", "not-a-hash")
    assert not verify_password("anything", "scrypt$1$1$1$bad$bad")


def test_create_su_only_once(auth_store: AuthStore) -> None:
    """The `su` account can be initialized exactly once."""
    user = auth_store.create_user(
        "su", "supassword", role=ROLE_SU, must_change_password=False
    )
    assert user.role == ROLE_SU
    assert auth_store.has_su()
    with pytest.raises(AuthConflict):
        auth_store.create_user("su2", "supassword", role=ROLE_SU)


def test_username_validation(auth_store: AuthStore) -> None:
    """Login names are lowercase and start with a letter."""
    with pytest.raises(AuthError):
        auth_store.create_user("Alice", "password123")
    with pytest.raises(AuthError):
        auth_store.create_user("1alice", "password123")
    with pytest.raises(AuthConflict):
        auth_store.create_user("alice", "password123")
        auth_store.create_user("alice", "password456")


def test_authenticate_is_case_insensitive(auth_store: AuthStore) -> None:
    """Stored names are lowercase but login input is normalized."""
    auth_store.create_user("alice", "password123")
    assert auth_store.authenticate("Alice", "password123").username == "alice"
    assert auth_store.authenticate("alice", "wrong") is None
    assert auth_store.authenticate("missing", "password123") is None


def test_disabled_account_cannot_login(auth_store: AuthStore) -> None:
    """Disabling an account blocks credentials that still match."""
    user = auth_store.create_user("bob", "password123")
    auth_store.set_active(user.id, False)
    with pytest.raises(AuthError):
        auth_store.authenticate("bob", "password123")


def test_su_is_protected(auth_store: AuthStore) -> None:
    """The `su` row cannot be disabled, demoted or deleted."""
    su = auth_store.create_user("su", "supassword", role=ROLE_SU)
    with pytest.raises(AuthForbidden):
        auth_store.set_active(su.id, False)
    with pytest.raises(AuthForbidden):
        auth_store.set_role(su.id, ROLE_ADMIN)
    with pytest.raises(AuthForbidden):
        auth_store.delete_user(su.id)


def test_role_change(auth_store: AuthStore) -> None:
    """An admin can be promoted to admin and demoted again."""
    user = auth_store.create_user("alice", "password123")
    assert auth_store.set_role(user.id, ROLE_ADMIN).role == ROLE_ADMIN
    assert auth_store.set_role(user.id, ROLE_USER).role == ROLE_USER
    with pytest.raises(AuthError):
        auth_store.set_role(user.id, "root")


def test_sessions_roundtrip(auth_store: AuthStore) -> None:
    """Sessions resolve to the user and the CSRF token."""
    user = auth_store.create_user("alice", "password123")
    token, csrf = auth_store.create_session(user.id, ttl_seconds=600)
    info = auth_store.get_session(token)
    assert info is not None
    assert info.user.id == user.id
    assert info.csrf_token == csrf
    auth_store.delete_session(token)
    assert auth_store.get_session(token) is None


def test_expired_session_is_rejected(auth_store: AuthStore) -> None:
    """A zero-lifetime session is already expired."""
    user = auth_store.create_user("alice", "password123")
    token, _ = auth_store.create_session(user.id, ttl_seconds=0)
    assert auth_store.get_session(token) is None


def test_disabled_account_loses_sessions(auth_store: AuthStore) -> None:
    """Disabling an account revokes its sessions immediately."""
    user = auth_store.create_user("bob", "password123")
    token, _ = auth_store.create_session(user.id, ttl_seconds=600)
    auth_store.set_active(user.id, False)
    assert auth_store.get_session(token) is None


def test_password_change_revokes_sessions(auth_store: AuthStore) -> None:
    """Changing a password invalidates existing sessions."""
    user = auth_store.create_user("alice", "password123")
    token, _ = auth_store.create_session(user.id, ttl_seconds=600)
    auth_store.set_password(user.id, "newpassword", must_change=True)
    assert auth_store.get_session(token) is None
    updated = auth_store.authenticate("alice", "newpassword")
    assert updated is not None
    assert updated.must_change_password


def test_change_password_checks_current(auth_store: AuthStore) -> None:
    """A password change requires the current password."""
    user = auth_store.create_user("alice", "password123")
    with pytest.raises(AuthError):
        auth_store.change_password(user.id, "wrong", "newpassword")
    updated = auth_store.change_password(user.id, "password123", "newpassword")
    assert updated.id == user.id


def test_purge_expired_sessions(auth_store: AuthStore) -> None:
    """Expired sessions are removed by the maintenance helper."""
    user = auth_store.create_user("alice", "password123")
    auth_store.create_session(user.id, ttl_seconds=0)
    assert auth_store.purge_expired_sessions() == 1
    assert auth_store.purge_expired_sessions() == 0


def test_permissions() -> None:
    """Role helpers follow the confirmed permission matrix."""
    assert can_manage_users(ROLE_SU)
    assert can_manage_users(ROLE_ADMIN)
    assert not can_manage_users(ROLE_USER)
    assert can_manage_target(ROLE_SU, ROLE_ADMIN)
    assert not can_manage_target(ROLE_SU, ROLE_SU)
    assert can_manage_target(ROLE_ADMIN, ROLE_USER)
    assert not can_manage_target(ROLE_ADMIN, ROLE_ADMIN)
    assert not can_manage_target(ROLE_USER, ROLE_USER)
    assert can_change_roles(ROLE_SU)
    assert not can_change_roles(ROLE_ADMIN)
    assert can_access_settings(ROLE_ADMIN)
    assert not can_access_settings(ROLE_USER)
    assert can_edit_providers(ROLE_ADMIN)
    assert not can_edit_providers(ROLE_USER)


def _failure(
    scope: str,
    client: str,
    username: str,
    failures: int = 1,
    window_started_at: float | None = None,
    locked_until: float = 0.0,
) -> LoginFailure:
    """Build a throttle row for the store tests."""
    return LoginFailure(
        scope=scope,
        client=client,
        username=username,
        failures=failures,
        window_started_at=(
            time.time() if window_started_at is None else window_started_at
        ),
        locked_until=locked_until,
    )


def test_login_failures_roundtrip(auth_store: AuthStore) -> None:
    """Counters can be written and read back by scope key."""
    rows = [
        _failure("pair", "10.0.0.1", "alice", failures=3),
        _failure("account", "", "alice", failures=4),
        _failure("ip", "10.0.0.1", "", failures=5),
    ]
    auth_store.save_login_failures(rows)

    read = auth_store.get_login_failures(
        [
            ("pair", "10.0.0.1", "alice"),
            ("account", "", "ALICE"),
            ("ip", "10.0.0.1", ""),
        ]
    )

    assert read["pair"].failures == 3
    assert read["account"].username == "alice"
    assert read["ip"].client == "10.0.0.1"


def test_login_failures_normalize_usernames(auth_store: AuthStore) -> None:
    """Lookups and deletes match the case `authenticate` stores."""
    auth_store.save_login_failures(
        [
            _failure("account", "", "alice"),
            _failure("pair", "10.0.0.1", "alice"),
        ]
    )

    assert auth_store.delete_login_failures_by_username("  Alice  ") == 2
    assert auth_store.count_login_failures() == 0


def test_delete_login_failures_by_client(auth_store: AuthStore) -> None:
    """Clearing one source keeps other accounts and addresses."""
    auth_store.save_login_failures(
        [
            _failure("ip", "10.0.0.1", ""),
            _failure("pair", "10.0.0.1", "alice"),
            _failure("account", "", "alice"),
        ]
    )

    assert auth_store.delete_login_failures_by_client("10.0.0.1") == 2
    remaining = auth_store.get_login_failures([("account", "", "alice")])
    assert set(remaining) == {"account"}


def test_delete_all_login_failures(auth_store: AuthStore) -> None:
    """The maintenance helper empties the table."""
    auth_store.save_login_failures(
        [_failure("account", "", "alice"), _failure("ip", "10.0.0.1", "")]
    )

    assert auth_store.delete_all_login_failures() == 2
    assert auth_store.delete_all_login_failures() == 0


def test_purge_expired_login_failures(auth_store: AuthStore) -> None:
    """Old unlocked rows are removed; locked rows are kept."""
    now = time.time()
    auth_store.save_login_failures(
        [
            _failure("ip", "10.0.0.1", "", window_started_at=now),
            _failure("account", "", "alice", window_started_at=now),
        ]
    )
    auth_store.save_login_failures(
        [
            _failure(
                "ip",
                "10.0.0.2",
                "",
                locked_until=now + LOGIN_FAILURE_RETENTION_SECONDS + 100,
            )
        ]
    )

    removed = auth_store.purge_expired_login_failures(
        now + LOGIN_FAILURE_RETENTION_SECONDS + 1
    )

    assert removed == 2
    assert auth_store.count_login_failures() == 1


def test_login_failure_table_stays_bounded(auth_store: AuthStore) -> None:
    """The oldest source rows are evicted before account rows."""
    now = time.time()
    total = LOGIN_FAILURE_LIMIT + 4
    rows: list[LoginFailure] = []
    for index in range(total):
        if index % 2 == 0:
            rows.append(
                _failure(
                    "ip",
                    f"10.1.{index // 200}.{index % 200}",
                    "",
                    window_started_at=now + index,
                )
            )
        else:
            rows.append(
                _failure(
                    "account", "", f"user{index}", window_started_at=now + index
                )
            )

    auth_store.save_login_failures(rows)

    assert auth_store.count_login_failures() == LOGIN_FAILURE_LIMIT
    remaining = auth_store.get_login_failures([("account", "", "user1")])
    assert set(remaining) == {"account"}


def test_authenticate_burns_unknown_user(
    auth_store: AuthStore, monkeypatch
) -> None:
    """A missing account still pays the scrypt cost once."""
    calls = []
    monkeypatch.setattr(
        "src.auth.store.burn_password_check",
        lambda password: calls.append(password),
    )

    assert auth_store.authenticate("nobody", "whatever") is None
    assert calls == ["whatever"]


def test_authenticate_skips_burn_for_known_user(
    auth_store: AuthStore, monkeypatch
) -> None:
    """An existing account only runs the real password check."""
    auth_store.create_user("alice", "password123", must_change_password=False)
    calls = []
    monkeypatch.setattr(
        "src.auth.store.burn_password_check",
        lambda password: calls.append(password),
    )

    assert auth_store.authenticate("alice", "wrong-password") is None
    assert calls == []
