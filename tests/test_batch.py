"""Tests for batch target selection, especially reviewed cards."""

from __future__ import annotations

import contextlib
from types import SimpleNamespace

from src import config, messages
from src.providers.errors import KIND_BALANCE, ProviderFatalError
from src.services.batch import make_reporter, run_llm_stage, select_targets
from src.services.card_service import CardService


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


class _FakeStore:
    """Minimal card store for batch failover tests."""

    def __init__(self, cards: list[dict]):
        self.cards = {card["id"]: card for card in cards}

    def get(self, card_id: str) -> dict:
        return self.cards[card_id]

    def lock(self, card_id: str):
        return contextlib.nullcontext()


class _FakeExtractor:
    """Extractor carrying only the active provider backend."""

    def __init__(self, backend: str):
        self.cfg = SimpleNamespace(backend=backend)


class _FakeService:
    """Service double recording provider calls and rule fallbacks."""

    def __init__(
        self,
        cards: list[dict],
        providers: list[tuple[str, str]],
        *,
        fatal_after: dict[str, int] | None = None,
        errors: dict[str, ProviderFatalError] | None = None,
    ):
        self.store = _FakeStore(cards)
        self.providers = providers
        self.fatal_after = fatal_after or {}
        self.errors = errors or {}
        self.ensure_calls: list[tuple[str | None, set[str]]] = []
        self.attempts: dict[str, list[str]] = {}
        self.fallbacks: list[tuple[str, str]] = []
        self.closed = 0
        self._llm_cfg = SimpleNamespace(concurrency=1)

    def _ensure_llm(self, provider: str | None, *, exclude=None):
        excluded = set(exclude or ())
        self.ensure_calls.append((provider, excluded))
        if provider:
            matches = [item for item in self.providers if item[0] == provider]
        else:
            matches = [
                item for item in self.providers if item[0] not in excluded
            ]
        if not matches:
            raise RuntimeError("没有可用 Provider")
        backend, name = matches[0]
        self._llm_cfg = SimpleNamespace(concurrency=1)
        return _FakeExtractor(backend), f"{name} model-{backend}"

    def _close_llm(self) -> None:
        self.closed += 1

    def _mark_failed(self, card_id: str, message: str) -> None:
        card = self.store.get(card_id)
        card["status"] = "failed"
        card["errors"] = [message]

    def _extract_card(
        self,
        card_id: str,
        extractor,
        *,
        fallback_reason: str = "",
    ) -> None:
        card = self.store.get(card_id)
        if extractor is None:
            self.fallbacks.append((card_id, fallback_reason))
            card["status"] = "failed" if fallback_reason else "done"
            card["entries"] = [{"name": "规则结果"}]
            card["errors"] = (
                [messages.LLM_FALLBACK_REASON.format(reason=fallback_reason)]
                if fallback_reason
                else []
            )
            return
        backend = extractor.cfg.backend
        attempts = self.attempts.setdefault(backend, [])
        attempts.append(card_id)
        if (
            backend in self.fatal_after
            and len(attempts) > self.fatal_after[backend]
        ):
            raise self.errors[backend]
        card["status"] = "done"
        card["entries"] = [{"name": backend}]
        card["errors"] = []


def _batch_cards(count: int = 3) -> list[dict]:
    return [
        {"id": f"card-{index}", "status": "ocr_done", "entries": []}
        for index in range(1, count + 1)
    ]


def test_auto_mode_switches_provider_and_only_reruns_remaining() -> None:
    """Fail over to the next provider without repeating successful cards."""
    cards = _batch_cards()
    fatal = ProviderFatalError(
        "First", KIND_BALANCE, 402, detail="balance insufficient"
    )
    service = _FakeService(
        cards,
        [("p1", "First"), ("p2", "Second")],
        fatal_after={"p1": 1},
        errors={"p1": fatal},
    )
    summary = {"errors": []}
    events: list[dict] = []

    processed = run_llm_stage(
        service, cards, summary, make_reporter(events.append), None, True
    )

    assert processed == ["card-1", "card-2", "card-3"]
    assert service.attempts["p1"] == ["card-1", "card-2"]
    assert service.attempts["p2"] == ["card-2", "card-3"]
    assert all(card["status"] == "done" for card in cards)
    assert any("余额不足" in error for error in summary["errors"])
    assert any("尝试下一个 Provider" in event["message"] for event in events)
    assert summary["llm"].startswith("Second ")
    assert service.closed >= 2


def test_all_providers_failed_falls_back_with_real_reason() -> None:
    """Mark cards failed with the provider reason only after all candidates."""
    cards = _batch_cards()
    first = ProviderFatalError("First", KIND_BALANCE, 402)
    second = ProviderFatalError("Second", KIND_BALANCE, 402)
    service = _FakeService(
        cards,
        [("p1", "First"), ("p2", "Second")],
        fatal_after={"p1": 0, "p2": 0},
        errors={"p1": first, "p2": second},
    )
    summary = {"errors": []}

    processed = run_llm_stage(
        service, cards, summary, lambda *args: None, None, True
    )

    assert len(processed) == 3
    assert service.attempts["p1"] == ["card-1"]
    assert service.attempts["p2"] == ["card-1"]
    assert len(service.fallbacks) == 3
    for card in cards:
        assert card["status"] == "failed"
        assert "所有候选 Provider 均不可用" in card["errors"][0]
        assert "余额不足" in card["errors"][0]
        assert "已用启发式字段" in card["errors"][0]


