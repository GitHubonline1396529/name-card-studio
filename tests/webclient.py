"""Helpers that build an authenticated client for web tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.auth.store import AuthStore
from src.web.app import create_app

DEFAULT_PASSWORD = "supassword"
DEFAULT_USERNAME = "su"


def ensure_su(
    username: str = DEFAULT_USERNAME, password: str = DEFAULT_PASSWORD
) -> AuthStore:
    """Create the `su` account when the isolated database is still empty."""
    store = AuthStore()
    if not store.has_su():
        store.create_user(
            username,
            password,
            role="su",
            must_change_password=False,
        )
    return store


def make_web_client(
    username: str = DEFAULT_USERNAME, password: str = DEFAULT_PASSWORD
) -> TestClient:
    """Return a TestClient that is already signed in and CSRF-ready."""
    ensure_su()
    client = TestClient(create_app())
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return client
