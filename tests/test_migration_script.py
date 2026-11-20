"""Tests for the one-shot `.env` to YAML migration script."""

from __future__ import annotations

import sys
from pathlib import Path

from scripts import migrate_env_to_yaml as migrate


def test_migrate_env_creates_app_and_providers(
    isolated_config, tmp_path: Path, monkeypatch
) -> None:
    """Write both YAML files, back up and delete the legacy file."""
    monkeypatch.setattr(isolated_config, "BASE_DIR", tmp_path)
    env_path = tmp_path / ".env"
    env_path.write_text(
        "\n".join(
            [
                "WEB_HOST=0.0.0.0",
                "WEB_PORT=9001",
                "PROMPT_LANG=en",
                "LLM_BACKEND=glm",
                "SILICONFLOW_API_KEY=sk-" + "x" * 30,
                "SF_MODEL=sf-model",
                "ZHIPUAI_API_KEY=sk-" + "y" * 30,
                "GLM_MODEL=glm-4.7-flash",
                "LOCAL_MODEL_PATH=models/local.gguf",
                "LLAMA_PORT=19000",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "argv", ["migrate", "--plaintext"])

    code = migrate.main()

    assert code == 0
    assert env_path.exists() is False
    assert list(tmp_path.glob(".env.migrated-*"))
    app_text = isolated_config.APP_CONFIG_PATH.read_text(encoding="utf-8")
    providers_text = isolated_config.PROVIDERS_PATH.read_text(encoding="utf-8")
    assert "mode: local" in app_text
    assert "language: en" in app_text
    assert "id: glm" in providers_text
    assert providers_text.index("id: glm") < providers_text.index(
        "id: siliconflow"
    )
    assert "id: local" in providers_text
    assert "19000" in providers_text


def test_migrate_env_dry_run_does_not_write(
    isolated_config, tmp_path: Path, monkeypatch
) -> None:
    """Print YAML and leave every file untouched."""
    monkeypatch.setattr(isolated_config, "BASE_DIR", tmp_path)
    env_path = tmp_path / ".env"
    env_path.write_text("WEB_PORT=9002\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["migrate", "--dry-run"])

    code = migrate.main()

    assert code == 0
    assert env_path.exists()
    assert not isolated_config.APP_CONFIG_PATH.exists()
    assert not isolated_config.PROVIDERS_PATH.exists()
