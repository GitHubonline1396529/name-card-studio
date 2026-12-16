"""Card error-list maintenance shared by services."""

from __future__ import annotations

MAX_CARD_ERRORS = 20


def append_card_error(errors: list[str] | None, message: str) -> list[str]:
    """Return the error list with `message` as the latest unique entry.

    Exact duplicates are collapsed across the whole list, and a repeated
    message moves to the end so the most recent occurrence stays visible
    within the size limit.

    Args:
        errors: Existing error messages from `meta.json`, if any.
        message: New user-visible failure message to record.

    Returns:
        A new list containing at most `MAX_CARD_ERRORS` unique messages.
    """
    updated: list[str] = []
    for raw in [*(errors or []), message]:
        item = str(raw)
        if item in updated:
            updated.remove(item)
        updated.append(item)
    return updated[-MAX_CARD_ERRORS:]
