"""Job ownership and batch exclusivity tests for the WebUI."""

from __future__ import annotations

import threading

from fastapi.testclient import TestClient

from src import messages
from src.auth.store import AuthStore
from src.web.app import create_app
from webclient import ensure_su, make_web_client


def _create_user(username: str, role: str = "user") -> None:
    AuthStore().create_user(
        username,
        "password123",
        role=role,
        must_change_password=False,
    )


def _client(username: str, role: str = "user"):
    _create_user(username, role)
    return make_web_client(username, "password123")


def _login(client: TestClient, username: str) -> None:
    """Switch the signed-in account on a shared application instance."""
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": "password123"},
    )
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]


def _blocking_export(monkeypatch) -> tuple[threading.Event, threading.Event]:
    """Replace the exporter with a function that waits for the test."""
    started = threading.Event()
    release = threading.Event()

    def fake_export(_store, **_kwargs):
        started.set()
        release.wait(10)
        return "blocked.xlsx"

    monkeypatch.setattr(
        "src.web.routes.batch.exporter.export_cards", fake_export
    )
    return started, release


def test_job_owner_and_admins_can_poll(isolated_config, monkeypatch) -> None:
    """Only the owner and administrators may read a job payload."""
    started, release = _blocking_export(monkeypatch)
    ensure_su()
    _create_user("alice")
    _create_user("bob")
    _create_user("admin1", role="admin")
    client = TestClient(create_app())
    _login(client, "alice")

    created = client.post("/api/batch/export")
    assert created.status_code == 200
    job_id = created.json()["job"]
    assert started.wait(5)

    own = client.get(f"/api/jobs/{job_id}")
    assert own.status_code == 200
    assert own.json()["owner"] == "alice"

    _login(client, "bob")
    assert client.get(f"/api/jobs/{job_id}").status_code == 404

    _login(client, "admin1")
    assert client.get(f"/api/jobs/{job_id}").status_code == 200

    release.set()


def test_second_batch_waits_for_the_running_one(
    isolated_config, monkeypatch
) -> None:
    """Reject a second batch or export while one is already running."""
    started, release = _blocking_export(monkeypatch)
    client = _client("alice")

    first = client.post("/api/batch/export")
    assert first.status_code == 200
    assert started.wait(5)

    for path in ("/api/batch/export", "/api/batch/extract"):
        blocked = client.post(path)
        assert blocked.status_code == 400
        assert blocked.json()["detail"] == messages.BATCH_RUNNING

    release.set()


def test_active_job_list_is_scoped_to_owner(
    isolated_config, monkeypatch
) -> None:
    """The taskbar only sees the current user's unfinished jobs."""
    started, release = _blocking_export(monkeypatch)
    ensure_su()
    _create_user("alice")
    _create_user("bob")
    client = TestClient(create_app())
    _login(client, "alice")

    created = client.post("/api/batch/export")
    assert created.status_code == 200
    job_id = created.json()["job"]
    assert started.wait(5)

    own = client.get("/api/jobs?active=1").json()["jobs"]
    assert [job["id"] for job in own] == [job_id]

    _login(client, "bob")
    assert client.get("/api/jobs?active=1").json()["jobs"] == []

    release.set()


def test_unknown_job_returns_404(isolated_config) -> None:
    """Unknown job IDs use the standard not-found payload."""
    client = make_web_client()

    response = client.get("/api/jobs/does-not-exist")

    assert response.status_code == 404
    assert response.json()["detail"] == messages.JOB_NOT_FOUND
