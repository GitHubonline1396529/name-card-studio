"""Tests for batch target selection, especially reviewed cards."""

from __future__ import annotations

from src import config
from src.services.batch import select_targets


def _card(**values: object) -> dict:
    card = {
        "id": "a" * 64,
        "status": "done",
        "entries": [dict.fromkeys(config.FIELDS, "")],
        "images": [{"sha256": "1"}, {"sha256": "2"}],
    }
    card.update(values)
    return card


def test_select_targets_skips_reviewed_even_with_force() -> None:
    """Keep reviewed cards out of every batch, including forced reruns."""
    targets, single_image, reviewed = select_targets(
        [_card(reviewed=True)], force=True
    )

    assert targets == []
    assert single_image == 0
    assert reviewed == 1


def test_select_targets_keeps_unreviewed_force_target() -> None:
    """Select a finished unreviewed card only when force is set."""
    card = _card()

    assert select_targets([card], force=False)[0] == []
    assert select_targets([card], force=True)[0] == [card]


def test_select_targets_includes_collecting_cards() -> None:
    """Process single-image cards instead of skipping them."""
    collecting = _card(
        status="collecting", entries=[], images=[{"sha256": "1"}]
    )
    reviewed = _card(reviewed=True)
    target = _card(status="ocr_done")

    targets, single_image, skipped_reviewed = select_targets(
        [collecting, reviewed, target], force=False
    )

    assert targets == [collecting, target]
    assert single_image == 1
    assert skipped_reviewed == 1
