"""Timezone-aware timestamp helpers."""

from __future__ import annotations

from datetime import datetime


def now_iso() -> str:
    """Return the current local time as an ISO-8601 string."""
    return datetime.now().astimezone().isoformat(timespec="seconds")
