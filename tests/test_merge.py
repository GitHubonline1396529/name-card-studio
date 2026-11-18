"""Tests for rule and LLM merge behaviour: grounding, addresses and titles."""

from __future__ import annotations

from src import config
from src.pipeline import fields, merge
from src.pipeline.merge import language


def test_norm_removes_punctuation_and_case() -> None:
    """Normalise text to lowercase without punctuation or spaces."""
    assert merge.norm("上海 Douying，物流！") == "上海douying物流"


def test_split_values_handles_slash_and_semicolon() -> None:
    """Split multi-value fields on slashes and semicolons."""
    assert merge.split_values("13800138000 / 13900139000") == [
        "13800138000",
        "13900139000",
    ]
    assert merge.split_values("a;b") == ["a", "b"]
    assert merge.split_values("") == []


def test_ground_exact_match() -> None:
    """Report an exact match for text copied from the OCR output."""
    assert merge.ground("张伟", "张伟 销售经理") == (True, True)


def test_ground_rejects_short_fabricated_name() -> None:
    """Reject a short value that does not appear in the OCR text."""
    assert merge.ground("李娜", "张伟 销售经理") == (False, False)


def test_ground_allows_minor_ocr_differences_for_long_values() -> None:
    """Accept a long address that differs only in spacing."""
    ok, exact = merge.ground(
        "上海市浦东新区世纪大道100号",
        "上海市浦东新区世纪大道 100 号",
    )
    assert ok
    assert exact


def test_has_overlap_uses_bigrams() -> None:
    """Detect shared bigrams between two phrases."""
    assert merge.has_overlap("国际货运代理", "上海国际物流有限公司")
    assert not merge.has_overlap("影视制作", "上海国际物流有限公司")


def test_business_from_company_recognizes_industry() -> None:
    """Infer the business from explicit industry words in the company name."""
    assert merge.business_from_company("上海斗鹰国际物流有限公司") == "物流服务"
    assert merge.business_from_company("某某科技有限公司") == ""


