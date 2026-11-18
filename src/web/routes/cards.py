"""Card, image and statistics API routes."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Request, Response, UploadFile
from fastapi.responses import FileResponse

from ... import config, messages
from ...core.errors import CardError, CardNotFound, TooManyImages
from ...core.ids import SHA_RE
from ...core.qr_image import render_qr_png
from ...core.status import STATUS_OCR_RUNNING
from ...core.text import clean_qr_wx
from ..deps import AppContext, card_detail, queue_ocr, read_uploads


def build_router(ctx: AppContext) -> APIRouter:
    """Build the card management router."""
    router = APIRouter()

    @router.get("/api/cards")
    async def list_cards(q: str = "", status: str = ""):
        cards = [
            ctx.store.public(meta) for meta in ctx.store.list_cards(q, status)
        ]
        return {
            "cards": cards,
            "stats": ctx.store.stats(),
            "total": len(cards),
        }

    @router.get("/api/stats")
    async def stats():
        counts = ctx.store.stats()
        return {
            "counts": counts,
            "labels": config.CARD_STATUS_LABELS,
            "relationship_options": {
                field: list(options)
                for field, options in config.RELATIONSHIP_OPTIONS.items()
            },
            "total": sum(counts.values()),
            "export_exists": Path(config.EXCEL_PATH).exists(),
        }

    @router.get("/api/cards/{card_id}")
    async def get_card(card_id: str):
        return card_detail(ctx, card_id, detail=True)

    @router.patch("/api/cards/{card_id}/relationship")
    async def update_relationship(card_id: str, request: Request):
        try:
            body = await request.json()
        except Exception as exc:
            raise CardError(messages.RELATIONSHIP_BODY_INVALID) from exc
        if not isinstance(body, dict):
            raise CardError(messages.RELATIONSHIP_BODY_INVALID)
        meta = ctx.store.update_relationship(card_id, body)
        return {"card": ctx.store.public(meta)}

    @router.patch("/api/cards/{card_id}/fields")
    async def update_fields(card_id: str, request: Request):
        try:
            body = await request.json()
        except Exception as exc:
            raise CardError(messages.FIELD_BODY_INVALID) from exc
        if not isinstance(body, dict) or not isinstance(
            body.get("entries"), list
        ):
            raise CardError(messages.FIELD_BODY_INVALID)
        ctx.store.update_fields(card_id, body["entries"])
        return {"card": card_detail(ctx, card_id, detail=True)}

    @router.patch("/api/cards/{card_id}/review")
    async def update_review(card_id: str, request: Request):
        try:
            body = await request.json()
        except Exception as exc:
            raise CardError(messages.REVIEW_BODY_INVALID) from exc
        if not isinstance(body, dict):
            raise CardError(messages.REVIEW_BODY_INVALID)
        ctx.store.set_reviewed(card_id, body.get("reviewed"))
        return {"card": card_detail(ctx, card_id, detail=True)}

    @router.get("/api/cards/{card_id}/qr/{entry_pos}/{qr_pos}")
    async def card_qr(card_id: str, entry_pos: int, qr_pos: int):
        meta = ctx.store.get(card_id)
        entries = meta.get("entries") or []
        links: list[str] = []
        if 0 <= entry_pos < len(entries):
            links = clean_qr_wx(
                entries[entry_pos].get("qr_wx", "")
            ).splitlines()
        if not 0 <= qr_pos < len(links):
            raise CardNotFound(messages.QR_NOT_FOUND)
        return Response(
            content=render_qr_png(links[qr_pos]),
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @router.post("/api/cards")
    async def create_card(
        files: Annotated[list[UploadFile], File()],
    ):
        uploads = read_uploads(files, config.MAX_IMAGES_PER_CARD)
        meta, created = ctx.store.create_card(uploads)
        job_id = ""
        if meta.get("status") in ctx.ocr_statuses:
            job_id = queue_ocr(ctx, meta["id"])
        return {
            "card": ctx.store.public(meta),
            "created": created,
            "job": job_id,
        }

    @router.post("/api/cards/{card_id}/images")
    async def add_images(
        card_id: str,
        files: Annotated[list[UploadFile], File()],
    ):
        meta = ctx.store.get(card_id)
        uploads = read_uploads(files, config.MAX_IMAGES_PER_CARD)

        # 先按哈希算“真正会新增”的图片数，避免超限时只写进去一半
        existing = {image["sha256"] for image in meta.get("images", [])}
        room = config.MAX_IMAGES_PER_CARD - len(existing)
        fresh = {
            hashlib.sha256(data).hexdigest() for data, _ in uploads
        } - existing
        if not room:
            raise TooManyImages(
                messages.TOO_MANY_IMAGES_ON_CARD.format(
                    limit=config.MAX_IMAGES_PER_CARD
                )
            )
        if len(fresh) > room:
            raise TooManyImages(messages.TOO_MANY_IMAGES_ROOM.format(room=room))

        for data, name in uploads:
            meta = ctx.store.add_upload(card_id, data, name)
        job_id = ""
        if meta.get("status") in ctx.ocr_statuses:
            job_id = queue_ocr(ctx, card_id)
        return {"card": ctx.store.public(meta), "job": job_id}

    @router.delete("/api/cards/{card_id}/images/{sha}")
    async def remove_image(card_id: str, sha: str):
        if not SHA_RE.match(sha or ""):
            raise CardNotFound(messages.IMAGE_ID_INVALID)
        if ctx.store.get(card_id).get("status") == STATUS_OCR_RUNNING:
            raise CardError(messages.OCR_RUNNING_CANNOT_DELETE)
        ctx.store.remove_image(card_id, sha)
        meta = ctx.service.refresh_text(card_id)
        return {"card": ctx.store.public(meta, detail=True)}

    @router.post("/api/cards/{card_id}/ocr")
    async def run_ocr(card_id: str):
        meta = ctx.store.get(card_id)
        if meta.get("reviewed"):
            raise CardError(messages.CARD_REVIEWED_CANNOT_OCR)
        if not meta.get("images"):
            raise CardError(messages.CARD_HAS_NO_IMAGES)
        return {"job": queue_ocr(ctx, card_id, confirm_single=True)}

    @router.post("/api/cards/{card_id}/reprocess")
    async def reprocess(card_id: str):
        meta = ctx.store.get(card_id)
        if meta.get("reviewed"):
            raise CardError(messages.CARD_REVIEWED_CANNOT_OCR)
        return {"job": queue_ocr(ctx, card_id, force=True, confirm_single=True)}

    @router.delete("/api/cards/{card_id}")
    async def delete_card(card_id: str):
        ctx.store.delete_card(card_id)
        return {"ok": True}

    @router.get("/api/cards/{card_id}/thumb/{sha}")
    async def thumb(card_id: str, sha: str):
        if not SHA_RE.match(sha or ""):
            raise CardNotFound(messages.IMAGE_ID_INVALID)
        path = ctx.store.thumb_path(card_id, sha)
        return FileResponse(
            path,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @router.get("/api/cards/{card_id}/image/{sha}")
    async def image(card_id: str, sha: str):
        meta = ctx.store.get(card_id)
        target = next(
            (
                image
                for image in meta.get("images", [])
                if image["sha256"] == sha
            ),
            None,
        )
        if target is None:
            raise CardNotFound(messages.IMAGE_NOT_FOUND)
        path = ctx.store.image_path(meta, target)
        return FileResponse(path)

    return router
