"""Tests for the schema version 2 card migration script."""

from __future__ import annotations

import json

from scripts import migrate_multiuser as migrate

from src.storage.card_store import CardStore


def _legacy_card(card_store: CardStore, image_bytes: bytes) -> str:
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    path = card_store.card_dir(meta["id"]) / "meta.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy.pop("schema_version", None)
    legacy.pop("created_by", None)
    legacy.pop("wechat_marks", None)
    legacy.pop("reviewer", None)
    legacy["reviewed"] = True
    legacy["reviewed_at"] = "2026-11-18T13:41:57+08:00"
    legacy["wechat_contact"] = "已加"
    path.write_text(
        json.dumps(legacy, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return meta["id"]


def test_plan_fills_v2_fields(isolated_config, image_bytes: bytes) -> None:
    """The plan adds the schema marker, owner, reviewer and legacy mark."""
    card_store = CardStore()
    card_id = _legacy_card(card_store, image_bytes)
    meta = card_store.get(card_id)

    changes = migrate.plan(meta)

    assert changes["schema_version"] == 2
    assert changes["created_by"] == "su"
    assert changes["reviewer"] == "su"
    assert changes["wechat_marks"]["su"]["status"] == "已加"
    assert changes["wechat_marks"]["su"]["updated_at"]


def test_dry_run_does_not_write(isolated_config, image_bytes: bytes) -> None:
    """A dry run reports the work and leaves every file untouched."""
    card_store = CardStore()
    card_id = _legacy_card(card_store, image_bytes)
    before = (card_store.card_dir(card_id) / "meta.json").read_text(
        encoding="utf-8"
    )

    assert migrate.run(dry_run=True, backup=False) == 0

    after = (card_store.card_dir(card_id) / "meta.json").read_text(
        encoding="utf-8"
    )
    assert after == before


def test_migration_is_idempotent(isolated_config, image_bytes: bytes) -> None:
    """A second real run finds nothing left to change."""
    card_store = CardStore()
    card_id = _legacy_card(card_store, image_bytes)

    assert migrate.run(dry_run=False, backup=False) == 0
    meta = card_store.get(card_id)
    assert meta["schema_version"] == 2
    assert meta["created_by"] == "su"
    assert meta["reviewer"] == "su"
    assert meta["wechat_marks"]["su"]["status"] == "已加"
    assert meta["wechat_contact"] == "已加"

    assert migrate.plan(meta) == {}

    assert migrate.run(dry_run=False, backup=False) == 0
    assert card_store.get(card_id)["wechat_marks"]["su"]["status"] == "已加"


def test_unreviewed_card_gets_empty_reviewer(
    isolated_config, image_bytes: bytes
) -> None:
    """An unreviewed legacy card keeps an empty reviewer."""
    card_store = CardStore()
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    path = card_store.card_dir(meta["id"]) / "meta.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy.pop("reviewer", None)
    legacy["reviewed"] = False
    path.write_text(
        json.dumps(legacy, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    changes = migrate.plan(legacy)

    assert changes["reviewer"] == ""


def test_backup_copies_cards_and_index(
    isolated_config, image_bytes: bytes
) -> None:
    """A real run with backups leaves a restorable copy of the library."""
    card_store = CardStore()
    _legacy_card(card_store, image_bytes)

    assert migrate.run(dry_run=False, backup=True) == 0

    backups = list(card_store.cards_dir.parent.glob("backups/multiuser-*"))
    assert backups
    backup = backups[0]
    assert list((backup / "cards").glob("*/meta.json"))
