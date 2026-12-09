"""Tests for the cooperator field migration script."""

from __future__ import annotations

import json

from scripts import migrate_cooperator as migrate

from src import config
from src.storage.card_store import CardStore


def _legacy_card(card_store: CardStore, image_bytes: bytes) -> str:
    """Create a card and remove the cooperator field from disk."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    path = card_store.card_dir(meta["id"]) / "meta.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy.pop(config.COOPERATOR_FIELD, None)
    path.write_text(
        json.dumps(legacy, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meta["id"]


def test_plan_adds_empty_field() -> None:
    """A missing field is planned as unassigned."""
    assert migrate.plan({"id": "a"}) == {config.COOPERATOR_FIELD: ""}


def test_plan_preserves_existing_assignments() -> None:
    """Existing string values, including empty, are left alone."""
    assert migrate.plan({"cooperator": ""}) == {}
    assert migrate.plan({"cooperator": "alice"}) == {}


def test_plan_normalizes_malformed_values() -> None:
    """Non-string values become unassigned instead of leaking through."""
    assert migrate.plan({"cooperator": None}) == {config.COOPERATOR_FIELD: ""}
    assert migrate.plan({"cooperator": 123}) == {config.COOPERATOR_FIELD: ""}


def test_dry_run_does_not_write(isolated_config, image_bytes: bytes) -> None:
    """A dry run reports the work and leaves every file untouched."""
    card_store = CardStore()
    card_id = _legacy_card(card_store, image_bytes)
    path = card_store.card_dir(card_id) / "meta.json"
    before = path.read_text(encoding="utf-8")

    assert migrate.run(dry_run=True, backup=False) == 0

    after = path.read_text(encoding="utf-8")
    assert after == before


def test_migration_is_idempotent(isolated_config, image_bytes: bytes) -> None:
    """A second real run finds nothing left to change."""
    card_store = CardStore()
    card_id = _legacy_card(card_store, image_bytes)

    assert migrate.run(dry_run=False, backup=False) == 0
    meta = card_store.get(card_id)
    assert meta[config.COOPERATOR_FIELD] == ""
    assert meta["schema_version"] == 2
    assert migrate.plan(meta) == {}

    assert migrate.run(dry_run=False, backup=False) == 0
    assert card_store.get(card_id)[config.COOPERATOR_FIELD] == ""


def test_existing_assignment_is_preserved(
    isolated_config, image_bytes: bytes
) -> None:
    """A legacy card with a real assignment is not overwritten."""
    card_store = CardStore()
    card_id = _legacy_card(card_store, image_bytes)
    path = card_store.card_dir(card_id) / "meta.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy[config.COOPERATOR_FIELD] = "alice"
    path.write_text(
        json.dumps(legacy, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    assert migrate.run(dry_run=False, backup=False) == 0

    stored = card_store.get(card_id)
    assert stored[config.COOPERATOR_FIELD] == "alice"
    assert migrate.plan(stored) == {}


def test_backup_copies_cards_and_index(
    isolated_config, image_bytes: bytes
) -> None:
    """A real run with backups leaves a restorable copy of the library."""
    card_store = CardStore()
    _legacy_card(card_store, image_bytes)

    assert migrate.run(dry_run=False, backup=True) == 0

    backups = list(card_store.cards_dir.parent.glob("backups/cooperator-*"))
    assert backups
    backup = backups[0]
    assert list((backup / "cards").glob("*/meta.json"))
    assert (backup / "index.json").exists()
