"""Ownership rules shared by the card and image endpoints.

Card ownership comes from `created_by`, which is fixed when the card is
created, and from the optional `cooperator` assignment, which represents the
final customer owner. Admins may clean up anything, while a normal user may
delete their own cards, cards assigned to them, or a non-canonical duplicate.
The WebUI only mirrors `can_delete`; the server always re-checks it.
"""

from __future__ import annotations

from ..auth.permissions import ROLE_ADMIN, ROLE_SU


def can_delete(
    meta: dict,
    username: str,
    role: str,
    *,
    is_duplicate: bool = False,
) -> bool:
    """Return whether an account may delete a card or one of its images.

    Args:
        meta: Card metadata holding `created_by` and `cooperator`.
        username: Login name of the caller.
        role: Role of the caller.
        is_duplicate: Whether the card is a non-canonical duplicate.

    Returns:
        `True` for the uploader, the cooperating salesperson, admins, `su`
        and duplicate exception cards; `False` otherwise.
    """
    if role in {ROLE_SU, ROLE_ADMIN}:
        return True
    if not username:
        return bool(is_duplicate)
    if meta.get("created_by") == username:
        return True
    if meta.get("cooperator") == username:
        return True
    return bool(is_duplicate)


def can_assign_cooperator(meta: dict, username: str, role: str) -> bool:
    """Return whether an account may change a card's cooperating salesperson.

    Administrators may change any card. A normal user may change only cards
    they uploaded, and can then assign any active account or clear the value.

    Args:
        meta: Card metadata holding `created_by`.
        username: Login name of the caller.
        role: Role of the caller.

    Returns:
        `True` when the caller may change this card's assignment.
    """
    if role in {ROLE_SU, ROLE_ADMIN}:
        return True
    return bool(username) and meta.get("created_by") == username
