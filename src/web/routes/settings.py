"""Application settings API for administrators.

Only `su` and `admin` may read or write these values. The provider list stays
readable to every signed-in user, but provider edits and local service control
live behind the same administrator check.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from ... import messages
from ...core.errors import CardError
from ...services.settings import load_settings, save_settings
from ..security import require_admin


async def _json_body(request: Request) -> dict:
    """Parse a JSON object body or raise `CardError`."""
    try:
        body = await request.json()
    except Exception as exc:
        raise CardError(messages.SETTINGS_BODY_INVALID) from exc
    if not isinstance(body, dict):
        raise CardError(messages.SETTINGS_BODY_INVALID)
    return body


def build_router() -> APIRouter:
    """Build the application settings router."""
    router = APIRouter(prefix="/api/settings")

    @router.get("/app")
    async def get_app_settings(request: Request):
        require_admin(request)
        return {"settings": load_settings()}

    @router.put("/app")
    async def put_app_settings(request: Request):
        require_admin(request)
        body = await _json_body(request)
        return {"settings": save_settings(body), "restart_required": True}

    return router
