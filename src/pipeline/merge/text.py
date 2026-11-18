"""Text normalization and matching helpers used by the merge step."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter


def norm(text: str) -> str:
    """Normalize text for comparison: drop spaces/punctuation, unify width."""
    s = unicodedata.normalize("NFKC", text or "").lower()
    return re.sub(r"[^0-9a-z\u4e00-\u9fa5]+", "", s)


def split_values(value: str) -> list[str]:
    """Split a multi-value cell on `/` or `;` and trim each part."""
    if not value:
        return []
    return [v.strip() for v in re.split(r"\s*/\s*|\s*;\s*", value) if v.strip()]


def ground(
    value: str, raw: str, *, short_exact: bool = True, min_ratio: float = 0.85
) -> tuple[bool, bool]:
    """Check that an LLM value really appears in the OCR text.

    Returns `(accepted, exact_match)`. An exact match is a plain substring;
    otherwise the character coverage ratio is used to tolerate OCR line breaks,
    spaces and punctuation while still rejecting invented values.
    """
    v, r = norm(value), norm(raw)
    if not v or len(v) < 2:
        return False, False
    if v in r:
        return True, True
    if len(v) <= 4 and short_exact:
        # 短字段（尤其是名字）必须精确出现，防止两个常见字凑出一个不存在的人名
        return False, False
    counter_v, counter_r = Counter(v), Counter(r)
    covered = sum(min(counter_v[ch], counter_r[ch]) for ch in counter_v)
    ratio = covered / len(v)
    return ratio >= min_ratio, False


def has_overlap(value: str, raw: str, n: int = 2) -> bool:
    """Check whether a summary shares at least one n-gram with the source.

    Uses 2-grams instead of single characters so invented content that only
    reuses common characters cannot slip through. Strings that are already a
    substring, or shorter than `n`, count as overlapping.
    """
    v, r = norm(value), norm(raw)
    if not v or not r:
        return False
    if v in r:
        return True
    if len(v) < n:
        return False
    return any(v[i : i + n] in r for i in range(len(v) - n + 1))


SUMMARY_MAX_CHARS = 80


def clean_summary(value: str) -> str:
    """Collapse a free-form business summary into one bounded line."""
    text = re.sub(r"\s*\n\s*", " ", value or "")
    text = re.sub(r"[ \t]{2,}", " ", text).strip(" ：:;,，、")
    if len(text) > SUMMARY_MAX_CHARS:
        text = text[:SUMMARY_MAX_CHARS].rstrip("，、；;:： ")
    return text


def is_subsequence_of_line(value: str, raw_text: str) -> bool:
    """Return whether `value` appears in order inside one source line."""
    v = norm(value)
    if not v:
        return False
    for line in (raw_text or "").splitlines():
        chars = iter(norm(line))
        if all(ch in chars for ch in v):
            return True
    return False
