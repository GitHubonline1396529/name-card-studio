"""Tests for the cooperating-salesperson field and its permissions."""

from __future__ import annotations

from src.auth.store import AuthStore
from src.storage.card_store import CardStore
from webclient import make_web_client

PASSWORD = "password123"


def _create_user(store: AuthStore, username: str, **kwargs) -> None:
    """Create an active test account without forcing a password change."""
    store.create_user(
        username,
        PASSWORD,
        must_change_password=False,
        **kwargs,
    )


def test_create_card_starts_unassigned(
    card_store: CardStore, image_bytes: bytes
):
    """A new card has no cooperating salesperson."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    assert meta["cooperator"] == ""
    assert card_store.public(meta)["cooperator"] == ""


def test_set_cooperator_persists_and_clears(
    card_store: CardStore, image_bytes: bytes
):
    """The store writes a login name and can clear it again."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    card_store.set_cooperator(meta["id"], "alice")
    assert card_store.get(meta["id"])["cooperator"] == "alice"

    card_store.set_cooperator(meta["id"], "")
    assert card_store.get(meta["id"])["cooperator"] == ""


def test_uploader_can_assign_self_and_others(
    card_store: CardStore, image_bytes: bytes
):
    """An uploader may assign any active account, including themselves."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    store = AuthStore()
    _create_user(store, "alice")
    _create_user(store, "bob")
    alice = make_web_client("alice", PASSWORD)

    mine = alice.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "alice"}
    )
    assert mine.status_code == 200
    assert mine.json()["card"]["cooperator"] == "alice"
    assert mine.json()["card"]["cooperator_label"] == "alice"

    other = alice.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "bob"}
    )
    assert other.status_code == 200
    assert other.json()["card"]["cooperator"] == "bob"
    assert card_store.get(meta["id"])["cooperator"] == "bob"

    back_to_self = alice.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "alice"}
    )
    assert back_to_self.status_code == 200
    assert back_to_self.json()["card"]["cooperator"] == "alice"

    cleared = alice.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": ""}
    )
    assert cleared.status_code == 200
    assert cleared.json()["card"]["cooperator"] == ""
    assert card_store.get(meta["id"])["cooperator"] == ""


def test_normal_user_cannot_modify_card_uploaded_by_other(
    card_store: CardStore, image_bytes: bytes
):
    """A normal user who did not upload the card cannot change its owner."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    store = AuthStore()
    _create_user(store, "alice")
    _create_user(store, "bob")
    bob = make_web_client("bob", PASSWORD)

    claim = bob.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "bob"}
    )
    unknown = bob.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "nobody"}
    )
    assert claim.status_code == 403
    assert unknown.status_code == 403
    assert card_store.get(meta["id"])["cooperator"] == ""

    card_store.set_cooperator(meta["id"], "bob")
    clear_self = bob.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": ""}
    )
    assign_alice = bob.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "alice"}
    )

    assert clear_self.status_code == 403
    assert assign_alice.status_code == 403
    assert card_store.get(meta["id"])["cooperator"] == "bob"


def test_admin_and_su_can_assign_any_active_user(
    card_store: CardStore, image_bytes: bytes
):
    """Administrators can pick any active account and clear the value."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    store = AuthStore()
    _create_user(store, "alice")
    _create_user(store, "bob", display_name="Bob Lee")
    _create_user(store, "carol")
    _create_user(store, "admin1", role="admin")
    admin = make_web_client("admin1", PASSWORD)

    assigned = admin.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "BOB"}
    )

    assert assigned.status_code == 200
    card = assigned.json()["card"]
    assert card["cooperator"] == "bob"
    assert card["cooperator_label"] == "Bob Lee"

    changed = admin.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "carol"}
    )
    assert changed.status_code == 200
    assert changed.json()["card"]["cooperator"] == "carol"

    cleared = admin.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": ""}
    )
    assert cleared.status_code == 200
    assert cleared.json()["card"]["cooperator"] == ""

    su = make_web_client()
    su_assigned = su.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "bob"}
    )
    assert su_assigned.status_code == 200
    assert su_assigned.json()["card"]["cooperator"] == "bob"


def test_assignment_rejects_unknown_and_inactive_users(
    card_store: CardStore, image_bytes: bytes
):
    """Unknown or disabled accounts cannot become cooperating salespeople."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    store = AuthStore()
    _create_user(store, "bob")
    _create_user(store, "admin1", role="admin")
    admin = make_web_client("admin1", PASSWORD)

    unknown = admin.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "nobody"}
    )
    bob = store.get_user_by_username("bob")
    store.set_active(bob.id, False)
    inactive = admin.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": "bob"}
    )

    assert unknown.status_code == 400
    assert inactive.status_code == 400
    assert card_store.get(meta["id"])["cooperator"] == ""


