"""Merge rule output with LLM output, then validate and score the result."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ... import config
from .. import fields
from . import address, confidence, language, semantic, title
from .text import (
    clean_summary,
    ground,
    has_overlap,
    is_subsequence_of_line,
    norm,
    split_values,
)


@dataclass
class MergeResult:
    """A merged record plus confidence and manual-review metadata."""

    record: dict[str, str] = field(default_factory=dict)
    confidence: float = 0.0
    needs_review: bool = False
    reasons: list[str] = field(default_factory=list)


def merge(
    raw_text: str,
    rule: fields.RuleResult,
    llm_values: dict[str, str] | None,
    ocr_mean: float,
    ocr_min: float,
) -> MergeResult:
    """Merge rule and LLM values into one grounded, scored record."""
    reasons: list[str] = []
    record: dict[str, str] = dict.fromkeys(config.FIELDS, "")

    # 1) 联系方式：正则说了算
    for name in config.RULE_FIELDS:
        record[name] = rule.values.get(name, "")

    # 2) 语义字段：LLM 结果必须能在原文中找到依据
    if llm_values:
        for name in config.LLM_FIELDS:
            if name in config.SUMMARY_FIELDS:
                continue
            value = (llm_values.get(name) or "").strip()
            if not value:
                continue
            ok, exact = ground(
                value,
                raw_text,
                short_exact=(name == "name"),
                min_ratio=0.90 if name == "address" else 0.85,
            )
            if not ok:
                reasons.append(
                    f"{config.FIELD_HEADERS[name]}未在原文中找到依据，已丢弃"
                )
                continue
            if name == "address" and not address.looks_like_address(value):
                reasons.append("地址不像完整地址，已丢弃")
                continue
            if name == "company" and semantic.looks_like_slogan(value):
                reasons.append("公司名像是宣传语，已丢弃")
                continue
            if (
                name == "title"
                and record.get("department")
                and norm(value) == norm(record["department"])
            ):
                # 部门尾部可能还藏着职位（业务部经理），交给后处理拆分
                continue
            if not exact and not is_subsequence_of_line(value, raw_text):
                reasons.append(f"{config.FIELD_HEADERS[name]}为模糊匹配")
            record[name] = value

        # 主营业务是归纳字段：只要求不是完全脱离原文，不做逐字比对
        summary = clean_summary(llm_values.get("main_business") or "")
        if summary:
            if not has_overlap(summary, raw_text):
                reasons.append("公司主营业务未在原文中找到依据，已丢弃")
            else:
                record["main_business"] = summary
    else:
        # 降级：纯规则启发式
        guess = fields.guess_fields(raw_text)
        for name, value in guess.items():
            record[name] = value
        reasons.append("未使用 LLM，语义字段为启发式结果")

    # 名片常把部门和职位写成一行："研发部·技术总监"，LLM 有时会整体塞进职位
    title.split_inline_department_title(record)

    # 3) LLM 漏掉的语义字段，用版式启发式补一个兜底（避免和已有值重复）
    used = {norm(value) for value in record.values() if value}
    for name in ("company", "title", "department"):
        if record.get(name):
            continue
        for candidate in rule.hints.get(name, []):
            key = norm(candidate)
            if not key or key in used:
                continue
            record[name] = candidate
            used.add(key)
            if name == "company":
                reasons.append("公司来自版式启发式")
            break

    # 地址以 OCR 原文行为准，LLM 只负责选择：公司/地址标签优先于仓库/工厂
    candidates = fields.address_candidates(raw_text)
    if candidates:
        candidates = address.rank_by_company_city(
            candidates, record.get("company", "")
        )
        best_score, best_value = candidates[0]
        best_value = address.prepend_city(best_value, candidates)
        current = record.get("address", "")
        if best_score >= 3.0:
            if norm(current) != norm(best_value):
                if current:
                    reasons.append("地址以公司/地址标签行为准")
                record["address"] = best_value
        elif not current or norm(current) not in norm(raw_text):
            record["address"] = best_value
            if current:
                reasons.append("地址按原文行校正")

    # 中英文写法同时出现时，按当前语言偏好替换语义字段并追加复核原因。
    # 必须在职位清洗之前执行：`Sales` 这类英文职位在清洗阶段会被丢弃，
    # 先换成原文里的中文写法才能保留下来。
    language.prefer_fields(record, raw_text, rule.hints, reasons)

    # LLM 偶发问题：职位里带人名、职位与部门重复、部门尾部带职位、伪职位
    title.normalize_role_fields(record, raw_text, reasons)

    if record.get("name") and not semantic.name_is_plausible(
        record["name"], record
    ):
        reasons.append("姓名疑似职位或公司名，已丢弃")
        record["name"] = ""
    if record.get("company"):
        record["company"] = re.sub(
            r"^[a-z]{2,8}(?=[\u4e00-\u9fa5])", "", record["company"]
        ).strip()

    # 主营业务：模型没给时，从公司名里的具体行业词兜底（泛词不填）
    if not record.get("main_business") and record.get("company"):
        record["main_business"] = semantic.business_from_company(
            record["company"]
        )
        if record["main_business"]:
            reasons = [
                "模型给出的公司主营业务未在原文中找到依据，已按公司名兜底"
                if reason == "公司主营业务未在原文中找到依据，已丢弃"
                else reason
                for reason in reasons
            ]

    # 主营业务是归纳字段，语言不符时只提示复核，不自动翻译
    language.check_main_business(record, raw_text, reasons)

    # 4) 置信度
    score = confidence.score_record(record, rule.hints, ocr_mean)

    # 5) 需要人工看一眼的情况
    confidence.append_review_flags(reasons, record, score, ocr_min)

    needs_review = bool(reasons)

    return MergeResult(
        record=record,
        confidence=score,
        needs_review=needs_review,
        reasons=list(dict.fromkeys(reasons)),
    )


def dedupe_keys(record: dict[str, str]) -> list[str]:
    """Build dedupe keys: mobile, landline, email, then name+company."""
    keys: list[str] = []
    for mobile in split_values(record.get("mobile", "")):
        digits = fields.digits_only(mobile)
        if len(digits) == 11:
            keys.append(f"mobile:{digits}")
    for landline in split_values(record.get("landline", "")):
        digits = fields.digits_only(landline)
        if digits:
            keys.append(f"tel:{digits}")
    for email in split_values(record.get("email", "")):
        keys.append(f"email:{email.lower()}")
    name, company = (
        norm(record.get("name", "")),
        norm(record.get("company", "")),
    )
    if name and company:
        keys.append(f"nc:{name}|{company[:16]}")
    return keys


__all__ = [
    "MergeResult",
    "business_from_company",
    "clean_summary",
    "dedupe_keys",
    "ground",
    "has_overlap",
    "merge",
    "norm",
    "split_values",
]

business_from_company = semantic.business_from_company
