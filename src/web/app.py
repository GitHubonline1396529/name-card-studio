"""FastAPI WebUI: drag-and-drop archive, background OCR and Excel export.

The module only defines the application factory; importing it must not create
the card store or touch `data/`. Use `create_app` (or `src.web.app:app` via
the package-level lazy attribute) when a running application is needed.
"""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .. import config, messages
from ..core.errors import CardError, CardNotFound
from ..core.status import STATUS_PROCESSING, STATUS_STALE
from ..llm.local_server import LocalServerManager
from ..providers import (
    ProviderConfigError,
    ProviderNotFound,
    ProviderStore,
    ProviderUnavailable,
    ProviderValidationError,
    SecretBox,
)
from ..services.card_service import CardService
from ..storage.card_store import CardStore
from ..version import get_version
from .deps import make_context
from .jobs import JobManager
from .routes import batch as batch_routes
from .routes import cards as card_routes
from .routes import pages as page_routes
from .routes import providers as provider_routes

log = logging.getLogger(__name__)

WEB_DIR = config.BASE_DIR / "web"


def _warmup() -> None:
    """Warm the OCR engine in the background at startup."""
    try:
        from ..pipeline import ocr

        ocr.warmup()
        log.info("OCR engine warmed up")
    except Exception as exc:
        log.warning("OCR warmup failed: %s", exc)


def _build_app() -> FastAPI:
    """Create the application, its stores, routes and error handlers."""
    store = CardStore()
    secret_box = SecretBox()
    providers = ProviderStore(secret_box=secret_box)
    local_servers = LocalServerManager(providers)
    service = CardService(store, local_servers, providers)
    jobs = JobManager()
    ctx = make_context(
        store, service, jobs, providers, local_servers, secret_box
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        config.ensure_config_files()
        config.ensure_dirs()
        for meta in store.iter_cards():
            status = meta.get("status")
            if status in {"ocr_running", STATUS_PROCESSING}:
                meta["status"] = (
                    STATUS_STALE if meta.get("entries") else "ocr_pending"
                )
                store.save(meta)
        threading.Thread(target=_warmup, daemon=True).start()
        yield
        local_servers.stop_all()

    app = FastAPI(
        title="名片归档",
        description="拖图建卡、本地 OCR、按需批量 LLM 并导出 Excel。",
        version=get_version(),
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
    )

    # ------------------------------------------------------------ 错误处理
    @app.exception_handler(CardNotFound)
    async def _not_found(_: Request, exc: CardNotFound):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(CardError)
    async def _bad_request(_: Request, exc: CardError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(ProviderNotFound)
    async def _provider_not_found(_: Request, exc: ProviderNotFound):
        return JSONResponse(
            {"detail": messages.PROVIDER_NOT_FOUND}, status_code=404
        )

    @app.exception_handler(ProviderValidationError)
    @app.exception_handler(ProviderUnavailable)
    @app.exception_handler(ProviderConfigError)
    async def _provider_bad_request(_: Request, exc: Exception):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(Exception)
    async def _server_error(_: Request, exc: Exception):
        log.exception("Unhandled exception")
        return JSONResponse(
            {"detail": messages.SERVER_ERROR.format(error=exc)},
            status_code=500,
        )

    # ------------------------------------------------------------ 路由
    app.include_router(page_routes.build_router())
    app.include_router(card_routes.build_router(ctx))
    app.include_router(batch_routes.build_router(ctx))
    app.include_router(provider_routes.build_router(ctx))

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    return app


def create_app() -> FastAPI:
    """Create a configured FastAPI application."""
    return _build_app()
