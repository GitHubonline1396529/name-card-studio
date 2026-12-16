"""Tests for prompt rendering and cache keys in the LLM extractor."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import requests

from src import config
from src.llm import extractor
from src.providers.errors import ProviderFatalError
from src.providers.models import LLMConfig


def _llm_config() -> LLMConfig:
    return LLMConfig(
        backend="test",
        provider_name="Test",
        provider_type="openai",
        api_key="sk-" + "a" * 24,
        base_url="http://127.0.0.1:1/v1",
        model="test-model",
        concurrency=1,
        timeout=5.0,
        max_retries=0,
        min_interval=0.0,
    )


def test_cache_key_includes_preferred_language(
    monkeypatch, tmp_path: Path
) -> None:
    """Use a different cache entry after the preferred language changes."""
    extractor_instance = extractor.LLMExtractor(
        _llm_config(), cache_path=tmp_path / "cache.json"
    )
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    chinese_key = extractor_instance._cache_key("同一张名片")
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "en")
    english_key = extractor_instance._cache_key("同一张名片")
    extractor_instance.close()

    assert chinese_key != english_key


def test_messages_include_preferred_language(
    monkeypatch, tmp_path: Path
) -> None:
    """Render the preferred language name into the user message."""
    monkeypatch.setattr(config, "PREFERRED_LANGUAGE", "zh")
    extractor_instance = extractor.LLMExtractor(
        _llm_config(), cache_path=tmp_path / "cache.json"
    )
    messages = extractor_instance._messages("张三", {})
    extractor_instance.close()

    assert "当前语言：中文" in messages[1]["content"]


def _response(status: int, body: str) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = body.encode("utf-8")
    return response


def test_extractor_raises_balance_error_without_retry(
    monkeypatch, tmp_path: Path
) -> None:
    """Stop immediately on HTTP 402 instead of retrying every card."""
    cfg = replace(_llm_config(), max_retries=2)
    instance = extractor.LLMExtractor(cfg, cache_path=tmp_path / "cache.json")
    calls = {"count": 0}
    body = (
        '{"code":30001,"message":"Sorry, your account balance is '
        'insufficient","data":null}'
    )

    def fake_post(*args, **kwargs):
        calls["count"] += 1
        return _response(402, body)

    monkeypatch.setattr(instance._session, "post", fake_post)
    with pytest.raises(ProviderFatalError) as raised:
        instance.extract("张三 13800138000")
    instance.close()

    assert calls["count"] == 1
    assert raised.value.kind == "balance"
    assert "Test" in str(raised.value)
    assert "余额不足" in str(raised.value)
    assert "402" in str(raised.value)
    assert "30001" in str(raised.value)


def test_extractor_429_balance_is_fatal_but_plain_429_retries(
    monkeypatch, tmp_path: Path
) -> None:
    """Treat quota business errors as fatal and ordinary 429 as rate limit."""
    balance_body = '{"code":30001,"message":"insufficient balance"}'
    cfg = replace(_llm_config(), max_retries=0)
    fatal_instance = extractor.LLMExtractor(
        cfg, cache_path=tmp_path / "fatal.json"
    )
    monkeypatch.setattr(
        fatal_instance._session,
        "post",
        lambda *args, **kwargs: _response(429, balance_body),
    )
    with pytest.raises(ProviderFatalError) as raised:
        fatal_instance.extract("张三 13800138000")
    fatal_instance.close()
    assert raised.value.kind == "balance"

    rate_instance = extractor.LLMExtractor(
        cfg, cache_path=tmp_path / "rate.json"
    )
    rate_calls = {"count": 0}

    def rate_post(*args, **kwargs):
        rate_calls["count"] += 1
        return _response(429, '{"message":"too many requests"}')

    monkeypatch.setattr(rate_instance._session, "post", rate_post)
    assert rate_instance.extract("张三 13800138000") is None
    rate_instance.close()
    assert rate_calls["count"] == 1
