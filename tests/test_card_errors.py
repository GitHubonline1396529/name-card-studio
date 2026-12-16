"""Tests for de-duplicating card error notices."""

from __future__ import annotations

from src.core.card_errors import MAX_CARD_ERRORS, append_card_error
from src.services.card_service import CardService
from src.storage.card_store import CardStore

LLM_FAILURE = "LLM 未返回结果，已用启发式字段，下次批量会重试"


class _EmptyExtractor:
    """Extractor stub that reports no LLM result."""

    def extract(self, raw_text: str, rule_values: dict) -> None:
        """Return no LLM values so extraction falls back to rules."""
        return None


def test_append_card_error_collapses_duplicates_but_keeps_distinct() -> None:
    """Keep one copy of each message in recency order."""
    errors = ["A", "B", "A"]
    assert append_card_error(errors, "B") == ["A", "B"]
    assert append_card_error(["A", "A", "C"], "B") == ["A", "C", "B"]


def test_append_card_error_keeps_latest_messages_up_to_limit() -> None:
    """Trim the oldest messages while preserving the newest duplicate."""
    errors = [f"err-{index}" for index in range(MAX_CARD_ERRORS + 2)]
    updated = append_card_error(errors, "err-1")

    assert updated == [
        *(f"err-{index}" for index in range(3, MAX_CARD_ERRORS + 2)),
        "err-1",
    ]


def test_mark_failed_records_same_message_once(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Repeated batch failures do not accumulate identical notices."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    service = CardService(card_store)

    for _ in range(4):
        service._mark_failed(meta["id"], LLM_FAILURE)

    assert card_store.get(meta["id"])["errors"] == [LLM_FAILURE]


def test_extract_card_records_same_llm_failure_once(
    card_store: CardStore, image_bytes: bytes, sample_text: str
) -> None:
    """Repeated extraction failures keep one notice in meta.json."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    card_store.save_combined_text(meta["id"], sample_text)
    service = CardService(card_store)

    for _ in range(4):
        service._extract_card(meta["id"], _EmptyExtractor())

    saved = card_store.get(meta["id"])
    assert saved["status"] == "failed"
    assert saved["errors"] == [LLM_FAILURE]
