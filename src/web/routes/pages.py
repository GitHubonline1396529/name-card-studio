"""Page routes for the single-page WebUI."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse

from ... import config, messages
from .. import assets

WEB_DIR = config.BASE_DIR / "web"
THEME_PLACEHOLDER = "__APP_THEME__"
STATIC_PLACEHOLDER = "__STATIC_PREFIX__"


def _render_page(page: str) -> str | None:
    """Return the page HTML with the theme and static prefix filled in.

    Args:
        page: File name under the web directory.

    Returns:
        The rendered HTML, or `None` when the file is missing.
    """
    path = WEB_DIR / page
    if not path.exists():
        return None
    html = path.read_text(encoding="utf-8")
    theme = config.APP_CONFIG.web.theme
    html = html.replace(THEME_PLACEHOLDER, theme)
    return html.replace(STATIC_PLACEHOLDER, assets.static_prefix())


def build_router() -> APIRouter:
    """Build the router that serves the SPA shell."""
    router = APIRouter()

    @router.get("/", include_in_schema=False)
    async def index():
        html = _render_page("index.html")
        if html is None:
            return JSONResponse(
                {"detail": messages.FRONTEND_MISSING}, status_code=500
            )
        return HTMLResponse(
            html,
            headers={"Cache-Control": "no-store"},
        )

    @router.get("/login", include_in_schema=False)
    async def login_page():
        html = _render_page("login.html")
        if html is None:
            return JSONResponse(
                {"detail": messages.FRONTEND_MISSING}, status_code=500
            )
        return HTMLResponse(
            html,
            headers={"Cache-Control": "no-store"},
        )

    return router
