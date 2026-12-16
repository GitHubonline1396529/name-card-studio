"""Semantic field extraction with prompt caching and retries.

Requests go to any OpenAI-compatible chat completions endpoint chosen from
`config/providers.yaml`, including a local `llama-server`. Successful results
are cached by text, provider, model and prompt digest, so editing a prompt
invalidates the cache without a manual version bump.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from pathlib import Path
from string import Template

import requests

from .. import config, messages
from ..providers.errors import ProviderFatalError, classify_provider_response
from ..providers.models import LLMConfig

log = logging.getLogger(__name__)

# ---------------------------------------------------------------- 提示词
# prompt 是内容资源：放在 config/prompts/<lang>/ 下，改规则/示例不用动 Python。
# system prompt 原样发送，不做格式化；user 模板只替换占位符。
PROMPT_DIR = config.BASE_DIR / "config" / "prompts"


def _prompt_path(name: str) -> Path:
    return PROMPT_DIR / config.PROMPT_LANG / name


def _read_prompt(name: str) -> str:
    path = _prompt_path(name)
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        langs = (
            sorted(p.name for p in PROMPT_DIR.iterdir() if p.is_dir())
            if PROMPT_DIR.exists()
            else []
        )
        raise RuntimeError(
            f"提示词文件读取失败：{path}；现有语言：{', '.join(langs) or '无'}"
        ) from exc
    if not text:
        raise RuntimeError(f"提示词文件为空：{path}")
    return text


SYSTEM_PROMPT = _read_prompt("name_card.system.md")
USER_TEMPLATE = Template(_read_prompt("name_card.user.md"))

# prompt 和字段列表必须一致，否则模型输出会被 strict schema 拒绝
_missing = [
    name for name in config.LLM_FIELDS if f'"{name}"' not in SYSTEM_PROMPT
]
if _missing:
    raise RuntimeError(
        f"提示词缺少字段说明：{', '.join(_missing)}"
        f"（{_prompt_path('name_card.system.md')}）"
    )

# 内容摘要：改 prompt 自动让缓存失效，不依赖人记得 bump PROMPT_VERSION
PROMPT_DIGEST = hashlib.sha1(
    f"{config.PROMPT_LANG}\x00{SYSTEM_PROMPT}\x00{USER_TEMPLATE.template}".encode()
).hexdigest()[:10]


JSON_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "name_card",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                name: {"type": "string"} for name in config.LLM_FIELDS
            },
            "required": list(config.LLM_FIELDS),
            "additionalProperties": False,
        },
    },
}


def probe(cfg: LLMConfig, timeout: float = 8.0) -> bool:
    """Check once whether a cloud provider is reachable.

    Probing avoids waiting for a full timeout on every card when the network
    or the endpoint is down.

    Args:
        cfg: Provider settings to probe.
        timeout: Request timeout in seconds.

    Returns:
        `True` for local providers and for endpoints answering with 200.
    """
    if cfg.is_local:
        return True
    headers = {}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"
    try:
        resp = requests.get(
            cfg.base_url.rstrip("/") + "/models",
            headers=headers,
            timeout=timeout,
        )
        return resp.status_code == 200
    except Exception:
        return False


def _clean_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        parts = [_clean_value(v) for v in value]
        return " / ".join(p for p in parts if p)
    if isinstance(value, bool):
        return ""
    text = str(value).strip()
    if text.lower() in {
        "",
        "null",
        "none",
        "n/a",
        "na",
        "无",
        "-",
        "—",
        "未知",
        "不详",
    }:
        return ""
    text = re.sub(r"\s*\n\s*", " ", text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip(" ：:;,，、")
    return text


def parse_json_loose(content: str) -> dict:
    """Parse a JSON object from model output, tolerating code fences.

    Args:
        content: Raw message content returned by the model.

    Returns:
        The decoded object.

    Raises:
        ValueError: If the content is empty or does not contain a JSON object.
        json.JSONDecodeError: If no valid object can be decoded.
    """
    if not content:
        raise ValueError("empty response")
    text = content.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError(f"期望 JSON 对象，实际是 {type(data).__name__}")
    return data


class _Throttle:
    """Enforce a minimum interval between requests.

    Free tiers react badly to bursts, so requests are smoothed instead of
    relying on concurrency limits alone.
    """

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._last = 0.0

    def wait(self) -> None:
        """Sleep just enough to respect the configured minimum interval."""
        if self.min_interval <= 0:
            return
        with self._lock:
            delta = time.monotonic() - self._last
            if delta < self.min_interval:
                time.sleep(self.min_interval - delta)
            self._last = time.monotonic()


class RateLimited(Exception):
    """Raised when the provider rejects a request with HTTP 429.

    Attributes:
        retry_after: Delay requested by the service, in seconds, if any.
    """

    def __init__(self, message: str, retry_after: float | None = None):
        """Record the message and the optional server-side delay.

        Args:
            message: Error detail from the response body.
            retry_after: Value of the `Retry-After` header in seconds.
        """
        super().__init__(message)
        self.retry_after = retry_after


class LLMExtractor:
    """Call one provider and cache extracted fields by prompt and text.

    Attributes:
        cfg: Backend settings in use.
        cache_path: JSON file holding cached results.
    """

    def __init__(self, cfg: LLMConfig, cache_path: Path | None = None):
        """Create the extractor and load any existing cache.

        Args:
            cfg: Backend settings, including retry and throttling limits.
            cache_path: Cache file path; defaults to `config.LLM_CACHE_PATH`.
        """
        self.cfg = cfg
        self.cache_path = cache_path or config.LLM_CACHE_PATH
        self._lock = threading.Lock()
        self._cache: dict[str, dict] = self._load_cache()
        self._dirty = False
        self._session = requests.Session()
        self._throttle = _Throttle(cfg.min_interval)
        self._schema_ok = cfg.json_schema
        self._extra_body_ok = bool(cfg.extra_body)
        # 免费模型并发受限：一旦碰到 429，后续请求自动串行
        self._serialize = False
        self._serial_lock = threading.Lock()
        self._flag_lock = threading.Lock()

    # ------------------------------------------------------------ 缓存
    def _load_cache(self) -> dict[str, dict]:
        try:
            if self.cache_path.exists():
                data = json.loads(self.cache_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except Exception as exc:
            log.warning("Failed to read the LLM cache, ignoring it: %s", exc)
        return {}

    def _save_cache(self) -> None:
        if not self._dirty:
            return
        with self._lock:
            try:
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.cache_path.with_suffix(".tmp")
                tmp.write_text(
                    json.dumps(self._cache, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                tmp.replace(self.cache_path)
                self._dirty = False
            except Exception as exc:
                log.warning("Failed to write the LLM cache: %s", exc)

    def _cache_key(self, raw_text: str) -> str:
        payload = (
            f"{self.cfg.backend}|{self.cfg.model}|{config.PROMPT_LANG}|"
            f"{config.PREFERRED_LANGUAGE}|{config.PROMPT_VERSION}|"
            f"{PROMPT_DIGEST}|{raw_text}"
        )
        return hashlib.sha1(payload.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------ 调用
    def _messages(self, raw_text: str, hints: dict[str, str]) -> list[dict]:
        language = config.PREFERRED_LANGUAGE or config.PROMPT_LANG or "zh"
        return [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": USER_TEMPLATE.substitute(
                    raw_text=raw_text[:6000],
                    mobile=hints.get("mobile") or "—",
                    email=hints.get("email") or "—",
                    preferred_language_name=messages.LANGUAGE_LABELS.get(
                        language, language
                    ),
                ),
            },
        ]

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.cfg.api_key:
            headers["Authorization"] = f"Bearer {self.cfg.api_key}"
        return headers

    def _post(self, payload: dict) -> dict:
        headers = self._headers()
        self._throttle.wait()
        resp = self._session.post(
            self.cfg.chat_url,
            headers=headers,
            json=payload,
            timeout=self.cfg.timeout,
        )
        fatal = classify_provider_response(
            self.cfg.provider_name, resp.status_code, resp.text
        )
        if fatal is not None:
            raise fatal
        if (
            resp.status_code == 400
            and self.cfg.extra_body
            and self._extra_body_ok
        ):
            self._extra_body_ok = False
            log.debug("Model rejects extra_body fields, retrying without them")
            payload = {
                key: value
                for key, value in payload.items()
                if key not in self.cfg.extra_body
            }
            self._throttle.wait()
            resp = self._session.post(
                self.cfg.chat_url,
                headers=headers,
                json=payload,
                timeout=self.cfg.timeout,
            )
            fatal = classify_provider_response(
                self.cfg.provider_name, resp.status_code, resp.text
            )
            if fatal is not None:
                raise fatal
        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            try:
                wait = float(retry_after) if retry_after else None
            except ValueError:
                wait = None
            detail = resp.text[:200].replace("\n", " ")
            raise RateLimited(f"触发限流(429) {detail}", retry_after=wait)
        if resp.status_code >= 500:
            raise TimeoutError(
                f"服务端错误({resp.status_code}) {resp.text[:160]}"
            )
        resp.raise_for_status()
        return resp.json()

    def _response_format(self) -> dict:
        if self.cfg.json_schema and self._schema_ok:
            return JSON_SCHEMA
        return {"type": "json_object"}

    def _payload(self, raw_text: str, hints: dict[str, str]) -> dict:
        payload = {
            "model": self.cfg.model,
            "messages": self._messages(raw_text, hints),
            "temperature": 0,
            "max_tokens": self.cfg.max_tokens,
            "response_format": self._response_format(),
        }
        payload.update(self.cfg.extra_body)
        return payload

    def _post_locked(self, payload: dict) -> dict:
        if self._serialize:
            with self._serial_lock:
                return self._post(payload)
        return self._post(payload)

    def _call_once(self, raw_text: str, hints: dict[str, str]) -> dict:
        try:
            data = self._post_locked(self._payload(raw_text, hints))
        except requests.HTTPError as exc:
            resp = exc.response
            body = (resp.text or "").lower() if resp is not None else ""
            if (
                resp is not None
                and resp.status_code == 400
                and self._schema_ok
                and any(
                    k in body for k in ("schema", "response_format", "grammar")
                )
            ):
                self._schema_ok = False
                log.warning(
                    "Local server rejects JSON Schema, using json_object"
                )
                data = self._post_locked(self._payload(raw_text, hints))
            else:
                raise
        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"响应缺少 choices：{str(data)[:200]}")
        content = (choices[0].get("message") or {}).get("content", "")
        parsed = parse_json_loose(content)
        return {key: _clean_value(parsed.get(key)) for key in config.LLM_FIELDS}

    def extract(
        self, raw_text: str, hints: dict[str, str] | None = None
    ) -> dict[str, str] | None:
        """Extract semantic fields from OCR text.

        Args:
            raw_text: Combined OCR text of the card.
            hints: Rule-based contact values passed to the prompt.

        Returns:
            Field values keyed by field name, or `None` when the provider is
            unusable or every retry failed; callers then keep rule results.
        """
        if not self.cfg.usable or not raw_text.strip():
            return None
        hints = hints or {}
        key = self._cache_key(raw_text)
        with self._lock:
            cached = self._cache.get(key)
        if cached and isinstance(cached.get("values"), dict):
            return dict(cached["values"])

        attempt = 0
        while True:
            try:
                values = self._call_once(raw_text, hints)
                with self._lock:
                    self._cache[key] = {
                        "values": values,
                        "backend": self.cfg.backend,
                        "model": self.cfg.model,
                        "prompt_version": config.PROMPT_VERSION,
                        "ts": int(time.time()),
                    }
                    self._dirty = True
                return values
            except ProviderFatalError:
                raise
            except RateLimited as exc:
                attempt += 1
                if not self._serialize:
                    with self._flag_lock:
                        self._serialize = True
                    log.debug(
                        "Free tier rate limited, serialising later requests"
                    )
                if attempt > self.cfg.max_retries:
                    log.warning(
                        "LLM extraction failed after %d retries: %s",
                        self.cfg.max_retries,
                        exc,
                    )
                    return None
                wait = max(
                    exc.retry_after or 0, min(5 * 2 ** (attempt - 1), 30)
                )
                log.warning(
                    "Rate limited, retrying in %ss (%d/%d)",
                    round(wait, 1),
                    attempt,
                    self.cfg.max_retries,
                )
                time.sleep(wait)
            except Exception as exc:
                attempt += 1
                if attempt > self.cfg.max_retries:
                    log.warning(
                        "LLM extraction failed after %d retries: %s",
                        self.cfg.max_retries,
                        exc,
                    )
                    if self.cfg.is_local and isinstance(
                        exc, requests.ConnectionError
                    ):
                        log.warning(
                            "Local model server unreachable (%s). "
                            "Start it in the model configuration page.",
                            self.cfg.base_url,
                        )
                    return None
                wait = 1.0 if self.cfg.is_local else min(2**attempt, 8)
                log.debug("LLM retry %d in %ss: %s", attempt, wait, exc)
                time.sleep(wait)

    def close(self) -> None:
        """Flush the cache and close the HTTP session."""
        self._save_cache()
        self._session.close()