def test_merge_prefers_rule_contacts(sample_text: str) -> None:
    """Keep rule-based contact values even when the LLM returns others."""
    rule = fields.extract(sample_text)
    result = merge.merge(
        raw_text=sample_text,
        rule=rule,
        llm_values={
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
            "title": "销售经理",
            "address": "上海市浦东新区世纪大道 100 号环球金融中心 18 楼",
            "main_business": "国际货运代理",
            "mobile": "13900139000",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["mobile"] == "13800138000"
    assert result.record["name"] == "张伟"
    assert result.record["company"] == "上海斗鹰国际物流有限公司"
    assert result.record["title"] == "销售经理"
    assert result.record["main_business"] == "国际货运代理"
    assert result.confidence >= 0.7


def test_merge_drops_ungrounded_address(sample_text: str) -> None:
    """Discard an address that cannot be found in the OCR text."""
    rule = fields.extract(sample_text)
    result = merge.merge(
        raw_text=sample_text,
        rule=rule,
        llm_values={
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
            "address": "北京市朝阳区建国路 1 号",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["address"].startswith("上海市")
    assert any("地址" in reason for reason in result.reasons)


def test_merge_without_llm_uses_rules_and_flags_review(
    sample_text: str,
) -> None:
    """Fall back to rules and flag the card when no LLM result is present."""
    rule = fields.extract(sample_text)
    result = merge.merge(
        raw_text=sample_text,
        rule=rule,
        llm_values=None,
        ocr_mean=0.8,
        ocr_min=0.6,
    )

    assert result.needs_review
    assert any("未使用 LLM" in reason for reason in result.reasons)


def test_merge_splits_department_tail_title(sample_text: str) -> None:
    """Split a trailing title from the department field."""
    raw_text = sample_text + "\n业务部经理"
    rule = fields.extract(raw_text)
    result = merge.merge(
        raw_text=raw_text,
        rule=rule,
        llm_values={
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
            "department": "业务部经理",
            "title": "经理",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["department"] == "业务部"
    assert result.record["title"] == "经理"


def test_dedupe_keys_priority() -> None:
    """Order duplicate keys by reliability, mobile first."""
    keys = merge.dedupe_keys(
        {
            "mobile": "13800138000",
            "landline": "021-66775102",
            "email": "ZHANGWEI@douying.com",
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
        }
    )

    assert keys[0] == "mobile:13800138000"
    assert "tel:02166775102" in keys
    assert "email:zhangwei@douying.com" in keys
    assert any(key.startswith("nc:") for key in keys)


def test_merge_prefers_chinese_name_and_title(monkeypatch) -> None:
    """Replace English values when the card also prints Chinese ones."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    raw_text = "\n".join(
        [
            "上海斗鹰国际物流有限公司",
            "Emily Chen",
            "张垚",
            "Sales",
            "销售",
            "邮箱：ozzy.zhang@shfhlogistics.com",
        ]
    )
    rule = fields.extract(raw_text)
    result = merge.merge(
        raw_text=raw_text,
        rule=rule,
        llm_values={
            "name": "Emily Chen",
            "company": "上海斗鹰国际物流有限公司",
            "department": "",
            "title": "Sales",
            "address": "",
            "main_business": "",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["name"] == "张垚"
    assert result.record["title"] == "销售"
    assert any("姓名原为英文" in reason for reason in result.reasons)
    assert any("职位原为英文" in reason for reason in result.reasons)
    assert result.needs_review


def test_merge_keeps_english_name_without_chinese_variant(monkeypatch) -> None:
    """Do not replace an English name when the card prints no Chinese name."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    raw_text = "\n".join(
        [
            "深圳诺瓦机器人有限公司",
            "Emily Chen",
            "Business Development · Business Development Manager",
            "Email: emily.chen@novarobotics.com",
            "地址：深圳市南山区科技园科苑路 15 号",
        ]
    )
    rule = fields.extract(raw_text)
    result = merge.merge(
        raw_text=raw_text,
        rule=rule,
        llm_values={
            "name": "Emily Chen",
            "company": "深圳诺瓦机器人有限公司",
            "department": "Business Development",
            "title": "Business Development Manager",
            "address": "深圳市南山区科技园科苑路 15 号",
            "main_business": "",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["name"] == "Emily Chen"
    assert result.record["title"] == "Business Development Manager"
    assert not any("当前语言" in reason for reason in result.reasons)


def test_merge_skips_language_checks_on_english_only_card(
    monkeypatch,
) -> None:
    """Leave an all-English card alone even when Chinese is preferred."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    raw_text = "\n".join(
        [
            "Shenzhen Nova Robotics Co., Ltd",
            "Emily Chen",
            "Business Development Manager",
            "emily.chen@novarobotics.com",
        ]
    )
    rule = fields.extract(raw_text)
    result = merge.merge(
        raw_text=raw_text,
        rule=rule,
        llm_values={
            "name": "Emily Chen",
            "company": "Shenzhen Nova Robotics Co., Ltd",
            "department": "",
            "title": "Business Development Manager",
            "address": "",
            "main_business": "",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["name"] == "Emily Chen"
    assert not any("当前语言" in reason for reason in result.reasons)


def test_merge_flags_ambiguous_company_language(monkeypatch) -> None:
    """Keep the extracted company when two Chinese companies are printed."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    raw_text = "\n".join(
        [
            "上海甲物流有限公司",
            "上海乙供应链有限公司",
            "Example Trading Co., Ltd",
            "张伟",
            "销售经理",
        ]
    )
    rule = fields.extract(raw_text)
    result = merge.merge(
        raw_text=raw_text,
        rule=rule,
        llm_values={
            "name": "张伟",
            "company": "Example Trading Co., Ltd",
            "department": "",
            "title": "销售经理",
            "address": "",
            "main_business": "",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["company"] == "Example Trading Co., Ltd"
    assert any("未能自动确定" in reason for reason in result.reasons)


def test_merge_flags_ambiguous_name_language(monkeypatch) -> None:
    """Keep the extracted name when two Chinese names are nearby."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    raw_text = "\n".join(
        [
            "上海斗鹰国际物流有限公司",
            "Emily Chen",
            "张垚",
            "李娜",
            "销售经理",
        ]
    )
    rule = fields.extract(raw_text)
    result = merge.merge(
        raw_text=raw_text,
        rule=rule,
        llm_values={
            "name": "Emily Chen",
            "company": "上海斗鹰国际物流有限公司",
            "department": "",
            "title": "销售经理",
            "address": "",
            "main_business": "",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["name"] == "Emily Chen"
    assert any("姓名同时存在" in reason for reason in result.reasons)


def test_merge_accepts_mixed_language_value(monkeypatch) -> None:
    """Treat a value with Chinese characters as compliant for `zh`."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    raw_text = "\n".join(
        [
            "上海斗鹰国际物流有限公司",
            "张伟",
            "IT 经理",
        ]
    )
    rule = fields.extract(raw_text)
    result = merge.merge(
        raw_text=raw_text,
        rule=rule,
        llm_values={
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
            "department": "",
            "title": "IT 经理",
            "address": "",
            "main_business": "",
        },
        ocr_mean=0.95,
        ocr_min=0.9,
    )

    assert result.record["title"] == "IT 经理"
    assert not any("当前语言" in reason for reason in result.reasons)


def test_main_business_flags_wrong_language(monkeypatch) -> None:
    """Flag a generated summary that is not in the preferred language."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    reasons: list[str] = []
    record = {"main_business": "Logistics services"}

    language.check_main_business(record, "上海斗鹰国际物流有限公司", reasons)

    assert reasons
    assert "公司主营业务" in reasons[0]
    assert "当前语言" in reasons[0]
