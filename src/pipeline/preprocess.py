"""Image preprocessing: loading, orientation, card detection and enhancement.

The pipeline reads an image, optionally rectifies the card quadrilateral, then
downscales a working copy for OCR while keeping a high-resolution copy for QR
decoding. Rotation and contrast enhancement are exposed for retry passes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from .. import config


@dataclass
class Prepared:
    """Images produced by `prepare` for the OCR and QR steps.

    Attributes:
        image: BGR working copy, already rotated, rectified and resized.
        rectified: Whether perspective correction succeeded.
        quad_ratio: Card area as a fraction of the original image, `0.0` when
            no quadrilateral was detected.
        orig_size: Original `(width, height)` in pixels.
        work_size: Working copy `(width, height)` in pixels.
        image_hd: High-resolution copy kept for QR decoding.
    """

    image: np.ndarray  # BGR，已摆正/拉平/缩放（OCR 用）
    rectified: bool  # 是否成功做了透视矫正
    quad_ratio: float  # 卡片面积占整图比例（0 表示未检测到）
    orig_size: tuple[int, int]
    work_size: tuple[int, int]
    image_hd: np.ndarray | None = None  # 高分辨率版本，仅二维码解码用


def load_image(path: str | Path) -> np.ndarray:
    """Read an image as BGR.

    PIL applies the EXIF orientation and copes with non-ASCII paths, which
    `cv2.imread` does not guarantee on Windows.

    Args:
        path: Image file to read.

    Returns:
        The image as a BGR array.
    """
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        rgb = np.array(im.convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _order_quad(pts: np.ndarray) -> np.ndarray | None:
    pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
    if pts.shape[0] != 4:
        return None
    # 去掉重复点，避免退化四边形
    uniq = np.unique(np.round(pts, 1), axis=0)
    if uniq.shape[0] != 4:
        return None

    s = uniq.sum(axis=1)
    d = np.diff(uniq, axis=1).ravel()
    tl, br = uniq[np.argmin(s)], uniq[np.argmax(s)]
    tr, bl = uniq[np.argmin(d)], uniq[np.argmax(d)]
    quad = np.array([tl, tr, br, bl], dtype=np.float32)
    if len({tuple(p) for p in quad}) != 4:
        return None
    return quad


def _right_angle_score(quad: np.ndarray) -> float:
    """Score how close the four corners are to right angles, from 0 to 1."""
    scores = []
    for i in range(4):
        a, b, c = quad[(i - 1) % 4], quad[i], quad[(i + 1) % 4]
        v1, v2 = a - b, c - b
        n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if n1 < 1e-6 or n2 < 1e-6:
            return 0.0
        cos = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
        scores.append(1.0 - abs(np.degrees(np.arccos(cos)) - 90.0) / 90.0)
    return float(np.mean(scores))


def _candidate_quads(img: np.ndarray) -> list[tuple[float, np.ndarray]]:
    h, w = img.shape[:2]
    scale = 900.0 / max(h, w)
    small = (
        cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if scale < 1
        else img
    )
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)

    found: list[tuple[float, np.ndarray]] = []
    img_area = float(small.shape[0] * small.shape[1])

    edges = cv2.Canny(gray, 40, 120)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(
        edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:6]

    for cnt in contours:
        area = cv2.contourArea(cnt)
        ratio = area / img_area
        if not (
            config.MIN_CARD_AREA_RATIO <= ratio <= config.MAX_CARD_AREA_RATIO
        ):
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        quad = _order_quad(approx) if len(approx) == 4 else None
        if quad is None:
            # 圆角/遮挡导致 4 点拟合失败时，用最小外接矩形兜底
            rect = cv2.minAreaRect(cnt)
            (rw, rh) = rect[1]
            if rw < 10 or rh < 10:
                continue
            aspect = max(rw, rh) / min(rw, rh)
            if 1.15 <= aspect <= 2.8:
                quad = _order_quad(cv2.boxPoints(rect))
        if quad is None or not cv2.isContourConvex(quad.astype(np.int32)):
            continue

        score = ratio * 0.7 + _right_angle_score(quad) * 0.3
        found.append((score, quad / scale if scale < 1 else quad))

    found.sort(key=lambda x: x[0], reverse=True)
    return found


def _warp(img: np.ndarray, quad: np.ndarray) -> np.ndarray:
    tl, tr, br, bl = quad
    width = round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    height = round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    if width < 20 or height < 20:
        return img
    dst = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(quad.astype(np.float32), dst)
    warped = cv2.warpPerspective(
        img, matrix, (width, height), flags=cv2.INTER_CUBIC
    )
    # 名片基本都是横向的；竖着拍的全部转正，避免竖排文字
    if warped.shape[0] > warped.shape[1]:
        warped = cv2.rotate(warped, cv2.ROTATE_90_CLOCKWISE)
    return warped


def _resize(img: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    longest = max(h, w)
    if longest <= max_side:
        return img
    scale = max_side / longest
    return cv2.resize(
        img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA
    )


def prepare(
    path: str | Path, rectify: bool = True, max_side: int | None = None
) -> Prepared:
    """Load an image and prepare OCR and QR copies.

    Args:
        path: Image file to read.
        rectify: Whether to detect the card quadrilateral and flatten it.
        max_side: Longest side of the working copy; defaults to
            `config.IMAGE_MAX_SIDE`.

    Returns:
        The prepared working copy, the high-resolution copy and geometry
        metadata used in the OCR record.
    """
    img = load_image(path)
    orig_size = (img.shape[1], img.shape[0])

    rectified = False
    quad_ratio = 0.0
    if rectify:
        cands = _candidate_quads(img)
        if cands:
            for _, quad in cands:
                warped = _warp(img, quad)
                if warped is img or not warped.size:
                    continue
                # 只框到卡片内部的白色色块时，拉平结果会是细长条。
                # 这种裁切会切掉姓名、联系方式等内容，直接回退原图。
                height, width = warped.shape[:2]
                short_side = min(height, width)
                if short_side and max(height, width) / short_side > (
                    config.MAX_CARD_ASPECT
                ):
                    continue
                h, w = img.shape[:2]
                quad_ratio = float(
                    cv2.contourArea(quad.astype(np.float32)) / (h * w)
                )
                img = warped
                rectified = True
                break

    work = _resize(img, max_side or config.IMAGE_MAX_SIDE)
    hd = _resize(img, config.QR_MAX_SIDE) if config.QR_MAX_SIDE else img
    return Prepared(
        image=work,
        rectified=rectified,
        quad_ratio=quad_ratio,
        orig_size=orig_size,
        work_size=(work.shape[1], work.shape[0]),
        image_hd=hd,
    )


def rectify_suspicion(
    prepared: Prepared,
    boxes: Sequence[Sequence[Sequence[float]]],
) -> str | None:
    """Explain why a rectified crop may have cut off card content.

    A false quadrilateral can slice a card into a card-shaped piece that
    passes the aspect guard in `prepare`, so geometry alone cannot catch it.
    The recognised line boxes are the second signal: text running into the
    crop border hints that content continues past the edge.

    Args:
        prepared: Result of `prepare` for the image being recognised.
        boxes: Four corner points per OCR line, in working-copy pixels.

    Returns:
        `"area"`, `"aspect"` or `"edge"` for the first failing signal, or
        `None` when the image was not rectified or the crop looks plausible.
    """
    if not prepared.rectified:
        return None
    if prepared.quad_ratio < config.RECTIFY_SUSPECT_AREA_RATIO:
        return "area"
    width, height = prepared.work_size
    short_side = min(width, height)
    if short_side and max(width, height) / short_side > (
        config.RECTIFY_SUSPECT_ASPECT
    ):
        return "aspect"
    with_box = [box for box in boxes if box]
    if not with_box:
        return None
    margin_x = width * config.RECTIFY_EDGE_MARGIN
    margin_y = height * config.RECTIFY_EDGE_MARGIN
    on_edge = sum(
        1
        for box in with_box
        if any(
            x <= margin_x
            or x >= width - margin_x
            or y <= margin_y
            or y >= height - margin_y
            for x, y in box
        )
    )
    if on_edge / len(with_box) >= config.RECTIFY_SUSPECT_EDGE_RATIO:
        return "edge"
    return None


def enhance(img: np.ndarray) -> np.ndarray:
    """Boost contrast and sharpness for glare, dim or low-contrast photos.

    Args:
        img: BGR image to enhance.

    Returns:
        A new BGR image with CLAHE applied and a light unsharp mask.
    """
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    lightness, a_chan, b_chan = cv2.split(lab)
    lightness = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(
        lightness
    )
    out = cv2.cvtColor(
        cv2.merge([lightness, a_chan, b_chan]), cv2.COLOR_LAB2BGR
    )
    blur = cv2.GaussianBlur(out, (0, 0), 1.2)
    return cv2.addWeighted(out, 1.35, blur, -0.35, 0)


def rotate(img: np.ndarray, angle: int) -> np.ndarray:
    """Rotate an image clockwise by 90, 180 or 270 degrees.

    Args:
        img: BGR image to rotate.
        angle: Rotation in degrees; other values return the image unchanged.

    Returns:
        The rotated image.
    """
    if angle == 90:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if angle == 180:
        return cv2.rotate(img, cv2.ROTATE_180)
    if angle == 270:
        return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return img
