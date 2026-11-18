"""Rule-based field extraction.

Contact fields (phone, email, website, WeChat, fax) are extracted
deterministically with regular expressions; the LLM only handles semantic
fields. Public names are re-exported here so callers can keep using
`fields.extract`, `fields.normalize_mobile` and friends.
"""

from __future__ import annotations

from ...core.text import clean_qr_wx
from .address import address_candidates, looks_like_address
from .extract import extract, guess_fields, is_contact_field
from .model import RuleResult
from .normalize import (
    EMAIL_RE,
    HOTLINE_RE,
    INTL_LANDLINE_RE,
    LANDLINE_RE,
    MOBILE_RE,
    URL_RE,
    digits_only,
    fix_email,
    flatten,
    normalize_hotline,
    normalize_landline,
    normalize_mobile,
    normalize_text,
    normalize_url,
)
from .semantic import (
    CJK_ONLY_RE,
    COMPANY_RE,
    DEPT_RE,
    FAX_RE,
    NAME_STOPWORDS,
    TITLE_RE,
    WECHAT_RE,
)

__all__ = [
    "CJK_ONLY_RE",
    "COMPANY_RE",
    "DEPT_RE",
    "EMAIL_RE",
    "FAX_RE",
    "HOTLINE_RE",
    "INTL_LANDLINE_RE",
    "LANDLINE_RE",
    "MOBILE_RE",
    "NAME_STOPWORDS",
    "TITLE_RE",
    "URL_RE",
    "WECHAT_RE",
    "RuleResult",
    "address_candidates",
    "clean_qr_wx",
    "digits_only",
    "extract",
    "fix_email",
    "flatten",
    "guess_fields",
    "is_contact_field",
    "looks_like_address",
    "normalize_hotline",
    "normalize_landline",
    "normalize_mobile",
    "normalize_text",
    "normalize_url",
]
