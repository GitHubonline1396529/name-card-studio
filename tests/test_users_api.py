"""Tests for the user-management API and its permission matrix."""

from __future__ import annotations

from fastapi.testclient import TestClient

from src.auth import AuthNotFound
from src.auth.store import AuthStore
from src.web.app import create_app
from webclient import make_web_client

PASSWORD = "password123"


def _store() -> AuthStore:
    return AuthStore()


def _add(username: str, role: str = "user") -> int:
    store = _store()
    try:
        return store.get_user_by_username(username).id
    except AuthNotFound:
        return store.create_user(
            username, PASSWORD, role=role, must_change_password=False
        ).id


def _admin_client(username: str = "admin1"):
    _add(username, role="admin")
    return make_web_client(username, PASSWORD)


def _user_client(username: str = "bob"):
    _add(username, role="user")
    return make_web_client(username, PASSWORD)


def test_admin_lists_users(isolated_config) -> None:
    """An admin sees every account, including the protected su row."""
    client = _admin_client()
    response = client.get("/api/users")

    assert response.status_code == 200
    usernames = {user["username"] for user in response.json()["users"]}
    assert {"su", "admin1"} <= usernames


def test_normal_user_cannot_list_users(isolated_config) -> None:
    """User management is closed to normal accounts."""
    client = _user_client()

    response = client.get("/api/users")

    assert response.status_code == 403
    assert response.json()["detail"] == "没有权限执行这个操作"


def test_directory_requires_login_and_returns_minimal_fields(
    isolated_config,
) -> None:
    """Every signed-in account can read labels without sensitive fields."""
    anonymous = TestClient(create_app())
    assert anonymous.get("/api/users/directory").status_code == 401

    client = _user_client()
    response = client.get("/api/users/directory")

    assert response.status_code == 200
    users = {item["username"]: item for item in response.json()["users"]}
    assert users["su"]["label"] == "系统管理员"
    assert users["bob"]["label"] == "bob"
    assert set(users["bob"]) == {"username", "label", "is_active"}


def test_directory_reflects_display_name_changes(isolated_config) -> None:
    """Directory labels update and disabled accounts keep their history."""
    client = _user_client()
    admin = _admin_client()
    bob_id = _store().get_user_by_username("bob").id

    updated = admin.patch(f"/api/users/{bob_id}", json={"display_name": "鲍勃"})
    assert updated.status_code == 200

    users = {
        item["username"]: item
        for item in client.get("/api/users/directory").json()["users"]
    }
    assert users["bob"] == {
        "username": "bob",
        "label": "鲍勃",
        "is_active": True,
    }

    deleted = admin.delete(f"/api/users/{bob_id}")
    assert deleted.status_code == 200
    users = {
        item["username"]: item
        for item in admin.get("/api/users/directory").json()["users"]
    }
    assert users["bob"]["is_active"] is False
    assert users["bob"]["label"] == "鲍勃"


