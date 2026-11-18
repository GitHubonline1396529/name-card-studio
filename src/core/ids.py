"""Validation patterns for card and image identifiers."""

from __future__ import annotations

import re

CARD_ID_RE = re.compile(r"^[0-9a-f]{64}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def is_card_id(value: str) -> bool:
    """Return whether `value` looks like a card ID."""
    return bool(CARD_ID_RE.match(value or ""))


def is_sha256(value: str) -> bool:
    """Return whether `value` looks like an image digest."""
    return bool(SHA_RE.match(value or ""))
