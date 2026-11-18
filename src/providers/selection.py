"""Choose a provider by priority and probe reachability."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

import requests

from .. import config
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


def probe_cloud(cfg: LLMConfig, timeout: float = 5.0) -> dict:
    """Probe an OpenAI-compatible endpoint with its model list.

    The standard `/models` endpoint does not generate tokens, so this check
    is safe to run before a batch.

    Args:
        cfg: Provider settings.
        timeout: Request timeout in seconds.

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
        return {
            "ok": True,
            "status": 200,
            "detail": "模型列表可用",
            "unknown": False,
            "latency_ms": latency,
        }
    if response.status_code in (401, 403):
        detail = response.text[:200].replace("\n", " ")
        return {
            "ok": False,
            "status": response.status_code,
            "detail": f"鉴权失败：{detail}",
            "unknown": False,
            "latency_ms": latency,
        }
    if response.status_code in (404, 405):
        return {
            "ok": True,
            "status": response.status_code,
            "detail": "该服务未提供 /models，使用实际请求验证",
            "unknown": True,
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
    """Probe one provider without sending a chat completion.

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
    return probe_cloud(cfg, timeout=timeout)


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
) -> LLMConfig:
    """Select a provider and return its runtime configuration.

    Args:
        preferred: Provider ID, display name or alias; `None` means auto.
        store: Provider store; a default store is created when omitted.
        timeout: Probe timeout in seconds.

    Returns:
        The first usable provider in priority order.

    Raises:
        ProviderUnavailable: If no provider can serve a request.
    """
    store = store or ProviderStore()
    records = store.load()
    explicit = bool(preferred and preferred not in {"auto", "off"})
    candidates = [_match(records, str(preferred))] if explicit else records
    reasons: list[str] = []
    for record in candidates:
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
        reasons.append(f"{record.name}：{result['detail']}")
    if explicit and reasons:
        raise ProviderUnavailable("；".join(reasons))
    detail = "；".join(reasons) if reasons else "没有启用的 Provider"
    raise ProviderUnavailable(f"没有可用的模型配置：{detail}")