def test_explicit_provider_does_not_fail_over() -> None:
    """Keep the explicitly selected provider and surface its error."""
    cards = _batch_cards()
    fatal = ProviderFatalError(
        "First", KIND_BALANCE, 402, detail="balance insufficient"
    )
    service = _FakeService(
        cards,
        [("p1", "First"), ("p2", "Second")],
        fatal_after={"p1": 0},
        errors={"p1": fatal},
    )
    summary = {"errors": []}

    processed = run_llm_stage(
        service, cards, summary, lambda *args: None, "p1", True
    )

    assert len(processed) == 3
    assert service.attempts["p1"] == ["card-1"]
    assert "p2" not in service.attempts
    assert [provider for provider, _ in service.ensure_calls] == ["p1"]
    assert all(card["status"] == "failed" for card in cards)
    assert "所有候选 Provider 均不可用" not in cards[0]["errors"][0]
    assert "余额不足" in cards[0]["errors"][0]
    assert any("余额不足" in error for error in summary["errors"])


class _RuleStore:
    """Minimal card store for testing rule fallback on one card."""

    def __init__(self, card: dict, raw_text: str):
        self.card = card
        self.raw_text = raw_text

    def lock(self, card_id: str):
        return contextlib.nullcontext()

    def get(self, card_id: str) -> dict:
        return self.card

    def load_combined_text(self, card_id: str) -> str:
        return self.raw_text

    def load_ocr(self, meta: dict, image: dict):
        return None

    def save(self, meta: dict) -> None:
        self.card = meta

    def save_result(self, card_id: str, payload: dict) -> None:
        self.result = payload


def test_single_card_auto_mode_switches_provider() -> None:
    """Retry one card with the next provider after a fatal error."""
    card = {
        "id": "card-1",
        "status": "ocr_done",
        "reviewed": False,
        "images": [{"sha256": "1"}],
        "entries": [],
    }
    service = object.__new__(CardService)
    service.store = SimpleNamespace(get=lambda card_id: card)
    service.run_ocr_for_card = lambda card_id, **kwargs: card
    extractors = [
        (_FakeExtractor("p1"), "First model-p1"),
        (_FakeExtractor("p2"), "Second model-p2"),
    ]
    ensure_calls: list[tuple[str | None, set[str]]] = []
    attempts: list[str] = []

    def fake_ensure(provider, *, exclude=None):
        ensure_calls.append((provider, set(exclude or ())))
        return extractors[len(ensure_calls) - 1]

    def fake_extract(card_id, extractor, *, fallback_reason=""):
        if extractor is None:
            raise AssertionError("rule fallback should not run")
        attempts.append(extractor.cfg.backend)
        if extractor.cfg.backend == "p1":
            raise ProviderFatalError("First", KIND_BALANCE, 402)

    service._ensure_llm = fake_ensure
    service._extract_card = fake_extract
    service._close_llm = lambda: None

    summary = service.extract_card("card-1", provider=None)

    assert attempts == ["p1", "p2"]
    assert ensure_calls == [(None, set()), (None, {"p1"})]
    assert summary["llm"] == "Second model-p2"
    assert summary["rules_only"] is False
    assert any("余额不足" in error for error in summary["errors"])


def test_single_card_explicit_provider_falls_back_with_reason() -> None:
    """Do not switch an explicit provider on a single-card request."""
    card = {
        "id": "card-1",
        "status": "ocr_done",
        "reviewed": False,
        "images": [{"sha256": "1"}],
        "entries": [],
    }
    service = object.__new__(CardService)
    service.store = SimpleNamespace(get=lambda card_id: card)
    service.run_ocr_for_card = lambda card_id, **kwargs: card
    fallbacks: list[str] = []

    def fake_extract(card_id, extractor, *, fallback_reason=""):
        if extractor is None:
            fallbacks.append(fallback_reason)
            return
        raise ProviderFatalError("First", KIND_BALANCE, 402)

    service._ensure_llm = lambda provider, *, exclude=None: (
        _FakeExtractor("p1"),
        "First model-p1",
    )
    service._extract_card = fake_extract
    service._close_llm = lambda: None

    summary = service.extract_card("card-1", provider="p1")

    assert len(fallbacks) == 1
    assert "余额不足" in fallbacks[0]
    assert summary["llm"] == "off"
    assert summary["rules_only"] is True
    assert "余额不足" in summary["errors"][0]


def test_rule_fallback_records_provider_reason() -> None:
    """Keep the concrete provider failure in the card error list."""
    card = {"id": "card-1", "images": [], "entries": []}
    store = _RuleStore(
        card,
        "上海示例国际物流有限公司\n张三\n手机：13800138000",
    )
    service = object.__new__(CardService)
    service.store = store
    service._llm_cfg = None

    service._extract_card(
        "card-1",
        None,
        fallback_reason="SiliconFlow 余额不足或额度耗尽(402)",
    )

    assert card["status"] == "failed"
    assert len(card["entries"]) == 1
    assert "SiliconFlow 余额不足" in card["errors"][-1]
    assert "已用启发式字段，下次批量会重试" in card["errors"][-1]
