"""Batch extraction stages: target selection, OCR, LLM and export."""

from __future__ import annotations

import contextlib
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from .. import config
from ..core.status import (
    READY_STATUSES,
    STATUS_COLLECTING,
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_OCR_FAILED,
    STATUS_OCR_PENDING,
    STATUS_PROCESSING,
    STATUS_STALE,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .card_service import CardService

log = logging.getLogger(__name__)


def make_reporter(progress):
    """Wrap a progress callback so failures never break a batch run."""

    def report(
        stage: str,
        done: int = 0,
        total: int = 0,
        message: str = "",
        card_id: str = "",
    ) -> None:
        if not progress:
            return
        with contextlib.suppress(Exception):
            progress(
                {
                    "stage": stage,
                    "done": done,
                    "total": total,
                    "message": message,
                    "card_id": card_id,
                }
            )

    return report


def select_targets(
    cards: list[dict], force: bool
) -> tuple[list[dict], int, int]:
    """Return cards that need processing, plus single-image and skip counters.

    Reviewed cards are never selected, even with `force`, because their
    fields were confirmed manually. Single-image cards are selected too, so
    a batch can process cards that were uploaded without a back side.

    Args:
        cards: Every card in the library.
        force: Reprocess cards that already have results.

    Returns:
        The target cards, how many targets have fewer than two images, and
        the reviewed skip counter.
    """
    targets: list[dict] = []
    skipped_reviewed = 0
    for meta in cards:
        if meta.get("reviewed"):
            skipped_reviewed += 1
            continue
        status = meta.get("status", "")
        if status == STATUS_PROCESSING:
            targets.append(meta)
            continue
        # 新增字段后（如主营业务），旧卡 entries 缺键就自动补跑一次
        if status in (STATUS_DONE, STATUS_STALE, STATUS_FAILED) and any(
            isinstance(entry, dict)
            and any(name not in entry for name in config.FIELDS)
            for entry in (meta.get("entries") or [])
        ):
            targets.append(meta)
            continue
        if (
            force
            or status in READY_STATUSES
            or status
            in (
                STATUS_COLLECTING,
                STATUS_OCR_PENDING,
                STATUS_OCR_FAILED,
            )
        ):
            targets.append(meta)
    single_image = sum(
        1 for meta in targets if len(meta.get("images") or []) < 2
    )
    return targets, single_image, skipped_reviewed


def run_ocr_stage(
    service: CardService,
    targets: list[dict],
    summary: dict,
    report,
) -> None:
    """Run OCR for cards whose images or combined text are incomplete."""
    need_ocr = [
        meta
        for meta in targets
        if any(
            image.get("ocr_status") != "done"
            for image in meta.get("images", [])
        )
        or not service.store.load_combined_text(meta["id"])
    ]
    for idx, meta in enumerate(need_ocr, start=1):
        report("ocr", idx - 1, len(need_ocr), "识别图片文字…", meta["id"])
        try:
            service.run_ocr_for_card(meta["id"])
        except Exception as exc:
            log.exception("OCR failed: %s", meta["id"])
            summary["errors"].append(f"{meta['id'][:8]} OCR 失败：{exc}")
        report("ocr", idx, len(need_ocr), "识别图片文字…", meta["id"])


def _llm_worker_count(service: CardService) -> int:
    cfg = service._llm_cfg
    return max(1, cfg.concurrency if cfg else 1)


def run_llm_stage(
    service: CardService,
    targets: list[dict],
    summary: dict,
    report,
    provider: str | None,
    use_llm: bool,
) -> list[str]:
    """Run LLM extraction, or rules only, and return processed card IDs."""
    extractor = None
    llm_label = "off"
    if use_llm:
        try:
            extractor, llm_label = service._ensure_llm(provider)
            summary["llm"] = llm_label
        except Exception as exc:
            summary["errors"].append(f"LLM 不可用：{exc}")
            report(
                "llm",
                0,
                len(targets),
                f"LLM 不可用，使用规则结果：{exc}",
            )

    if extractor is None:
        return _rules_only(service, targets, summary, report)
    return _llm_batch(service, targets, summary, report, extractor, llm_label)


def _rules_only(
    service: CardService,
    targets: list[dict],
    summary: dict,
    report,
) -> list[str]:
    processed: list[str] = []
    for idx, meta in enumerate(targets, start=1):
        try:
            service._extract_card(meta["id"], None)
            processed.append(meta["id"])
        except Exception as exc:
            summary["errors"].append(f"{meta['id'][:8]} 处理失败：{exc}")
        report("llm", idx, len(targets), "使用规则结果…", meta["id"])
    return processed


def _llm_batch(
    service: CardService,
    targets: list[dict],
    summary: dict,
    report,
    extractor,
    llm_label: str,
) -> list[str]:
    workers = _llm_worker_count(service)
    report("llm", 0, len(targets), f"{llm_label} 抽取字段…")
    aborted = threading.Event()
    counter = {"done": 0}
    counter_lock = threading.Lock()
    total = len(targets)

    def task(meta: dict) -> bool:
        if aborted.is_set():
            return False
        try:
            service._extract_card(meta["id"], extractor)
            return True
        except PermissionError:
            aborted.set()
            raise
        except Exception as exc:
            log.warning("LLM extraction failed: %s: %s", meta["id"], exc)
            service._mark_failed(meta["id"], f"LLM 抽取失败：{exc}")
            return False
        finally:
            with counter_lock:
                counter["done"] += 1
                report(
                    "llm",
                    counter["done"],
                    total,
                    "抽取字段…",
                    meta["id"],
                )

    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = list(pool.map(task, targets))
    except PermissionError:
        aborted.set()
        outcomes = []
    processed = (
        [meta["id"] for meta, ok in zip(targets, outcomes, strict=True) if ok]
        if outcomes
        else []
    )
    if aborted.is_set():
        summary["errors"].append("LLM 鉴权失败，后续卡片降级为规则结果")
        _retry_with_rules(service, targets, processed)
    return processed


def _retry_with_rules(
    service: CardService, targets: list[dict], processed: list[str]
) -> None:
    for meta in targets:
        if meta["id"] in processed:
            continue
        fresh = service.store.get(meta["id"])
        if fresh.get("status") == STATUS_DONE and fresh.get("entries"):
            processed.append(meta["id"])
            continue
        try:
            service._extract_card(meta["id"], None)
            processed.append(meta["id"])
        except Exception as exc:
            log.warning("Rule fallback failed: %s: %s", meta["id"], exc)


def failed_count(service: CardService, targets: list[dict]) -> int:
    """Count target cards that ended in the failed state."""
    return sum(
        1
        for meta in targets
        if service.store.get(meta["id"]).get("status") == STATUS_FAILED
    )


def run_export_stage(service: CardService, summary: dict, report) -> None:
    """Export the workbook, recording success or failure in `summary`."""
    report("export", 0, 1, "生成 Excel…")
    try:
        from .. import exporter

        summary["exported"] = str(exporter.export_cards(service.store))
    except Exception as exc:
        log.exception("Export failed")
        summary["export_error"] = str(exc)
    report("export", 1, 1, "生成 Excel…")
