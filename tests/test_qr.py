"""Tests for QR payload classification, scan summaries and record filling."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from src.pipeline import qr
from src.pipeline.qr import QRCode, QRScan, classify, fill_record


@pytest.mark.parametrize(
    ("payload", "kind"),
    [
        ("https://u.wechat.com/abc123", "个人微信"),
        ("https://u.weixin.qq.com/abc123", "个人微信"),
        ("https://weixin.qq.com/r/abc123", "个人微信"),
        ("wxid_abcd1234", "个人微信"),
        ("https://weixin.qq.com/g/abc123", "微信群"),
        ("https://mp.weixin.qq.com/s/abc123", "公众号"),
        ("https://work.weixin.qq.com/ca/abc123", "企业微信"),
        ("https://work.weixin.qq.com/gm/abc123", "企业微信群"),
        ("https://work.weixin.qq.com/wework_admin/login", "其它"),
        ("https://example.com/card", "其它"),
        ("", "其它"),
    ],
)
def test_classify_payload_by_url_shape(payload: str, kind: str) -> None:
    """Map each known payload shape to its WeChat category."""
    assert classify(payload) == kind


def test_scan_keeps_only_valid_wechat_codes() -> None:
    """Expose only valid personal and enterprise codes."""
    scan = QRScan(
        codes=[
            QRCode("https://u.wechat.com/a", "个人微信", True),
            QRCode("https://example.com", "其它", True),
            QRCode("https://work.weixin.qq.com/ca/b", "企业微信", True),
            QRCode("broken", "未知", False),
        ]
    )
    assert [code.text for code in scan.wechat] == [
        "https://u.wechat.com/a",
        "https://work.weixin.qq.com/ca/b",
    ]
    assert scan.undecoded


def test_scan_reports_no_undecoded_symbols_when_all_valid() -> None:
    """Leave the undecoded flag clear for a fully decoded scan."""
    scan = QRScan(codes=[QRCode("https://u.wechat.com/a", "个人微信", True)])
    assert not scan.undecoded


def test_fill_record_joins_types_and_links() -> None:
    """Write both WeChat kinds and every link into the record."""
    record: dict[str, str] = {}
    scan = QRScan(
        codes=[
            QRCode("https://u.wechat.com/a", "个人微信", True),
            QRCode("https://work.weixin.qq.com/ca/b", "企业微信", True),
        ]
    )

    assert fill_record(record, scan) == []
    assert record["qr_wx_type"] == "个人微信+企业微信"
    assert record["qr_wx"] == (
        "https://u.wechat.com/a\nhttps://work.weixin.qq.com/ca/b"
    )


def test_fill_record_lists_each_kind_once() -> None:
    """Deduplicate the type label while keeping every link."""
    record: dict[str, str] = {}
    scan = QRScan(
        codes=[
            QRCode("https://u.wechat.com/a", "个人微信", True),
            QRCode("https://u.wechat.com/b", "个人微信", True),
        ]
    )

    fill_record(record, scan)
    assert record["qr_wx_type"] == "个人微信"
    assert record["qr_wx"] == "https://u.wechat.com/a\nhttps://u.wechat.com/b"


def test_fill_record_flags_undecodable_symbol() -> None:
    """Ask for a manual scan when the only symbol cannot be decoded."""
    record: dict[str, str] = {}
    scan = QRScan(codes=[QRCode("", "未知", False)])

    reasons = fill_record(record, scan)
    assert len(reasons) == 1
    assert "二维码" in reasons[0]
    assert record == {}


def test_fill_record_ignores_scan_without_codes() -> None:
    """Leave the record untouched when no symbol was found."""
    record = {"name": "张伟"}
    assert fill_record(record, QRScan()) == []
    assert record == {"name": "张伟"}


def _barcode(text: str, valid: bool) -> SimpleNamespace:
    """Build the minimal zxing result shape `_collect` reads."""
    return SimpleNamespace(
        text=text, valid=valid, format="BarcodeFormat.QRCode"
    )


def test_scan_retries_with_other_thresholds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recover a symbol that the first two binarizers only half-decode."""
    calls: list = []

    def fake_read(img, binarizer=None):
        calls.append(binarizer)
        if binarizer is qr.zxingcpp.Binarizer.FixedThreshold:
            return [_barcode("https://u.wechat.com/abc?s=2", True)]
        return [_barcode("https://u.wechat.com/abc?s=", False)]

    monkeypatch.setattr(qr, "_read_codes", fake_read)

    scan = qr.scan(np.zeros((200, 200, 3), dtype=np.uint8))

    assert calls == [
        None,
        qr.zxingcpp.Binarizer.GlobalHistogram,
        qr.zxingcpp.Binarizer.FixedThreshold,
    ]
    assert [code.text for code in scan.wechat] == [
        "https://u.wechat.com/abc?s=2"
    ]


def test_scan_skips_global_threshold_when_default_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not spend a second pass when the adaptive one already works."""
    calls: list = []

    def fake_read(img, binarizer=None):
        calls.append(binarizer)
        return [_barcode("https://u.wechat.com/abc", True)]

    monkeypatch.setattr(qr, "_read_codes", fake_read)

    scan = qr.scan(np.zeros((200, 200, 3), dtype=np.uint8))

    assert calls == [None]
    assert [code.text for code in scan.wechat] == ["https://u.wechat.com/abc"]


def _undecoded_with_box(text: str) -> SimpleNamespace:
    """Build an undecoded symbol carrying a detector bounding box."""
    point = SimpleNamespace
    return SimpleNamespace(
        text=text,
        valid=False,
        format="BarcodeFormat.QRCode",
        position=SimpleNamespace(
            top_left=point(x=50, y=50),
            top_right=point(x=150, y=50),
            bottom_right=point(x=150, y=150),
            bottom_left=point(x=50, y=150),
        ),
    )


def test_scan_crops_and_upscales_undecoded_symbol(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retry a located symbol on an upscaled crop before giving up."""
    shapes: list = []

    def fake_read(img, binarizer=None):
        shapes.append(img.shape[:2])
        if max(img.shape[:2]) < 500:
            return [_undecoded_with_box("https://u.wechat.com/abc?s=")]
        return [_barcode("https://u.wechat.com/abc?s=2", True)]

    monkeypatch.setattr(qr, "_read_codes", fake_read)

    scan = qr.scan(np.zeros((400, 400, 3), dtype=np.uint8))

    assert any(max(shape) >= 500 for shape in shapes)
    assert [code.text for code in scan.wechat] == [
        "https://u.wechat.com/abc?s=2"
    ]
