"""Card service: per-image OCR, cross-image merging and batch extraction.

OCR runs while images are archived, so text lands on disk immediately and
never leaves the machine. The LLM pass only runs for the batch action and
writes its results back into `meta.json`.
"""

from __future__ import annotations

import contextlib
import json
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .. import config, messages
from ..core.card_errors import append_card_error
from ..core.errors import CardError
from ..core.fs import sha256_file
from ..core.status import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_OCR_DONE,
    STATUS_OCR_FAILED,
    STATUS_OCR_PENDING,
    STATUS_OCR_RUNNING,
    STATUS_STALE,
)
from ..core.time import now_iso
from ..llm import extractor as llm_extract
from ..llm.local_server import LocalServerManager
from ..pipeline import fields, merge, preprocess
from ..pipeline import ocr as ocr_engine
from ..pipeline import qr as qr_engine
from ..providers import (
    ProviderFatalError,
    ProviderStore,
    select_llm_config,
)
from ..providers.models import LLMConfig
from ..storage.card_store import CardStore

log = logging.getLogger(__name__)

# RapidOCR 不是线程安全的，全局串行
_OCR_LOCK = threading.Lock()

# `_extractor` 与 `_llm_cfg` 是实例级共享状态，批量与单卡任务必须串行切换
_LLM_LOCK = threading.Lock()


def _qr_codes_from_dict(data: dict | None) -> list[qr_engine.QRCode]:
    codes: list[qr_engine.QRCode] = []
    if not isinstance(data, dict):
        return codes
    for item in data.get("codes") or []:
        try:
            codes.append(
                qr_engine.QRCode(
                    text=str(item.get("text", "")),
                    kind=str(item.get("kind", "其它")),
                    valid=bool(item.get("valid", False)),
                    fmt=str(item.get("format", "")),
                )
            )
        except Exception:
            continue
    return codes


def _recognize(
    prepared: preprocess.Prepared, path: Path
) -> tuple[preprocess.Prepared, ocr_engine.OCRResult, str]:
    """Recognise text, retrying the raw photo when the crop looks cut off.

    A false quadrilateral can pass the aspect guard yet still slice off part
    of the card, and the truncated lines keep high confidence. When the crop
    geometry or edge-hugging lines look suspicious, run OCR on the raw photo
    too and keep it only when it clearly reads more text.

    Args:
        prepared: Prepared image produced from `path`.
        path: Original image path, used for the fallback pass.

    Returns:
        The prepared copy that produced the text, the OCR result and the
        fallback reason (`""` when the rectified result was kept).
    """
    result = ocr_engine.run(prepared.image)
    if not prepared.rectified:
        return prepared, result, ""
    reason = preprocess.rectify_suspicion(
        prepared, [line.box for line in result.lines]
    )
    if not reason:
        return prepared, result, ""
    raw = preprocess.prepare(path, rectify=False)
    raw_result = ocr_engine.run(raw.image)
    threshold = ocr_engine.quality(result) * config.RECTIFY_FALLBACK_GAIN
    if ocr_engine.quality(raw_result) > threshold:
        return raw, raw_result, reason
    return prepared, result, ""


def _scan_qr(prepared: preprocess.Prepared, path: Path) -> qr_engine.QRScan:
    """Decode QR codes, retrying the unrectified photo when needed.

    Perspective correction can crop a code at the card edge, which removes a
    finder pattern and makes the symbol undecodable. When the rectified copy
    yields no valid WeChat code, scan the original high-resolution photo.

    Args:
        prepared: Result of `preprocess.prepare` for the card image.
        path: Original image path, used for the fallback pass.

    Returns:
        The first scan containing a valid WeChat code, or the rectified scan.
    """
    scan = qr_engine.scan(prepared.image_hd)
    if prepared.rectified and not scan.wechat:
        fallback = preprocess.prepare(path, rectify=False)
        fallback_scan = qr_engine.scan(fallback.image_hd)
        if fallback_scan.wechat:
            return fallback_scan
    return scan


