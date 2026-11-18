"""Deterministic language preference checks for merged semantic fields.

The prompt asks the model to prefer one language, but models still pick the
English variant when a card prints both. This module adds a safety net:
wrong-language values are replaced with a nearby candidate from the OCR text
when that is unambiguous, and every remaining bilingual ambiguity becomes a
review reason instead of being silently accepted.

Only semantic fields take part. Addresses keep their printed form and contact
fields are rule-based, so neither is ever rewritten here.
"""

from __future__ import annotations

import logging
import re

from ... import config, messages
from .. import fields
from .semantic import looks_like_slogan
from .text import norm
from .title import is_title_like

log = logging.getLogger(__name__)

CJK_RE = re.compile(r"[\u4e00-\u9fa5]")
LATIN_RE = re.compile(r"[A-Za-z]")
EN_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'’-]{1,29}$")
PARTS_RE = re.compile(r"\s*[·•|｜/]\s*")

# 支持的语言代码 -> 判定语言所需的字符脚本
LANGUAGES = {"zh": "cjk", "en": "latin"}

# 语义字段：只有这些字段参与语言偏好检查
ROLE_FIELDS = ("name", "company", "department", "title")

_warned: set[str] = set()


def script_of(value: str) -> str:
    """Return the script profile of one field value.

    Args:
        value: Text to inspect.

    Returns:
        `cjk`, `latin`, `mixed` when both scripts appear, or an empty string
        for values without letters.
    """
    text = value or ""
    has_cjk = bool(CJK_RE.search(text))
    has_latin = bool(LATIN_RE.search(text))
    if has_cjk and has_latin:
        return "mixed"
    if has_cjk:
        return "cjk"
    if has_latin:
        return "latin"
    return ""


def matches_language(value: str, language: str) -> bool:
    """Return whether a value is acceptable for the preferred language.

    Empty values always match so missing fields do not create review noise.
    For `zh` a value containing any Chinese character counts as compliant,
    which keeps mixed values such as `IT 经理` untouched.

    Args:
        value: Field value to check.
        language: Preferred language code.

    Returns:
        `True` when the value already uses the preferred language.
    """
    text = (value or "").strip()
    if not text:
        return True
    if language == "zh":
        return bool(CJK_RE.search(text))
    if language == "en":
        return bool(LATIN_RE.search(text)) and not CJK_RE.search(text)
    return True


def prefer_fields(
    record: dict[str, str],
    raw_text: str,
    hints: dict[str, list[str]],
    reasons: list[str],
) -> None:
    """Replace wrong-language role fields and record review reasons.

    Args:
        record: Merged record mutated in place.
        raw_text: Combined OCR text used as the candidate source.
        hints: Layout hints produced by `fields.extract`.
        reasons: Review reasons appended in place.
    """
    language = _active_language(raw_text)
    if not language:
        return
    lines = _lines(raw_text)
    target = _label(language)
    for field in ROLE_FIELDS:
        value = (record.get(field) or "").strip()
        if not value or matches_language(value, language):
            continue
        candidates = [
            candidate
            for candidate in _source_candidates(field, hints)
            if _valid_candidate(field, candidate, record, hints, language)
        ]
        if field == "company":
            candidates = _drop_contained(candidates)
        chosen, status = _choose_candidate(field, candidates, value, lines)
        source = _label(_value_language(value))
        field_label = config.FIELD_HEADERS[field]
        if status == "replaced":
            record[field] = chosen
            reasons.append(
                messages.LANGUAGE_VALUE_REPLACED.format(
                    field=field_label,
                    source=source,
                    target=target,
                    value=chosen,
                )
            )
        elif status == "ambiguous":
            reasons.append(
                messages.LANGUAGE_CANDIDATES_AMBIGUOUS.format(
                    field=field_label,
                    source=source,
                    target=target,
                )
            )


def check_main_business(
    record: dict[str, str], raw_text: str, reasons: list[str]
) -> None:
    """Flag a generated business summary written in the wrong language.

    The summary is an abstraction rather than a printed value, so it is never
    replaced here; translating it would require inventing content.

    Args:
        record: Merged record read in place.
        raw_text: Combined OCR text of the card.
        reasons: Review reasons appended in place.
    """
    language = _active_language(raw_text)
    if not language:
        return
    value = (record.get("main_business") or "").strip()
    if not value or matches_language(value, language):
        return
    reasons.append(
        messages.LANGUAGE_VALUE_MISMATCH.format(
            field=config.FIELD_HEADERS["main_business"],
            source=_label(_value_language(value)),
            target=_label(language),
        )
    )


