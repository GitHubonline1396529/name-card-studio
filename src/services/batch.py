"""Batch extraction stages: target selection, OCR, LLM and export."""

from __future__ import annotations

import contextlib
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from .. import config, messages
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
from ..providers import ProviderFatalError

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
    """Run LLM extraction, failing over between auto-selected providers.

    Cards that already succeeded are never sent to another provider. Fatal
    provider errors stop further dispatch immediately; an explicit provider is
    never replaced, while auto mode advances to the next candidate.

    Args:
        service: Card service owning provider state.
        targets: Cards selected for this batch.
        summary: Mutable batch summary.
        report: Progress callback.
        provider: Explicit provider ID or alias; `None` means auto.
        use_llm: When false, only rule extraction runs.

    Returns:
        The processed card IDs, including rule fallbacks.
    """
    if not use_llm:
        return _rules_only(service, targets, summary, report)

    explicit = bool(provider and provider not in {"auto", "off"})
    pending = list(targets)
    processed: list[str] = []
    excluded: set[str] = set()
    failures: list[str] = []
    fallback = False
    while pending:
        try:
            extractor, llm_label = service._ensure_llm(
                provider, exclude=excluded
            )
        except Exception as exc:
            reason = f"LLM 不可用：{exc}"
            failures.append(reason)
            summary["errors"].append(reason)
            report(
                "llm",
                len(processed),
                len(targets),
                f"LLM 不可用，使用规则结果：{exc}",
            )
            fallback = True
            break
        summary["llm"] = llm_label
        report(
            "llm",
            len(processed),
            len(targets),
            f"{llm_label} 抽取字段…",
        )
        try:
            round_processed, fatal = _llm_batch(
                service,
                pending,
                summary,
                report,
                extractor,
                offset=len(processed),
                total=len(targets),
            )
        finally:
            service._close_llm()
        processed.extend(round_processed)
        done = set(processed)
        pending = [meta for meta in pending if meta["id"] not in done]
        if fatal is None:
            fallback = False
            break
        failures.append(str(fatal))
        summary["errors"].append(str(fatal))
        log.warning("Provider fatal error: %s", fatal)
        if explicit:
            fallback = True
            break
        excluded.add(extractor.cfg.backend)
        fallback = True
        if not pending:
            break
        report(
            "llm",
            len(processed),
            len(targets),
            messages.PROVIDER_TRY_NEXT.format(reason=fatal),
        )
    if pending and fallback:
        reason = "；".join(dict.fromkeys(failures)) or "没有可用的 Provider"
        if not explicit:
            reason = messages.LLM_ALL_PROVIDERS_FAILED.format(reason=reason)
        report(
            "llm",
            len(processed),
            len(targets),
            f"使用规则结果：{reason}",
        )
        _retry_with_rules(service, pending, processed, reason)
    return processed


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
    *,
    offset: int = 0,
    total: int | None = None,
) -> tuple[list[str], ProviderFatalError | None]:
    """Run one concurrent extraction round with one provider.

    Args:
        service: Card service used to extract cards.
        targets: Cards not yet processed in this batch.
        summary: Mutable batch summary.
        report: Progress callback.
        extractor: Extractor configured for the active provider.
        offset: Cards already processed before this round.
        total: Total batch targets for progress reporting.

    Returns:
        The successfully processed card IDs and the first fatal provider
        error, if any. Cards stopped by that error stay unprocessed.
    """
    workers = _llm_worker_count(service)
    aborted = threading.Event()
    counter = {"done": 0}
    counter_lock = threading.Lock()
    fatal_holder: list[ProviderFatalError] = []
    fatal_lock = threading.Lock()
    total = total if total is not None else len(targets)

    def task(meta: dict) -> str:
        if aborted.is_set():
            return "skipped"
        try:
            service._extract_card(meta["id"], extractor)
            return "done"
        except ProviderFatalError as exc:
            with fatal_lock:
                if not fatal_holder:
                    fatal_holder.append(exc)
            aborted.set()
            return "fatal"
        except Exception as exc:
            log.warning("LLM extraction failed: %s: %s", meta["id"], exc)
            service._mark_failed(meta["id"], f"LLM 抽取失败：{exc}")
            return "failed"
        finally:
            with counter_lock:
                counter["done"] += 1
                report(
                    "llm",
                    min(total, offset + counter["done"]),
                    total,
                    "抽取字段…",
                    meta["id"],
                )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outcomes = list(pool.map(task, targets))
    processed = [
        meta["id"]
        for meta, outcome in zip(targets, outcomes, strict=True)
        if outcome == "done"
    ]
    return processed, (fatal_holder[0] if fatal_holder else None)


def _retry_with_rules(
    service: CardService,
    targets: list[dict],
    processed: list[str],
    reason: str = "",
) -> None:
    for meta in targets:
        if meta["id"] in processed:
            continue
        fresh = service.store.get(meta["id"])
        if fresh.get("status") == STATUS_DONE and fresh.get("entries"):
            processed.append(meta["id"])
            continue
        try:
            service._extract_card(meta["id"], None, fallback_reason=reason)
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
