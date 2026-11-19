"""Per-user WeChat contact marks stored inside one card's metadata.

`wechat_marks` is the source of truth for the four salesperson columns. The
legacy card-level `wechat_contact` field is only kept for rollback and for
reading cards written by older versions; the helpers here never touch it.

A missing username means "unmarked": choosing `未标记` deletes the entry
instead of storing a fifth status, so the four exported lists stay derived.
"""

from __future__ import annotations

from .. import config
from ..core.time import now_iso

UNSET = config.WECHAT_MARK_UNSET
STATUSES = config.WECHAT_MARK_OPTIONS
CHOICES = config.WECHAT_MARK_CHOICES


def _records(meta: dict) -> dict[str, dict[str, str]]:
    """Return the valid per-user records of a card.

    Args:
        meta: Card metadata that may or may not carry `wechat_marks`.

    Returns:
        A fresh mapping from username to `{"status", "updated_at"}`, with
        malformed entries dropped.
    """
    raw = meta.get("wechat_marks")
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, str]] = {}
    for username, record in raw.items():
        if not isinstance(username, str) or not isinstance(record, dict):
            continue
        status = record.get("status")
        if status not in STATUSES:
            continue
        out[username] = {
            "status": str(status),
            "updated_at": str(record.get("updated_at") or ""),
        }
    return out


def user_mark(meta: dict, username: str) -> str:
    """Return one user's WeChat contact status on a card.

    Args:
        meta: Card metadata.
        username: Immutable login name of the viewer.

    Returns:
        One of the four statuses, or `未标记` when the user has no record.
    """
    if not username:
        return UNSET
    record = _records(meta).get(username)
    return record["status"] if record else UNSET


def set_user_mark(meta: dict, username: str, status: str) -> bool:
    """Set or clear one user's WeChat contact status in place.

    Args:
        meta: Card metadata to mutate.
        username: Immutable login name of the owner of the mark.
        status: One of the four statuses or `未标记`.

    Returns:
        Whether the card metadata changed.

    Raises:
        ValueError: If the username is empty or the status is unknown.
    """
    if not username:
        raise ValueError("username is required")
    if status not in CHOICES:
        raise ValueError(f"invalid WeChat status: {status}")
    records = _records(meta)
    before = records.get(username, {}).get("status", UNSET)
    if status == UNSET:
        if username in records:
            records.pop(username)
            meta["wechat_marks"] = records
            return True
        return False
    if before == status:
        return False
    records[username] = {"status": status, "updated_at": now_iso()}
    meta["wechat_marks"] = records
    return True


def mark_summary(meta: dict) -> dict[str, list[str]]:
    """Group the users holding each status, used by the export and WebUI.

    Args:
        meta: Card metadata.

    Returns:
        A mapping with one entry per status. Usernames are sorted so the
        payload is stable across requests.
    """
    summary: dict[str, list[str]] = {status: [] for status in STATUSES}
    for username, record in _records(meta).items():
        summary[record["status"]].append(username)
    for users in summary.values():
        users.sort()
    return summary


def marked_users(meta: dict, username: str) -> bool:
    """Return whether one user has marked the card.

    Args:
        meta: Card metadata.
        username: Immutable login name.

    Returns:
        `True` when the user has a record on the card.
    """
    return user_mark(meta, username) != UNSET


def clear_user(meta: dict, username: str) -> bool:
    """Drop one user's mark, for example when an account is deleted.

    Args:
        meta: Card metadata to mutate.
        username: Immutable login name.

    Returns:
        Whether an entry was removed.
    """
    return set_user_mark(meta, username, UNSET)
