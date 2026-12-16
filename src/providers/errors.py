"""Classify provider HTTP responses into actionable fatal errors."""

from __future__ import annotations

import json
import re
from typing import Any

from .. import messages

KIND_AUTH = "auth"
KIND_BALANCE = "balance"
KIND_MODEL = "model"

BALANCE_CODES = {
    "30001",
    "arrearage",
    "billing_hard_limit_reached",
    "insufficient_quota",
}
BALANCE_PATTERNS = (
    "insufficient balance",
    "insufficient_quota",
    "insufficient funds",
    "account balance",
    "credit balance",
    "out of credits",
    "no credits",
    "payment required",
    "quota exhausted",
    "quota exceeded",
    "exceeded your current quota",
    "余额不足",
    "余额已用尽",
    "账户余额不足",
    "额度不足",
    "额度耗尽",
    "额度已用尽",
    "配额不足",
    "配额已用完",
    "欠费",
)
MODEL_PATTERNS = (
    "model not found",
    "model does not exist",
    "model is not available",
    "model_not_found",
    "unknown model",
    "invalid model",
    "no such model",
    "unsupported model",
    "does not support model",
    "模型不存在",
    "模型不可用",
    "模型未找到",
    "模型不支持",
    "不支持的模型",
    "无效的模型",
)
CODE_KEYS = {"code", "error_code", "errno", "status_code", "type"}
MESSAGE_KEYS = ("message", "msg", "error_description", "detail")

_BALANCE_STATUSES = {400, 402, 404, 422, 429}
_MODEL_STATUSES = {400, 404, 422}
_CODE_RE = re.compile(r'"code"\s*:\s*"?([A-Za-z0-9_-]+)', re.IGNORECASE)


class ProviderFatalError(RuntimeError):
    """Raised when retrying the same provider cannot succeed.

    Attributes:
        provider_name: Display name used in user-facing messages.
        kind: One of `auth`, `balance` or `model`.
        status: HTTP status code, or 0 when no response was received.
        code: Provider business code, when the response contains one.
        detail: Short response summary without line breaks.
    """

    def __init__(
        self,
        provider_name: str,
        kind: str,
        status: int,
        *,
        code: str = "",
        detail: str = "",
    ):
        """Build an actionable message and keep the parsed response fields.

        Args:
            provider_name: Display name of the failing provider.
            kind: Failure category.
            status: HTTP status code.
            code: Business code extracted from the response body.
            detail: Short response summary.
        """
        self.provider_name = provider_name
        self.kind = kind
        self.status = status
        self.code = code
        self.detail = detail
        super().__init__(self._render())

    def _render(self) -> str:
        label = str(self.status) if self.status else "未知"
        if self.kind == KIND_AUTH:
            text = messages.PROVIDER_AUTH_ERROR.format(
                provider=self.provider_name, status=label
            )
        elif self.kind == KIND_BALANCE:
            text = messages.PROVIDER_BALANCE_ERROR.format(
                provider=self.provider_name, status=label
            )
        else:
            text = messages.PROVIDER_MODEL_ERROR.format(
                provider=self.provider_name, status=label
            )
        detail = self.detail.strip()
        if self.code and self.code.casefold() not in detail.casefold():
            label = f"code {self.code}"
            detail = f"{label}：{detail}" if detail else label
        return f"{text}：{detail}" if detail else text


def _find_message(value: Any) -> str:
    """Return the first non-empty message field in a JSON payload."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in MESSAGE_KEYS:
            text = _find_message(value.get(key))
            if text:
                return text
        for key in ("error", "data"):
            text = _find_message(value.get(key))
            if text:
                return text
    return ""


def _summarize_response(text: str) -> str:
    """Return a one-line summary of an error response body.

    Args:
        text: Raw response body.

    Returns:
        A message field when the body is JSON, otherwise truncated text.
    """
    raw = (text or "").strip().replace("\r", " ").replace("\n", " ")
    if not raw:
        return ""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return raw[:240]
    message = _find_message(data)
    return (message or raw)[:240]


def _walk_codes(value: Any) -> list[str]:
    """Collect business code values from a decoded JSON payload."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).casefold() in CODE_KEYS and isinstance(
                item, (str, int)
            ):
                text = str(item).strip()
                if text:
                    found.append(text)
            found.extend(_walk_codes(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_walk_codes(item))
    return found


def _business_codes(text: str) -> list[str]:
    """Return business codes found in a response body, best effort."""
    raw = text or ""
    try:
        codes = _walk_codes(json.loads(raw))
    except (TypeError, ValueError):
        codes = []
    codes.extend(_CODE_RE.findall(raw))
    return list(dict.fromkeys(codes))


def classify_provider_response(
    provider_name: str, status: int, body: str
) -> ProviderFatalError | None:
    """Classify a provider response that should stop retrying.

    Args:
        provider_name: Display name of the provider.
        status: HTTP status code.
        body: Raw response body.

    Returns:
        A fatal error when the provider cannot serve requests because of
        authentication, balance or model availability; otherwise `None`.
    """
    detail = _summarize_response(body)
    codes = _business_codes(body)
    haystack = (body or "").casefold()
    code = codes[0] if codes else ""

    if status in (401, 403):
        return ProviderFatalError(
            provider_name, KIND_AUTH, status, code=code, detail=detail
        )
    if status == 402:
        return ProviderFatalError(
            provider_name, KIND_BALANCE, status, code=code, detail=detail
        )
    balance = any(item.casefold() in BALANCE_CODES for item in codes) or any(
        pattern in haystack for pattern in BALANCE_PATTERNS
    )
    if status in _BALANCE_STATUSES and balance:
        return ProviderFatalError(
            provider_name, KIND_BALANCE, status, code=code, detail=detail
        )
    model = any(pattern in haystack for pattern in MODEL_PATTERNS)
    if status in _MODEL_STATUSES and model:
        return ProviderFatalError(
            provider_name, KIND_MODEL, status, code=code, detail=detail
        )
    return None
