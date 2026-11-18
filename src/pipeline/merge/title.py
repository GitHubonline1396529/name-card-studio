"""Title and department cleanup rules for merged records."""

from __future__ import annotations

import re

from .. import fields
from .text import norm, split_values

# 单独出现时更可能是职位的英文翻译，而不是部门
EN_DEPT_WORDS = {
    "sales",
    "marketing",
    "engineering",
    "finance",
    "operations",
    "humanresources",
    "design",
    "product",
    "logistics",
}
EN_TITLE_WORD_RE = re.compile(
    r"(manager|representative|specialist|engineer|director|consultant|"
    r"executive|officer|analyst|designer|head)",
    re.I,
)

# 英文人名（Qian LIU / Emily Chen）+ 职位，只保留职位部分
EN_NAME_PREFIX_RE = re.compile(
    r"^([A-Z][A-Za-z'’.-]+(?:\s+[A-Z][A-Za-z'’.-]+){0,2})\s+(.+)$"
)
EN_BUSINESS_WORDS = {
    "business",
    "sales",
    "marketing",
    "development",
    "product",
    "project",
    "engineering",
    "finance",
    "operations",
    "human",
    "resources",
    "design",
    "logistics",
    "supply",
    "chain",
    "general",
    "deputy",
    "senior",
    "junior",
    "chief",
    "regional",
    "global",
    "account",
    "customer",
    "technical",
}

# 常见职位缩写（LLM 有时只写缩写）
TITLE_ABBR = {
    "ceo",
    "cto",
    "cfo",
    "coo",
    "cmo",
    "cio",
    "chro",
    "vp",
    "svp",
    "evp",
    "avp",
    "gm",
    "hrm",
    "hrd",
    "hr",
    "bd",
    "pm",
    "pmo",
    "qa",
    "qc",
    "r&d",
}
# TITLE_RE 之外的口语化职位
TITLE_EXTRA_RE = re.compile(
    r"(业务员|跟单|操作|客服|文员|助理|秘书|翻译|会计|出纳|司机|仓管|品检|"
    r"采购|单证|报关员|外贸业务|外贸|销售|运营|策划|美工|店长|组长|科长|处长)"
)
# 部门尾部误带职位：“业务部经理” → 业务部 + 经理
DEPT_TAIL_SPLIT_RE = re.compile(
    r"^([\u4e00-\u9fa5A-Za-z]{2,12}?(?:事业部|部门|部|科|组|室|处|课))"
    r"((?:副|高级|资深|首席|执行)?"
    r"(?:总经理|经理|总监|主管|主任|工程师|专员|助理|组长|科长|处长|总裁|董事长))$"
)


def is_title_like(value: str) -> bool:
    """Return whether `value` looks like a job title."""
    text = (value or "").strip()
    if not text:
        return False
    if norm(text) in TITLE_ABBR:
        return True
    return bool(
        fields.TITLE_RE.search(text)
        or EN_TITLE_WORD_RE.search(text)
        or TITLE_EXTRA_RE.search(text)
    )


def filter_title(value: str) -> tuple[str, bool]:
    """Keep only title-like parts; return `(title, dropped_anything)`."""
    parts = split_values(value)
    kept = [part for part in parts if is_title_like(part)]
    return " / ".join(kept), len(kept) != len(parts)


def strip_person_prefix(title: str) -> str:
    """Drop a leading person name from an English title line."""
    match = EN_NAME_PREFIX_RE.match(title)
    if not match:
        return title
    prefix, rest = match.group(1), match.group(2)
    words = [word.lower().strip(".") for word in prefix.split()]
    if any(word in EN_BUSINESS_WORDS for word in words):
        return title
    if EN_TITLE_WORD_RE.search(rest):
        return rest.strip()
    return title


def split_inline_department_title(record: dict[str, str]) -> None:
    """Split `研发部·技术总监` stored entirely in the title field."""
    title = record.get("title", "")
    if not title:
        return
    parts = [
        part.strip()
        for part in re.split(r"\s*[·•|｜]\s*", title)
        if part.strip()
    ]
    if (
        len(parts) == 2
        and fields.DEPT_RE.search(parts[0])
        and fields.TITLE_RE.search(parts[1])
    ):
        dept, real_title = parts[0], parts[1]
        if not record.get("department"):
            record["department"] = dept
        if norm(record.get("department", "")) == norm(dept):
            record["title"] = real_title


def normalize_role_fields(
    record: dict[str, str], raw_text: str, reasons: list[str]
) -> None:
    """Clean titles and departments after the initial merge."""
    if record.get("title"):
        record["title"] = strip_person_prefix(record["title"])
        # 职位尾部粘上电话号码/QQ 的情况
        record["title"] = re.sub(r"[\d\s]{6,}.*$", "", record["title"]).strip(
            " ：:;,，、/"
        )
    if (
        record.get("title")
        and record.get("department")
        and norm(record["title"]) == norm(record["department"])
    ):
        record["title"] = ""

    # “业务部经理”这类部门名尾部其实是职位
    dept = record.get("department", "")
    if dept:
        match = DEPT_TAIL_SPLIT_RE.match(dept)
        if match:
            dept_head, dept_title = match.group(1), match.group(2)
            if not record.get("title") or norm(record["title"]) == norm(
                dept_title
            ):
                record["department"] = dept_head
                record["title"] = dept_title

    if record.get("title"):
        cleaned, dropped = filter_title(record["title"])
        if dropped:
            reasons.append("职位不像职位，已丢弃")
        record["title"] = cleaned

    dept = record.get("department", "")
    title = record.get("title", "")
    if (
        dept
        and title
        and re.search(r"[\u4e00-\u9fa5]", title)
        and re.fullmatch(r"[A-Za-z .&/+-]+", dept)
    ):
        looks_like_title = norm(dept) in EN_DEPT_WORDS or bool(
            EN_TITLE_WORD_RE.search(dept)
        )
        marked_as_dept = re.search(
            rf"{re.escape(dept)}\s*(?:部|department)", raw_text, re.I
        )
        if looks_like_title and not marked_as_dept:
            record["department"] = ""
