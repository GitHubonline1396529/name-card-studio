"""Tests for OCR output normalisation and reading-order sorting."""

from __future__ import annotations

from types import SimpleNamespace

from src.pipeline.ocr import (
    OCRLine,
    _normalize_output,
    _sort_reading_order,
)


def test_normalize_output_reads_text_scores_and_boxes() -> None:
    """Convert a RapidOCR result object into line records."""
    out = SimpleNamespace(
        txts=["张伟", " 销售经理 "],
        scores=[0.98, 0.91],
        boxes=[
            [[0, 0], [20, 0], [20, 10], [0, 10]],
            [[0, 20], [60, 20], [60, 30], [0, 30]],
        ],
    )

    lines = _normalize_output(out)

    assert [line.text for line in lines] == ["张伟", "销售经理"]
    assert [line.score for line in lines] == [0.98, 0.91]
    assert lines[0].box == [[0.0, 0.0], [20.0, 0.0], [20.0, 10.0], [0.0, 10.0]]


def test_normalize_output_defaults_missing_scores_and_boxes() -> None:
    """Fall back to full confidence and empty boxes when fields are absent."""
    out = SimpleNamespace(txts=["张伟"], scores=None, boxes=None)

    lines = _normalize_output(out)

    assert len(lines) == 1
    assert lines[0].score == 1.0
    assert lines[0].box == []


def test_normalize_output_skips_blank_text() -> None:
    """Drop empty and whitespace-only recognitions."""
    out = SimpleNamespace(txts=["张伟", "", "   "], scores=[0.9, 0.8, 0.7])

    lines = _normalize_output(out)

    assert [line.text for line in lines] == ["张伟"]


def test_normalize_output_returns_empty_without_txts() -> None:
    """Treat an object without text output as an empty result."""
    assert _normalize_output(SimpleNamespace()) == []


def test_sort_reading_order_groups_rows_and_sorts_columns() -> None:
    """Read rows top to bottom and each row left to right."""
    top_left = _line("公司", x=0, y=0)
    top_right = _line("部门", x=100, y=0)
    bottom = _line("张伟", x=0, y=40)

    ordered = _sort_reading_order([top_right, bottom, top_left])

    assert [line.text for line in ordered] == ["公司", "部门", "张伟"]


def test_sort_reading_order_keeps_lines_without_boxes() -> None:
    """Keep the original order when no geometry is available."""
    first = OCRLine(text="第一行", score=0.9, box=[])
    second = OCRLine(text="第二行", score=0.9, box=[])

    assert _sort_reading_order([first, second]) == [first, second]


def test_sort_reading_order_returns_empty_for_empty_input() -> None:
    """Return an empty list when there is nothing to sort."""
    assert _sort_reading_order([]) == []


def _line(text: str, x: int, y: int) -> OCRLine:
    """Build a line with a 10-pixel-high box at the given position."""
    return OCRLine(
        text=text,
        score=0.9,
        box=[
            [float(x), float(y)],
            [float(x + 10), float(y)],
            [float(x + 10), float(y + 10)],
            [float(x), float(y + 10)],
        ],
    )
