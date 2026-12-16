"""Application settings API and provider permission tests."""

from __future__ import annotations

import shutil

from fastapi.testclient import TestClient

from src import config, messages
from src.auth.store import AuthStore
from src.services.settings import load_settings
from src.web.app import create_app
from src.web.runtime import RUNTIME
from webclient import ensure_su, make_web_client

NEW_PROVIDER = {
    "name": "Demo",
    "type": "openai",
    "base_url": "https://api.example.com/v1",
    "model": "demo-model",
}


def _create_user(username: str, role: str = "user") -> None:
    AuthStore().create_user(
        username,
        "password123",
        role=role,
        must_change_password=False,
    )


def _normal_client():
    _create_user("bob")
    return make_web_client("bob", "password123")


def _admin_client():
    _create_user("admin1", role="admin")
    return make_web_client("admin1", "password123")


def test_settings_require_admin(isolated_config) -> None:
    """Normal users get a 403 for reads and writes."""
    client = _normal_client()

    assert client.get("/api/settings/app").status_code == 403
    response = client.put("/api/settings/app", json={"web": {"port": 9000}})
    assert response.status_code == 403


def test_get_settings_returns_effective_sections(isolated_config) -> None:
    """Expose the same values the loader resolves for the process."""
    client = make_web_client()

    response = client.get("/api/settings/app")

    assert response.status_code == 200
    assert response.json()["settings"] == load_settings()