class CardService:
    """Orchestrate OCR, QR decoding, batch extraction and legacy import.

    Attributes:
        store: Card library used for every read and write.
    """

    def __init__(
        self,
        store: CardStore,
        local_servers: LocalServerManager | None = None,
        provider_store: ProviderStore | None = None,
    ):
        """Create the service around one card store.

        Args:
            store: Card library that owns files and metadata.
            local_servers: Optional shared local server manager.
            provider_store: Optional shared provider store.
        """
        self.store = store
        if local_servers is None:
            provider_store = provider_store or ProviderStore()
            local_servers = LocalServerManager(provider_store)
        elif provider_store is None:
            provider_store = local_servers.store
        self.provider_store = provider_store
        self.local_servers = local_servers
        self._extractor: llm_extract.LLMExtractor | None = None
        self._llm_cfg: LLMConfig | None = None

    # ================================================================ OCR
    def run_ocr_for_card(
        self, card_id: str, force: bool = False, confirm_single: bool = False
    ) -> dict:
        """Run OCR on every image of one card and persist the results.

        Args:
            card_id: Card to process.
            force: Ignore cached per-image OCR results and recognise again.
            confirm_single: Mark the card as intentionally single-sided.

        Returns:
            The updated metadata after OCR finishes.
        """
        with self.store.lock(card_id):
            meta = self.store.get(card_id)
            images = meta.get("images", [])
            if not images:
                return meta
            meta["status"] = STATUS_OCR_RUNNING
            if confirm_single:
                meta["single_confirmed"] = True
            self.store.save(meta)

        try:
            with _OCR_LOCK:
                for image in images:
                    cached = None if force else self.store.load_ocr(meta, image)
                    if cached and cached.get("ocr"):
                        image["ocr_status"] = "done"
                        image["ocr_mean"] = float(
                            cached["ocr"].get("mean_score", 0.0)
                        )
                        image["ocr_min"] = float(
                            cached["ocr"].get("min_score", 0.0)
                        )
                        continue
                    self._ocr_image(meta, image)
        except Exception as exc:
            log.exception("OCR failed: %s", card_id)
            with self.store.lock(card_id):
                meta = self.store.get(card_id)
                meta["status"] = STATUS_OCR_FAILED
                meta["errors"] = append_card_error(
                    meta.get("errors"), f"OCR 失败：{exc}"
                )
                self.store.save(meta)
            return meta

        combined = self._combine(meta)
        self.store.save_combined_text(card_id, combined)

        with self.store.lock(card_id):
            meta = self.store.get(card_id)
            pending = [
                i
                for i in meta.get("images", [])
                if i.get("ocr_status") != "done"
            ]
            empty = not combined.strip()
            if pending:
                # OCR 期间又补了图，留给下一次 OCR 处理
                meta["status"] = STATUS_OCR_PENDING
            elif meta.get("entries"):
                # 已有识别结果，补图后需要重跑 LLM
                meta["status"] = STATUS_STALE
            elif empty:
                meta["status"] = STATUS_OCR_FAILED
                meta["errors"] = append_card_error(
                    meta.get("errors"),
                    "OCR 未识别出文字，可能是模糊、反光或非名片图片",
                )
            else:
                meta["status"] = STATUS_OCR_DONE
                if len(meta.get("images", [])) < config.MAX_IMAGES_PER_CARD:
                    meta["single_confirmed"] = True
            meta["label"] = self._guess_label(meta, combined)
            self.store.save(meta)
        return meta

    def _ocr_image(self, meta: dict, image: dict) -> dict:
        path = self.store.image_path(meta, image)
        started = time.perf_counter()
        prepared = preprocess.prepare(path, rectify=config.ENABLE_RECTIFY)
        prepared, ocr, fallback = _recognize(prepared, path)
        try:
            scan = _scan_qr(prepared, path)
        except Exception as exc:
            log.warning("QR decoding failed: %s", exc)
            scan = qr_engine.QRScan()
        payload = {
            "sha256": image["sha256"],
            "file": image.get("file", ""),
            "original_name": image.get("original_name", ""),
            "when": now_iso(),
            "elapsed": round(time.perf_counter() - started, 3),
            "preprocess": {
                "rectified": prepared.rectified,
                "quad_ratio": round(prepared.quad_ratio, 4),
                "orig_size": list(prepared.orig_size),
                "work_size": list(prepared.work_size),
                "fallback": fallback,
            },
            "ocr": ocr.to_dict(),
            "qr": scan.to_dict(),
        }
        self.store.save_ocr(meta, image, payload)
        with self.store.lock(meta["id"]):
            fresh = self.store.get(meta["id"])
            target = next(
                (i for i in fresh["images"] if i["sha256"] == image["sha256"]),
                None,
            )
            if target is not None:
                target["ocr_status"] = "done"
                target["ocr_mean"] = round(ocr.mean_score, 4)
                target["ocr_min"] = round(ocr.min_score, 4)
                self.store.save(fresh)
        image["ocr_status"] = "done"
        image["ocr_mean"] = round(ocr.mean_score, 4)
        image["ocr_min"] = round(ocr.min_score, 4)
        return payload

    def refresh_text(self, card_id: str) -> dict:
        """Recompute the merged text after images are added or removed.

        Without this the next batch pass would still see text from a deleted
        image.

        Args:
            card_id: Card whose merged text must be rebuilt.

        Returns:
            The updated metadata.
        """
        with self.store.lock(card_id):
            meta = self.store.get(card_id)
            combined = self._combine(meta)
            self.store.save_combined_text(card_id, combined)
            label = self._guess_label(
                {k: v for k, v in meta.items() if k != "label"}, combined
            )
            if label:
                meta["label"] = label
            self.store.save(meta)
            return meta

    def _combine(self, meta: dict) -> str:
        """Merge OCR text of all images on a card, dropping duplicate lines."""
        seen: set[str] = set()
        blocks: list[str] = []
        for image in sorted(
            meta.get("images", []), key=lambda i: i.get("added_at", "")
        ):
            data = self.store.load_ocr(meta, image)
            if not data:
                continue
            lines: list[str] = []
            for line in (data.get("ocr") or {}).get("lines", []):
                text = (line.get("text") or "").strip()
                if not text:
                    continue
                key = merge.norm(text)
                if key and key in seen:
                    continue
                if key:
                    seen.add(key)
                lines.append(text)
            if lines:
                blocks.append("\n".join(lines))
        return "\n".join(blocks)

    def _merged_qr(self, meta: dict) -> qr_engine.QRScan:
        index: dict[str, qr_engine.QRCode] = {}
        for image in meta.get("images", []):
            data = self.store.load_ocr(meta, image)
            for code in _qr_codes_from_dict((data or {}).get("qr")):
                key = f"{code.text}|{code.kind}"
                existing = index.get(key)
                if existing is None or (code.valid and not existing.valid):
                    index[key] = code
        return qr_engine.QRScan(codes=list(index.values()))

    def _guess_label(self, meta: dict, text: str) -> str:
        if meta.get("label"):
            return meta["label"]
        guess = fields.guess_fields(text)
        parts = [guess.get("name", ""), guess.get("company", "")]
        label = " · ".join(p for p in parts if p)
        if label:
            return label
        stripped = text.strip()
        return stripped.splitlines()[0][:24] if stripped else ""

    # ================================================================ LLM
    def _ensure_llm(
        self, provider: str | None, *, exclude: set[str] | None = None
    ) -> tuple[llm_extract.LLMExtractor | None, str]:
        cfg = select_llm_config(
            provider, store=self.provider_store, exclude=exclude
        )
        if cfg.is_local:
            self.local_servers.ensure_running(cfg.backend)
            cfg = self.local_servers.resolve_model(cfg)
        self._llm_cfg = cfg
        self._extractor = llm_extract.LLMExtractor(cfg)
        return self._extractor, f"{cfg.provider_name} {cfg.model}"

    def _close_llm(self) -> None:
        if self._extractor is not None:
            with contextlib.suppress(Exception):
                self._extractor.close()
            self._extractor = None

    def extract_card(
        self,
        card_id: str,
        *,
        force_ocr: bool = False,
        provider: str | None = None,
        use_llm: bool = True,
        progress: Callable[[dict], None] | None = None,
    ) -> dict:
        """Re-run OCR and field extraction for one card.

        OCR text is written to disk before the LLM pass starts, so a failed or
        unavailable model never discards the recognised text.

        Args:
            card_id: Card to process.
            force_ocr: Ignore cached OCR results and recognise images again.
            provider: Provider ID or alias; `None` uses priority order.
            use_llm: When false, only rule extraction runs.
            progress: Optional callback receiving progress payloads.

        Returns:
            A summary with the final status, the LLM label and whether only
            rule extraction ran.

        Raises:
            CardError: If the card is reviewed or has no images.
        """
        meta = self.store.get(card_id)
        if meta.get("reviewed"):
            raise CardError(messages.CARD_REVIEWED_CANNOT_OCR)
        if not meta.get("images"):
            raise CardError(messages.CARD_HAS_NO_IMAGES)

        report = progress or (lambda payload: None)
        report(
            {
                "stage": "ocr",
                "message": "识别图片文字…",
                "card_id": card_id,
            }
        )
        meta = self.run_ocr_for_card(
            card_id, force=force_ocr, confirm_single=True
        )
        # 复核可能在 OCR 期间打开，不能再用新结果覆盖已确认的字段
        if self.store.get(card_id).get("reviewed"):
            raise CardError(messages.CARD_REVIEWED_CANNOT_OCR)
        summary = {
            "card_id": card_id,
            "status": meta.get("status", ""),
            "llm": "off",
            "rules_only": True,
            "ocr_saved": meta.get("status") != STATUS_OCR_FAILED,
            "errors": [],
        }
        if not summary["ocr_saved"]:
            return summary

        report(
            {
                "stage": "llm",
                "message": "抽取字段…",
                "card_id": card_id,
            }
        )
        explicit = bool(provider and provider not in {"auto", "off"})
        try:
            with _LLM_LOCK:
                if not use_llm:
                    self._extract_card(card_id, None)
                else:
                    excluded: set[str] = set()
                    failures: list[str] = []
                    succeeded = False
                    while not succeeded:
                        try:
                            extractor, llm_label = self._ensure_llm(
                                provider, exclude=excluded
                            )
                        except Exception as exc:
                            reason = f"LLM 不可用：{exc}"
                            log.warning("%s %s", card_id, reason)
                            summary["errors"].append(reason)
                            failures.append(reason)
                            break
                        try:
                            self._extract_card(card_id, extractor)
                            succeeded = True
                        except ProviderFatalError as exc:
                            log.warning("%s %s", card_id, exc)
                            summary["errors"].append(str(exc))
                            failures.append(str(exc))
                            if explicit:
                                break
                            excluded.add(extractor.cfg.backend)
                        finally:
                            self._close_llm()
                    if succeeded:
                        summary["llm"] = llm_label
                        summary["rules_only"] = extractor is None
                    else:
                        reason = "；".join(dict.fromkeys(failures))
                        self._extract_card(
                            card_id, None, fallback_reason=reason
                        )
        except Exception as exc:
            log.exception("Field extraction failed: %s", card_id)
            self._mark_failed(card_id, f"字段抽取失败：{exc}")
            raise

        summary["status"] = self.store.get(card_id).get("status", "")
        return summary

    def batch_extract(
        self,
        force: bool = False,
        provider: str | None = None,
        use_llm: bool = True,
        export: bool = True,
        progress: Callable[[dict], None] | None = None,
    ) -> dict:
        """Run batch extraction and optionally export Excel, incrementally.

        Args:
            force: Reprocess cards that already have results.
            provider: Provider ID or alias; `None` uses priority order.
            use_llm: When false, only rule extraction runs.
            export: Whether to write the Excel workbook at the end.
            progress: Optional callback receiving progress payloads.

        Returns:
            Summary counters used by the CLI and the job result payload.
        """
        from . import batch

        report = batch.make_reporter(progress)
        cards = self.store.iter_cards()
        targets, single_image, skipped_reviewed = batch.select_targets(
            cards, force
        )
        summary = {
            "cards_total": len(cards),
            "targets": len(targets),
            "single_image": single_image,
            "skipped_reviewed": skipped_reviewed,
            "processed": 0,
            "failed": 0,
            "llm": "off",
            "exported": "",
            "export_error": "",
            "errors": [],
        }
        if not targets:
            report(
                "export" if export else "llm",
                0,
                0,
                "没有需要识别的卡片",
            )
            if export:
                batch.run_export_stage(self, summary, report)
            return summary

        batch.run_ocr_stage(self, targets, summary, report)
        with _LLM_LOCK:
            try:
                processed_ids = batch.run_llm_stage(
                    self, targets, summary, report, provider, use_llm
                )
            finally:
                self._close_llm()
        summary["processed"] = len(processed_ids)
        summary["failed"] = batch.failed_count(self, targets)

        if export:
            batch.run_export_stage(self, summary, report)
        return summary

    def _export(self, summary: dict, report) -> None:
        from . import batch

        batch.run_export_stage(self, summary, report)

    def _mark_failed(self, card_id: str, message: str) -> None:
        with self.store.lock(card_id):
            meta = self.store.get(card_id)
            meta["status"] = STATUS_FAILED
            meta["errors"] = append_card_error(meta.get("errors"), message)
            self.store.save(meta)

    def _extract_card(
        self,
        card_id: str,
        extractor: llm_extract.LLMExtractor | None,
        *,
        fallback_reason: str = "",
    ) -> None:
        with self.store.lock(card_id):
            meta = self.store.get(card_id)
            images = meta.get("images", [])
            raw_text = self.store.load_combined_text(card_id) or self._combine(
                meta
            )
            if not raw_text.strip():
                meta["status"] = STATUS_OCR_FAILED
                meta["errors"] = append_card_error(
                    meta.get("errors"), messages.NO_OCR_TEXT
                )
                self.store.save(meta)
                raise ValueError(messages.NO_OCR_TEXT)

            ocr_mean = self._weighted_mean(meta)
            ocr_min = min(
                (float(i.get("ocr_min") or 0.0) for i in images), default=0.0
            )
            rule = fields.extract(raw_text)
            llm_values = None
            failure = ""
            if extractor is not None:
                llm_values = extractor.extract(raw_text, rule.values)
                if llm_values is None:
                    failure = messages.LLM_NOT_RETURNED
                    log.warning(
                        "%s LLM returned nothing, using heuristics", card_id
                    )
            elif fallback_reason:
                failure = messages.LLM_FALLBACK_REASON.format(
                    reason=fallback_reason
                )

            merged = merge.merge(
                raw_text=raw_text,
                rule=rule,
                llm_values=llm_values,
                ocr_mean=ocr_mean,
                ocr_min=ocr_min,
            )
            record = dict(merged.record)
            reasons = list(merged.reasons)
            qr_reasons = qr_engine.fill_record(record, self._merged_qr(meta))
            reasons.extend(qr_reasons)
            if len(images) > config.MAX_IMAGES_PER_CARD:
                reasons.append(f"检测到 {len(images)} 张图，已合并处理")
            if len(images) == 1 and not meta.get("single_confirmed"):
                reasons.append(messages.MISSING_IMAGE_RESULT)

            entry = {
                "entry_index": 1,
                **{name: record.get(name, "") for name in config.FIELDS},
                "confidence": merged.confidence,
                "needs_review": bool(reasons),
                "review_reasons": list(dict.fromkeys(reasons)),
            }
            meta["entries"] = [entry]
            # LLM 调用失败时保留启发式结果，但标记 failed，下次批量会重试
            if failure:
                meta["status"] = STATUS_FAILED
                meta["errors"] = append_card_error(meta.get("errors"), failure)
            else:
                meta["status"] = STATUS_DONE
                meta["errors"] = []
            meta["label"] = self._label_from(record, raw_text)
            meta["llm"] = {
                "backend": self._llm_cfg.backend if self._llm_cfg else "rule",
                "provider_name": (
                    self._llm_cfg.provider_name if self._llm_cfg else ""
                ),
                "model": self._llm_cfg.model if self._llm_cfg else "",
                "prompt_version": config.PROMPT_VERSION,
                "prompt_lang": config.PROMPT_LANG,
                "preferred_language": config.PREFERRED_LANGUAGE,
                "prompt_digest": llm_extract.PROMPT_DIGEST,
                "when": now_iso(),
                "llm_used": llm_values is not None,
            }
            self.store.save(meta)
            self.store.save_result(
                card_id,
                {
                    "when": now_iso(),
                    "prompt_version": config.PROMPT_VERSION,
                    "prompt_lang": config.PROMPT_LANG,
                    "preferred_language": config.PREFERRED_LANGUAGE,
                    "prompt_digest": llm_extract.PROMPT_DIGEST,
                    "llm": llm_values,
                    "rule": {"values": rule.values, "hints": rule.hints},
                    "merged": {
                        "record": record,
                        "confidence": merged.confidence,
                        "needs_review": merged.needs_review,
                        "reasons": reasons,
                    },
                },
            )

    @staticmethod
    def _weighted_mean(meta: dict) -> float:
        totals = 0.0
        weight = 0
        for image in meta.get("images", []):
            # 用图片尺寸近似权重，避免额外读文件
            w = max(
                1,
                int(image.get("width") or 1)
                * int(image.get("height") or 1)
                // 100000,
            )
            totals += float(image.get("ocr_mean") or 0.0) * w
            weight += w
        return totals / weight if weight else 0.0

    @staticmethod
    def _label_from(record: dict[str, str], raw_text: str) -> str:
        parts = [record.get("name", ""), record.get("company", "")]
        label = " · ".join(p for p in parts if p)
        if label:
            return label
        guess = fields.guess_fields(raw_text)
        label = " · ".join(
            p for p in (guess.get("name", ""), guess.get("company", "")) if p
        )
        return label or raw_text.strip().splitlines()[0][:24]

    # ================================================================ 迁移
    def import_loose_images(
        self,
        input_dir: Path | None = None,
        progress: Callable[[dict], None] | None = None,
    ) -> dict:
        """Import loose images and subdirectories into the card library.

        Images in the input directory become single-image cards; each
        subdirectory becomes one card with up to the configured image limit.
        Existing OCR results are reused by original file name.

        Args:
            input_dir: Source directory; defaults to `config.INPUT_DIR`.
            progress: Optional callback receiving progress payloads.

        Returns:
            Counters for created, skipped and failed cards plus error text.
        """
        input_dir = Path(input_dir or config.INPUT_DIR)
        legacy_ocr = self._load_legacy_ocr()
        stats = {
            "created": 0,
            "reused_ocr": 0,
            "skipped": 0,
            "failed": 0,
            "errors": [],
        }

        groups: list[list[Path]] = []
        if input_dir.exists():
            loose = sorted(
                (
                    p
                    for p in input_dir.iterdir()
                    if p.is_file() and p.suffix.lower() in config.SUPPORTED_EXTS
                ),
                key=lambda p: p.name.lower(),
            )
            groups.extend([[p] for p in loose])
            for sub in sorted(
                (p for p in input_dir.iterdir() if p.is_dir()),
                key=lambda p: p.name.lower(),
            ):
                files = sorted(
                    (
                        p
                        for p in sub.rglob("*")
                        if p.is_file()
                        and p.suffix.lower() in config.SUPPORTED_EXTS
                    ),
                    key=lambda p: p.name.lower(),
                )
                if files:
                    groups.append(files[: config.MAX_IMAGES_PER_CARD])

        total = len(groups)
        for idx, files in enumerate(groups, start=1):
            if progress:
                with contextlib.suppress(Exception):
                    progress(
                        {
                            "stage": "import",
                            "done": idx - 1,
                            "total": total,
                            "message": f"导入 {files[0].name}",
                            "card_id": "",
                        }
                    )
            try:
                digests = [sha256_file(p) for p in files]
                if all(self.store.image_owner(sha) for sha in digests):
                    stats["skipped"] += 1
                    continue
                uploads = [(p.read_bytes(), p.name) for p in files]
                meta, created = self.store.create_card(uploads)
                card_id = meta["id"]
                if not created:
                    stats["skipped"] += 1
                    continue
                stats["created"] += 1
                self._reuse_ocr(card_id, legacy_ocr, stats)
                self.run_ocr_for_card(card_id, confirm_single=True)
            except Exception as exc:
                log.exception("Import failed: %s", files[0])
                stats["failed"] += 1
                stats["errors"].append(f"{files[0].name}: {exc}")
        return stats

    def _load_legacy_ocr(self) -> dict[str, dict]:
        index: dict[str, dict] = {}
        if not config.OCR_RAW_DIR.exists():
            return index
        for path in config.OCR_RAW_DIR.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            name = data.get("file")
            if name and isinstance(data.get("ocr"), dict):
                index[name] = data
        return index

    def _reuse_ocr(
        self, card_id: str, legacy: dict[str, dict], stats: dict
    ) -> None:
        meta = self.store.get(card_id)
        for image in meta.get("images", []):
            data = legacy.get(image.get("original_name", ""))
            if not data:
                continue
            payload = {
                "sha256": image["sha256"],
                "file": image.get("file", ""),
                "original_name": image.get("original_name", ""),
                "when": data.get("when") or now_iso(),
                "reused": True,
                "preprocess": data.get("preprocess") or {},
                "ocr": data["ocr"],
                "qr": data.get("qr")
                or {"codes": [], "kept": 0, "undecoded": False},
            }
            self.store.save_ocr(meta, image, payload)
            with self.store.lock(card_id):
                fresh = self.store.get(card_id)
                target = next(
                    (
                        i
                        for i in fresh["images"]
                        if i["sha256"] == image["sha256"]
                    ),
                    None,
                )
                if target is not None:
                    target["ocr_status"] = "done"
                    target["ocr_mean"] = float(
                        payload["ocr"].get("mean_score", 0.0)
                    )
                    target["ocr_min"] = float(
                        payload["ocr"].get("min_score", 0.0)
                    )
                    self.store.save(fresh)
            stats["reused_ocr"] += 1
