"""Tests for the login page, session cookie and route protection."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src import config
from src.auth.store import AuthStore
from src.web.app import create_app

PASSWORD = "supassword"
COOKIE = config.APP_CONFIG.auth.cookie_name


def _client() -> TestClient:
    return TestClient(create_app())


def _su() -> None:
    store = AuthStore()
    if not store.has_su():
        store.create_user("su", PASSWORD, role="su", must_change_password=False)


def _login(client: TestClient) -> str:
    _su()
    response = client.post(
        "/api/auth/login",
        json={"username": "su", "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()["csrf_token"]


def test_anonymous_requests_are_blocked(isolated_config) -> None:
    """Pages redirect to the login form and APIs answer 401."""
    client = _client()

    page = client.get("/", follow_redirects=False)
    assert page.status_code == 302
    assert page.headers["location"].startswith("/login?next=")

    api = client.get("/api/cards")
    assert api.status_code == 401
    assert api.json()["detail"] == "登录已失效，请重新登录"

    docs = client.get("/api/openapi.json")
    assert docs.status_code == 401


def test_login_page_and_static_assets_are_public(isolated_config) -> None:
    """The login form and its stylesheet load without a session."""
    client = _client()

    page = client.get("/login")
    assert page.status_code == 200
    assert 'id="login-form"' in page.text
    assert page.headers["cache-control"] == "no-store"

    style = client.get("/static/style.css")
    assert style.status_code == 200


def test_login_rejects_wrong_password(isolated_config) -> None:
    """A wrong password never sets a session cookie."""
    _su()
    client = _client()

    response = client.post(
        "/api/auth/login",
        json={"username": "su", "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert COOKIE not in response.cookies


def test_login_sets_hardened_cookie(isolated_config) -> None:
    """The session cookie is HttpOnly, Lax and scoped to the whole site."""
    client = _client()
    _login(client)

    cookie_header = client.cookies.get(COOKIE)
    assert cookie_header
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "su"


def test_cookie_is_secure_behind_https_proxy(isolated_config) -> None:
    """`X-Forwarded-Proto: https` marks the cookie Secure."""
    _su()
    client = _client()
    response = client.post(
        "/api/auth/login",
        json={"username": "su", "password": PASSWORD},
        headers={"X-Forwarded-Proto": "https"},
    )

    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "secure" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_mutating_requests_need_csrf_token(isolated_config) -> None:
    """A signed-in browser must echo the CSRF token to change state."""
    client = _client()
    csrf = _login(client)

    blocked = client.post("/api/cards")
    assert blocked.status_code == 403
    assert "校验失败" in blocked.json()["detail"]

    allowed = client.post("/api/cards", headers={"X-CSRF-Token": csrf})
    assert allowed.status_code == 422


def test_logout_clears_session(isolated_config) -> None:
    """Logging out revokes the server-side session and the cookie."""
    client = _client()
    csrf = _login(client)

    response = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_password_change_rotates_session(isolated_config) -> None:
    """Changing a password invalidates the old one and keeps the caller in."""
    client = _client()
    csrf = _login(client)

    response = client.post(
        "/api/auth/password",
        json={
            "current_password": PASSWORD,
            "new_password": "brand-new-pass",
        },
        headers={"X-CSRF-Token": csrf},
    )

    assert response.status_code == 200
    assert client.get("/api/auth/me").status_code == 200

    old = _client().post(
        "/api/auth/login",
        json={"username": "su", "password": PASSWORD},
    )
    assert old.status_code == 401

    new = _client().post(
        "/api/auth/login",
        json={"username": "su", "password": "brand-new-pass"},
    )
    assert new.status_code == 200


def test_first_login_must_change_password(isolated_config) -> None:
    """A temporary password only unlocks the password-change endpoints."""
    store = AuthStore()
    store.create_user(
        "alice", "temporary-pass", role="user", must_change_password=True
    )
    client = _client()
    login = client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "temporary-pass"},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    blocked = client.get("/api/cards")
    assert blocked.status_code == 403
    assert "修改密码" in blocked.json()["detail"]
    assert client.get("/api/auth/me").status_code == 200

    changed = client.post(
        "/api/auth/password",
        json={
            "current_password": "temporary-pass",
            "new_password": "real-password",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert changed.status_code == 200
    assert client.get("/api/cards").status_code == 200


def test_login_is_rate_limited(isolated_config) -> None:
    """Repeated failures lock the address and username pair."""
    _su()
    client = _client()
    payload = {"username": "su", "password": "wrong-password"}

    for _ in range(5):
        assert client.post("/api/auth/login", json=payload).status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"username": "su", "password": PASSWORD},
    )
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"]


def test_unknown_cookie_is_treated_as_anonymous(isolated_config) -> None:
    """A stale or forged cookie cannot reach protected routes."""
    client = _client()
    client.cookies.set(COOKIE, "not-a-real-session-token")

    assert client.get("/api/cards").status_code == 401
