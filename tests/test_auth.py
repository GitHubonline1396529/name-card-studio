"""Tests for password hashing, account storage and role permissions."""

from __future__ import annotations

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
