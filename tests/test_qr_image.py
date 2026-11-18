"""Tests for server-side QR image rendering."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from src.core.qr_image import render_qr_png
from src.pipeline import qr

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def test_render_qr_png_round_trips_payload() -> None:
    """Encode a WeChat link that the pipeline can decode again."""
    payload = "https://u.wechat.com/EJ3kL9mNpQ2rS8tUvWxY"

    png = render_qr_png(payload)

    assert png.startswith(PNG_SIGNATURE)
    with Image.open(io.BytesIO(png)) as image:
        bgr = np.array(image.convert("RGB"))[:, :, ::-1]
    scan = qr.scan(bgr)
    assert payload in [code.text for code in scan.codes]


def test_render_qr_png_rejects_empty_payload() -> None:
    """Reject an empty payload instead of producing a blank code."""
    with pytest.raises(ValueError):
        render_qr_png("   ")
