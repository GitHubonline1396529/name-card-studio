"""Tests for YAML application configuration and runtime file creation."""

from __future__ import annotations

from pathlib import Path

from src import config


def test_load_app_config_reads_custom_values(tmp_path: Path) -> None:
    """Read host, port, auto-open and prompt language from YAML."""
    path = tmp_path / "app.yaml"
    path.write_text(
        "web:\n"
        "  host: 0.0.0.0\n"
        "  port: 9000\n"
        "  auto_open: false\n"
        "prompts:\n"
        "  language: en\n"
        "extraction:\n"
        "  preferred_language: zh\n",
        encoding="utf-8",
    )

    app = config.load_app_config(path)

    assert app.web.host == "0.0.0.0"
    assert app.web.port == 9000
    assert app.web.auto_open is False
    assert app.prompts.language == "en"
    assert app.extraction.preferred_language == "zh"
    assert app.effective_language() == "zh"


def test_effective_language_follows_prompt_language(tmp_path: Path) -> None:
    """Fall back to the prompt language when no preference is configured."""
    path = tmp_path / "app.yaml"
    path.write_text(
        "prompts:\n  language: en\n",
        encoding="utf-8",
    )

    app = config.load_app_config(path)

    assert app.extraction.preferred_language == ""
    assert app.effective_language() == "en"


def test_load_app_config_falls_back_when_missing(tmp_path: Path) -> None:
    """Use the tracked default or code defaults when no runtime file exists."""
    app = config.load_app_config(tmp_path / "missing.yaml")

    assert app.web.host == "127.0.0.1"
    assert app.web.theme == "auto"
    assert app.prompts.language == "zh"
    assert app.effective_language() == "zh"


def test_load_app_config_reads_theme(tmp_path: Path) -> None:
    """Normalise the configured WebUI theme to lower case."""
    path = tmp_path / "app.yaml"
    path.write_text("web:\n  theme: Dark\n", encoding="utf-8")

    app = config.load_app_config(path)

    assert app.web.theme == "dark"


def test_load_app_config_rejects_unknown_theme(tmp_path: Path) -> None:
    """Fall back to auto when the theme is not one of the supported values."""
    path = tmp_path / "app.yaml"
    path.write_text("web:\n  theme: blue\n", encoding="utf-8")

    app = config.load_app_config(path)

    assert app.web.theme == "auto"


def test_ensure_config_files_copies_defaults(isolated_config) -> None:
    """Create runtime YAML files from tracked defaults on first use."""
    assert not isolated_config.APP_CONFIG_PATH.exists()
    assert not isolated_config.PROVIDERS_PATH.exists()

    isolated_config.ensure_config_files()

    assert isolated_config.APP_CONFIG_PATH.exists()
    assert isolated_config.PROVIDERS_PATH.exists()
    assert "providers:" in isolated_config.PROVIDERS_PATH.read_text(
        encoding="utf-8"
    )
