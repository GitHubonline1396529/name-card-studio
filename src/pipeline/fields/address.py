"""Address candidate extraction from OCR text."""

from __future__ import annotations

import re

from .normalize import normalize_text

# 地址行：优先“公司 / 地址”标签，其次无标签，最后才是仓库 / 工厂 / 门店
ADDRESS_VALUE_SHAPE_RE = re.compile(
    r"(省|自治区|市|区|县|旗|镇|乡|街道|路|街|道|巷|弄|号|栋|幢|座|楼|室|层|单元|"
    r"大厦|广场|中心|园区|开发区|小区|花园|公寓|写字楼)"
)
ADDRESS_BAD_LABEL_RE = re.compile(
    r"(电话|手机|邮箱|传真|网址|QQ|微信|邮编|联系人)", re.I
)
# “仓库地址”“工厂地址”里也有“地址”，所以必须先判 LOW，再判 GOOD
ADDRESS_LOW_LABEL_RE = re.compile(
    r"(仓库|仓库地址|工厂|工厂地址|门店|库房|收货|发货|提货)", re.I
)
ADDRESS_GOOD_LABEL_RE = re.compile(r"(公司|办公室|办公|地址|address)", re.I)


def looks_like_address(value: str) -> bool:
    """Return whether `value` has a recognizable address shape."""
    return bool(ADDRESS_VALUE_SHAPE_RE.search(value))


def address_candidates(text: str) -> list[tuple[float, str]]:
    """Pick address candidates from OCR text as `[(priority, value)]`.

    Addresses are a hallucination hotspot, so the LLM only chooses among
    candidates and the stored value prefers an original OCR line.
    """
    scored: list[tuple[float, int, str]] = []
    for raw_line in (text or "").splitlines():
        line = normalize_text(raw_line).strip()
        if not line or "@" in line or re.search(r"https?://", line, re.I):
            continue
        label, value = "", line
        match = re.match(
            r"^(?P<label>[^：:]{0,12})[：:]\s*(?P<value>.+)$", line
        )
        if match:
            label, value = (
                match.group("label").strip(),
                match.group("value").strip(),
            )
        if ADDRESS_BAD_LABEL_RE.search(label) or not looks_like_address(value):
            continue
        if len(value) < 6 or re.search(r"\d{7,}", value):
            continue
        # 公司名里也可能出现“市”，但没有门牌信息的不算地址
        if re.search(r"(公司|集团|事务所)\s*$", value):
            continue
        if "公司" in value and not re.search(
            r"(号|路|街|道|室|楼|层|单元)", value
        ):
            continue
        if ADDRESS_LOW_LABEL_RE.search(label):
            # 仓库/工厂地址排在公司地址之后，避免把仓库当成办公地址
            score = 1.0
        elif ADDRESS_GOOD_LABEL_RE.search(label):
            score = 3.0
        elif not label:
            score = 2.0
        else:
            score = 1.5
        scored.append((score, len(value), value))
    scored.sort(key=lambda item: (-item[0], -item[1]))
    return [(score, value) for score, _, value in scored]
