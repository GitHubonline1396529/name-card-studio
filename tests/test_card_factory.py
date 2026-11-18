"""Tests for the synthetic business-card factory used by smoke tests."""

from __future__ import annotations

import json
import random
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

import card_factory
from src.pipeline import qr


def test_make_qr_decodes_to_its_payload() -> None:
    """Encode a personal WeChat link that the pipeline can decode."""
    pytest.importorskip("qrcode")
    payload = "https://u.wechat.com/EJ3kL9mNpQ2rS8tUvWxY"

    image = card_factory.make_qr(payload, 320)

    scan = qr.scan(_to_bgr(image))
    assert payload in [code.text for code in scan.codes]
    assert scan.wechat[0].kind == "个人微信"


def test_make_qr_with_logo_stays_decodable() -> None:
    """Keep enough error correction for the centred logo overlay."""
    pytest.importorskip("qrcode")
    payload = "https://work.weixin.qq.com/ca/cawcde8f7a6b5c4d3e2f1a0b"

    image = card_factory.make_qr(payload, 320, logo=True)

    scan = qr.scan(_to_bgr(image))
    assert payload in [code.text for code in scan.codes]


def test_render_card_keeps_qr_area_clear() -> None:
    """Render text and QR codes without the text column covering the code."""
    pytest.importorskip("qrcode")
    spec = card_factory.CARDS[0]

    image = card_factory.render_card(spec)

    assert image.size == (card_factory.CARD_W, card_factory.CARD_H)
    scan = qr.scan(_to_bgr(image))
    assert spec["qrcodes"][0][1] in [code.text for code in scan.codes]


def test_render_card_without_qr_codes() -> None:
    """Render the decorative layout used when a card has no QR code."""
    spec = dict(card_factory.CARDS[1])
    spec["qrcodes"] = []

    image = card_factory.render_card(spec)

    assert image.size == (card_factory.CARD_W, card_factory.CARD_H)
    pixels = np.array(image)
    assert pixels.min() < 255


def test_make_photo_is_deterministic_for_one_seed() -> None:
    """Produce identical pixels when the same seed is reused."""
    card = card_factory.render_card(card_factory.CARDS[2])

    first = card_factory.make_photo(card, random.Random(7))
    second = card_factory.make_photo(card, random.Random(7))

    assert np.array_equal(first, second)


def test_make_photo_has_expected_shape_and_detail() -> None:
    """Return a BGR photo of the fixed canvas with visible variation."""
    card = card_factory.render_card(card_factory.CARDS[2])

    photo = card_factory.make_photo(card, random.Random(7))

    assert photo.shape == (1200, 1600, 3)
    assert photo.dtype == np.uint8
    assert photo.std() > 10


def test_write_dataset_writes_images_and_labels(tmp_path: Path) -> None:
    """Write one JPEG per card plus a labels file derived from the specs."""
    pytest.importorskip("qrcode")

    paths = card_factory.write_dataset(tmp_path, count=2, seed=5)

    assert len(paths) == 2
    assert all(path.exists() for path in paths)
    labels = json.loads((tmp_path / "labels.json").read_text("utf-8"))
    assert [item["file"] for item in labels] == [p.name for p in paths]
    assert labels[0]["expected"] == card_factory.CARDS[0]["expected"]
    assert labels[1]["expected"] == card_factory.CARDS[1]["expected"]


def test_write_dataset_reuses_cards_when_count_exceeds_specs(
    tmp_path: Path,
) -> None:
    """Cycle through the card specifications for larger datasets."""
    pytest.importorskip("qrcode")

    paths = card_factory.write_dataset(tmp_path, count=5, seed=5)

    assert len(paths) == 5
    assert paths[4].name.startswith("名片_05_张伟")


def test_font_falls_back_when_candidates_are_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return Pillow's bundled font when no configured file exists."""
    monkeypatch.delenv(card_factory.FONT_ENV, raising=False)
    monkeypatch.setattr(card_factory, "FONT_CANDIDATES", [])

    font = card_factory._font(16)

    assert font is not None


def _to_bgr(image: Image.Image) -> np.ndarray:
    """Convert a Pillow RGB image to the BGR array used by the pipeline."""
    return cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
