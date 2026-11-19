"""Deletion rules shared by the card and image endpoints.

Card ownership comes from `created_by`, which is fixed when the card is
created. Admins may clean up anything, while a normal user may delete their
own cards or a non-canonical duplicate. The WebUI only mirrors
`can_delete`; the server always re-checks it.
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
        meta: Card metadata holding `created_by`.
        username: Login name of the caller.
        role: Role of the caller.
        is_duplicate: Whether the card is a non-canonical duplicate.

    Returns:
        `True` for the card owner, admins, `su` and duplicate exception
        cards; `False` otherwise.
    """
    if role in {ROLE_SU, ROLE_ADMIN}:
        return True
    if username and meta.get("created_by") == username:
        return True
    return bool(is_duplicate)
