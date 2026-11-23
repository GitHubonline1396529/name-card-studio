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

# Statuses shown as "未识别": the card is stored but its fields are not final.
UNRECOGNIZED_STATUSES = frozenset(
    {STATUS_COLLECTING, STATUS_OCR_PENDING, STATUS_OCR_DONE, STATUS_STALE}
)

# Statuses shown as "失败": the last pass needs attention before a retry.
FAILED_STATUSES = frozenset({STATUS_FAILED, STATUS_OCR_FAILED})
