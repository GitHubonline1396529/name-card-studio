"""Role constants and permission checks for the three-tier model.

Roles are ordered ``su`` > ``admin`` > ``user``. The rules here are pure
functions so routes, CLI commands and tests share one definition.
"""

from __future__ import annotations

ROLE_SU = "su"
ROLE_ADMIN = "admin"
ROLE_USER = "user"
ROLES: tuple[str, ...] = (ROLE_SU, ROLE_ADMIN, ROLE_USER)


def is_role(value: str) -> bool:
    """Return whether a string is a known role name.

    Args:
        value: Candidate role name.

    Returns:
        ``True`` for `su`, `admin` and `user`.
    """
    return value in ROLES


def can_manage_users(actor_role: str) -> bool:
    """Return whether a role may open the user-management module."""
    return actor_role in {ROLE_SU, ROLE_ADMIN}


def can_manage_target(actor_role: str, target_role: str) -> bool:
    """Return whether an actor may modify a specific account.

    Args:
        actor_role: Role of the signed-in user.
        target_role: Role of the account being changed.

    Returns:
        `su` may manage everyone except other `su` accounts; `admin` may
        manage normal users only.
    """
    if actor_role == ROLE_SU:
        return target_role != ROLE_SU
    if actor_role == ROLE_ADMIN:
        return target_role == ROLE_USER
    return False


def can_change_roles(actor_role: str) -> bool:
    """Return whether a role may promote or demote accounts."""
    return actor_role == ROLE_SU


def can_access_settings(actor_role: str) -> bool:
    """Return whether a role may read and write application settings."""
    return actor_role in {ROLE_SU, ROLE_ADMIN}


def can_edit_providers(actor_role: str) -> bool:
    """Return whether a role may edit providers or control local servers."""
    return actor_role in {ROLE_SU, ROLE_ADMIN}
