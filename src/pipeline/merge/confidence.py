"""Confidence scoring and manual-review flags for merged records."""

from __future__ import annotations

from ... import config
from .text import norm


def score_record(
    record: dict[str, str], hints: dict[str, list[str]], ocr_mean: float
) -> float:
    """Return a 0–0.97 confidence score for a merged record."""
    score = 0.05
    if record["name"]:
        score += 0.20
        if hints.get("name") and norm(record["name"]) in {
            norm(value) for value in hints["name"]
        }:
            score += 0.05
    if record["company"]:
        score += 0.20
    if record["title"] or record["department"]:
        score += 0.08
    if record["address"]:
        score += 0.04
    if record["mobile"]:
        score += 0.15
    elif record["email"]:
        score += 0.12
    elif record["landline"]:
        score += 0.08
    if record["mobile"] and record["email"]:
        score += 0.04
    if ocr_mean >= 0.88:
        score += 0.08
    elif ocr_mean >= 0.75:
        score += 0.04
    if not record["name"]:
        score -= 0.12
    if not record["company"]:
        score -= 0.08
    return round(min(max(score, 0.0), 0.97), 2)


def append_review_flags(
    reasons: list[str],
    record: dict[str, str],
    score: float,
    ocr_min: float,
) -> None:
    """Append reasons that mark the record for manual review."""
    if score < config.CONFIDENCE_REVIEW_THRESHOLD:
        reasons.append(f"综合置信度偏低({score})")
    if not record["name"]:
        reasons.append("未识别出姓名")
    if not any(record[f] for f in ("mobile", "landline", "email")):
        reasons.append("未识别出任何联系方式")
    if ocr_min and ocr_min < config.LOW_LINE_SCORE:
        reasons.append(f"存在低置信度文本行({ocr_min:.2f})")
