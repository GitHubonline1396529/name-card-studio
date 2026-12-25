"""FastAPI WebUI: drag-and-drop archive, background OCR and Excel export.

The module only defines the application factory; importing it must not create
the card store or touch `data/`. Use `create_app` (or `src.web.app:app` via
the package-level lazy attribute) when a running application is needed.
"""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from .. import config, messages
from ..auth import (
    AuthError,
    AuthForbidden,
    AuthNotFound,
    AuthStore,
    AuthUnauthorized,
)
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
from . import assets
from .deps import make_context
from .jobs import JobManager
from .routes import auth as auth_routes
from .routes import batch as batch_routes
from .routes import cards as card_routes
from .routes import pages as page_routes
from .routes import providers as provider_routes
from .routes import settings as settings_routes
from .routes import users as user_routes
from .runtime import RUNTIME
from .security import (
    PASSWORD_CHANGE_ALLOWED,
    SAFE_METHODS,
    SESSION_ATTR,
    USER_ATTR,
    csrf_matches,
    is_public_path,
    resolve_session,
)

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


def _boot_local_servers(local_servers: LocalServerManager) -> None:
    """Start local providers configured for boot without blocking startup."""
    try:
        local_servers.start_on_boot()
    except Exception as exc:
        log.warning("Local server boot start failed: %s", exc)


def _build_app() -> FastAPI:
    """Create the application, its stores, routes and error handlers."""
    store = CardStore()
    auth_store = AuthStore()
    secret_box = SecretBox()
    providers = ProviderStore(secret_box=secret_box)
    local_servers = LocalServerManager(providers)
    service = CardService(store, local_servers, providers)
    jobs = JobManager()
    ctx = make_context(
        store,
        service,
        jobs,
        providers,
        local_servers,
        secret_box,
        auth_store,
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
        threading.Thread(
            target=_boot_local_servers,
            args=(local_servers,),
            name="local-server-boot",
            daemon=True,
        ).start()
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
    # Compress large JSON card lists for LAN and reverse-proxy clients.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)

    # ------------------------------------------------------------ 登录保护
    @app.middleware("http")
    async def _auth_guard(request: Request, call_next):
        path = request.url.path
        session = resolve_session(request, auth_store)
        setattr(request.state, SESSION_ATTR, session)
        setattr(request.state, USER_ATTR, session.user if session else None)

        if session and path == "/login" and request.method in SAFE_METHODS:
            return RedirectResponse("/", status_code=302)
        if is_public_path(path):
            return await call_next(request)
        if session is None:
            if path.startswith("/api/"):
                return JSONResponse(
                    {"detail": messages.AUTH_SESSION_INVALID},
                    status_code=401,
                )
            if request.method in SAFE_METHODS:
                target = path
                if request.url.query:
                    target = f"{path}?{request.url.query}"
                return RedirectResponse(
                    f"/login?next={quote(target, safe='')}",
                    status_code=302,
                )
            return JSONResponse(
                {"detail": messages.AUTH_SESSION_INVALID}, status_code=401
            )

        if path.startswith("/api/"):
            if (
                session.user.must_change_password
                and path not in PASSWORD_CHANGE_ALLOWED
            ):
                return JSONResponse(
                    {"detail": messages.AUTH_PASSWORD_CHANGE_REQUIRED},
                    status_code=403,
                )
            if request.method not in SAFE_METHODS and not csrf_matches(
                request, session
            ):
                return JSONResponse(
                    {"detail": messages.AUTH_CSRF_INVALID},
                    status_code=403,
                )
        return await call_next(request)

    # ------------------------------------------------------------ 局域网闸门
    # Registered after the auth guard so it is the outermost middleware: a
    # closed broadcast must reject LAN clients before any page, static asset
    # or login request is served.
    @app.middleware("http")
    async def _lan_guard(request: Request, call_next):
        client = request.client.host if request.client else ""
        if not RUNTIME.accepts_client(client):
            return JSONResponse(
                {"detail": messages.LAN_BROADCAST_DISABLED},
                status_code=403,
            )
        return await call_next(request)

    # ------------------------------------------------------------ 静态缓存
    # Static files keep their ETag; `no-cache` only forces a revalidation so
    # a phone does not keep running an old bundle after the server upgrades.
    @app.middleware("http")
    async def _static_cache(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            response.headers.setdefault("cache-control", "no-cache")
        return response

    # ------------------------------------------------------------ 错误处理
    @app.exception_handler(AuthUnauthorized)
    async def _unauthorized(_: Request, exc: AuthUnauthorized):
        return JSONResponse({"detail": str(exc)}, status_code=401)

    @app.exception_handler(AuthForbidden)
    async def _forbidden(_: Request, exc: AuthForbidden):
        return JSONResponse({"detail": str(exc)}, status_code=403)

    @app.exception_handler(AuthNotFound)
    async def _auth_not_found(_: Request, exc: AuthNotFound):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(AuthError)
    async def _auth_bad_request(_: Request, exc: AuthError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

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
    app.include_router(auth_routes.build_router(ctx))
    app.include_router(card_routes.build_router(ctx))
    app.include_router(batch_routes.build_router(ctx))
    app.include_router(provider_routes.build_router(ctx))
    app.include_router(settings_routes.build_router())
    app.include_router(user_routes.build_router(ctx))

    # ------------------------------------------------------------ 静态资源
    static_files = StaticFiles(directory=WEB_DIR) if WEB_DIR.exists() else None

    @app.get("/static/{build}/{file_path:path}", include_in_schema=False)
    async def versioned_static(build: str, file_path: str, request: Request):
        if static_files is None or build != assets.build_id():
            raise HTTPException(status_code=404)
        response = await static_files.get_response(file_path, request.scope)
        response.headers["cache-control"] = (
            "public, max-age=31536000, immutable"
        )
        return response

    if static_files is not None:
        app.mount("/static", static_files, name="static")

    return app


def create_app() -> FastAPI:
    """Create a configured FastAPI application."""
    return _build_app()
