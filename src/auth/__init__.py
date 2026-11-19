"""Authentication package: accounts, sessions, roles and permissions."""

from __future__ import annotations

from .errors import (
    AuthConflict,
    AuthError,
    AuthForbidden,
    AuthNotFound,
    AuthUnauthorized,
)
from .passwords import (
    MIN_PASSWORD_LENGTH,
    hash_password,
    validate_password,
    verify_password,
)
from .permissions import (
    ROLE_ADMIN,
    ROLE_SU,
    ROLE_USER,
    ROLES,
    can_access_settings,
    can_change_roles,
    can_edit_providers,
    can_manage_target,
    can_manage_users,
    is_role,
)
from .store import AuthStore, SessionInfo, User

__all__ = [
    "MIN_PASSWORD_LENGTH",
    "ROLES",
    "ROLE_ADMIN",
    "ROLE_SU",
    "ROLE_USER",
    "AuthConflict",
    "AuthError",
    "AuthForbidden",
    "AuthNotFound",
    "AuthStore",
    "AuthUnauthorized",
    "SessionInfo",
    "User",
    "can_access_settings",
    "can_change_roles",
    "can_edit_providers",
    "can_manage_target",
    "can_manage_users",
    "hash_password",
    "is_role",
    "validate_password",
    "verify_password",
]
