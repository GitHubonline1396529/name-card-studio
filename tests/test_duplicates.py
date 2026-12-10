"""Tests for the dynamic duplicate graph and deletion ownership rules."""

from __future__ import annotations

from src.core import duplicates, ownership


def _card(cid: str, created_at: str, **entry: str) -> dict:
    return {
        "id": cid,
        "created_at": created_at,
        "created_by": "alice",
        "entries": [{"name": "", "company": "", "mobile": "", **entry}],
    }


def test_unique_cards_have_no_duplicates() -> None:
    """Cards without a shared key are never marked."""
    cards = [
        _card("a", "2026-01-01", mobile="13800138000"),
        _card("b", "2026-01-02", mobile="13900139000"),
    ]

    assert duplicates.duplicate_index(cards) == {}


def test_later_card_points_at_the_earliest_canonical() -> None:
    """The oldest card owns the key and later cards link to it."""
    cards = [
        _card("b", "2026-01-02", mobile="13800138000"),
        _card("a", "2026-01-01", mobile="13800138000"),
    ]

    index = duplicates.duplicate_index(cards)

    assert index["b"] == {"is_duplicate": True, "duplicate_of": "a"}
    assert "a" not in index


def test_tie_on_created_at_uses_the_card_id() -> None:
    """Identical timestamps fall back to the lexicographic card ID."""
    cards = [
        _card("b", "2026-01-01", email="a@example.com"),
        _card("a", "2026-01-01", email="a@example.com"),
    ]

    index = duplicates.duplicate_index(cards)

    assert index["b"]["duplicate_of"] == "a"
    assert "a" not in index


def test_canonical_on_any_key_is_protected() -> None:
    """A card may be a duplicate on one key but stay canonical on another."""
    cards = [
        _card("a", "2026-01-01", email="team@example.com"),
        _card(
            "b", "2026-01-02", email="team@example.com", mobile="13800138000"
        ),
        _card("c", "2026-01-03", mobile="13800138000"),
    ]

    index = duplicates.duplicate_index(cards)

    assert "b" not in index
    assert index["c"] == {"is_duplicate": True, "duplicate_of": "b"}


def test_deleting_the_canonical_promotes_the_next_card() -> None:
    """The graph is recomputed, so no dangling duplicate_of remains."""
    cards = [
        _card("a", "2026-01-01", mobile="13800138000"),
        _card("b", "2026-01-02", mobile="13800138000"),
        _card("c", "2026-01-03", mobile="13800138000"),
    ]
    assert len(duplicates.duplicate_index(cards)) == 2

    remaining = [card for card in cards if card["id"] != "a"]
    index = duplicates.duplicate_index(remaining)

    assert "b" not in index
    assert index["c"]["duplicate_of"] == "b"


def test_name_and_company_build_one_key() -> None:
    """A name is only a key together with the company."""
    cards = [
        _card("a", "2026-01-01", name="张三"),
        _card("b", "2026-01-02", name="张三"),
    ]
    assert duplicates.duplicate_index(cards) == {}

    cards[0]["entries"][0]["company"] = "示例"
    cards[1]["entries"][0]["company"] = "示例"
    assert duplicates.duplicate_index(cards)["b"]["duplicate_of"] == "a"


def test_can_delete_matrix() -> None:
    """Owners, cooperators, admins and duplicate cards pass."""
    meta = {"id": "a", "created_by": "alice"}
    assigned = {**meta, "cooperator": "bob"}

    assert ownership.can_delete(meta, "alice", "user")
    assert ownership.can_delete(assigned, "bob", "user")
    assert ownership.can_delete(meta, "bob", "admin")
    assert ownership.can_delete(meta, "su", "su")
    assert ownership.can_delete(meta, "bob", "user", is_duplicate=True)
    assert not ownership.can_delete(meta, "bob", "user")
    assert not ownership.can_delete(assigned, "carol", "user")
    assert not ownership.can_delete({"id": "a"}, "", "user")


def test_can_assign_cooperator_matrix() -> None:
    """Uploaders and managers may change assignments; others may not."""
    owned = {"id": "a", "created_by": "alice"}
    foreign = {"id": "a", "created_by": "bob"}

    assert ownership.can_assign_cooperator(owned, "alice", "user")
    assert ownership.can_assign_cooperator(owned, "alice", "admin")
    assert ownership.can_assign_cooperator(foreign, "alice", "admin")
    assert ownership.can_assign_cooperator(foreign, "su", "su")
    assert not ownership.can_assign_cooperator(foreign, "alice", "user")
    assert not ownership.can_assign_cooperator(owned, "bob", "user")
    assert not ownership.can_assign_cooperator({"id": "a"}, "alice", "user")
