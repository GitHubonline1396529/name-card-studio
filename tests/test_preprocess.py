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


def test_prepare_rejects_inner_panel_quad(tmp_path: Path, monkeypatch) -> None:
    """Fall back to the original photo when the quad is a thin inner panel."""
    path = _write_png(tmp_path, (1800, 2400))
    inner_panel = np.array(
        [[725, 77], [1570, 0], [1570, 2298], [818, 2397]],
        dtype=np.float32,
    )
    monkeypatch.setattr(
        preprocess, "_candidate_quads", lambda _img: [(1.0, inner_panel)]
    )

    prepared = preprocess.prepare(path)

    assert prepared.rectified is False
    assert prepared.quad_ratio == 0.0
    assert prepared.work_size == (1200, 1600)


def test_prepare_accepts_plausible_card_quad(
    tmp_path: Path, monkeypatch
) -> None:
    """Keep perspective correction for a quad shaped like a real card."""
    path = _write_png(tmp_path, (1800, 2400))
    card = np.array(
        [[215, 80], [1570, 5], [1600, 2300], [230, 2400]],
        dtype=np.float32,
    )
    monkeypatch.setattr(
        preprocess, "_candidate_quads", lambda _img: [(1.0, card)]
    )

    prepared = preprocess.prepare(path)

    assert prepared.rectified is True
    assert prepared.quad_ratio > 0
    assert max(prepared.work_size) == 1600
    assert max(prepared.work_size) / min(prepared.work_size) < 2.2


def test_rectify_suspicion_ignores_unrectified_photo() -> None:
    """Skip the suspicion check when the raw photo was passed to OCR."""
    prepared = _prepared(rectified=False, quad_ratio=0.2, size=(1000, 600))

    assert preprocess.rectify_suspicion(prepared, [_box(0, 0, 100, 20)]) is None


def test_rectify_suspicion_flags_small_crop_area() -> None:
    """Report a quad that covers only a small part of the photo."""
    prepared = _prepared(quad_ratio=0.3, size=(1000, 600))

    assert (
        preprocess.rectify_suspicion(prepared, [_box(100, 100, 300, 140)])
        == "area"
    )


def test_rectify_suspicion_flags_wide_crop() -> None:
    """Report a crop whose aspect is card-like but stretched."""
    prepared = _prepared(quad_ratio=0.7, size=(1200, 600))

    assert (
        preprocess.rectify_suspicion(prepared, [_box(100, 100, 300, 140)])
        == "aspect"
    )


def test_rectify_suspicion_flags_edge_text() -> None:
    """Report lines that run into the crop border."""
    prepared = _prepared(quad_ratio=0.7, size=(1000, 600))
    interior = _box(100, 100, 300, 140)
    clipped = _box(100, 560, 500, 598)

    assert preprocess.rectify_suspicion(prepared, [interior, clipped]) == "edge"


def test_rectify_suspicion_accepts_interior_text() -> None:
    """Keep a plausible crop whose lines stay inside the border."""
    prepared = _prepared(quad_ratio=0.7, size=(1000, 600))
    lines = [_box(100, 100, 300, 140), _box(100, 200, 500, 240)]

    assert preprocess.rectify_suspicion(prepared, lines) is None


def test_rectify_suspicion_ignores_lines_without_boxes() -> None:
    """Skip edge detection when no line has geometry."""
    prepared = _prepared(quad_ratio=0.7, size=(1000, 600))

    assert preprocess.rectify_suspicion(prepared, [[], []]) is None


def _prepared(
    rectified: bool = True,
    quad_ratio: float = 0.7,
    size: tuple[int, int] = (1000, 600),
) -> preprocess.Prepared:
    """Build a prepared image stub with the requested geometry."""
    return preprocess.Prepared(
        image=np.zeros((size[1], size[0], 3), dtype=np.uint8),
        rectified=rectified,
        quad_ratio=quad_ratio,
        orig_size=size,
        work_size=size,
    )


def _box(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
    """Return the four corners of an axis-aligned box."""
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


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