def test_put_settings_writes_yaml_without_losing_comments(
    isolated_config,
) -> None:
    """Persist submitted values and keep comments and unknown keys."""
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(config.APP_CONFIG_DEFAULT_PATH, config.APP_CONFIG_PATH)
    source = config.APP_CONFIG_PATH.read_text(encoding="utf-8")
    config.APP_CONFIG_PATH.write_text(
        source + "# keep this comment\ncustom:\n  note: hand-written\n",
        encoding="utf-8",
    )
    client = _admin_client()

    response = client.put(
        "/api/settings/app",
        json={
            "web": {"auto_open": False, "theme": "dark"},
            "prompts": {"language": "en"},
            "extraction": {"preferred_language": ""},
            "auth": {"session_ttl_hours": 24, "cookie_name": "ncs_test"},
            "upload": {"max_side": 1800, "jpeg_quality": 0.75},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["restart_required"] is False
    assert body["settings"]["prompts"]["language"] == "en"
    assert body["settings"]["extraction"]["preferred_language"] == ""
    assert body["settings"]["auth"]["session_ttl_hours"] == 24
    assert body["settings"]["upload"]["max_side"] == 1800
    assert body["settings"]["upload"]["jpeg_quality"] == 0.75

    written = config.APP_CONFIG_PATH.read_text(encoding="utf-8")
    assert "# keep this comment" in written
    assert "note: hand-written" in written
    assert "max_side: 1800" in written
    assert "jpeg_quality: 0.75" in written
    assert config.PROMPT_LANG == "en"
    assert config.PREFERRED_LANGUAGE == "en"


def test_settings_save_keeps_yaml_only_auth_keys(isolated_config) -> None:
    """Saving from the page keeps throttle and proxy settings."""
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(config.APP_CONFIG_DEFAULT_PATH, config.APP_CONFIG_PATH)
    client = _admin_client()

    response = client.put("/api/settings/app", json={"web": {"theme": "dark"}})

    assert response.status_code == 200
    written = config.APP_CONFIG_PATH.read_text(encoding="utf-8")
    assert "login_pair_limit: 5" in written
    assert "login_account_lock_seconds: 900" in written
    assert "login_ip_limit: 100" in written
    assert "trusted_proxies: 127.0.0.1" in written


def test_network_settings_are_su_only(isolated_config) -> None:
    """Only `su` may change the access mode or port."""
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(config.APP_CONFIG_DEFAULT_PATH, config.APP_CONFIG_PATH)
    admin = _admin_client()

    denied = admin.put(
        "/api/settings/network", json={"mode": "proxy", "port": 9001}
    )
    assert denied.status_code == 403
    assert config.APP_CONFIG.web.mode == "local"

    su = make_web_client()
    changed = su.put(
        "/api/settings/network", json={"mode": "proxy", "port": 9001}
    )

    assert changed.status_code == 200
    assert changed.json()["restart_required"] is True
    assert load_settings()["web"]["mode"] == "proxy"
    written = config.APP_CONFIG_PATH.read_text(encoding="utf-8")
    assert "mode: proxy" in written
    assert "port: 9001" in written


def test_access_mode_switch_requires_restart(isolated_config) -> None:
    """Local and proxy bind different addresses, so the mode needs a restart."""
    config.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(config.APP_CONFIG_DEFAULT_PATH, config.APP_CONFIG_PATH)
    client = make_web_client()

    changed = client.put("/api/settings/network", json={"mode": "proxy"})

    assert changed.status_code == 200
    assert changed.json()["restart_required"] is True
    assert load_settings()["web"]["mode"] == "proxy"


def test_broadcast_toggle_is_su_only_and_starts_closed(
    isolated_config,
) -> None:
    """A wildcard start opens the gate only after su enables it."""
    admin = _admin_client()
    assert (
        admin.put("/api/settings/broadcast", json={"enabled": True}).status_code
        == 403
    )

    RUNTIME.configure(
        host="0.0.0.0",
        port=8765,
        mode="local",
        source="config",
        lan_available=True,
        lan_enabled=False,
        can_toggle=True,
    )
    ensure_su()
    # The operator turning broadcast on is on the server itself.
    su = TestClient(create_app(), client=("127.0.0.1", 50000))
    login = su.post(
        "/api/auth/login",
        json={"username": "su", "password": "supassword"},
    )
    su.headers["X-CSRF-Token"] = login.json()["csrf_token"]

    started = su.put("/api/settings/broadcast", json={"enabled": True})
    assert started.status_code == 200
    assert started.json()["broadcast"]["enabled"] is True

    stopped = su.put("/api/settings/broadcast", json={"enabled": False})
    assert stopped.status_code == 200
    assert stopped.json()["broadcast"]["enabled"] is False

    resumed = su.put("/api/settings/broadcast", json={"enabled": True})
    assert resumed.status_code == 200
    assert resumed.json()["broadcast"]["enabled"] is True


def test_broadcast_unavailable_on_loopback_start(isolated_config) -> None:
    """Proxy or custom-loopback starts cannot expose LAN from the page."""
    client = make_web_client()

    response = client.put("/api/settings/broadcast", json={"enabled": True})

    assert response.status_code == 400
    assert response.json()["detail"] == messages.SETTINGS_BROADCAST_UNAVAILABLE


def test_put_settings_rejects_invalid_values(isolated_config) -> None:
    """Reject unknown themes, unsafe cookie names and bad upload values."""
    client = make_web_client()
    payloads = (
        {"web": {"theme": "neon"}},
        {"web": {"auto_open": "yes"}},
        {"prompts": {"language": "../en"}},
        {"extraction": {"preferred_language": "zh en"}},
        {"auth": {"session_ttl_hours": 0}},
        {"auth": {"cookie_name": "bad name"}},
        {"upload": {"max_side": 9000}},
        {"upload": {"jpeg_quality": 2}},
        [],
    )

    for payload in payloads:
        response = client.put("/api/settings/app", json=payload)
        assert response.status_code == 400, payload


def test_paused_broadcast_rejects_lan_clients(isolated_config) -> None:
    """The gate runs before auth and blocks non-loopback clients."""
    RUNTIME.configure(
        host="0.0.0.0",
        port=8765,
        mode="local",
        source="config",
        lan_available=True,
        lan_enabled=True,
        can_toggle=True,
    )
    client = make_web_client()

    RUNTIME.lan_enabled = False
    blocked = client.get("/api/stats")
    assert blocked.status_code == 403
    assert "局域网广播已关闭" in blocked.json()["detail"]

    RUNTIME.lan_enabled = True
    assert client.get("/api/stats").status_code == 200


def test_network_share_and_qr_use_detected_urls(
    isolated_config, monkeypatch
) -> None:
    """Only detected LAN URLs become QR payloads; admins can read the panel."""
    url = "http://192.168.1.5:8765/"
    monkeypatch.setattr(
        "src.web.routes.settings.share_urls", lambda port: [url]
    )
    monkeypatch.setattr(
        "src.web.routes.settings.local_ipv4_addresses",
        lambda: ["192.168.1.5"],
    )
    admin = _admin_client()

    share = admin.get("/api/settings/network/share")
    assert share.status_code == 200
    assert share.json()["urls"] == [url]
    assert admin.get("/api/settings/app").json()["network"]["can_edit"] is False

    qr = admin.get("/api/settings/network/qr", params={"url": url})
    assert qr.status_code == 200
    assert qr.content.startswith(b"\x89PNG\r\n\x1a\n")

    denied = admin.get(
        "/api/settings/network/qr", params={"url": "http://example.com/"}
    )
    assert denied.status_code == 400


def test_normal_user_can_read_but_not_edit_providers(isolated_config) -> None:
    """Provider listings stay readable; every mutation needs an admin."""
    client = _normal_client()

    listed = client.get("/api/providers")
    assert listed.status_code == 200
    assert client.post("/api/providers", json=NEW_PROVIDER).status_code == 403


def test_admin_can_edit_providers(isolated_config) -> None:
    """Administrators keep full provider access after the permission split."""
    client = _admin_client()

    created = client.post("/api/providers", json=NEW_PROVIDER)

    assert created.status_code == 200
    provider = created.json()["provider"]
    updated = client.put(
        f"/api/providers/{provider['id']}", json={"name": "Demo 2"}
    )
    assert updated.status_code == 200
    assert updated.json()["provider"]["name"] == "Demo 2"
    assert client.delete(f"/api/providers/{provider['id']}").status_code == 200
