"""Tests for image preprocessing helpers that do not run OCR."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from src.pipeline import preprocess


def test_resize_caps_long_edge() -> None:
    """Downscale a wide image and keep its aspect ratio."""
    img = np.zeros((100, 200, 3), dtype=np.uint8)

    out = preprocess._resize(img, 100)

    assert out.shape == (50, 100, 3)


def test_resize_returns_small_image_unchanged() -> None:
    """Return the original array when it already fits the limit."""
    img = np.zeros((80, 120, 3), dtype=np.uint8)

    assert preprocess._resize(img, 200) is img


def test_rotate_quarter_turns() -> None:
    """Rotate by 90, 180 and 270 degrees around the image centre."""
    img = np.zeros((30, 60, 3), dtype=np.uint8)

    assert preprocess.rotate(img, 90).shape == (60, 30, 3)
    assert preprocess.rotate(img, 180).shape == (30, 60, 3)
    assert preprocess.rotate(img, 270).shape == (60, 30, 3)


def test_rotate_ignores_other_angles() -> None:
    """Return the image unchanged for unsupported angles."""
    img = np.zeros((30, 60, 3), dtype=np.uint8)

    assert preprocess.rotate(img, 45) is img


def test_prepare_without_rectify_keeps_geometry(tmp_path: Path) -> None:
    """Produce working and high-resolution copies from a flat photo."""
    path = _write_png(tmp_path, (400, 300))

    prepared = preprocess.prepare(path, rectify=False)

    assert prepared.rectified is False
    assert prepared.quad_ratio == 0.0
    assert prepared.orig_size == (400, 300)
    assert prepared.work_size == (400, 300)
    assert prepared.image.shape == (300, 400, 3)
    assert prepared.image_hd is not None
    assert prepared.image_hd.shape == (300, 400, 3)


def test_enhance_preserves_shape_and_dtype() -> None:
    """Keep the image geometry while boosting contrast."""
    img = np.full((40, 60, 3), 128, dtype=np.uint8)

    out = preprocess.enhance(img)

    assert out.shape == img.shape
    assert out.dtype == np.uint8
    assert out is not img


def _write_png(directory: Path, size: tuple[int, int]) -> Path:
    """Write a grey PNG and return its path."""
    path = directory / "card.png"
    Image.new("RGB", size, (200, 200, 200)).save(path)
    return path
