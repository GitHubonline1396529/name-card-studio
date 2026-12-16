"""Provider management, model discovery and local server control routes."""

from __future__ import annotations

import contextlib
import json
from concurrent.futures import ThreadPoolExecutor

import requests
from fastapi import APIRouter, Request

from ... import messages
from ...core.errors import CardError
from ...core.fs import redact_text
from ...llm import local_server
from ...providers import (
    PRESETS,
    ProviderNotFound,
    ProviderValidationError,
    probe_provider,
)
from ...providers.models import ProviderRecord, fingerprint_key
from ...providers.secrets import key_hint
from ..deps import AppContext
from ..security import require_admin

PROVIDER_FIELDS = {
    "id",
    "name",
    "type",
    "enabled",
    "base_url",
    "model",
    "concurrency",
    "timeout",
    "max_retries",
    "min_interval",
    "max_tokens",
    "json_schema",
    "extra_body",
    "exe",
    "model_path",
    "host",
    "port",
    "ctx",
    "threads",
    "ngl",
    "autostart",
    "start_on_boot",
    "stop_on_exit",
    "start_timeout",
    "extra_args",
}


def _extra_body(value) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as exc:
            raise CardError(
                messages.PROVIDER_EXTRA_BODY_INVALID.format(error=exc)
            ) from exc
        if isinstance(parsed, dict):
            return parsed
    return {}


def _apply_key_action(data: dict, body: dict, ctx: AppContext) -> dict:
    """Apply the key change requested by a create or update payload.

    Args:
        data: Provider mapping being built.
        body: Request body, optionally carrying `key_action` and `api_key`.
        ctx: Shared context holding the secret box.

    Returns:
        The mapping with `api_key*` fields updated.

    Raises:
        CardError: If the key is empty or encryption is unavailable.
    """
    action = str(body.get("key_action") or "").strip().lower()
    key = str(body.get("api_key") or "").strip()
    if action == "clear":
        data["api_key"] = ""
        data["api_key_enc"] = ""
        data["key_hint"] = ""
        data["key_fingerprint"] = ""
        return data
    if action != "set":
        return data
    if not key:
        raise CardError(messages.PROVIDER_KEY_EMPTY)
    data["key_hint"] = key_hint(key)
    data["key_fingerprint"] = fingerprint_key(key)
    if body.get("encrypt", body.get("encrypt_key", True)) is False:
        data["api_key"] = key
        data["api_key_enc"] = ""
        return data
    if not ctx.secret_box.available:
        raise CardError(messages.PROVIDER_ENCRYPTION_UNAVAILABLE)
    try:
        data["api_key_enc"] = ctx.secret_box.encrypt(key)
    except Exception as exc:
        raise CardError(
            messages.PROVIDER_KEY_SET_FAILED.format(error=exc)
        ) from exc
    data["api_key"] = ""
    return data


def _payload(
    body: dict, ctx: AppContext, current: ProviderRecord | None = None
) -> dict:
    data = current.to_mapping() if current else {}
    for key in PROVIDER_FIELDS:
        if key in body:
            data[key] = body[key]
    if "extra_body" in body:
        data["extra_body"] = _extra_body(body["extra_body"])
    if str(data.get("type")) == "llama_cpp":
        data["api_key"] = ""
        data["api_key_enc"] = ""
        data["key_hint"] = ""
        data["key_fingerprint"] = ""
        return data
    return _apply_key_action(data, body, ctx)


def _fetch_models(
    base_url: str, api_key: str, timeout: float = 10.0
) -> list[str]:
    """Return model IDs from an OpenAI-compatible `/models` endpoint.

    Args:
        base_url: Provider base URL ending before `/models`.
        api_key: Bearer token; empty for local servers.
        timeout: Request timeout in seconds.

    Returns:
        Model IDs in the order returned by the service.

    Raises:
        CardError: If the request fails or the payload is not JSON.
    """
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    url = base_url.rstrip("/") + "/models"
    try:
        response = requests.get(url, headers=headers, timeout=timeout)
    except Exception as exc:
        raise CardError(
            messages.PROVIDER_MODELS_FAILED.format(error=exc)
        ) from exc
    if response.status_code != 200:
        raise CardError(
            messages.PROVIDER_MODELS_FAILED.format(
                error=f"HTTP {response.status_code}"
            )
        )
    try:
        payload = response.json()
    except Exception as exc:
        raise CardError(
            messages.PROVIDER_MODELS_FAILED.format(error=exc)
        ) from exc
    items = payload.get("data") if isinstance(payload, dict) else None
    return [
        str(item.get("id"))
        for item in (items or [])
        if isinstance(item, dict) and item.get("id")
    ]


