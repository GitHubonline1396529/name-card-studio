"""Tests for the OCR fallback when rectification cuts off card content."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src.pipeline import preprocess
from src.pipeline.ocr import OCRLine, OCRResult
from src.services import card_service


def test_recognize_falls_back_to_raw_photo_for_suspicious_crop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Re-run OCR on the raw photo and keep it when it reads more text."""
    rectified = _prepared(True, 0.25, (1000, 600))
    raw = _prepared(False, 0.0, (1000, 600))
    prepare_calls: list[bool] = []

    def fake_prepare(path, rectify=True, max_side=None):
        prepare_calls.append(rectify)
        return rectified if rectify else raw

    def fake_run(img):
        if img is rectified.image:
            return _result("TEL:138")
        return _result("TEL:13800138000", "sales@example.com")

    monkeypatch.setattr(card_service.preprocess, "prepare", fake_prepare)
    monkeypatch.setattr(card_service.ocr_engine, "run", fake_run)

    chosen, result, fallback = card_service._recognize(
        rectified, Path("card.jpg")
    )

    assert prepare_calls == [False]
    assert chosen is raw
    assert result.full_text == "TEL:13800138000\nsales@example.com"
    assert fallback == "area"


def test_recognize_keeps_rectified_result_when_raw_is_not_better(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the rectified OCR result when the raw photo reads less text."""
    rectified = _prepared(True, 0.25, (1000, 600))
    raw = _prepared(False, 0.0, (1000, 600))

    def fake_prepare(path, rectify=True, max_side=None):
        return rectified if rectify else raw

    def fake_run(img):
        if img is rectified.image:
            return _result("TEL:13800138000", "sales@example.com")
        return _result("TEL:138")

    monkeypatch.setattr(card_service.preprocess, "prepare", fake_prepare)
    monkeypatch.setattr(card_service.ocr_engine, "run", fake_run)

    chosen, result, fallback = card_service._recognize(
        rectified, Path("card.jpg")
    )

    assert chosen is rectified
    assert result.full_text == "TEL:13800138000\nsales@example.com"
    assert fallback == ""


def test_recognize_skips_fallback_for_plausible_crop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avoid a second OCR pass when the crop geometry and lines look fine."""
    rectified = _prepared(True, 0.7, (1000, 600))
    prepare_calls: list[bool] = []

    def fake_prepare(path, rectify=True, max_side=None):
        prepare_calls.append(rectify)
        return rectified

    def fake_run(img):
        return _result("TEL:13800138000")

    monkeypatch.setattr(card_service.preprocess, "prepare", fake_prepare)
    monkeypatch.setattr(card_service.ocr_engine, "run", fake_run)

    chosen, result, fallback = card_service._recognize(
        rectified, Path("card.jpg")
    )

    assert prepare_calls == []
    assert chosen is rectified
    assert result.full_text == "TEL:13800138000"
    assert fallback == ""


def _prepared(
    rectified: bool, quad_ratio: float, size: tuple[int, int]
) -> preprocess.Prepared:
    """Build a prepared image stub with the requested geometry."""
    return preprocess.Prepared(
        image=np.zeros((size[1], size[0], 3), dtype=np.uint8),
        rectified=rectified,
        quad_ratio=quad_ratio,
        orig_size=size,
        work_size=size,
    )


def _result(*texts: str) -> OCRResult:
    """Build an OCR result with confidently recognised interior lines."""
    lines = [
        OCRLine(
            text=text,
            score=0.95,
            box=[
                [100.0, 100.0 + 60 * i],
                [400.0, 100.0 + 60 * i],
                [400.0, 140.0 + 60 * i],
                [100.0, 140.0 + 60 * i],
            ],
        )
        for i, text in enumerate(texts)
    ]
    return OCRResult(lines=lines)
