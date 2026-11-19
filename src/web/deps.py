"""Shared application context and request helpers."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import UploadFile

from .. import messages
from ..auth import AuthStore
from ..core.errors import CardError, TooManyImages
from ..core.status import STATUS_OCR_PENDING, STATUS_STALE
from ..llm.local_server import LocalServerManager
from ..providers import ProviderStore, SecretBox
from ..services.card_service import CardService
from ..storage.card_store import CardStore
from .jobs import JobManager
from .security import LoginLimiter


@dataclass
class AppContext:
    """Objects shared by every route module."""

    store: CardStore
    service: CardService
    jobs: JobManager
    providers: ProviderStore
    local_servers: LocalServerManager
    secret_box: SecretBox
    auth: AuthStore
    login_limiter: LoginLimiter
    ocr_statuses: frozenset[str]
    provider_health: dict[str, dict]


def make_context(
    store: CardStore,
    service: CardService,
    jobs: JobManager,
    providers: ProviderStore,
    local_servers: LocalServerManager,
    secret_box: SecretBox,
    auth: AuthStore,
):
    """Build the shared context with the default OCR status set."""
    return AppContext(
        store=store,
        service=service,
        jobs=jobs,
        providers=providers,
        local_servers=local_servers,
        secret_box=secret_box,
        auth=auth,
        login_limiter=LoginLimiter(),
        ocr_statuses=frozenset({STATUS_OCR_PENDING, STATUS_STALE}),
        provider_health={},
    )


def card_detail(ctx: AppContext, card_id: str, detail: bool = False) -> dict:
    """Return the public card payload with optional OCR text and QR codes."""
    meta = ctx.store.get(card_id)
    out = ctx.store.public(meta, detail=detail)
    out["images"] = [
        {**image, "ocr_text": "", "qr": None} for image in out["images"]
    ]
    if detail:
        for idx, image in enumerate(meta.get("images", [])):
            data = ctx.store.load_ocr(meta, image) or {}
            lines = [
                (line.get("text") or "")
                for line in (data.get("ocr") or {}).get("lines", [])
            ]
            out["images"][idx]["ocr_text"] = "\n".join(lines)
            out["images"][idx]["qr"] = (data.get("qr") or {}).get("codes", [])
        out["combined_text"] = ctx.store.load_combined_text(card_id)
    return out


def queue_ocr(
    ctx: AppContext,
    card_id: str,
    force: bool = False,
    confirm_single: bool = False,
) -> str:
    """Queue an OCR job for one card and return the job ID."""

    def task(progress):
        progress(
            {"stage": "ocr", "message": "识别图片文字…", "card_id": card_id}
        )
        meta = ctx.service.run_ocr_for_card(
            card_id, force=force, confirm_single=confirm_single
        )
        return {"card_id": card_id, "status": meta.get("status", "")}

    return ctx.jobs.submit("ocr", task, card_id=card_id)


def read_uploads(
    files: list[UploadFile], limit: int
) -> list[tuple[bytes, str]]:
    """Read uploaded images, enforcing the per-card limit."""
    if not files:
        raise CardError(messages.NO_IMAGES_RECEIVED)
    if len(files) > limit:
        raise TooManyImages(messages.UPLOAD_TOO_MANY_ONCE.format(limit=limit))
    out: list[tuple[bytes, str]] = []
    for upload in files:
        data = upload.file.read()
        if not data:
            continue
        out.append((data, upload.filename or "image"))
    if not out:
        raise CardError(messages.NO_IMAGES_RECEIVED)
    return out
