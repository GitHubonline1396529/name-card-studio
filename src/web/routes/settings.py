"""Application settings API for administrators.

Only `su` and `admin` may read or write these values. Access mode, port and
LAN broadcast are stricter: only `su` may change them, because they decide
who can reach the server. The provider list stays readable to every signed-in
user, but provider edits and local service control live behind the
administrator check.
"""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from ... import config, messages
from ...auth.permissions import ROLE_SU
from ...core.errors import CardError
from ...core.network import local_ipv4_addresses, share_urls
from ...core.qr_image import render_qr_png
from ...services.settings import load_settings, save_network, save_settings
from ..runtime import RUNTIME
from ..security import request_is_secure, require_admin, require_su


async def _json_body(request: Request) -> dict:
    """Parse a JSON object body or raise `CardError`."""
    try:
        body = await request.json()
    except Exception as exc:
        raise CardError(messages.SETTINGS_BODY_INVALID) from exc
    if not isinstance(body, dict):
        raise CardError(messages.SETTINGS_BODY_INVALID)
    return body


def _network_payload(can_edit: bool) -> dict:
    """Return the saved network settings plus derived bind info."""
    app = config.APP_CONFIG
    return {
        "mode": app.web.mode,
        "host": app.web.bind_host,
        "port": app.web.port,
        "can_edit": can_edit,
    }


def build_router() -> APIRouter:
    """Build the application settings router."""
    router = APIRouter(prefix="/api/settings")

    @router.get("/app")
    async def get_app_settings(request: Request):
        actor = require_admin(request)
        return {
            "settings": load_settings(),
            "network": _network_payload(actor.role == ROLE_SU),
            "runtime": RUNTIME.runtime_payload(),
            "broadcast": RUNTIME.broadcast_payload(),
            "secure": request_is_secure(request),
        }

    @router.put("/app")
    async def put_app_settings(request: Request):
        require_admin(request)
        body = await _json_body(request)
        web = body.get("web")
        if isinstance(web, dict):
            for key in ("mode", "host", "port"):
                web.pop(key, None)
        saved = save_settings(body)
        return {"settings": saved, "restart_required": False}

    @router.put("/network")
    async def put_network_settings(request: Request):
        require_su(request)
        body = await _json_body(request)
        before = config.APP_CONFIG.web
        saved = save_network(body)
        after = config.APP_CONFIG.web
        if before.mode == after.mode:
            RUNTIME.mode = after.mode
        # The access mode decides the bind address, so switching it needs a
        # restart just like changing the port.
        return {
            "settings": saved,
            "network": _network_payload(True),
            "runtime": RUNTIME.runtime_payload(),
            "broadcast": RUNTIME.broadcast_payload(),
            "restart_required": (
                before.mode != after.mode or before.port != after.port
            ),
        }

    @router.put("/broadcast")
    async def put_broadcast(request: Request):
        require_su(request)
        body = await _json_body(request)
        enabled = body.get("enabled")
        if not isinstance(enabled, bool):
            raise CardError(messages.SETTINGS_BROADCAST_BODY_INVALID)
        if not RUNTIME.lan_available:
            raise CardError(messages.SETTINGS_BROADCAST_UNAVAILABLE)
        if not RUNTIME.can_toggle:
            raise CardError(messages.SETTINGS_BROADCAST_CUSTOM_HOST)
        RUNTIME.lan_enabled = enabled
        return {"broadcast": RUNTIME.broadcast_payload()}

    @router.get("/network/share")
    async def get_network_share(request: Request):
        require_admin(request)
        app = config.APP_CONFIG
        port = RUNTIME.port or app.web.port
        return {
            "mode": app.web.mode,
            "port": port,
            "saved_port": app.web.port,
            "addresses": local_ipv4_addresses(),
            "urls": share_urls(port),
            "secure": request_is_secure(request),
            "current_host": request.url.hostname or "",
            "broadcast": RUNTIME.broadcast_payload(),
        }

    @router.get("/network/qr")
    async def get_network_qr(request: Request, url: str = ""):
        require_admin(request)
        port = RUNTIME.port or config.APP_CONFIG.web.port
        allowed = set(share_urls(port))
        if url not in allowed:
            raise CardError(messages.SETTINGS_SHARE_URL_INVALID)
        return Response(
            content=render_qr_png(url),
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    return router