def build_router(ctx: AppContext) -> APIRouter:
    """Build the provider management router."""
    router = APIRouter()

    async def body_of(request: Request) -> dict:
        try:
            body = await request.json()
        except Exception:
            return {}
        return body if isinstance(body, dict) else {}

    def public(record: ProviderRecord) -> dict:
        return record.public()

    @router.get("/api/providers")
    async def list_providers():
        providers = ctx.providers.public_list()
        for item in providers:
            item["health"] = ctx.provider_health.get(item["id"], {})
        return {
            "providers": providers,
            "encryption": {
                "available": ctx.secret_box.available,
                "scheme": ctx.secret_box.scheme,
            },
            "presets": PRESETS,
        }

    @router.post("/api/providers")
    async def create_provider(request: Request):
        require_admin(request)
        body = await body_of(request)
        data = _payload(body, ctx)
        data.setdefault("type", "openai")
        record = ctx.providers.add(data)
        return {"provider": public(record)}

    @router.put("/api/providers/{provider_id}")
    async def update_provider(provider_id: str, request: Request):
        require_admin(request)
        body = await body_of(request)
        current = ctx.providers.get(provider_id)
        data = _payload(body, ctx, current)
        record = ctx.providers.update(provider_id, data)
        return {"provider": public(record)}

    @router.delete("/api/providers/{provider_id}")
    async def delete_provider(provider_id: str, request: Request):
        require_admin(request)
        current = ctx.providers.get(provider_id)
        if current.is_local:
            with contextlib.suppress(Exception):
                ctx.local_servers.stop(provider_id)
        ctx.provider_health.pop(provider_id, None)
        ctx.providers.delete(provider_id)
        return {"deleted": provider_id}

    @router.post("/api/providers/order")
    async def reorder_providers(request: Request):
        require_admin(request)
        body = await body_of(request)
        ids = body.get("ids")
        if not isinstance(ids, list):
            raise CardError(messages.PROVIDER_ORDER_INVALID)
        records = ctx.providers.reorder([str(item) for item in ids])
        return {"providers": [public(record) for record in records]}

    @router.post("/api/providers/{provider_id}/encrypt-key")
    async def encrypt_key(provider_id: str, request: Request):
        require_admin(request)
        if not ctx.secret_box.available:
            raise CardError(messages.PROVIDER_ENCRYPTION_UNAVAILABLE)
        record = ctx.providers.encrypt_key(provider_id)
        return {"provider": public(record)}

    @router.post("/api/providers/{provider_id}/key")
    async def set_provider_key(provider_id: str, request: Request):
        require_admin(request)
        body = await body_of(request)
        encrypt = body.get("encrypt", True) is not False
        if encrypt and not ctx.secret_box.available:
            raise CardError(messages.PROVIDER_ENCRYPTION_UNAVAILABLE)
        try:
            record = ctx.providers.set_key(
                provider_id,
                str(body.get("api_key") or ""),
                encrypt=encrypt,
            )
        except (ProviderNotFound, ProviderValidationError):
            raise
        except Exception as exc:
            raise CardError(
                messages.PROVIDER_KEY_SET_FAILED.format(error=exc)
            ) from exc
        return {
            "provider": public(record),
            "encrypted": record.key_mode == "encrypted",
        }

    @router.delete("/api/providers/{provider_id}/key")
    async def clear_provider_key(provider_id: str, request: Request):
        require_admin(request)
        record = ctx.providers.clear_key(provider_id)
        return {"provider": public(record)}

    @router.post("/api/providers/{provider_id}/test")
    async def test_provider(provider_id: str, request: Request):
        require_admin(request)
        record = ctx.providers.get(provider_id)
        result = _probe_record(record, ctx)
        ctx.provider_health[provider_id] = result
        return {"provider_id": provider_id, **result}

    @router.post("/api/providers/test-all")
    async def test_all(request: Request):
        require_admin(request)
        body = await body_of(request)
        ids = body.get("ids")
        records = ctx.providers.load()
        if isinstance(ids, list) and ids:
            wanted = {str(item) for item in ids}
            records = [item for item in records if item.id in wanted]

        def probe(record: ProviderRecord) -> tuple[str, dict]:
            return record.id, _probe_record(record, ctx)

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(probe, records))
        for provider_id, result in results:
            ctx.provider_health[provider_id] = result
        return {
            "results": [
                {"provider_id": provider_id, **result}
                for provider_id, result in results
            ]
        }

    @router.get("/api/providers/{provider_id}/models")
    async def provider_models(provider_id: str, request: Request):
        require_admin(request)
        record = ctx.providers.get(provider_id)
        try:
            cfg = record.to_llm_config(ctx.providers.secret_box)
        except Exception as exc:
            raise CardError(messages.PROVIDER_KEY_DECRYPT_FAILED) from exc
        if cfg.is_local:
            models = local_server.list_served_models(cfg)
            return {"models": models, "source": "local"}
        return {
            "models": _fetch_models(cfg.base_url, cfg.api_key),
            "source": "remote",
        }

    @router.post("/api/providers/models/preview")
    async def preview_models(request: Request):
        require_admin(request)
        body = await body_of(request)
        provider_type = str(body.get("type") or "openai").strip()
        if provider_type == "llama_cpp":
            host = str(body.get("host") or "127.0.0.1").strip()
            host = host or "127.0.0.1"
            try:
                port = int(body.get("port") or 18080)
            except (TypeError, ValueError):
                port = 18080
            base_url = f"http://{host}:{port}/v1"
            return {
                "models": _fetch_models(base_url, "", timeout=3.0),
                "source": "local",
                "endpoint": f"{base_url}/models",
            }
        base_url = str(body.get("base_url") or "").strip()
        if not base_url.startswith(("http://", "https://")):
            raise CardError(messages.PROVIDER_BASE_URL_REQUIRED)
        key = str(body.get("api_key") or "").strip()
        provider_id = str(body.get("provider_id") or "").strip()
        if not key and provider_id:
            record = ctx.providers.get(provider_id)
            try:
                key = record.resolved_api_key(ctx.providers.secret_box)
            except Exception as exc:
                raise CardError(messages.PROVIDER_KEY_DECRYPT_FAILED) from exc
        return {
            "models": _fetch_models(base_url, key),
            "source": "remote",
            "endpoint": base_url.rstrip("/") + "/models",
        }

    @router.get("/api/providers/local/catalog")
    async def catalog():
        data = local_server.local_catalog()
        servers = {}
        for record in ctx.providers.load():
            if record.is_local:
                with contextlib.suppress(Exception):
                    servers[record.id] = ctx.local_servers.status(record.id)
        data["servers"] = servers
        return data

    @router.post("/api/providers/{provider_id}/local/start")
    async def local_start(provider_id: str, request: Request):
        require_admin(request)
        ctx.providers.get(provider_id)
        try:
            return ctx.local_servers.start(provider_id, wait=False)
        except Exception as exc:
            raise CardError(redact_text(str(exc))) from exc

    @router.post("/api/providers/{provider_id}/local/stop")
    async def local_stop(provider_id: str, request: Request):
        require_admin(request)
        ctx.providers.get(provider_id)
        if ctx.jobs.batch_job and ctx.jobs.is_running(ctx.jobs.batch_job):
            raise CardError(messages.LOCAL_SERVER_BUSY)
        try:
            return ctx.local_servers.stop(provider_id)
        except Exception as exc:
            raise CardError(redact_text(str(exc))) from exc

    @router.post("/api/providers/{provider_id}/local/restart")
    async def local_restart(provider_id: str, request: Request):
        require_admin(request)
        ctx.providers.get(provider_id)
        if ctx.jobs.batch_job and ctx.jobs.is_running(ctx.jobs.batch_job):
            raise CardError(messages.LOCAL_SERVER_BUSY)
        try:
            return ctx.local_servers.restart(provider_id, wait=False)
        except Exception as exc:
            raise CardError(redact_text(str(exc))) from exc

    @router.get("/api/providers/{provider_id}/local/status")
    async def local_status(provider_id: str):
        ctx.providers.get(provider_id)
        try:
            return ctx.local_servers.status(provider_id)
        except Exception as exc:
            raise CardError(redact_text(str(exc))) from exc

    @router.get("/api/providers/{provider_id}/local/logs")
    async def local_logs(provider_id: str, request: Request, tail: int = 4000):
        require_admin(request)
        ctx.providers.get(provider_id)
        return {"log": ctx.local_servers.logs(provider_id, tail=tail)}

    return router


def _probe_record(record: ProviderRecord, ctx: AppContext) -> dict:
    try:
        cfg = record.to_llm_config(ctx.providers.secret_box)
    except Exception as exc:
        return {
            "ok": False,
            "status": 0,
            "detail": redact_text(str(exc)),
            "unknown": False,
            "latency_ms": 0,
        }
    result = probe_provider(cfg)
    if cfg.is_local:
        with contextlib.suppress(Exception):
            result["local"] = ctx.local_servers.status(record.id)
    return result
