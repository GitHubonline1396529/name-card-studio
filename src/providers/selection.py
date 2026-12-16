"""Choose a provider by priority and probe reachability."""

from __future__ import annotations

import logging
import shutil
import time
from collections.abc import Iterable
from pathlib import Path

import requests

from .. import config
from .errors import classify_provider_response
from .models import LLMConfig, ProviderRecord, ProviderUnavailable
from .store import ProviderStore

log = logging.getLogger(__name__)

ALIASES = {
    "sf": "siliconflow",
    "silicon-flow": "siliconflow",
    "zhipu": "glm",
    "zhipuai": "glm",
    "llamacpp": "local",
    "llama": "local",
    "llama.cpp": "local",
}


def _auth_headers(cfg: LLMConfig) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    return headers


def _probe_chat(
    cfg: LLMConfig,
    timeout: float,
    started: float,
    *,
    models_ok: bool,
) -> dict:
    """Send one minimal chat request to verify the model is callable.

    Args:
        cfg: Provider settings.
        timeout: Request timeout in seconds.
        started: Monotonic start time used for total latency.
        models_ok: Whether the preceding `/models` probe succeeded.

    Returns:
        A probe result dict with the same keys as `probe_cloud`.
    """
    prefix = "模型列表可用，但对话请求失败" if models_ok else "对话请求失败"
    payload = {
        "model": cfg.model,
        "messages": [{"role": "user", "content": "ping"}],
        "temperature": 0,
        "max_tokens": 1,
        "stream": False,
    }
    try:
        response = requests.post(
            cfg.chat_url,
            headers=_auth_headers(cfg),
            json=payload,
            timeout=timeout,
        )
    except Exception as exc:
        return {
            "ok": False,
            "status": 0,
            "detail": f"{prefix}：网络错误：{exc}",
            "unknown": False,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    latency = round((time.perf_counter() - started) * 1000)
    fatal = classify_provider_response(
        cfg.provider_name, response.status_code, response.text
    )
    if fatal is not None:
        return {
            "ok": False,
            "status": response.status_code,
            "detail": str(fatal),
            "unknown": False,
            "latency_ms": latency,
        }
    if response.status_code == 200:
        return {
            "ok": True,
            "status": 200,
            "detail": "模型可调用",
            "unknown": False,
            "latency_ms": latency,
        }
    detail = response.text[:200].replace("\n", " ")
    return {
        "ok": False,
        "status": response.status_code,
        "detail": f"{prefix}：HTTP {response.status_code}：{detail}",
        "unknown": False,
        "latency_ms": latency,
    }


def probe_cloud(
    cfg: LLMConfig, timeout: float = 5.0, *, check_chat: bool = False
) -> dict:
    """Probe an OpenAI-compatible endpoint with its model list.

    The standard `/models` endpoint does not generate tokens, so this check
    is safe to run before a batch. Pass `check_chat=True` for the connection
    test to also verify that the configured model can answer a tiny prompt.

    Args:
        cfg: Provider settings.
        timeout: Request timeout in seconds.
        check_chat: Send one minimal chat completion after `/models`.

    Returns:
        A result with `ok`, `status`, `detail` and `unknown` keys.
    """
    headers = {}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    started = time.perf_counter()
    try:
        response = requests.get(
            cfg.models_url, headers=headers, timeout=timeout
        )
    except Exception as exc:
        return {
            "ok": False,
            "status": 0,
            "detail": f"网络错误：{exc}",
            "unknown": False,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    latency = round((time.perf_counter() - started) * 1000)
    if response.status_code == 200:
        if check_chat:
            return _probe_chat(cfg, timeout, started, models_ok=True)
        return {
            "ok": True,
            "status": 200,
            "detail": "模型列表可用",
            "unknown": False,
            "latency_ms": latency,
        }
    if response.status_code in (401, 403):
        fatal = classify_provider_response(
            cfg.provider_name, response.status_code, response.text
        )
        return {
            "ok": False,
            "status": response.status_code,
            "detail": str(fatal)
            if fatal
            else f"鉴权失败：{response.text[:200]}",
            "unknown": False,
            "latency_ms": latency,
        }
    if response.status_code in (404, 405):
        if check_chat:
            return _probe_chat(cfg, timeout, started, models_ok=False)
        return {
            "ok": True,
            "status": response.status_code,
            "detail": "该服务未提供 /models，使用实际请求验证",
            "unknown": True,
            "latency_ms": latency,
        }
    fatal = classify_provider_response(
        cfg.provider_name, response.status_code, response.text
    )
    if fatal is not None:
        return {
            "ok": False,
            "status": response.status_code,
            "detail": str(fatal),
            "unknown": False,
            "latency_ms": latency,
        }
    detail = response.text[:200].replace("\n", " ")
    return {
        "ok": False,
        "status": response.status_code,
        "detail": f"HTTP {response.status_code}：{detail}",
        "unknown": False,
        "latency_ms": latency,
    }


def _resolve_exe(exe: str) -> str | None:
    path = Path(exe).expanduser()
    if path.exists():
        return str(path)
    return shutil.which(exe)


def local_ready(cfg: LLMConfig) -> tuple[bool, str]:
    """Return whether a local provider is reachable or startable.

    Args:
        cfg: Local provider settings.

    Returns:
        A `(ready, detail)` pair.
    """
    from ..llm import local_server

    if local_server.is_healthy(cfg):
        return True, "本地服务已就绪"
    if not cfg.local:
        return False, "缺少本地服务配置"
    if not _resolve_exe(cfg.local.exe):
        return False, f"找不到 {cfg.local.exe}"
    model = cfg.local.resolved_model_path(config.BASE_DIR)
    if not cfg.local.model_path:
        return False, "未配置 GGUF 模型路径"
    if not model.is_file():
        return False, f"模型文件不存在：{model}"
    if not cfg.local.autostart:
        return False, "本地服务未运行，且未允许自动启动"
    return True, "本地服务未运行，将在需要时启动"


def probe_provider(cfg: LLMConfig, timeout: float = 5.0) -> dict:
    """Probe one provider including a minimal cloud chat completion.

    Args:
        cfg: Provider settings.
        timeout: Request timeout in seconds.

    Returns:
        A result dict suitable for the WebUI.
    """
    if cfg.is_local:
        from ..llm import local_server

        started = time.perf_counter()
        ok = local_server.is_healthy(cfg, timeout=timeout)
        return {
            "ok": ok,
            "status": 200 if ok else 0,
            "detail": "本地服务已就绪" if ok else "本地服务未运行",
            "unknown": False,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    return probe_cloud(cfg, timeout=timeout, check_chat=True)


def _match(records: list[ProviderRecord], preferred: str) -> ProviderRecord:
    needle = preferred.strip().lower()
    needle = ALIASES.get(needle, needle)
    for record in records:
        if record.id.lower() == needle:
            return record
    for record in records:
        if record.name.lower() == needle:
            return record
    raise ProviderUnavailable(f"找不到 Provider：{preferred}")


def select_llm_config(
    preferred: str | None = None,
    *,
    store: ProviderStore | None = None,
    timeout: float = 5.0,
    exclude: Iterable[str] | None = None,
) -> LLMConfig:
    """Select a provider and return its runtime configuration.

    Args:
        preferred: Provider ID, display name or alias; `None` means auto.
        store: Provider store; a default store is created when omitted.
        timeout: Probe timeout in seconds.
        exclude: Provider IDs to skip in auto mode, used after a fatal error.

    Returns:
        The first usable provider in priority order.

    Raises:
        ProviderUnavailable: If no provider can serve a request.
    """
    store = store or ProviderStore()
    records = store.load()
    explicit = bool(preferred and preferred not in {"auto", "off"})
    candidates = [_match(records, str(preferred))] if explicit else records
    excluded = {str(item).casefold() for item in (exclude or ())}
    reasons: list[str] = []
    for record in candidates:
        if not explicit and record.id.casefold() in excluded:
            continue
        if not record.enabled and not explicit:
            continue
        if not record.enabled and explicit:
            raise ProviderUnavailable(f"Provider 已禁用：{record.name}")
        try:
            cfg = record.to_llm_config(store.secret_box)
        except Exception as exc:
            reasons.append(f"{record.name}：{exc}")
            continue
        if cfg.is_local:
            ready, detail = local_ready(cfg)
            if ready:
                return cfg
            reasons.append(f"{record.name}：{detail}")
            continue
        if not cfg.usable:
            reasons.append(f"{record.name}：API Key 缺失或无效")
            continue
        result = probe_cloud(cfg, timeout=timeout)
        if result["ok"]:
            return cfg
        detail = str(result["detail"])
        if detail.startswith(f"{record.name} "):
            reasons.append(detail)
        else:
            reasons.append(f"{record.name}：{detail}")
    if explicit and reasons:
        raise ProviderUnavailable("；".join(reasons))
    detail = "；".join(reasons) if reasons else "没有启用的 Provider"
    raise ProviderUnavailable(f"没有可用的模型配置：{detail}")
