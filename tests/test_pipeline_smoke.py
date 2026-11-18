"""End-to-end smoke test: render, photograph and OCR a synthetic card."""

from __future__ import annotations

import random
from pathlib import Path

import cv2
import pytest

import card_factory
from src.pipeline import fields, ocr, preprocess

pytestmark = pytest.mark.slow


def test_rendered_card_is_read_by_the_full_pipeline(tmp_path: Path) -> None:
    """Recover contact fields from a rendered photo through OCR and rules."""
    pytest.importorskip("qrcode")
    card = card_factory.render_card(card_factory.CARDS[2])
    photo = card_factory.make_photo(card, random.Random(20261117))
    path = tmp_path / "card.jpg"
    ok, buffer = cv2.imencode(
        ".jpg", photo, [int(cv2.IMWRITE_JPEG_QUALITY), 88]
    )
    assert ok
    path.write_bytes(buffer.tobytes())

    prepared = preprocess.prepare(path)
    result = ocr.run(prepared.image)
    rule = fields.extract(result.full_text)

    assert rule.values["mobile"] == "18688881234"
    assert rule.values["email"] == "emily.chen@novarobotics.com"
    assert rule.values["website"] == "novarobotics.com"
