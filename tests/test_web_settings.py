"""Application settings API and provider permission tests."""

from __future__ import annotations

import shutil

from src import config
from src.auth.store import AuthStore
from src.services.settings import load_settings
from webclient import make_web_client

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
            "web": {
                "host": "0.0.0.0",
                "port": 8899,
                "auto_open": False,
                "theme": "dark",
            },
            "prompts": {"language": "en"},
            "extraction": {"preferred_language": ""},
            "auth": {"session_ttl_hours": 24, "cookie_name": "nco_test"},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["restart_required"] is True
    assert body["settings"]["web"]["port"] == 8899
    assert body["settings"]["prompts"]["language"] == "en"
    assert body["settings"]["extraction"]["preferred_language"] == ""
    assert body["settings"]["auth"]["session_ttl_hours"] == 24

    written = config.APP_CONFIG_PATH.read_text(encoding="utf-8")
    assert "# keep this comment" in written
    assert "note: hand-written" in written
    assert "port: 8899" in written
    assert config.APP_CONFIG.web.port == 8899
    assert config.PROMPT_LANG == "en"
    assert config.PREFERRED_LANGUAGE == "en"


def test_put_settings_rejects_invalid_values(isolated_config) -> None:
    """Reject out-of-range ports, unknown themes and unsafe cookie names."""
    client = make_web_client()
    payloads = (
        {"web": {"port": 70000}},
        {"web": {"port": "9000"}},
        {"web": {"theme": "neon"}},
        {"web": {"auto_open": "yes"}},
        {"prompts": {"language": "../en"}},
        {"extraction": {"preferred_language": "zh en"}},
        {"auth": {"session_ttl_hours": 0}},
        {"auth": {"cookie_name": "bad name"}},
        [],
    )

    for payload in payloads:
        response = client.put("/api/settings/app", json=payload)
        assert response.status_code == 400, payload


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
