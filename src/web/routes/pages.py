"""Page routes for the single-page WebUI."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse

from ... import config, messages

WEB_DIR = config.BASE_DIR / "web"
THEME_PLACEHOLDER = "__APP_THEME__"


def build_router() -> APIRouter:
    """Build the router that serves the SPA shell."""
    router = APIRouter()

    @router.get("/", include_in_schema=False)
    async def index():
        page = WEB_DIR / "index.html"
        if not page.exists():
            return JSONResponse(
                {"detail": messages.FRONTEND_MISSING}, status_code=500
            )
        html = page.read_text(encoding="utf-8")
        theme = config.APP_CONFIG.web.theme
        return HTMLResponse(
            html.replace(THEME_PLACEHOLDER, theme),
            headers={"Cache-Control": "no-store"},
        )

    @router.get("/login", include_in_schema=False)
    async def login_page():
        page = WEB_DIR / "login.html"
        if not page.exists():
            return JSONResponse(
                {"detail": messages.FRONTEND_MISSING}, status_code=500
            )
        html = page.read_text(encoding="utf-8")
        theme = config.APP_CONFIG.web.theme
        return HTMLResponse(
            html.replace(THEME_PLACEHOLDER, theme),
            headers={"Cache-Control": "no-store"},
        )

    return router
