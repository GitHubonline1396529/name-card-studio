"""Address heuristics: shape checks, city ranking and prefix repair."""

from __future__ import annotations

import re

from .text import norm

# 地址至少要有点“地址味”，防止 LLM 把航线、业务范围、口号塞进地址
ADDRESS_SHAPE_RE = re.compile(
    r"(省|自治区|市|区|县|旗|镇|乡|街道|路|街|道|巷|弄|号|栋|幢|座|楼|室|层|单元|"
    r"大厦|广场|中心|园区|开发区|小区|花园|公寓|写字楼|大厦)"
)
EN_ADDRESS_RE = re.compile(
    r"\d+\s+[A-Za-z].*\b(st|rd|ave|avenue|road|street|floor|room|suite|building)\b",
    re.I,
)

CITY_RE = re.compile(
    r"(北京|上海|天津|重庆|广州|深圳|杭州|宁波|青岛|厦门|武汉|成都|苏州|无锡|南京|"
    r"东莞|佛山|中山|珠海|汕头|义乌|太仓|泉州|福州|嘉兴|温州|香港|澳门|台北|"
    r"广东|浙江|江苏|福建|山东|河北|河南|湖北|湖南|四川|安徽|江西|辽宁|吉林|"
    r"黑龙江|陕西|山西|云南|贵州|广西|海南|甘肃|宁夏|青海|新疆|西藏|内蒙古)"
)


def looks_like_address(value: str) -> bool:
    """Return whether `value` looks like a Chinese or English address."""
    return bool(ADDRESS_SHAPE_RE.search(value) or EN_ADDRESS_RE.search(value))


def rank_by_company_city(
    candidates: list[tuple[float, str]], company: str
) -> list[tuple[float, str]]:
    """Prefer addresses in the same city as the company name.

    This avoids using a branch-office or warehouse address as the headquarters.
    """
    match = CITY_RE.search(company or "")
    if not match:
        return candidates
    city = match.group(1)
    preferred = [c for c in candidates if city in c[1]]
    if not preferred:
        return candidates
    return preferred + [c for c in candidates if city not in c[1]]


def prepend_city(address: str, candidates: list[tuple[float, str]]) -> str:
    """Complete a building-only address with a same-card street line."""
    if not address or re.search(r"(省|自治区|市|区|县)", address):
        return address
    key = norm(address)
    for score, value in candidates:
        if score < 1.5 or norm(value) == key:
            continue
        if not re.search(r"(省|市|区|县)", value):
            continue
        if not re.search(r"(路|街|道|大道|巷|弄)\s*\d+\s*号?$", value):
            continue
        if key in norm(value):
            return value
        return value + address
    return address
