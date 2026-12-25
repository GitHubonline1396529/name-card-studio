"""Card, image and statistics API routes."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Request, Response, UploadFile
from fastapi.responses import FileResponse

from ... import config, messages
from ...auth import AuthForbidden, AuthNotFound, User
from ...core import ownership
from ...core.errors import CardError, CardNotFound, TooManyImages
from ...core.ids import SHA_RE
from ...core.qr_image import render_qr_png
from ...core.status import STATUS_OCR_RUNNING
from ...core.text import clean_qr_wx
from ..deps import (
    AppContext,
    attach_access,
    card_detail,
    queue_recognize,
    read_uploads,
)
from ..security import current_user


async def _json_object(request: Request, error: str) -> dict:
    """Return a JSON object body or raise `CardError` with `error`."""
    try:
        body = await request.json()
    except Exception as exc:
        raise CardError(error) from exc
    if not isinstance(body, dict):
        raise CardError(error)
    return body


async def _optional_json(request: Request) -> dict:
    """Return a JSON object body, or an empty dict when absent or invalid."""
    try:
        body = await request.json()
    except Exception:
        return {}
    return body if isinstance(body, dict) else {}


def _provider_from_body(body: dict) -> tuple[str | None, bool]:
    """Map a request body to a provider argument and a use-LLM flag."""
    selected = str(body.get("provider") or "").strip()
    if selected == "off":
        return None, False
    if selected in ("", "auto"):
        return None, True
    return selected, True


def _user_labels(ctx: AppContext) -> dict[str, str]:
    """Return login-name to display-name mappings for card payload labels."""
    return ctx.auth.label_map()


def _with_cooperator_label(payload: dict, labels: dict[str, str]) -> dict:
    """Attach the display label of the card's cooperating salesperson."""
    username = str(payload.get("cooperator") or "")
    payload["cooperator_label"] = (
        labels.get(username, username) if username else ""
    )
    return payload


def _compact_list_payload(payload: dict, view: str) -> dict:
    """Trim one list card payload to the fields used by a frontend view.

    Args:
        payload: Full light payload built by `CardStore.public`.
        view: `archive`, `data`, or another value to keep the full payload.

    Returns:
        The trimmed payload, or the original dictionary for unknown views.
    """
    if view == "archive":
        return {
            "id": payload["id"],
            "status": payload.get("status", ""),
            "status_label": payload.get("status_label", ""),
            "created_at": payload.get("created_at", ""),
            "label": payload.get("label", ""),
            "images": [
                {"thumb_url": image.get("thumb_url", "")}
                for image in payload.get("images", [])
            ],
            "entries": [
                {
                    "name": entry.get("name", ""),
                    "company": entry.get("company", ""),
                }
                for entry in payload.get("entries", [])
            ],
            "needs_review": bool(payload.get("needs_review")),
            "is_duplicate": bool(payload.get("is_duplicate")),
        }
    if view == "data":
        keys = (
            "id",
            "status",
            "status_label",
            "created_at",
            "created_by",
            "label",
            "wechat_contact",
            "my_wechat_contact",
            "wechat_mark_summary",
            "nature",
            "cooperator",
            "cooperator_label",
            "reviewed",
            "reviewer",
            "reviewed_at",
            "needs_review",
            "is_duplicate",
            "duplicate_of",
            "can_delete",
            "entries",
        )
        return {key: payload[key] for key in keys if key in payload}
    return payload


def _card_payload(
    ctx: AppContext, card_id: str, actor: User, detail: bool = False
) -> dict:
    """Build a card payload with duplicate state, labels and `can_delete`."""
    payload = card_detail(ctx, card_id, detail=detail, viewer=actor.username)
    meta = ctx.store.get(card_id)
    index = ctx.store.duplicate_index()
    return _with_cooperator_label(
        attach_access(meta, payload, actor, index), _user_labels(ctx)
    )


def _ensure_can_delete(ctx: AppContext, meta: dict, actor: User) -> None:
    """Reject deletion when the caller owns neither the card nor a duplicate."""
    info = ctx.store.duplicate_index().get(meta["id"], {})
    if not ownership.can_delete(
        meta,
        actor.username,
        actor.role,
        is_duplicate=bool(info.get("is_duplicate")),
    ):
        raise AuthForbidden(messages.CARD_DELETE_FORBIDDEN)


