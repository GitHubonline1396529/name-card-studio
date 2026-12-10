"""Serving options: no CLI LAN flag and a broadcast gate closed at startup."""

from __future__ import annotations

import pytest

from src import cli, config
from src.web.runtime import RUNTIME
from webclient import ensure_su


def _run_serve(monkeypatch, argv: list[str]) -> dict:
    """Run `serve` with uvicorn replaced and return the captured bind call."""
    calls: dict = {}

    def fake_run(
        app,
        *,
        host: str,
        port: int,
        log_level: str,
        proxy_headers: bool,
        forwarded_allow_ips: str,
    ) -> None:
        calls["host"] = host
        calls["port"] = port
        calls["proxy_headers"] = proxy_headers
        calls["forwarded_allow_ips"] = forwarded_allow_ips

    monkeypatch.setattr("uvicorn.run", fake_run)
    ensure_su()
    assert cli.main(["serve", "--no-open", *argv]) == 0
    return calls


def test_serve_parser_rejects_lan_flag() -> None:
    """`--lan` was removed in favour of the WebUI switch."""
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["serve", "--lan"])


def test_default_local_serves_lan_but_starts_closed(
    isolated_config, monkeypatch
) -> None:
    """Local binds every interface while the gate defaults to closed."""
    calls = _run_serve(monkeypatch, [])

    assert calls == {
        "host": "0.0.0.0",
        "port": config.WEB_PORT,
        "proxy_headers": True,
        "forwarded_allow_ips": "127.0.0.1",
    }
    assert RUNTIME.lan_available is True
    assert RUNTIME.lan_enabled is False
    assert RUNTIME.can_toggle is True


def test_proxy_mode_has_no_broadcast(isolated_config, monkeypatch) -> None:
    """Proxy keeps loopback so Caddy owns the public entry point."""
    calls = _run_serve(monkeypatch, ["--mode", "proxy"])

    assert calls["host"] == "127.0.0.1"
    assert RUNTIME.lan_available is False
    assert RUNTIME.lan_enabled is False
    assert RUNTIME.can_toggle is False


def test_custom_host_cannot_toggle_broadcast(
    isolated_config, monkeypatch
) -> None:
    """A specific non-loopback address exposes LAN without a page switch."""
    calls = _run_serve(monkeypatch, ["--host", "192.168.1.5"])

    assert calls["host"] == "192.168.1.5"
    assert RUNTIME.lan_available is True
    assert RUNTIME.lan_enabled is True
    assert RUNTIME.can_toggle is False


def test_custom_wildcard_host_starts_closed(
    isolated_config, monkeypatch
) -> None:
    """An explicit wildcard still needs su to open the gate."""
    calls = _run_serve(monkeypatch, ["--host", "0.0.0.0"])

    assert calls["host"] == "0.0.0.0"
    assert RUNTIME.lan_available is True
    assert RUNTIME.lan_enabled is False
    assert RUNTIME.can_toggle is True


def test_trusted_proxies_are_passed_to_uvicorn(
    isolated_config, monkeypatch
) -> None:
    """The configured proxy list reaches uvicorn's forwarded-header guard."""
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config.APP_CONFIG_PATH.write_text(
        "web:\n  trusted_proxies: '10.0.0.0/8'\n", encoding="utf-8"
    )
    monkeypatch.setattr(config, "APP_CONFIG", config.load_app_config())

    calls = _run_serve(monkeypatch, [])

    assert calls["forwarded_allow_ips"] == "10.0.0.0/8"


def test_wildcard_proxy_warns_on_public_bind(
    isolated_config, monkeypatch, capsys
) -> None:
    """Trusting every peer while binding a LAN address prints a warning."""
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config.APP_CONFIG_PATH.write_text(
        "web:\n  trusted_proxies: '*'\n", encoding="utf-8"
    )
    monkeypatch.setattr(config, "APP_CONFIG", config.load_app_config())

    _run_serve(monkeypatch, ["--host", "192.168.1.5"])

    assert "警告" in capsys.readouterr().out
