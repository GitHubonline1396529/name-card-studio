"""Cross-card duplicate detection for the Excel export.

The implementation lives in `src.core.duplicates` so the WebUI and the
export cannot drift apart.
"""

from __future__ import annotations

from ..core.duplicates import build_owners, dup_keys

__all__ = ["build_owners", "dup_keys"]
