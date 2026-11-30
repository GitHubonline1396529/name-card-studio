"""Tests for prompt rendering and cache keys in the LLM extractor."""

from __future__ import annotations

from pathlib import Path

from src import config
from src.llm import extractor
from src.providers.models import LLMConfig


def _llm_config() -> LLMConfig:
    return LLMConfig(
        backend="test",
        provider_name="Test",
        provider_type="openai",
        api_key="x" * 24,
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