def _active_language(raw_text: str) -> str:
    language = (config.PREFERRED_LANGUAGE or "").strip().lower()
    if not language:
        return ""
    if language not in LANGUAGES:
        if language not in _warned:
            _warned.add(language)
            log.warning(
                "Unsupported preferred language %r, language checks off",
                language,
            )
        return ""
    if not _card_has_language(raw_text, language):
        return ""
    return language


def _card_has_language(text: str, language: str) -> bool:
    if language == "zh":
        return bool(CJK_RE.search(text or ""))
    if language == "en":
        return bool(LATIN_RE.search(text or ""))
    return False


def _lines(raw_text: str) -> list[str]:
    return [
        line.strip() for line in (raw_text or "").splitlines() if line.strip()
    ]


def _line_of(lines: list[str], value: str) -> int:
    key = norm(value)
    if not key:
        return -1
    for index, line in enumerate(lines):
        if key in norm(line):
            return index
    return -1


def _source_candidates(field: str, hints: dict[str, list[str]]) -> list[str]:
    values: list[str] = []
    seen: set[str] = set()
    for hint in hints.get(field) or []:
        pieces = (
            PARTS_RE.split(hint) if field in ("title", "department") else [hint]
        )
        for piece in pieces:
            text = piece.strip()
            key = norm(text)
            if not key or key in seen:
                continue
            seen.add(key)
            values.append(text)
    return values


def _valid_candidate(
    field: str,
    candidate: str,
    record: dict[str, str],
    hints: dict[str, list[str]],
    language: str,
) -> bool:
    text = (candidate or "").strip()
    key = norm(text)
    if not key or not matches_language(text, language):
        return False
    for name, value in record.items():
        if name != field and key == norm(value):
            return False
    if field == "name":
        return _valid_name(text, record, hints)
    if field == "company":
        return not looks_like_slogan(text)
    if field == "title":
        return is_title_like(text) and key != norm(record.get("department", ""))
    if field == "department":
        return bool(fields.DEPT_RE.search(text)) and key != norm(
            record.get("title", "")
        )
    return False


def _valid_name(
    text: str, record: dict[str, str], hints: dict[str, list[str]]
) -> bool:
    if any(word in text for word in fields.NAME_STOPWORDS):
        return False
    if (
        fields.TITLE_RE.search(text)
        or fields.DEPT_RE.search(text)
        or fields.COMPANY_RE.search(text)
    ):
        return False
    cjk_name = bool(fields.CJK_ONLY_RE.fullmatch(text))
    en_name = bool(EN_NAME_RE.fullmatch(text)) and not re.fullmatch(
        r"[a-z]{2,12}", text
    )
    if not (cjk_name or en_name):
        return False
    candidate_key = norm(text)
    for other in ("company", "title", "department"):
        for hint in hints.get(other) or []:
            if norm(hint) == candidate_key:
                return False
    return True


def _drop_contained(candidates: list[str]) -> list[str]:
    keys = [norm(candidate) for candidate in candidates]
    kept: list[str] = []
    for index, key in enumerate(keys):
        if any(key != other and key in other for other in keys):
            continue
        kept.append(candidates[index])
    return kept


def _choose_candidate(
    field: str, candidates: list[str], value: str, lines: list[str]
) -> tuple[str, str]:
    if not candidates:
        return "", "none"
    if field == "name":
        anchor = _line_of(lines, value)
        nearby = [
            candidate
            for candidate in candidates
            if anchor < 0
            or _line_of(lines, candidate) < 0
            or abs(anchor - _line_of(lines, candidate)) <= 2
        ]
        if not nearby:
            return "", "ambiguous"
        if len(nearby) == 1:
            return nearby[0], "replaced"
        return "", "ambiguous"
    if field == "company":
        if len(candidates) == 1:
            return candidates[0], "replaced"
        return "", "ambiguous"

    anchor = _line_of(lines, value)
    scored: list[tuple[int, int, str]] = []
    for candidate in candidates:
        index = _line_of(lines, candidate)
        distance = abs(anchor - index) if anchor >= 0 and index >= 0 else 99
        scored.append((distance, index, candidate))
    scored.sort()
    if len(scored) == 1 or scored[0][0] < scored[1][0]:
        return scored[0][2], "replaced"
    return "", "ambiguous"


def _value_language(value: str) -> str:
    script = script_of(value)
    if script == "cjk":
        return "zh"
    if script == "latin":
        return "en"
    if CJK_RE.search(value or ""):
        return "zh"
    if LATIN_RE.search(value or ""):
        return "en"
    return ""


def _label(language: str) -> str:
    if not language:
        return messages.LANGUAGE_OTHER
    return messages.LANGUAGE_LABELS.get(language, language)