def test_admin_creates_normal_user_with_temp_password(
    isolated_config,
) -> None:
    """Creating a user returns a one-time password that must be changed."""
    client = _admin_client()

    response = client.post(
        "/api/users",
        json={"username": "carol", "display_name": "Carol"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["user"]["role"] == "user"
    assert payload["user"]["must_change_password"] is True
    assert len(payload["temporary_password"]) >= 8

    store = _store()
    created = store.authenticate("carol", payload["temporary_password"])
    assert created is not None
    assert created.must_change_password


def test_admin_cannot_create_admin(isolated_config) -> None:
    """Only su may appoint an administrator."""
    client = _admin_client()

    response = client.post(
        "/api/users", json={"username": "carol", "role": "admin"}
    )

    assert response.status_code == 403


def test_su_can_create_admin(isolated_config) -> None:
    """The su account may create another administrator."""
    client = make_web_client()

    response = client.post(
        "/api/users", json={"username": "carol", "role": "admin"}
    )

    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"


def test_only_su_changes_roles(isolated_config) -> None:
    """Role changes are restricted to su even for an admin caller."""
    user_id = _add("carol")
    admin = _admin_client()
    su = make_web_client()

    blocked = admin.post(f"/api/users/{user_id}/role", json={"role": "admin"})
    assert blocked.status_code == 403

    allowed = su.post(f"/api/users/{user_id}/role", json={"role": "admin"})
    assert allowed.status_code == 200
    assert allowed.json()["user"]["role"] == "admin"


def test_admin_cannot_manage_other_admins(isolated_config) -> None:
    """An administrator only manages normal users."""
    other_id = _add("admin2", role="admin")
    client = _admin_client()

    for response in (
        client.patch(f"/api/users/{other_id}", json={"is_active": False}),
        client.delete(f"/api/users/{other_id}"),
        client.post(f"/api/users/{other_id}/reset-password"),
        client.post(f"/api/users/{other_id}/role", json={"role": "user"}),
    ):
        assert response.status_code == 403


def test_su_is_protected(isolated_config) -> None:
    """Even su cannot disable, delete or demote the su account."""
    client = make_web_client()
    su = _store().get_user_by_username("su")

    assert (
        client.patch(
            f"/api/users/{su.id}", json={"is_active": False}
        ).status_code
        == 403
    )
    assert client.delete(f"/api/users/{su.id}").status_code == 403
    assert (
        client.post(
            f"/api/users/{su.id}/role", json={"role": "user"}
        ).status_code
        == 403
    )


def test_disable_revokes_sessions(isolated_config) -> None:
    """Disabling an account logs it out immediately."""
    user_id = _add("bob")
    bob = _user_client()
    admin = _admin_client()

    response = admin.patch(f"/api/users/{user_id}", json={"is_active": False})

    assert response.status_code == 200
    assert bob.get("/api/auth/me").status_code == 401
    assert (
        bob.post(
            "/api/auth/login",
            json={"username": "bob", "password": PASSWORD},
        ).status_code
        == 403
    )


def test_reset_password_revokes_sessions(isolated_config) -> None:
    """Resetting a password invalidates the old password and sessions."""
    user_id = _add("bob")
    bob = _user_client()
    admin = _admin_client()

    response = admin.post(f"/api/users/{user_id}/reset-password")

    assert response.status_code == 200
    temporary = response.json()["temporary_password"]
    assert bob.get("/api/auth/me").status_code == 401

    login = bob.post(
        "/api/auth/login",
        json={"username": "bob", "password": temporary},
    )
    assert login.status_code == 200
    assert login.json()["user"]["must_change_password"] is True


def test_soft_delete_keeps_username_reserved(isolated_config) -> None:
    """Deleting disables the row and the login name cannot be reused."""
    user_id = _add("bob")
    client = _admin_client()

    response = client.delete(f"/api/users/{user_id}")

    assert response.status_code == 200
    assert response.json()["user"]["is_active"] is False
    assert "已停用" in response.json()["detail"]

    again = client.post("/api/users", json={"username": "bob"})
    assert again.status_code == 400
    assert "已存在" in again.json()["detail"]


def test_update_display_name_and_validation(isolated_config) -> None:
    """Display names are editable while malformed patches are rejected."""
    user_id = _add("bob")
    client = _admin_client()

    response = client.patch(
        f"/api/users/{user_id}", json={"display_name": "鲍勃"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["display_name"] == "鲍勃"
    assert response.json()["user"]["label"] == "鲍勃"

    unknown = client.patch(f"/api/users/{user_id}", json={"role": "user"})
    assert unknown.status_code == 400

    wrong_type = client.patch(
        f"/api/users/{user_id}", json={"is_active": "false"}
    )
    assert wrong_type.status_code == 400

    empty = client.patch(f"/api/users/{user_id}", json={})
    assert empty.status_code == 400


def test_missing_user_returns_404(isolated_config) -> None:
    """Unknown identifiers map to 404 instead of a server error."""
    client = _admin_client()

    response = client.patch("/api/users/9999", json={"is_active": False})

    assert response.status_code == 404
