"""Dynamic duplicate detection shared by the API and the Excel export.

Nothing is persisted: every call derives the duplicate graph from the cards
that currently exist. A card is a canonical card for a dedupe key while it is
the earliest card holding that key; cards that are canonical for at least one
key are protected from the "delete any duplicate" exception.
"""

from __future__ import annotations

from ..pipeline import fields, merge


def dup_keys(record: dict[str, str]) -> list[str]:
    """Build dedupe keys for cross-card checks: mobile, email, name+company.

    Landlines are excluded because colleagues at one company often share a
    switchboard, which would wrongly mark different people as duplicates.
    """
    keys: list[str] = []
    for mobile in merge.split_values(record.get("mobile", "")):
        digits = fields.digits_only(mobile)
        if len(digits) == 11:
            keys.append(f"mobile:{digits}")
    for email in merge.split_values(record.get("email", "")):
        keys.append(f"email:{email.lower()}")
    name, company = (
        merge.norm(record.get("name", "")),
        merge.norm(record.get("company", "")),
    )
    if name and company:
        keys.append(f"nc:{name}|{company[:16]}")
    return list(dict.fromkeys(keys))


def build_owners(cards: list[dict]) -> dict[str, set[str]]:
    """Map every dedupe key to the set of card IDs that contain it."""
    owners: dict[str, set[str]] = {}
    for meta in cards:
        for entry in meta.get("entries", []):
            for key in dup_keys(entry):
                owners.setdefault(key, set()).add(meta["id"])
    return owners


def _order(meta: dict) -> tuple[str, str]:
    """Sort key: creation time first, then card ID for a stable tie-break."""
    return str(meta.get("created_at") or ""), str(meta.get("id") or "")


def canonical_cards(cards: list[dict]) -> dict[str, str]:
    """Return the canonical card of every duplicate group.

    Args:
        cards: Card metadata objects.

    Returns:
        A mapping from dedupe key to the ID of the earliest card holding it.
    """
    owners = build_owners(cards)
    by_id = {meta["id"]: meta for meta in cards}
    canonical: dict[str, str] = {}
    for key, card_ids in owners.items():
        if len(card_ids) > 1:
            canonical[key] = min(card_ids, key=lambda cid: _order(by_id[cid]))
    return canonical


def duplicate_index(cards: list[dict]) -> dict[str, dict]:
    """Describe which cards are deletable duplicates.

    Args:
        cards: Card metadata objects.

    Returns:
        A mapping from card ID to `{"is_duplicate", "duplicate_of"}`. Cards
        without duplicate peers are omitted, so callers can use an empty
        fallback. A card that is canonical for any shared key is never
        reported as a duplicate.
    """
    owners = build_owners(cards)
    by_id = {meta["id"]: meta for meta in cards}
    canonical = canonical_cards(cards)
    out: dict[str, dict] = {}
    for cid, meta in by_id.items():
        keys = {
            key
            for entry in meta.get("entries", [])
            for key in dup_keys(entry)
            if len(owners.get(key, ())) > 1
        }
        if not keys:
            continue
        if any(canonical.get(key) == cid for key in keys):
            continue
        parents = {
            canonical[key]
            for key in keys
            if key in canonical and canonical[key] != cid
        }
        if not parents:
            continue
        parent = min(parents, key=lambda other: _order(by_id[other]))
        out[cid] = {"is_duplicate": True, "duplicate_of": parent}
    return out
