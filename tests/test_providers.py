"""Tests for provider storage, encryption, selection and HTTP routes."""

from __future__ import annotations

import threading

import pytest

from src.providers import selection
from src.providers.errors import (
    KIND_AUTH,
    KIND_BALANCE,
    KIND_MODEL,
    classify_provider_response,
)
from src.providers.models import (
    LLMConfig,
    ProviderRecord,
    ProviderUnavailable,
    ProviderValidationError,
)
from webclient import make_web_client


def test_default_store_creates_disabled_local(provider_store) -> None:
    """Create the tracked default entry on first load."""
    records = provider_store.load()

    assert records[0].id == "local"
    assert records[0].is_local
    assert records[0].enabled is False
    assert records[0].start_on_boot is False


def test_provider_crud_and_reorder(provider_store) -> None:
    """Persist create, update, reorder and delete operations."""
    first = provider_store.add(
        {
            "name": "DeepSeek",
            "type": "openai",
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "sk-" + "x" * 30,
            "model": "deepseek-chat",
        }
    )
    second = provider_store.add(
        {
            "name": "OpenAI",
            "type": "openai",
            "base_url": "https://api.openai.com/v1",
            "api_key": "sk-" + "y" * 30,
            "model": "gpt-4o-mini",
        }
    )

    assert first.id == "deepseek"
    assert second.id == "openai"

    updated = provider_store.update(first.id, {"name": "DeepSeek 2"})
    assert updated.name == "DeepSeek 2"

    ordered = provider_store.reorder([second.id, first.id, "local"])
    assert [item.id for item in ordered] == [second.id, first.id, "local"]

    provider_store.delete(second.id)
    assert [item.id for item in provider_store.load()] == [first.id, "local"]


def test_encrypt_key_removes_plaintext(provider_store) -> None:
    """Encrypt a plain key and keep it out of public payloads."""
    record = provider_store.add(
        {
            "name": "DeepSeek",
            "type": "openai",
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "sk-" + "x" * 30,
            "model": "deepseek-chat",
        }
    )

    encrypted = provider_store.encrypt_key(record.id)
    public = encrypted.public()

    assert encrypted.key_mode == "encrypted"
    assert encrypted.api_key == ""
    assert encrypted.api_key_enc.startswith("fernet:v1:")
    assert "api_key" not in public
    assert "api_key_enc" not in public
    assert encrypted.resolved_api_key(provider_store.secret_box).startswith(
        "sk-"
    )


def test_validation_rejects_both_key_forms() -> None:
    """Reject an entry with plaintext and encrypted keys at once."""
    with pytest.raises(ProviderValidationError):
        ProviderRecord.from_mapping(
            {
                "id": "x",
                "name": "X",
                "type": "openai",
                "base_url": "https://example.com/v1",
                "model": "m",
                "api_key": "sk-" + "x" * 30,
                "api_key_enc": "fernet:v1:abc",
            }
        )


def test_selection_skips_disabled_and_uses_priority(
    provider_store, monkeypatch
) -> None:
    """Pick the first enabled provider whose probe succeeds."""
    provider_store.add(
        {
            "name": "First",
            "type": "openai",
            "enabled": False,
            "base_url": "https://first.example/v1",
            "api_key": "sk-" + "x" * 30,
            "model": "m1",
        }
    )
    provider_store.add(
        {
            "name": "Second",
            "type": "openai",
            "base_url": "https://second.example/v1",
            "api_key": "sk-" + "y" * 30,
            "model": "m2",
        }
    )
    provider_store.add(
        {
            "name": "Third",
            "type": "openai",
            "base_url": "https://third.example/v1",
            "api_key": "sk-" + "z" * 30,
            "model": "m3",
        }
    )

    def fake_probe(cfg, timeout=5.0):
        return {
            "ok": cfg.backend == "third",
            "status": 200 if cfg.backend == "third" else 500,
            "detail": "probe",
            "unknown": False,
            "latency_ms": 1,
        }

    monkeypatch.setattr(selection, "probe_cloud", fake_probe)
    cfg = selection.select_llm_config(store=provider_store)

    assert cfg.backend == "third"


