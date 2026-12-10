"""Tests for YAML application configuration and runtime file creation."""

from __future__ import annotations

from pathlib import Path

from src import config


def test_load_app_config_reads_custom_values(tmp_path: Path) -> None:
    """Read port, auto-open and prompt language; legacy host stays local."""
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

    assert app.web.mode == "local"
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


def test_web_mode_derives_bind_host(tmp_path: Path) -> None:
    """Local listens on every interface; proxy keeps loopback for Caddy."""
    expected = {"local": "0.0.0.0", "proxy": "127.0.0.1"}
    for mode, host in expected.items():
        path = tmp_path / f"{mode}.yaml"
        path.write_text(f"web:\n  mode: {mode}\n", encoding="utf-8")
        app = config.load_app_config(path)
        assert app.web.mode == mode
        assert app.web.bind_host == host


def test_legacy_network_settings_fall_back_to_local(tmp_path: Path) -> None:
    """Old LAN hints map to local, where broadcast still starts disabled."""
    cases = {
        "web:\n  mode: lan\n": "local",
        "web:\n  host: 0.0.0.0\n": "local",
        "web:\n  host: 192.168.1.8\n": "local",
    }
    for text, mode in cases.items():
        path = tmp_path / f"legacy-{len(text)}.yaml"
        path.write_text(text, encoding="utf-8")
        app = config.load_app_config(path)
        assert app.web.mode == mode
        assert app.web.bind_host == "0.0.0.0"


def test_invalid_mode_falls_back_to_local(tmp_path: Path) -> None:
    """An explicit invalid mode never selects the proxy bind."""
    path = tmp_path / "invalid.yaml"
    path.write_text("web:\n  mode: public\n  host: 0.0.0.0\n", encoding="utf-8")
    app = config.load_app_config(path)
    assert app.web.mode == "local"
    assert app.web.bind_host == "0.0.0.0"


def test_upload_defaults_and_bounds(tmp_path: Path) -> None:
    """Read upload settings and clamp out-of-range values."""
    path = tmp_path / "upload.yaml"
    path.write_text(
        "upload:\n  max_side: 3600\n  jpeg_quality: 1.4\n",
        encoding="utf-8",
    )
    app = config.load_app_config(path)
    assert app.upload.max_side == 3600
    assert app.upload.jpeg_quality == 1.0


def test_login_limits_are_loaded_and_clamped(tmp_path: Path) -> None:
    """Throttle settings are read, clamped and fall back per field."""
    path = tmp_path / "limits.yaml"
    path.write_text(
        "auth:\n"
        "  login_pair_limit: 7\n"
        "  login_pair_window_seconds: 3\n"
        "  login_ip_limit: 999999\n"
        "  login_account_lock_seconds: abc\n",
        encoding="utf-8",
    )

    app = config.load_app_config(path)

    assert app.auth.login_pair_limit == 7
    assert app.auth.login_pair_window_seconds == 10
    assert app.auth.login_pair_lock_seconds == 300
    assert app.auth.login_ip_limit == 10000
    assert app.auth.login_account_lock_seconds == 900
    assert app.auth.login_account_limit == 20


def test_trusted_proxies_are_loaded(tmp_path: Path) -> None:
    """The proxy trust list is a plain string with a loopback default."""
    path = tmp_path / "proxies.yaml"
    path.write_text(
        "web:\n  trusted_proxies: '10.0.0.0/8, 172.16.0.1, *'\n",
        encoding="utf-8",
    )
    app = config.load_app_config(path)
    assert app.web.trusted_proxies == "10.0.0.0/8, 172.16.0.1, *"

    path.write_text('web:\n  trusted_proxies: ""\n', encoding="utf-8")
    app = config.load_app_config(path)
    assert app.web.trusted_proxies == "127.0.0.1"


def test_load_app_config_falls_back_when_missing(tmp_path: Path) -> None:
    """Use the tracked default or code defaults when no runtime file exists."""
    app = config.load_app_config(tmp_path / "missing.yaml")

    assert app.web.host == "0.0.0.0"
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