def test_assignment_requires_a_string_username(
    card_store: CardStore, image_bytes: bytes
):
    """Missing or non-string usernames are rejected before any write."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    client = make_web_client()

    missing = client.patch(f"/api/cards/{meta['id']}/cooperator", json={})
    wrong_type = client.patch(
        f"/api/cards/{meta['id']}/cooperator", json={"username": 123}
    )

    assert missing.status_code == 400
    assert wrong_type.status_code == 400
    assert card_store.get(meta["id"])["cooperator"] == ""


def test_cooperator_appears_in_list_and_detail_and_can_delete(
    card_store: CardStore, image_bytes: bytes, second_image_bytes: bytes
):
    """The payload exposes the assignment and grants the delete permission."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png"), (second_image_bytes, "back.png")],
        created_by="alice",
    )
    store = AuthStore()
    _create_user(store, "alice")
    _create_user(store, "bob")
    card_store.set_cooperator(meta["id"], "bob")
    bob = make_web_client("bob", PASSWORD)

    listed = bob.get("/api/cards").json()["cards"][0]
    detail = bob.get(f"/api/cards/{meta['id']}").json()

    assert listed["cooperator"] == "bob"
    assert listed["cooperator_label"] == "bob"
    assert listed["can_delete"] is True
    assert detail["cooperator"] == "bob"

    image = meta["images"][0]["sha256"]
    assert (
        bob.delete(f"/api/cards/{meta['id']}/images/{image}").status_code == 200
    )
    assert bob.delete(f"/api/cards/{meta['id']}").status_code == 200


def test_assignable_users_are_scoped_by_card_and_role(
    card_store: CardStore, image_bytes: bytes
):
    """Uploaders and managers see active users; other users cannot list them."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    store = AuthStore()
    _create_user(store, "alice")
    _create_user(store, "bob")
    _create_user(store, "admin1", role="admin")
    alice = make_web_client("alice", PASSWORD)
    bob = make_web_client("bob", PASSWORD)
    admin = make_web_client("admin1", PASSWORD)

    own = alice.get("/api/users/assignable")
    assert own.status_code == 200
    assert [user["username"] for user in own.json()["users"]] == ["alice"]

    scoped = alice.get("/api/users/assignable", params={"card_id": meta["id"]})
    assert scoped.status_code == 200
    usernames = {user["username"] for user in scoped.json()["users"]}
    assert {"alice", "bob", "admin1", "su"} <= usernames
    assert alice.get("/api/users").status_code == 403

    forbidden = bob.get("/api/users/assignable", params={"card_id": meta["id"]})
    assert forbidden.status_code == 403

    everyone = admin.get(
        "/api/users/assignable", params={"card_id": meta["id"]}
    )
    assert everyone.status_code == 200
    usernames = {user["username"] for user in everyone.json()["users"]}
    assert {"alice", "bob", "admin1", "su"} <= usernames

    bob_user = store.get_user_by_username("bob")
    store.set_active(bob_user.id, False)
    active = admin.get(
        "/api/users/assignable", params={"card_id": meta["id"]}
    ).json()["users"]

    assert "bob" not in {user["username"] for user in active}
