"""RapidOCR wrapper: multi-angle retries, reading order and structured results.

The engine is process-wide and not thread safe, so callers must serialise
inference. `run` retries rotated and enhanced copies when confidence is low,
then returns the candidate with the best length-weighted score.
"""

from __future__ import annotations

import contextlib
import threading
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .. import config
from . import preprocess

_ENGINE: Any = None
_ENGINE_LOCK = threading.Lock()


@dataclass
class OCRLine:
    """One recognised text line.

    Attributes:
        text: Recognised text with surrounding whitespace removed.
        score: Confidence reported by the recogniser, from 0 to 1.
        box: Four corner points of the detection box, in pixels.
    """

    text: str
    score: float
    box: list[list[float]]

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the line."""
        return {
            "text": self.text,
            "score": round(self.score, 4),
            "box": self.box,
        }


@dataclass
class OCRResult:
    """Recognition result for one image.

    Attributes:
        lines: Recognised lines in reading order.
        angle: Rotation applied before recognition, `0` for the original.
        enhanced: Whether contrast enhancement helped produce this result.
    """

    lines: list[OCRLine] = field(default_factory=list)
    angle: int = 0
    enhanced: bool = False

    @property
    def full_text(self) -> str:
        """Return all lines joined by newlines."""
        return "\n".join(line.text for line in self.lines)

    @property
    def mean_score(self) -> float:
        """Return the length-weighted mean confidence of all lines."""
        if not self.lines:
            return 0.0
        weights = [max(1, len(line.text)) for line in self.lines]
        return float(
            sum(
                line.score * weight
                for line, weight in zip(self.lines, weights, strict=True)
            )
            / sum(weights)
        )

    @property
    def min_score(self) -> float:
        """Return the lowest line confidence, or `0.0` without lines."""
        return min((line.score for line in self.lines), default=0.0)

    @property
    def low_lines(self) -> list[OCRLine]:
        """Return the lines whose confidence is below the review threshold."""
        return [
            line for line in self.lines if line.score < config.LOW_LINE_SCORE
        ]

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the result."""
        return {
            "angle": self.angle,
            "enhanced": self.enhanced,
            "mean_score": round(self.mean_score, 4),
            "lines": [line.to_dict() for line in self.lines],
        }


def get_engine() -> Any:
    """Return the shared RapidOCR engine, creating it on first use.

    Returns:
        The process-wide engine instance.

    Note:
        Importing RapidOCR and loading the models is expensive, so the import
        is deferred and the instance is cached behind a lock.
    """
    global _ENGINE
    if _ENGINE is None:
        with _ENGINE_LOCK:
            if _ENGINE is None:
                from rapidocr import RapidOCR  # 延迟导入，加快 --help 等场景

                _ENGINE = RapidOCR(params={"Global.log_level": "error"})
    return _ENGINE


def _normalize_output(out: Any) -> list[OCRLine]:
    """Convert RapidOCR output objects of different minor versions to lines."""
    txts = getattr(out, "txts", None)
    scores = getattr(out, "scores", None)
    boxes = getattr(out, "boxes", None)
    if txts is None:
        return []

    score_list = list(scores) if scores is not None else [1.0] * len(txts)
    box_list = list(boxes) if boxes is not None else [[]] * len(txts)

    lines: list[OCRLine] = []
    for text, score, box in zip(txts, score_list, box_list, strict=False):
        text = (text or "").strip()
        if not text:
            continue
        coords = (
            np.asarray(box, dtype=float).reshape(-1, 2).tolist()
            if len(box)
            else []
        )
        lines.append(OCRLine(text=text, score=float(score), box=coords))
    return lines


def _sort_reading_order(lines: list[OCRLine]) -> list[OCRLine]:
    """Group lines into rows by vertical centre, then sort each row by x."""
    if not lines:
        return []
    heights = []
    for line in lines:
        if len(line.box) >= 4:
            ys = [p[1] for p in line.box]
            heights.append(max(ys) - min(ys))
    med_h = float(np.median(heights)) if heights else 20.0
    med_h = max(med_h, 8.0)

    def center(line: OCRLine) -> tuple[float, float]:
        if len(line.box) >= 4:
            xs = [p[0] for p in line.box]
            ys = [p[1] for p in line.box]
            return (sum(ys) / len(ys), sum(xs) / len(xs))
        return (0.0, 0.0)

    ordered = sorted(lines, key=lambda item: center(item)[0])
    rows: list[list[OCRLine]] = []
    row_center = 0.0
    for line in ordered:
        cy, _ = center(line)
        if not rows or abs(cy - row_center) > med_h * 0.6:
            rows.append([line])
            row_center = cy
        else:
            rows[-1].append(line)

    result: list[OCRLine] = []
    for row in rows:
        result.extend(sorted(row, key=lambda item: center(item)[1]))
    return result


def _recognize(img: np.ndarray) -> OCRResult:
    out = get_engine()(img, use_det=True, use_cls=True, use_rec=True)
    lines = _sort_reading_order(_normalize_output(out))
    return OCRResult(lines=lines)


def quality(result: OCRResult) -> float:
    """Score a candidate result by recognised characters and confidence.

    Args:
        result: Recognition result to score.

    Returns:
        Character count multiplied by mean line confidence, `0.0` when empty.
    """
    if not result.lines:
        return 0.0
    chars = sum(len(line.text) for line in result.lines)
    return chars * result.mean_score


def run(img: np.ndarray, allow_multi_angle: bool = True) -> OCRResult:
    """Run OCR on a preprocessed image.

    When the first result looks weak, rotated copies and an enhanced copy are
    tried and the best candidate is returned.

    Args:
        img: BGR image produced by `pipeline.preprocess`.
        allow_multi_angle: Whether rotated and enhanced retries are allowed.

    Returns:
        The best recognition result. Blank or near-blank images yield an
        empty result without running inference.
    """
    # 纯色/近乎空白的图直接返回，省掉 3 次无意义推理
    if img.size == 0 or float(np.std(img)) < 3.0:
        return OCRResult()

    best = _recognize(img)
    if not allow_multi_angle:
        return best
    if (
        best.lines
        and best.mean_score >= config.LOW_MEAN_SCORE
        and len(best.full_text) >= 12
    ):
        return best

    candidates: list[OCRResult] = [best]
    for angle in (180, 90, 270):
        rotated = preprocess.rotate(img, angle)
        try:
            res = _recognize(rotated)
        except Exception:  # 单个角度失败不影响整体
            continue
        res.angle = angle
        candidates.append(res)
        if (
            res.lines
            and res.mean_score >= config.LOW_MEAN_SCORE
            and len(res.full_text) >= 12
        ):
            break

    best = max(candidates, key=quality)

    if quality(best) < 40 or best.mean_score < config.LOW_MEAN_SCORE:
        try:
            res = _recognize(preprocess.enhance(img))
            res.enhanced = True
            if quality(res) > quality(best):
                best = res
        except Exception:
            pass

    return best


def warmup() -> None:
    """Load the model early so the first card is not slow.

    No inference happens here, which keeps startup logs quiet.
    """
    with contextlib.suppress(Exception):
        get_engine()