def test_selection_explicit_failure_raises(provider_store, monkeypatch) -> None:
    """Fail loudly when an explicitly selected provider is unusable."""
    provider_store.add(
        {
            "name": "Broken",
            "type": "openai",
            "base_url": "https://broken.example/v1",
            "api_key": "sk-" + "x" * 30,
            "model": "m",
        }
    )
    monkeypatch.setattr(
        selection,
        "probe_cloud",
        lambda cfg, timeout=5.0: {
            "ok": False,
            "status": 500,
            "detail": "down",
            "unknown": False,
            "latency_ms": 1,
        },
    )

    with pytest.raises(ProviderUnavailable):
        selection.select_llm_config("broken", store=provider_store)


def test_selection_skips_excluded_provider(provider_store, monkeypatch) -> None:
    """Allow auto selection to advance after a fatal provider error."""
    first = provider_store.add(
        _cloud(
            "First",
            "https://first.example/v1",
            "m1",
            "sk-" + "x" * 30,
        )
    )
    second = provider_store.add(
        _cloud(
            "Second",
            "https://second.example/v1",
            "m2",
            "sk-" + "y" * 30,
        )
    )
    monkeypatch.setattr(
        selection,
        "probe_cloud",
        lambda cfg, timeout=5.0: {
            "ok": True,
            "status": 200,
            "detail": "ok",
            "unknown": False,
            "latency_ms": 1,
        },
    )

    cfg = selection.select_llm_config(store=provider_store, exclude={first.id})

    assert cfg.backend == second.id


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (
            402,
            '{"code":30001,"message":"account balance is insufficient"}',
            KIND_BALANCE,
        ),
        (
            429,
            '{"code":30001,"message":"insufficient balance"}',
            KIND_BALANCE,
        ),
        (400, '{"message":"账户余额不足"}', KIND_BALANCE),
        (
            400,
            '{"error":{"message":"The model does not exist"}}',
            KIND_MODEL,
        ),
        (401, '{"message":"invalid api key"}', KIND_AUTH),
        (429, '{"message":"too many requests"}', None),
        (400, '{"message":"invalid json schema"}', None),
    ],
)
def test_classify_provider_response(status: int, body: str, kind) -> None:
    """Classify balance, auth, model and retryable responses."""
    result = classify_provider_response("SiliconFlow", status, body)

    if kind is None:
        assert result is None
        return
    assert result is not None
    assert result.kind == kind
    assert result.status == status


class _ProbeResponse:
    """Minimal response object for provider probe tests."""

    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text
        self.headers: dict[str, str] = {}


def _probe_config() -> LLMConfig:
    return LLMConfig(
        backend="sf",
        provider_name="SiliconFlow",
        provider_type="openai",
        api_key="x" * 24,
        base_url="https://api.siliconflow.cn/v1",
        model="Qwen/Qwen2.5-7B-Instruct",
        concurrency=1,
        timeout=5.0,
        max_retries=2,
        min_interval=0.0,
    )


def test_provider_probe_reports_balance_error_from_chat(
    monkeypatch,
) -> None:
    """Verify the model is callable and surface chat 402 in connection test."""
    monkeypatch.setattr(
        selection.requests,
        "get",
        lambda url, headers=None, timeout=None: _ProbeResponse(200, ""),
    )
    calls = {"count": 0}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls["count"] += 1
        assert url.endswith("/chat/completions")
        assert json["max_tokens"] == 1
        return _ProbeResponse(
            402,
            '{"code":30001,"message":"account balance is insufficient"}',
        )

    monkeypatch.setattr(selection.requests, "post", fake_post)

    result = selection.probe_provider(_probe_config())

    assert calls["count"] == 1
    assert result["ok"] is False
    assert "SiliconFlow" in result["detail"]
    assert "余额不足" in result["detail"]
    assert "402" in result["detail"]


