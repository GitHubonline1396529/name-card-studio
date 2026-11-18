"""Effective manual-review state shared by storage, export and the API.

Review reasons stay in `entries[].review_reasons` even after a card is
checked. Once `reviewed` is true, callers must treat those reasons as
resolved, so the WebUI and the workbook stop showing them while the raw
metadata keeps them for later un-review.
"""

from __future__ import annotations


def entry_review_reasons(meta: dict, entry: dict) -> list[str]:
    """Return the review reasons of one entry that still apply.

    Args:
        meta: Card metadata holding the card-level review flag.
        entry: One entry of `meta["entries"]`.

    Returns:
        Reasons in their original order, or an empty list once reviewed.
    """
    if meta.get("reviewed") or not isinstance(entry, dict):
        return []
    raw = entry.get("review_reasons") or []
    return [str(reason) for reason in raw if reason]


def entry_needs_review(meta: dict, entry: dict) -> bool:
    """Return whether one entry still needs manual review.

    Args:
        meta: Card metadata holding the card-level review flag.
        entry: One entry of `meta["entries"]`.

    Returns:
        `False` once reviewed, otherwise whether the entry is flagged.
    """
    if meta.get("reviewed") or not isinstance(entry, dict):
        return False
    return bool(entry.get("needs_review")) or bool(
        entry_review_reasons(meta, entry)
    )


def card_review_reasons(meta: dict) -> list[str]:
    """Return the de-duplicated review reasons of a whole card.

    Args:
        meta: Card metadata holding the entries.

    Returns:
        De-duplicated reasons, or an empty list once reviewed.
    """
    reasons: list[str] = []
    for entry in meta.get("entries") or []:
        for reason in entry_review_reasons(meta, entry):
            if reason not in reasons:
                reasons.append(reason)
    return reasons


def card_needs_review(meta: dict) -> bool:
    """Return whether any entry of a card still needs manual review.

    Args:
        meta: Card metadata holding the entries.

    Returns:
        `True` when an unreviewed entry is flagged.
    """
    return any(
        entry_needs_review(meta, entry) for entry in (meta.get("entries") or [])
    )
