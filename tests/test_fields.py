"""Tests for rule-based contact extraction and normalisation."""

from __future__ import annotations

from src.pipeline import fields


def test_normalize_mobile_accepts_plain_and_prefixed_numbers() -> None:
    """Accept bare, spaced and country-prefixed mobile numbers."""
    assert fields.normalize_mobile("13800138000") == "13800138000"
    assert fields.normalize_mobile("+86 138 0013 8000") == "13800138000"
    assert fields.normalize_mobile("8613800138000") == "13800138000"


def test_normalize_mobile_rejects_invalid_prefix() -> None:
    """Reject numbers with a wrong prefix or too few digits."""
    assert fields.normalize_mobile("12800138000") is None
    assert fields.normalize_mobile("1380013800") is None


def test_normalize_landline_formats_area_code() -> None:
    """Format landline numbers as area code plus hyphenated number."""
    assert fields.normalize_landline("021-66775102") == "021-66775102"
    assert fields.normalize_landline("010 8888 6666") == "010-88886666"


def test_normalize_landline_adds_missing_leading_zero() -> None:
    """Restore the leading zero dropped after a country prefix."""
    assert fields.normalize_landline("+86 21 6677 5102") == "021-66775102"


def test_normalize_hotline() -> None:
    """Accept 400 hotlines and reject ordinary landline numbers."""
    assert fields.normalize_hotline("400-123-4567") == "400-123-4567"
    assert fields.normalize_hotline("021-66775102") is None


def test_fix_email_repairs_common_ocr_confusions() -> None:
    """Repair common OCR errors and reject strings without an address."""
    assert fields.fix_email("zhangwei@gmai1.com") == "zhangwei@gmail.com"
    assert fields.fix_email("zhangwei(at)gmail.com") == "zhangwei@gmail.com"
    assert fields.fix_email("not-an-email") is None


def test_normalize_url_keeps_host_and_path() -> None:
    """Strip the scheme and leading `www`, and reject email addresses."""
    assert fields.normalize_url("https://www.douying.com/about") == (
        "douying.com/about"
    )
    assert fields.normalize_url("www.douying.com") == "douying.com"
    assert fields.normalize_url("zhangwei@douying.com") is None


def test_extract_contact_fields(sample_text: str) -> None:
    """Extract every contact field from a complete card."""
    result = fields.extract(sample_text)

    assert result.values["mobile"] == "13800138000"
    assert result.values["landline"] == "021-66775102"
    assert result.values["fax"] == "021-66775103"
    assert result.values["email"] == "zhangwei@douying.com"
    assert result.values["website"] == "douying.com"
    assert result.values["wechat"] == "zhangwei_tech"


def test_extract_does_not_treat_fax_as_landline(sample_text: str) -> None:
    """Keep the fax number out of the landline field."""
    result = fields.extract(sample_text)

    assert "021-66775103" not in result.values["landline"]


def test_address_candidates_prefers_company_label() -> None:
    """Rank a company address above a warehouse address."""
    text = "\n".join(
        [
            "仓库地址：上海市青浦区华新镇华志路 1 号",
            "公司地址：上海市浦东新区世纪大道 100 号",
        ]
    )
    values = [value for _, value in fields.address_candidates(text)]

    assert values[0].startswith("上海市浦东新区")


def test_looks_like_address_requires_address_shape() -> None:
    """Accept street addresses and reject marketing slogans."""
    assert fields.looks_like_address("上海市浦东新区世纪大道 100 号")
    assert not fields.looks_like_address("欢迎洽谈合作")


def test_guess_fields_uses_layout_hints(sample_text: str) -> None:
    """Guess name, company and title from line order and keywords."""
    guess = fields.guess_fields(sample_text)

    assert guess["name"] == "张伟"
    assert "斗鹰" in guess["company"]
    assert guess["title"] == "销售经理"


def test_clean_qr_wx_strips_legacy_prefix() -> None:
    """Remove the legacy personal or enterprise prefix from QR links."""
    assert fields.clean_qr_wx("个人微信 https://u.wechat.com/abc") == (
        "https://u.wechat.com/abc"
    )
    long_url = "https://work.weixin.qq.com/wework_admin"
    assert fields.clean_qr_wx(f"企业微信 {long_url}") == long_url
