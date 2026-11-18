"""Semantic heuristics for company, business and person names."""

from __future__ import annotations

import re

from .. import fields
from .text import norm

# 公司名里能直接说明业务的行业词（泛词如科技/实业/贸易不作为唯一依据）
BUSINESS_WORDS: tuple[tuple[str, str], ...] = (
    ("货运代理", "货运代理服务"),
    ("供应链", "供应链管理"),
    ("物流", "物流服务"),
    ("报关", "报关服务"),
    ("仓储", "仓储服务"),
    ("运输", "运输服务"),
    ("海运", "海运服务"),
    ("空运", "空运服务"),
    ("机器人", "机器人"),
    ("制造", "制造"),
    ("贸易", "贸易"),
)


def business_from_company(company: str) -> str:
    """Infer a main business from explicit industry words in the company name.

    Only clear industry words such as 物流/货运代理/供应链 count; generic
    words such as 科技/实业/集团 are left empty on purpose.
    """
    text = company or ""
    lower = text.lower()
    if "freight forward" in lower or "forwarding" in lower:
        return "国际货运代理服务"
    if "supply chain" in lower:
        return "供应链管理"
    if "logistics" in lower:
        return "物流服务"
    for word, phrase in BUSINESS_WORDS:
        if word not in text:
            continue
        if word in ("货运代理", "贸易") and "国际" in text:
            return f"国际{phrase}"
        return phrase
    return ""


# 公司名至少有这些词之一，否则可能只是宣传语
ORG_HINT_RE = re.compile(
    r"(公司|集团|有限|物流|货运|运输|供应链|科技|贸易|实业|工厂|厂|商行|事务所|"
    r"研究院|中心|学校|学院|医院|银行|酒店|传媒|文化|咨询|服务|国际|进出口|电商|"
    r"网络|信息|技术|电子|机械|建筑|装饰|设计|广告|旅游|教育|投资|医药|生物|"
    r"能源|环保|农业|食品|服装|家具|汽车|航空|船务|报关|店|工作室)",
    re.I,
)


def looks_like_slogan(company: str) -> bool:
    """Treat separator-heavy text without org keywords as a slogan."""
    if not re.search(r"[·•|｜]", company):
        return False
    return not ORG_HINT_RE.search(company)


def name_is_plausible(name: str, record: dict[str, str]) -> bool:
    """Reject values that are clearly titles, companies or common words."""
    text = (name or "").strip()
    if not text:
        return False
    if any(word in text for word in fields.NAME_STOPWORDS):
        return False
    if re.fullmatch(r"[a-z]{2,12}", text):
        # 全小写英文单词（will / sales / mick）不是人名
        return False
    key = norm(text)
    for other in ("title", "department", "company"):
        if key and key == norm(record.get(other, "")):
            return False
    return True
