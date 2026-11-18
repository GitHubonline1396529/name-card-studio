"""Deterministic contact extraction and layout hints for the LLM."""

from __future__ import annotations

import re

from .model import RuleResult
from .normalize import (
    EMAIL_RE,
    HOTLINE_RE,
    INTL_LANDLINE_RE,
    LANDLINE_RE,
    MOBILE_RE,
    URL_RE,
    dedupe,
    digits_only,
    fix_email,
    flatten,
    label_scoped,
    normalize_hotline,
    normalize_landline,
    normalize_mobile,
    normalize_text,
    normalize_url,
)
from .semantic import (
    CJK_ONLY_RE,
    DEPT_RE,
    FAX_RE,
    NAME_STOPWORDS,
    TITLE_RE,
    WECHAT_RE,
)

# 投诉/客服/售后号码不是本人联系方式，抽手机/座机时优先避开这些行
LOW_PRIORITY_CONTACT_RE = re.compile(
    r"(投诉|热线|客服|售后|举报|传真|FAX|Fax)", re.I
)


def _primary_contact_text(text: str, flat: str) -> str:
    lines = [normalize_text(line).strip() for line in (text or "").splitlines()]
    lines = [line for line in lines if line]
    kept = [line for line in lines if not LOW_PRIORITY_CONTACT_RE.search(line)]
    return "\n".join(kept) if kept else flat


def extract(text: str) -> RuleResult:
    """Extract contact fields and layout hints from OCR text."""
    flat = flatten(text)
    contact_text = _primary_contact_text(text, flat)
    result = RuleResult()

    fax_raw = label_scoped(FAX_RE, flat)
    fax_values: list[str] = []
    for raw in fax_raw:
        fixed = normalize_landline(raw) or normalize_hotline(raw)
        if fixed:
            fax_values.append(fixed)
    fax_values = dedupe(fax_values)

    mobiles = [
        mobile
        for mobile in (
            normalize_mobile(value) for value in MOBILE_RE.findall(contact_text)
        )
        if mobile
    ]
    mobiles = dedupe(mobiles)

    fax_digits = {digits_only(value) for value in fax_values}
    mobile_digits = set(mobiles)
    landlines = []
    for raw in LANDLINE_RE.findall(contact_text):
        fixed = normalize_landline(raw)
        if (
            fixed
            and digits_only(fixed) not in fax_digits
            and digits_only(fixed) not in mobile_digits
        ):
            landlines.append(fixed)
    for raw in INTL_LANDLINE_RE.findall(contact_text):
        fixed = normalize_landline(raw)
        if (
            fixed
            and digits_only(fixed) not in fax_digits
            and digits_only(fixed) not in mobile_digits
        ):
            landlines.append(fixed)
    for raw in HOTLINE_RE.findall(contact_text):
        fixed = normalize_hotline(raw)
        if fixed and digits_only(fixed) not in fax_digits:
            landlines.append(fixed)
    landlines = dedupe(landlines)

    emails = dedupe(
        [
            email
            for email in (fix_email(x) for x in EMAIL_RE.findall(flat))
            if email
        ]
    )

    # 先把邮箱从文本里抠掉，避免 "emily.chen@xx.com" 的本地部分被当成域名
    flat_without_email = EMAIL_RE.sub(" ", flat)
    urls = []
    for raw in URL_RE.findall(flat_without_email):
        fixed = normalize_url(raw)
        if fixed:
            urls.append(fixed)
    urls = dedupe(urls)

    wechats = dedupe(
        [
            value
            for value in label_scoped(WECHAT_RE, flat)
            if not re.fullmatch(r"(?:wechat|weixin|vx|wx)", value, re.I)
        ]
    )

    if mobiles:
        result.values["mobile"] = " / ".join(mobiles)
    if landlines:
        result.values["landline"] = " / ".join(landlines)
    if fax_values:
        result.values["fax"] = " / ".join(fax_values)
    if emails:
        result.values["email"] = " / ".join(emails)
    if urls:
        result.values["website"] = " / ".join(urls)
    if wechats:
        result.values["wechat"] = " / ".join(wechats)

    result.candidates = {
        "mobile": mobiles,
        "landline": landlines,
        "fax": fax_values,
        "email": emails,
        "website": urls,
        "wechat": wechats,
    }

    # ---------------------------------------------------------- 版式提示
    lines = [normalize_text(item).strip() for item in (text or "").splitlines()]
    lines = [item for item in lines if item]
    hints: dict[str, list[str]] = {
        "company": [],
        "title": [],
        "department": [],
        "name": [],
    }
    for line in lines:
        if (
            any(
                key in line
                for key in (
                    "公司",
                    "集团",
                    "工作室",
                    "事务所",
                    "研究院",
                    "中心",
                    "大学",
                    "学院",
                    "有限",
                )
            )
            and len(line) <= 40
            and not re.search(r"[\d@]", line)
        ):
            hints["company"].append(line)
        # "研发部·技术总监" 这种一行写两个字段的，先拆开再整体收，
        # 保证优先取到拆出的短值。
        parts = [part.strip() for part in re.split(r"[·•|｜/]", line)]
        if len(parts) > 1:
            for part in parts:
                if not part or len(part) > 30:
                    continue
                if TITLE_RE.search(part):
                    hints["title"].append(part)
                if DEPT_RE.search(part):
                    hints["department"].append(part)
        if TITLE_RE.search(line) and len(line) <= 45:
            hints["title"].append(line)
        if DEPT_RE.search(line) and len(line) <= 45:
            hints["department"].append(line)
        # 纯 2~4 个汉字、且不含任何业务关键词，优先当作姓名候选
        if CJK_ONLY_RE.fullmatch(line) and not any(
            key in line for key in NAME_STOPWORDS
        ):
            hints["name"].append(line)

    result.hints = {key: dedupe(value)[:5] for key, value in hints.items()}
    return result


def guess_fields(text: str) -> dict[str, str]:
    """Fallback semantic fields from layout hints when no LLM is used."""
    hints = extract(text).hints
    out: dict[str, str] = {}
    if hints["name"]:
        # 名片姓名通常在最上方，取第一个候选
        out["name"] = hints["name"][0]
    if hints["company"]:
        out["company"] = max(hints["company"], key=len)
    if hints["title"]:
        out["title"] = hints["title"][0]
    if hints["department"]:
        out["department"] = hints["department"][0]
    return out


def is_contact_field(name: str) -> bool:
    """Return whether `name` is one of the regex-extracted contact fields."""
    return name in {"mobile", "landline", "fax", "email", "website", "wechat"}
