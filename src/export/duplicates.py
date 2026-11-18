"""Cross-card duplicate detection for the Excel export."""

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
    return keys


def build_owners(cards: list[dict]) -> dict[str, set[str]]:
    """Map every dedupe key to the set of card IDs that contain it."""
    owners: dict[str, set[str]] = {}
    for meta in cards:
        for entry in meta.get("entries", []):
            for key in dup_keys(entry):
                owners.setdefault(key, set()).add(meta["id"])
    return owners
