"""Card lifecycle statuses shared by storage, services and the API."""

from __future__ import annotations

STATUS_COLLECTING = "collecting"
STATUS_OCR_PENDING = "ocr_pending"
STATUS_OCR_RUNNING = "ocr_running"
STATUS_OCR_DONE = "ocr_done"
STATUS_PROCESSING = "processing"
STATUS_DONE = "done"
STATUS_STALE = "stale"
STATUS_FAILED = "failed"
STATUS_OCR_FAILED = "ocr_failed"

# Statuses that still need an LLM pass.
READY_STATUSES = frozenset({STATUS_OCR_DONE, STATUS_STALE, STATUS_FAILED})