def test_provider_probe_confirms_callable_model(monkeypatch) -> None:
    """Report success only after both model listing and chat succeed."""
    monkeypatch.setattr(
        selection.requests,
        "get",
        lambda url, headers=None, timeout=None: _ProbeResponse(200, ""),
    )
    monkeypatch.setattr(
        selection.requests,
        "post",
        lambda url, headers=None, json=None, timeout=None: _ProbeResponse(
            200, '{"choices":[]}'
        ),
    )

    result = selection.probe_provider(_probe_config())

    assert result["ok"] is True
    assert result["detail"] == "模型可调用"


def test_provider_api_does_not_leak_keys(isolated_config) -> None:
    """Create and update providers without returning key material."""
    client = make_web_client()
    response = client.post(
        "/api/providers",
        json={
            "name": "DeepSeek",
            "type": "openai",
            "base_url": "https://api.deepseek.com/v1",
            "api_key": "sk-" + "x" * 30,
            "model": "deepseek-chat",
            "key_action": "set",
            "encrypt_key": True,
        },
    )

    assert response.status_code == 200
    provider = response.json()["provider"]
    assert provider["key_mode"] == "encrypted"
    assert "api_key" not in provider
    assert "api_key_enc" not in provider

    listed = client.get("/api/providers")
    assert listed.status_code == 200
    raw = listed.text
    assert "sk-" + "x" * 30 not in raw
    assert "fernet:v1:" not in raw

    updated = client.put(
        f"/api/providers/{provider['id']}",
        json={"enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json()["provider"]["enabled"] is False

    catalog = client.get("/api/providers/local/catalog")
    assert catalog.status_code == 200
    assert "llama_server" in catalog.json()


def test_models_view_module_is_served(isolated_config) -> None:
    """Serve the model configuration frontend module."""
    client = make_web_client()

    assert client.get("/static/models.js").status_code == 200


def _cloud(name: str, url: str, model: str, key: str, **extra):
    """Build a cloud provider payload for duplicate tests."""
    data = {
        "name": name,
        "type": "openai",
        "base_url": url,
        "api_key": key,
        "model": model,
    }
    data.update(extra)
    return data


def test_duplicate_name_is_rejected(provider_store) -> None:
    """Reject the same display name on create and on rename."""
    provider_store.add(
        _cloud(
            "DeepSeek",
            "https://api.deepseek.com/v1",
            "deepseek-chat",
            "sk-" + "x" * 30,
        )
    )
    with pytest.raises(ProviderValidationError, match="同名"):
        provider_store.add(
            _cloud(
                "deepseek",
                "https://api.openai.com/v1",
                "gpt-4o-mini",
                "sk-" + "y" * 30,
            )
        )

    second = provider_store.add(
        _cloud(
            "OpenAI",
            "https://api.openai.com/v1",
            "gpt-4o-mini",
            "sk-" + "y" * 30,
        )
    )
    with pytest.raises(ProviderValidationError, match="同名"):
        provider_store.update(second.id, {"name": "DeepSeek"})


def test_duplicate_endpoint_model_and_key_are_rejected(provider_store) -> None:
    """Only the same endpoint, model and key count as a duplicate."""
    provider_store.add(
        _cloud(
            "DeepSeek",
            "https://api.deepseek.com/v1",
            "deepseek-chat",
            "sk-" + "x" * 30,
        )
    )
    with pytest.raises(ProviderValidationError, match="完全相同"):
        provider_store.add(
            _cloud(
                "DeepSeek 副本",
                "https://API.DeepSeek.com/v1/",
                "deepseek-chat",
                "sk-" + "x" * 30,
            )
        )

    allowed = provider_store.add(
        _cloud(
            "DeepSeek 备用",
            "https://api.deepseek.com/v1",
            "deepseek-chat",
            "sk-" + "z" * 30,
        )
    )
    assert allowed.id == "deepseek-2"

    provider_store.add(
        _cloud(
            "DeepSeek 另一模型",
            "https://api.deepseek.com/v1",
            "deepseek-reasoner",
            "sk-" + "x" * 30,
        )
    )


def test_duplicate_local_endpoint_and_model_are_rejected(
    provider_store,
) -> None:
    """Reject two local entries sharing the address and model file."""
    first = provider_store.add(
        {
            "name": "本地 A",
            "type": "llama_cpp",
            "host": "127.0.0.1",
            "port": 19001,
            "model_path": "models/a.gguf",
        }
    )
    assert first.is_local
    with pytest.raises(ProviderValidationError, match="完全相同"):
        provider_store.add(
            {
                "name": "本地 B",
                "type": "llama_cpp",
                "host": "127.0.0.1",
                "port": 19001,
                "model_path": "models/a.gguf",
            }
        )
    provider_store.add(
        {
            "name": "本地 C",
            "type": "llama_cpp",
            "host": "127.0.0.1",
            "port": 19002,
            "model_path": "models/a.gguf",
        }
    )


def test_key_endpoints_set_and_clear(isolated_config) -> None:
    """Persist a key through the dedicated endpoint and clear it again."""
    client = make_web_client()
    created = client.post(
        "/api/providers",
        json={
            "name": "DeepSeek",
            "type": "openai",
            "base_url": "https://api.deepseek.com/v1",
            "model": "deepseek-chat",
        },
    )
    assert created.status_code == 200
    provider = created.json()["provider"]
    assert provider["key_mode"] == "none"

    saved = client.post(
        f"/api/providers/{provider['id']}/key",
        json={"api_key": "sk-" + "q" * 30},
    )
    assert saved.status_code == 200
    assert saved.json()["provider"]["key_mode"] == "encrypted"
    assert saved.json()["encrypted"] is True
    assert "sk-" + "q" * 30 not in saved.text
    assert "fernet:v1:" not in saved.text

    cleared = client.delete(f"/api/providers/{provider['id']}/key")
    assert cleared.status_code == 200
    assert cleared.json()["provider"]["key_mode"] == "none"


class _FakeResponse:
    """Minimal requests response used by the preview route tests."""

    def __init__(self, items: list[dict], status_code: int = 200):
        self.status_code = status_code
        self._items = items

    def json(self) -> dict:
        return {"data": self._items}


def test_model_preview_uses_draft_key(isolated_config, monkeypatch) -> None:
    """Fetch models for an unsaved provider without storing it."""
    from src.web.routes import providers as provider_routes

    seen: dict[str, str] = {}

    def fake_get(url, headers=None, timeout=None):
        seen["url"] = url
        seen["auth"] = (headers or {}).get("Authorization", "")
        return _FakeResponse([{"id": "m1"}, {"id": "m2"}])

    monkeypatch.setattr(provider_routes.requests, "get", fake_get)
    client = make_web_client()
    response = client.post(
        "/api/providers/models/preview",
        json={
            "type": "openai",
            "base_url": "https://example.com/v1",
            "api_key": "sk-" + "d" * 30,
        },
    )

    assert response.status_code == 200
    assert response.json()["models"] == ["m1", "m2"]
    assert seen["url"] == "https://example.com/v1/models"
    assert seen["auth"] == "Bearer " + "sk-" + "d" * 30


def test_model_preview_requires_base_url(isolated_config) -> None:
    """Reject a cloud preview without a base URL."""
    client = make_web_client()
    response = client.post(
        "/api/providers/models/preview",
        json={"type": "openai"},
    )

    assert response.status_code == 400


def test_display_path_hides_outside_directories(tmp_path) -> None:
    """Show project paths relative and reduce outside paths to a suffix."""
    from src.core.fs import display_path, redact_text

    root = tmp_path / "project"
    inside = root / "models" / "a.gguf"
    outside = tmp_path / "private" / "b.gguf"

    assert display_path(inside, root) == "models/a.gguf"
    assert display_path(outside, root) == "…/private/b.gguf"
    assert str(tmp_path) not in display_path(outside, root)

    text = redact_text(f"load {outside} and {inside}", root)
    assert str(tmp_path) not in text
    assert "b.gguf" in text
    assert "<项目>" in text
    assert "a.gguf" in text


def test_provider_payloads_never_include_local_paths(
    isolated_config, tmp_path
) -> None:
    """Keep absolute model paths out of the provider and catalog payloads."""
    client = make_web_client()
    secret = tmp_path / "private" / "m.gguf"
    created = client.post(
        "/api/providers",
        json={
            "name": "本地测试",
            "type": "llama_cpp",
            "model_path": str(secret),
            "host": "127.0.0.1",
            "port": 19011,
        },
    )
    assert created.status_code == 200
    provider = created.json()["provider"]
    assert provider["model_path_display"] == "…/private/m.gguf"

    listed = client.get("/api/providers")
    assert listed.status_code == 200
    assert "config_path" not in listed.json()
    assert str(tmp_path) not in listed.text

    catalog = client.get("/api/providers/local/catalog")
    data = catalog.json()
    assert data["model_dir"] == "models"
    assert set(data["llama_server"]) == {"found", "name"}
    for item in data["models"]:
        assert "path" not in item
        assert not item["relative"].startswith(("/", "\\"))
        assert ":" not in item["relative"]


def test_local_status_payload_omits_log_path(provider_store) -> None:
    """Return a local status without the log location or raw paths."""
    from src.llm.local_server import LocalServerManager

    record = provider_store.add(
        {
            "name": "本地状态",
            "type": "llama_cpp",
            "model_path": "models/a.gguf",
            "host": "127.0.0.1",
            "port": 19012,
        }
    )
    status = LocalServerManager(provider_store).status(record.id)

    assert "log_path" not in status
    assert status["model_path"] == "models/a.gguf"


def test_start_on_boot_config_round_trip(provider_store) -> None:
    """Persist start_on_boot through YAML, public payload and runtime."""
    record = provider_store.add(
        {
            "name": "本地自启",
            "type": "llama_cpp",
            "model_path": "models/a.gguf",
            "host": "127.0.0.1",
            "port": 19013,
            "start_on_boot": True,
        }
    )

    assert record.start_on_boot is True
    reloaded = provider_store.get(record.id)
    assert reloaded.start_on_boot is True
    assert reloaded.public()["start_on_boot"] is True
    mapping = reloaded.to_mapping()
    assert mapping["start_on_boot"] is True
    assert ProviderRecord.from_mapping(mapping).start_on_boot is True
    cfg = reloaded.to_llm_config(provider_store.secret_box)
    assert cfg.local is not None
    assert cfg.local.start_on_boot is True


def test_provider_api_accepts_start_on_boot(isolated_config) -> None:
    """Create and toggle start_on_boot through the provider API."""
    client = make_web_client()
    created = client.post(
        "/api/providers",
        json={
            "name": "本地自启",
            "type": "llama_cpp",
            "model_path": "models/a.gguf",
            "host": "127.0.0.1",
            "port": 19014,
            "start_on_boot": True,
        },
    )

    assert created.status_code == 200
    provider = created.json()["provider"]
    assert provider["start_on_boot"] is True

    updated = client.put(
        f"/api/providers/{provider['id']}",
        json={"start_on_boot": False},
    )
    assert updated.status_code == 200
    assert updated.json()["provider"]["start_on_boot"] is False


def test_local_manager_starts_only_enabled_boot_providers(
    provider_store, monkeypatch, caplog
) -> None:
    """Start enabled local boot providers and isolate failures."""
    from src.llm.local_server import LocalServerManager, ServerStartError

    provider_store.add(
        {
            "id": "boot-local",
            "name": "本地自启",
            "type": "llama_cpp",
            "model_path": "models/a.gguf",
            "host": "127.0.0.1",
            "port": 19015,
            "start_on_boot": True,
        }
    )
    provider_store.add(
        {
            "id": "broken-local",
            "name": "本地损坏",
            "type": "llama_cpp",
            "model_path": "models/b.gguf",
            "host": "127.0.0.1",
            "port": 19016,
            "start_on_boot": True,
        }
    )
    provider_store.add(
        {
            "id": "manual-local",
            "name": "本地手动",
            "type": "llama_cpp",
            "model_path": "models/c.gguf",
            "host": "127.0.0.1",
            "port": 19017,
        }
    )
    provider_store.add(
        {
            "id": "disabled-local",
            "name": "本地禁用",
            "type": "llama_cpp",
            "enabled": False,
            "model_path": "models/d.gguf",
            "host": "127.0.0.1",
            "port": 19018,
            "start_on_boot": True,
        }
    )
    provider_store.add(
        {
            "id": "boot-cloud",
            "name": "云端自启",
            "type": "openai",
            "base_url": "https://boot.example/v1",
            "api_key": "sk-" + "b" * 30,
            "model": "m",
            "start_on_boot": True,
        }
    )
    started: list[tuple[str, bool]] = []

    def fake_start(provider_id: str, *, wait: bool = False) -> dict:
        started.append((provider_id, wait))
        if provider_id == "broken-local":
            raise ServerStartError("boom")
        return {"state": "starting"}

    manager = LocalServerManager(provider_store)
    monkeypatch.setattr(manager, "start", fake_start)
    manager.start_on_boot()

    assert started == [("boot-local", False), ("broken-local", False)]
    assert "broken-local" in caplog.text
    assert "boom" in caplog.text


def test_web_lifespan_invokes_boot_start(isolated_config, monkeypatch) -> None:
    """Call the boot hook from the WebUI lifespan in the background."""
    from fastapi.testclient import TestClient

    from src.llm.local_server import LocalServerManager
    from src.web import app as app_module

    called = threading.Event()
    monkeypatch.setattr(app_module, "_warmup", lambda: None)
    monkeypatch.setattr(
        LocalServerManager,
        "start_on_boot",
        lambda self: called.set(),
    )

    with TestClient(app_module.create_app()):
        assert called.wait(2.0)


def test_duplicate_key_is_caught_when_other_fields_match(
    provider_store,
) -> None:
    """Reject a second provider once its key matches the same endpoint."""
    first = provider_store.add(
        _cloud(
            "主用",
            "https://api.deepseek.com/v1",
            "deepseek-chat",
            "sk-" + "x" * 30,
        )
    )
    second = provider_store.add(
        _cloud(
            "备用",
            "https://api.deepseek.com/v1",
            "deepseek-chat",
            "sk-" + "y" * 30,
        )
    )
    assert second.id != first.id

    with pytest.raises(ProviderValidationError, match="完全相同"):
        provider_store.set_key(second.id, "sk-" + "x" * 30)


def test_fingerprint_is_stored_but_not_public(provider_store) -> None:
    """Persist the key fingerprint while keeping it out of API payloads."""
    record = provider_store.add(
        _cloud(
            "DeepSeek",
            "https://api.deepseek.com/v1",
            "deepseek-chat",
            "sk-" + "x" * 30,
        )
    )
    encrypted = provider_store.encrypt_key(record.id)

    assert encrypted.key_fingerprint
    assert "key_fingerprint" not in encrypted.public()
    text = provider_store.path.read_text(encoding="utf-8")
    assert "key_fingerprint:" in text
