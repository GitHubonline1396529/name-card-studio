"""Provider configuration, encryption and priority selection."""

from __future__ import annotations

from .errors import (
    KIND_AUTH,
    KIND_BALANCE,
    KIND_MODEL,
    ProviderFatalError,
    classify_provider_response,
)
from .models import (
    LLMConfig,
    LocalServerConfig,
    ProviderNotFound,
    ProviderRecord,
    ProviderSecretError,
    ProviderUnavailable,
    ProviderValidationError,
)
from .presets import PRESETS
from .secrets import SecretBox
from .selection import (
    local_ready,
    probe_cloud,
    probe_provider,
    select_llm_config,
)
from .store import ProviderConfigError, ProviderStore

__all__ = [
    "KIND_AUTH",
    "KIND_BALANCE",
    "KIND_MODEL",
    "PRESETS",
    "LLMConfig",
    "LocalServerConfig",
    "ProviderConfigError",
    "ProviderFatalError",
    "ProviderNotFound",
    "ProviderRecord",
    "ProviderSecretError",
    "ProviderStore",
    "ProviderUnavailable",
    "ProviderValidationError",
    "SecretBox",
    "classify_provider_response",
    "local_ready",
    "probe_cloud",
    "probe_provider",
    "select_llm_config",
]
