"""Provider data models and the runtime LLM configuration."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from ..core.fs import display_path

PROVIDER_TYPES = ("openai", "llama_cpp")
DEFAULT_TUNING = {
    "concurrency": 2,
    "timeout": 90.0,
    "max_retries": 2,
    "min_interval": 0.2,
    "max_tokens": 800,
    "json_schema": False,
}


class ProviderValidationError(ValueError):
    """Raised when a provider entry is malformed."""


class ProviderNotFound(LookupError):
    """Raised when a provider ID is unknown."""


class ProviderSecretError(RuntimeError):
    """Raised when an encrypted key cannot be decrypted."""


class ProviderUnavailable(RuntimeError):
    """Raised when no configured provider can serve a request."""


def slugify(name: str) -> str:
    """Return a filesystem-friendly ID from a display name.

    Args:
        name: Human-readable provider name.

    Returns:
        Lowercase slug, or an empty string when the name has no ASCII
        alphanumeric characters.
    """
    text = name.strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:48]


def fingerprint_key(plaintext: str) -> str:
    """Return a stable fingerprint used only to detect duplicate keys.

    Args:
        plaintext: Plain API key.

    Returns:
        Truncated SHA256 hex digest, or an empty string for an empty key.
    """
    text = plaintext.strip()
    if not text:
        return ""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def normalize_base_url(url: str) -> str:
    """Return a canonical base URL used for duplicate detection.

    Args:
        url: User-entered base URL.

    Returns:
        Lowercase scheme and host, default ports removed, trailing slash
        stripped. Unparsable values are returned lowercased.
    """
    text = url.strip()
    if not text:
        return ""
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        return text.rstrip("/").lower()
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    default_port = (scheme == "http" and port == 80) or (
        scheme == "https" and port == 443
    )
    if port and not default_port:
        host = f"{host}:{port}"
    return urlunsplit((scheme, host, parts.path.rstrip("/"), "", ""))


def normalize_model_path(path: str) -> str:
    """Return a comparable form of a local model path.

    Args:
        path: Absolute or project-relative GGUF path.

    Returns:
        Expanded path with forward slashes and case folded, so Windows
        comparisons ignore case and separator differences.
    """
    text = path.strip()
    if not text:
        return ""
    return str(Path(text).expanduser()).replace("\\", "/").casefold()


def _as_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip()


def _as_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on", "y"}:
        return True
    if text in {"0", "false", "no", "off", "n"}:
        return False
    return default


def _as_int(value: Any, default: int, minimum: int | None = None) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = default
    return max(minimum, result) if minimum is not None else result


def _as_float(
    value: Any, default: float, minimum: float | None = None
) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        result = default
    return max(minimum, result) if minimum is not None else result


def _as_mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items()}


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part for part in value.split() if part]
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if str(item).strip()]
    return []


@dataclass(frozen=True, slots=True)
class LocalServerConfig:
    """Command line settings for one `llama-server` process.

    Attributes:
        exe: Executable name or path of `llama-server`.
        model_path: Path to the GGUF model file.
        host: Interface the server binds to.
        port: Port the server listens on.
        ctx: Context window size in tokens.
        threads: Number of CPU threads used for generation.
        ngl: Layers offloaded to the GPU; `0` keeps everything on the CPU.
        autostart: Whether batch jobs may start the server automatically.
        start_on_boot: Whether app startup starts the server automatically.
        stop_on_exit: Whether app shutdown stops a process started here.
        start_timeout: Seconds to wait for the health endpoint.
        extra_args: Additional command line arguments appended verbatim.
    """

    exe: str
    model_path: str
    host: str
    port: int
    ctx: int
    threads: int
    ngl: int
    autostart: bool
    start_on_boot: bool
    stop_on_exit: bool
    start_timeout: float
    extra_args: tuple[str, ...] = ()

    @property
    def base_url(self) -> str:
        """Return the OpenAI-compatible base URL of the local server."""
        return f"http://{self.host}:{self.port}/v1"

    @property
    def health_url(self) -> str:
        """Return the health check URL of the local server."""
        return f"http://{self.host}:{self.port}/health"

    def resolved_model_path(self, base_dir: Path) -> Path:
        """Return an absolute model path, resolving relative paths."""
        path = Path(self.model_path).expanduser()
        return path if path.is_absolute() else base_dir / path


@dataclass(frozen=True, slots=True)
class LLMConfig:
    """Connection settings for one provider.

    Attributes:
        backend: Provider ID; kept for cache keys and `meta.json`.
        provider_name: Display name used in labels and error messages.
        provider_type: `openai` or `llama_cpp`.
        api_key: Bearer token; empty for local servers.
        base_url: Base URL of the OpenAI-compatible API.
        model: Model identifier used in chat completion requests.
        concurrency: Maximum number of parallel extraction requests.
        timeout: Per-request timeout in seconds.
        max_retries: Retries after a rate limit or a transient failure.
        min_interval: Minimum spacing between two requests, in seconds.
        json_schema: Whether to request strict JSON Schema output.
        max_tokens: Upper bound for generated tokens per request.
        extra_body: Provider-specific fields merged into each request.
        local: Local server settings when `provider_type` is `llama_cpp`.
    """

    backend: str
    provider_name: str
    provider_type: str
    api_key: str = field(repr=False)
    base_url: str
    model: str
    concurrency: int
    timeout: float
    max_retries: int
    min_interval: float = 1.0
    json_schema: bool = False
    max_tokens: int = 800
    extra_body: dict[str, Any] = field(default_factory=dict)
    local: LocalServerConfig | None = None

    @property
    def is_local(self) -> bool:
        """Return whether this provider is a local llama.cpp server."""
        return self.provider_type == "llama_cpp"

    @property
    def usable(self) -> bool:
        """Return whether the provider has everything needed to run.

        Local providers only need a reachable or startable server; cloud
        providers need a key that does not look like a placeholder.
        """
        if self.is_local:
            return True
        key = self.api_key.strip()
        if not key or len(key) < 20:
            return False
        if set(key) <= {"*", "x", "X"}:
            return False
        return not (key.upper().startswith("YOUR") or "占位" in key)

    @property
    def chat_url(self) -> str:
        """Return the full chat completions endpoint URL."""
        return self.base_url.rstrip("/") + "/chat/completions"

    @property
    def models_url(self) -> str:
        """Return the model listing endpoint URL."""
        return self.base_url.rstrip("/") + "/models"


@dataclass(slots=True)
class ProviderRecord:
    """One editable provider entry stored in `providers.yaml`.

    Attributes:
        id: Stable identifier generated from the display name.
        name: Human-readable name.
        type: `openai` or `llama_cpp`.
        enabled: Whether the provider participates in auto selection.
        base_url: OpenAI-compatible base URL.
        api_key: Plaintext API key, if any.
        api_key_enc: Fernet ciphertext, if the key is encrypted.
        key_hint: Masked suffix shown in the WebUI.
        key_fingerprint: Truncated SHA256 used to detect duplicate keys.
        model: Model identifier, optional for local servers.
        extra_body: Provider-specific request fields.
        extra: Unknown fields preserved for forward compatibility.
    """

    id: str
    name: str
    type: str = "openai"
    enabled: bool = True
    base_url: str = ""
    api_key: str = ""
    api_key_enc: str = ""
    key_hint: str = ""
    key_fingerprint: str = ""
    model: str = ""
    concurrency: int = 2
    timeout: float = 90.0
    max_retries: int = 2
    min_interval: float = 0.2
    max_tokens: int = 800
    json_schema: bool = False
    extra_body: dict[str, Any] = field(default_factory=dict)
    exe: str = "llama-server"
    model_path: str = ""
    host: str = "127.0.0.1"
    port: int = 18080
    ctx: int = 4096
    threads: int = 8
    ngl: int = 99
    autostart: bool = True
    start_on_boot: bool = False
    stop_on_exit: bool = True
    start_timeout: float = 180.0
    extra_args: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_local(self) -> bool:
        """Return whether this entry is a local llama.cpp server."""
        return self.type == "llama_cpp"

    @property
    def key_mode(self) -> str:
        """Return `none`, `plain` or `encrypted` for API key storage."""
        if self.api_key_enc:
            return "encrypted"
        if self.api_key:
            return "plain"
        return "none"

    @classmethod
    def from_mapping(
        cls, data: dict[str, Any], *, default_id: str = ""
    ) -> ProviderRecord:
        """Build a record from a YAML mapping.

        Args:
            data: Raw YAML mapping for one provider.
            default_id: ID to use when the mapping omits one.

        Returns:
            A validated provider record.

        Raises:
            ProviderValidationError: If required fields are invalid.
        """
        if not isinstance(data, dict):
            raise ProviderValidationError("provider entry must be an object")
        name = _as_text(data.get("name"))
        provider_id = _as_text(data.get("id")) or default_id or slugify(name)
        if not provider_id:
            raise ProviderValidationError("provider id is required")
        provider_type = _as_text(data.get("type"), "openai") or "openai"
        if provider_type not in PROVIDER_TYPES:
            raise ProviderValidationError(
                f"unsupported provider type: {provider_type}"
            )
        known = {
            "id",
            "name",
            "type",
            "enabled",
            "base_url",
            "api_key",
            "api_key_enc",
            "key_hint",
            "key_fingerprint",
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
        extra = {
            str(key): value
            for key, value in data.items()
            if str(key) not in known
        }
        record = cls(
            id=provider_id,
            name=name or provider_id,
            type=provider_type,
            enabled=_as_bool(data.get("enabled"), True),
            base_url=_as_text(data.get("base_url")),
            api_key=_as_text(data.get("api_key")),
            api_key_enc=_as_text(data.get("api_key_enc")),
            key_hint=_as_text(data.get("key_hint")),
            key_fingerprint=_as_text(data.get("key_fingerprint")),
            model=_as_text(data.get("model")),
            concurrency=_as_int(
                data.get("concurrency"),
                DEFAULT_TUNING["concurrency"],
                1,
            ),
            timeout=_as_float(
                data.get("timeout"),
                DEFAULT_TUNING["timeout"],
                5.0,
            ),
            max_retries=_as_int(
                data.get("max_retries"),
                DEFAULT_TUNING["max_retries"],
                0,
            ),
            min_interval=_as_float(
                data.get("min_interval"),
                DEFAULT_TUNING["min_interval"],
                0.0,
            ),
            max_tokens=_as_int(
                data.get("max_tokens"),
                DEFAULT_TUNING["max_tokens"],
                50,
            ),
            json_schema=_as_bool(
                data.get("json_schema"),
                DEFAULT_TUNING["json_schema"],
            ),
            extra_body=_as_mapping(data.get("extra_body")),
            exe=_as_text(data.get("exe"), "llama-server") or "llama-server",
            model_path=_as_text(data.get("model_path")),
            host=_as_text(data.get("host"), "127.0.0.1") or "127.0.0.1",
            port=_as_int(data.get("port"), 18080, 1),
            ctx=_as_int(data.get("ctx"), 4096, 512),
            threads=_as_int(data.get("threads"), 8, 1),
            ngl=_as_int(data.get("ngl"), 99, 0),
            autostart=_as_bool(data.get("autostart"), True),
            start_on_boot=_as_bool(data.get("start_on_boot"), False),
            stop_on_exit=_as_bool(data.get("stop_on_exit"), True),
            start_timeout=_as_float(data.get("start_timeout"), 180.0, 10.0),
            extra_args=_as_list(data.get("extra_args")),
            extra=extra,
        )
        record.validate()
        return record

    def validate(self) -> None:
        """Validate the entry before it is written.

        Raises:
            ProviderValidationError: If required fields are missing or
                inconsistent.
        """
        if not self.id.strip():
            raise ProviderValidationError("provider id is required")
        if not self.name.strip():
            raise ProviderValidationError("provider name is required")
        if self.type not in PROVIDER_TYPES:
            raise ProviderValidationError("unsupported provider type")
        if self.api_key and self.api_key_enc:
            raise ProviderValidationError(
                "api_key and api_key_enc cannot both be set"
            )
        if self.is_local:
            if not 1 <= self.port <= 65535:
                raise ProviderValidationError("local port is out of range")
            return
        if not self.base_url.startswith(("http://", "https://")):
            raise ProviderValidationError(
                "base_url must start with http:// or https://"
            )
        if not self.model.strip():
            raise ProviderValidationError("model is required")

    def to_mapping(self) -> dict[str, Any]:
        """Return a YAML-ready mapping, preserving unknown fields."""
        data = dict(self.extra)
        data.update(
            {
                "id": self.id,
                "name": self.name,
                "type": self.type,
                "enabled": self.enabled,
                "base_url": self.base_url,
                "api_key": self.api_key,
                "api_key_enc": self.api_key_enc,
                "key_hint": self.key_hint,
                "key_fingerprint": self.key_fingerprint,
                "model": self.model,
                "concurrency": self.concurrency,
                "timeout": self.timeout,
                "max_retries": self.max_retries,
                "min_interval": self.min_interval,
                "max_tokens": self.max_tokens,
                "json_schema": self.json_schema,
                "extra_body": dict(self.extra_body),
            }
        )
        if self.is_local:
            data.update(
                {
                    "exe": self.exe,
                    "model_path": self.model_path,
                    "host": self.host,
                    "port": self.port,
                    "ctx": self.ctx,
                    "threads": self.threads,
                    "ngl": self.ngl,
                    "autostart": self.autostart,
                    "start_on_boot": self.start_on_boot,
                    "stop_on_exit": self.stop_on_exit,
                    "start_timeout": self.start_timeout,
                    "extra_args": list(self.extra_args),
                }
            )
        return data

    def public(self) -> dict[str, Any]:
        """Return a WebUI-safe payload without any key material."""
        data = {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "enabled": self.enabled,
            "base_url": self.base_url,
            "model": self.model,
            "key_mode": self.key_mode,
            "key_hint": self.key_hint,
            "concurrency": self.concurrency,
            "timeout": self.timeout,
            "max_retries": self.max_retries,
            "min_interval": self.min_interval,
            "max_tokens": self.max_tokens,
            "json_schema": self.json_schema,
            "extra_body": dict(self.extra_body),
        }
        if self.is_local:
            data.update(
                {
                    "exe": self.exe,
                    "exe_display": display_path(self.exe),
                    "model_path": self.model_path,
                    "model_path_display": display_path(self.model_path),
                    "host": self.host,
                    "port": self.port,
                    "ctx": self.ctx,
                    "threads": self.threads,
                    "ngl": self.ngl,
                    "autostart": self.autostart,
                    "start_on_boot": self.start_on_boot,
                    "stop_on_exit": self.stop_on_exit,
                    "start_timeout": self.start_timeout,
                    "extra_args": list(self.extra_args),
                }
            )
        return data

    def resolved_api_key(self, secret_box) -> str:
        """Return the plaintext API key, decrypting it when needed.

        Args:
            secret_box: Object exposing `decrypt(token)`.

        Returns:
            The plaintext key, or an empty string for local providers.

        Raises:
            ProviderSecretError: If an encrypted key cannot be decrypted.
        """
        if self.api_key_enc:
            try:
                return secret_box.decrypt(self.api_key_enc)
            except Exception as exc:
                raise ProviderSecretError(
                    f"无法解密 Provider {self.id} 的 API Key"
                ) from exc
        return self.api_key

    def resolved_fingerprint(self, secret_box) -> str:
        """Return the key fingerprint, computing it when it is missing.

        Older configs predate the persisted fingerprint, so the key is
        decrypted once for comparison. A key that cannot be decrypted is
        treated as unknown and skipped by duplicate detection.

        Args:
            secret_box: Object exposing `decrypt(token)`.

        Returns:
            A truncated SHA256 digest, or an empty string when unknown.
        """
        if self.key_fingerprint:
            return self.key_fingerprint
        try:
            return fingerprint_key(self.resolved_api_key(secret_box))
        except ProviderSecretError:
            return ""

    def to_llm_config(self, secret_box) -> LLMConfig:
        """Build the runtime configuration used by the extractor."""
        local = None
        if self.is_local:
            local = LocalServerConfig(
                exe=self.exe,
                model_path=self.model_path,
                host=self.host,
                port=self.port,
                ctx=self.ctx,
                threads=self.threads,
                ngl=self.ngl,
                autostart=self.autostart,
                start_on_boot=self.start_on_boot,
                stop_on_exit=self.stop_on_exit,
                start_timeout=self.start_timeout,
                extra_args=tuple(self.extra_args),
            )
        base_url = local.base_url if local else self.base_url
        return LLMConfig(
            backend=self.id,
            provider_name=self.name,
            provider_type=self.type,
            api_key="" if local else self.resolved_api_key(secret_box),
            base_url=base_url,
            model=self.model,
            concurrency=self.concurrency,
            timeout=self.timeout,
            max_retries=self.max_retries,
            min_interval=self.min_interval,
            json_schema=self.json_schema,
            max_tokens=self.max_tokens,
            extra_body=dict(self.extra_body),
            local=local,
        )