def build_router(ctx: AppContext) -> APIRouter:
    """Build the card management router."""
    router = APIRouter()

    @router.get("/api/cards")
    def list_cards(
        request: Request, q: str = "", status: str = "", view: str = ""
    ):
        actor = current_user(request)
        revision = ctx.store.revision()
        metas = ctx.store.iter_cards()
        index = ctx.store.duplicate_index()
        labels = _user_labels(ctx)
        cards = [
            _compact_list_payload(
                _with_cooperator_label(
                    attach_access(
                        meta,
                        ctx.store.public(meta, viewer=actor.username),
                        actor,
                        index,
                    ),
                    labels,
                ),
                view,
            )
            for meta in ctx.store.list_cards(q, status, metas=metas)
        ]
        return {
            "cards": cards,
            "stats": ctx.store.stats(),
            "total": len(cards),
            "revision": revision,
        }

    @router.get("/api/stats")
    def stats():
        counts = ctx.store.stats()
        return {
            "counts": counts,
            "labels": config.CARD_STATUS_LABELS,
            "relationship_options": {
                field: list(options)
                for field, options in config.RELATIONSHIP_OPTIONS.items()
            },
            "wechat_mark_options": list(config.WECHAT_MARK_CHOICES),
            "nature_options": list(config.NATURE_OPTIONS),
            "total": sum(counts.values()),
            "export_exists": Path(config.EXCEL_PATH).exists(),
        }

    @router.get("/api/stats/summary")
    def stats_summary():
        return ctx.store.stats_summary()

    @router.get("/api/cards/{card_id}")
    def get_card(card_id: str, request: Request):
        return _card_payload(ctx, card_id, current_user(request), detail=True)

    @router.patch("/api/cards/{card_id}/wechat-mark")
    async def update_wechat_mark(card_id: str, request: Request):
        actor = current_user(request)
        body = await _json_object(request, messages.WECHAT_MARK_BODY_INVALID)
        ctx.store.set_wechat_mark(card_id, actor.username, body.get("status"))
        return {"card": _card_payload(ctx, card_id, actor, detail=True)}

    @router.patch("/api/cards/{card_id}/nature")
    async def update_nature(card_id: str, request: Request):
        actor = current_user(request)
        body = await _json_object(request, messages.RELATIONSHIP_BODY_INVALID)
        ctx.store.set_nature(card_id, body.get("nature"))
        return {"card": _card_payload(ctx, card_id, actor, detail=True)}

    @router.patch("/api/cards/{card_id}/cooperator")
    async def update_cooperator(card_id: str, request: Request):
        actor = current_user(request)
        body = await _json_object(request, messages.COOPERATOR_BODY_INVALID)
        raw = body.get("username")
        if "username" not in body or not isinstance(raw, str):
            raise CardError(messages.COOPERATOR_BODY_INVALID)
        target = raw.strip()
        with ctx.store.lock(card_id):
            meta = ctx.store.get(card_id)
            if not ownership.can_assign_cooperator(
                meta, actor.username, actor.role
            ):
                raise AuthForbidden(messages.COOPERATOR_FORBIDDEN)
            current = str(meta.get(config.COOPERATOR_FIELD) or "")
            if target != current and target:
                try:
                    target_user = ctx.auth.get_user_by_username(target)
                except AuthNotFound as exc:
                    raise CardError(
                        messages.COOPERATOR_NOT_FOUND.format(username=target)
                    ) from exc
                if not target_user.is_active:
                    raise CardError(
                        messages.COOPERATOR_INACTIVE.format(username=target)
                    )
                target = target_user.username
            if target != current:
                ctx.store.set_cooperator(card_id, target)
        return {"card": _card_payload(ctx, card_id, actor, detail=True)}

    @router.patch("/api/cards/{card_id}/relationship")
    async def update_relationship(card_id: str, request: Request):
        """Compatibility shim for clients written before per-user marks."""
        actor = current_user(request)
        body = await _json_object(request, messages.RELATIONSHIP_BODY_INVALID)
        touched = False
        if "wechat_contact" in body:
            ctx.store.set_wechat_mark(
                card_id, actor.username, body["wechat_contact"]
            )
            touched = True
        if "nature" in body:
            ctx.store.set_nature(card_id, body["nature"])
            touched = True
        if not touched:
            raise CardError(messages.RELATIONSHIP_NO_FIELDS)
        return {"card": _card_payload(ctx, card_id, actor, detail=True)}

    @router.patch("/api/cards/{card_id}/fields")
    async def update_fields(card_id: str, request: Request):
        actor = current_user(request)
        body = await _json_object(request, messages.FIELD_BODY_INVALID)
        if not isinstance(body.get("entries"), list):
            raise CardError(messages.FIELD_BODY_INVALID)
        ctx.store.update_fields(card_id, body["entries"])
        return {"card": _card_payload(ctx, card_id, actor, detail=True)}

    @router.patch("/api/cards/{card_id}/review")
    async def update_review(card_id: str, request: Request):
        actor = current_user(request)
        body = await _json_object(request, messages.REVIEW_BODY_INVALID)
        ctx.store.set_reviewed(
            card_id, body.get("reviewed"), reviewer=actor.username
        )
        return {"card": _card_payload(ctx, card_id, actor, detail=True)}

    @router.get("/api/cards/{card_id}/qr/{entry_pos}/{qr_pos}")
    def card_qr(card_id: str, entry_pos: int, qr_pos: int):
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
    def create_card(
        request: Request,
        files: Annotated[list[UploadFile], File()],
    ):
        actor = current_user(request)
        uploads = read_uploads(files, config.MAX_IMAGES_PER_CARD)
        meta, created = ctx.store.create_card(
            uploads, created_by=actor.username
        )
        card = _with_cooperator_label(
            ctx.store.public(meta, viewer=actor.username), _user_labels(ctx)
        )
        return {
            "card": card,
            "created": created,
            "revision": ctx.store.revision(),
        }

    @router.post("/api/cards/{card_id}/images")
    def add_images(
        card_id: str,
        request: Request,
        files: Annotated[list[UploadFile], File()],
    ):
        actor = current_user(request)
        meta = ctx.store.get(card_id)
        uploads = read_uploads(files, config.MAX_IMAGES_PER_CARD)
        inspected = [
            (data, name, ctx.store.inspect_upload(data, name))
            for data, name in uploads
        ]

        # 先按哈希算“真正会新增”的图片数，避免超限时只写进去一半
        existing = {image["sha256"] for image in meta.get("images", [])}
        room = config.MAX_IMAGES_PER_CARD - len(existing)
        fresh = {info["sha256"] for _, _, info in inspected} - existing
        if not room:
            raise TooManyImages(
                messages.TOO_MANY_IMAGES_ON_CARD.format(
                    limit=config.MAX_IMAGES_PER_CARD
                )
            )
        if len(fresh) > room:
            raise TooManyImages(messages.TOO_MANY_IMAGES_ROOM.format(room=room))

        for data, name, info in inspected:
            meta = ctx.store.add_upload(card_id, data, name, info=info)
        card = _with_cooperator_label(
            ctx.store.public(meta, viewer=actor.username), _user_labels(ctx)
        )
        return {"card": card, "revision": ctx.store.revision()}

    @router.delete("/api/cards/{card_id}/images/{sha}")
    def remove_image(card_id: str, sha: str, request: Request):
        actor = current_user(request)
        if not SHA_RE.match(sha or ""):
            raise CardNotFound(messages.IMAGE_ID_INVALID)
        meta = ctx.store.get(card_id)
        _ensure_can_delete(ctx, meta, actor)
        if meta.get("status") == STATUS_OCR_RUNNING:
            raise CardError(messages.OCR_RUNNING_CANNOT_DELETE)
        ctx.store.remove_image(card_id, sha)
        ctx.service.refresh_text(card_id)
        return {"card": _card_payload(ctx, card_id, actor, detail=True)}

    @router.post("/api/cards/{card_id}/ocr")
    async def run_ocr(card_id: str, request: Request):
        actor = current_user(request)
        body = await _optional_json(request)
        provider, use_llm = _provider_from_body(body)
        meta = ctx.store.get(card_id)
        if meta.get("reviewed"):
            raise CardError(messages.CARD_REVIEWED_CANNOT_OCR)
        if not meta.get("images"):
            raise CardError(messages.CARD_HAS_NO_IMAGES)
        return {
            "job": queue_recognize(
                ctx,
                card_id,
                provider=provider,
                use_llm=use_llm,
                owner=actor.username,
            )
        }

    @router.post("/api/cards/{card_id}/reprocess")
    async def reprocess(card_id: str, request: Request):
        actor = current_user(request)
        body = await _optional_json(request)
        provider, use_llm = _provider_from_body(body)
        meta = ctx.store.get(card_id)
        if meta.get("reviewed"):
            raise CardError(messages.CARD_REVIEWED_CANNOT_OCR)
        if not meta.get("images"):
            raise CardError(messages.CARD_HAS_NO_IMAGES)
        return {
            "job": queue_recognize(
                ctx,
                card_id,
                force_ocr=True,
                provider=provider,
                use_llm=use_llm,
                owner=actor.username,
            )
        }

    @router.delete("/api/cards/{card_id}")
    def delete_card(card_id: str, request: Request):
        actor = current_user(request)
        meta = ctx.store.get(card_id)
        _ensure_can_delete(ctx, meta, actor)
        ctx.store.delete_card(card_id)
        return {"ok": True}

    @router.get("/api/cards/{card_id}/thumb/{sha}")
    def thumb(card_id: str, sha: str):
        if not SHA_RE.match(sha or ""):
            raise CardNotFound(messages.IMAGE_ID_INVALID)
        path = ctx.store.thumb_path(card_id, sha)
        return FileResponse(
            path,
            media_type="image/jpeg",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @router.get("/api/cards/{card_id}/image/{sha}")
    def image(card_id: str, sha: str):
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
