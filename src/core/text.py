"""Small text helpers shared by storage and the pipeline."""

from __future__ import annotations

import re

# Legacy QR payloads carried a Chinese kind prefix; the kind is now a
# separate field, so strip the prefix before display or export.
QR_PREFIX_RE = re.compile(r"^\s*(?:个人微信|企业微信)\s+")


def clean_qr_wx(value: str) -> str:
    """Remove legacy kind prefixes from one or more QR payload lines."""
    lines = [
        QR_PREFIX_RE.sub("", line).strip()
        for line in str(value or "").splitlines()
    ]
    return "\n".join(line for line in lines if line)
