"""Authentication errors shared by the store, CLI and web layer."""

from __future__ import annotations


class AuthError(Exception):
    """An expected authentication or account-management failure."""


class AuthNotFound(AuthError):
    """The requested account does not exist."""


class AuthConflict(AuthError):
    """The requested account change would break a uniqueness rule."""


class AuthUnauthorized(AuthError):
    """The caller is not authenticated or the session has expired."""


class AuthForbidden(AuthError):
    """The caller is authenticated but lacks the required role."""
