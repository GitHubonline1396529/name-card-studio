"""Tests for card creation, image limits, trash moves and public payloads."""

from __future__ import annotations

import json

import pytest

from src.core.errors import CardError, CardNotFound, TooManyImages
from src.core.status import STATUS_COLLECTING, STATUS_OCR_PENDING
from src.storage.card_store import CardStore


def test_create_card_with_one_image_collects_second_side(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Create a collecting card when only one side is uploaded."""
    meta, created = card_store.create_card([(image_bytes, "front.png")])

    assert created
    assert meta["status"] == STATUS_COLLECTING
    assert len(meta["images"]) == 1
    assert meta["id"] == meta["images"][0]["sha256"]


def test_create_card_with_two_images_starts_ocr(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
) -> None:
    """Queue OCR as soon as both sides are present."""
    meta, created = card_store.create_card(
        [(image_bytes, "front.png"), (second_image_bytes, "back.png")]
    )

    assert created
    assert meta["status"] == STATUS_OCR_PENDING
    assert len(meta["images"]) == 2


def test_create_card_reuses_existing_image(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Return the existing card instead of duplicating a known image."""
    first, created = card_store.create_card([(image_bytes, "front.png")])
    second, created_again = card_store.create_card([(image_bytes, "copy.png")])

    assert created
    assert not created_again
    assert second["id"] == first["id"]
    assert len(second["images"]) == 1


def test_add_upload_rejects_third_image(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
    third_image_bytes: bytes,
) -> None:
    """Reject a third image once the card holds two."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    card_store.add_upload(meta["id"], second_image_bytes, "back.png")

    with pytest.raises(TooManyImages):
        card_store.add_upload(meta["id"], third_image_bytes, "third.png")


def test_add_upload_marks_existing_result_stale(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
) -> None:
    """Flag a card for another LLM pass after a new image arrives."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    meta["entries"] = [{"entry_index": 1, "name": "张伟"}]
    card_store.save(meta)

    updated = card_store.add_upload(meta["id"], second_image_bytes, "back.png")

    assert updated["status"] == "stale"


def test_remove_image_moves_files_to_trash(
    isolated_config,
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
) -> None:
    """Move removed image files and their record into the trash group."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png"), (second_image_bytes, "back.png")]
    )
    first_sha = meta["images"][0]["sha256"]

    updated = card_store.remove_image(meta["id"], first_sha)

    assert len(updated["images"]) == 1
    assert card_store.image_owner(first_sha) is None
    trash_entries = list(isolated_config.TRASH_DIR.iterdir())
    assert trash_entries
    assert (trash_entries[0] / "removed.json").exists()


def test_remove_last_image_is_rejected(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Refuse to delete the only image of a card."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    with pytest.raises(CardError, match="只剩一张"):
        card_store.remove_image(meta["id"], meta["images"][0]["sha256"])


def test_index_rebuilds_from_meta_files(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Rebuild a deleted image index from the card metadata."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    card_store.index_path.unlink()

    rebuilt = CardStore()

    assert rebuilt.image_owner(meta["images"][0]["sha256"]) == meta["id"]


def test_public_view_has_stable_shape(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Expose the documented fields and image URLs in list payloads."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    public = card_store.public(meta)

    assert public["id"] == meta["id"]
    assert public["status"] == STATUS_COLLECTING
    assert public["status_label"] == "未识别"
    assert public["image_count"] == 1
    assert public["wechat_contact"] == "未标记"
    assert public["nature"] == "未标记"
    assert public["images"][0]["thumb_url"].endswith(
        f"/thumb/{meta['images'][0]['sha256']}"
    )
    assert public["entries"] == []
    assert public["created_by"] == "su"
    assert public["reviewer"] == ""
    assert public["my_wechat_contact"] == "未标记"
    assert public["wechat_mark_summary"] == {
        "已加": [],
        "待通过": [],
        "已拒绝": [],
        "未加": [],
    }


def test_public_view_defaults_missing_relationship_fields(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Read old cards without relationship fields as unmarked."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    meta.pop("wechat_contact")
    meta.pop("nature")

    public = card_store.public(meta)

    assert public["wechat_contact"] == "未标记"
    assert public["nature"] == "未标记"


def test_update_relationship_persists_card_fields(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Store manual relationship fields in the card metadata."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    card_store.update_relationship(
        meta["id"],
        {"wechat_contact": "已加", "nature": "潜在客户"},
    )

    stored = card_store.get(meta["id"])
    assert stored["wechat_contact"] == "已加"
    assert stored["nature"] == "潜在客户"
    public = card_store.public(stored)
    assert public["wechat_contact"] == "已加"
    assert public["nature"] == "潜在客户"


def test_update_relationship_accepts_new_wechat_statuses(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Accept the pending and rejected WeChat contact statuses."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    for value in ("待通过", "已拒绝"):
        card_store.update_relationship(meta["id"], {"wechat_contact": value})
        assert card_store.get(meta["id"])["wechat_contact"] == value


def test_update_relationship_rejects_unknown_value(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Keep the old value when a relationship update is invalid."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    with pytest.raises(CardError):
        card_store.update_relationship(meta["id"], {"nature": "随便写"})

    assert card_store.get(meta["id"])["nature"] == "未标记"


def test_create_card_records_the_uploader(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Store the creator passed by the web layer and keep it on refill."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )

    assert meta["schema_version"] == 2
    assert meta["created_by"] == "alice"
    assert meta["wechat_marks"] == {}
    assert meta["reviewer"] == ""


def test_set_wechat_mark_updates_only_the_viewer(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """The stored mark lives under the username while the old field stays."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    card_store.set_wechat_mark(meta["id"], "alice", "已加")

    stored = card_store.get(meta["id"])
    assert stored["wechat_marks"]["alice"]["status"] == "已加"
    assert stored["wechat_contact"] == "未标记"
    assert card_store.public(stored, viewer="alice")["wechat_contact"] == "已加"
    assert card_store.public(stored, viewer="bob")["wechat_contact"] == "未标记"


def test_set_nature_rejects_unknown_values(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Keep the current nature when the requested value is not allowed."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    with pytest.raises(CardError):
        card_store.set_nature(meta["id"], "随便写")

    assert card_store.get(meta["id"])["nature"] == "未标记"


def _seed_entry(card_store: CardStore, meta: dict, **values: object) -> dict:
    entry = {
        "entry_index": 1,
        "name": "张伟",
        "company": "上海斗鹰国际物流有限公司",
        "mobile": "13800138000",
        "confidence": 0.61,
        "needs_review": True,
        "review_reasons": ["手机号置信度偏低"],
    }
    entry.update(values)
    meta["entries"] = [entry]
    meta["status"] = "done"
    card_store.save(meta)
    return entry


def test_set_reviewed_hides_reasons_from_public_payload(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Hide review reasons after the card is marked as reviewed."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)

    card_store.set_reviewed(meta["id"], True)

    public = card_store.public(card_store.get(meta["id"]), detail=True)
    assert public["reviewed"] is True
    assert public["reviewed_at"]
    assert public["needs_review"] is False
    assert public["review_reasons"] == []
    assert public["entries"][0]["needs_review"] is False
    assert public["entries"][0]["review_reasons"] == []


def test_set_reviewed_false_restores_reasons(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Bring the original reasons back after switching to unreviewed."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)
    card_store.set_reviewed(meta["id"], True)

    card_store.set_reviewed(meta["id"], False)

    public = card_store.public(card_store.get(meta["id"]), detail=True)
    assert public["reviewed"] is False
    assert public["reviewed_at"] == ""
    assert public["needs_review"] is True
    assert public["review_reasons"] == ["手机号置信度偏低"]


def test_set_reviewed_records_and_clears_reviewer(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Keep the latest reviewer and drop it when review is undone."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)

    reviewed = card_store.set_reviewed(meta["id"], True, reviewer="alice")
    assert reviewed["reviewer"] == "alice"
    assert card_store.public(reviewed)["reviewer"] == "alice"

    unreviewed = card_store.set_reviewed(meta["id"], False)
    assert unreviewed["reviewer"] == ""


def test_set_reviewed_normalizes_stale_status(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Mark a stale card as done when the user confirms its fields."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)
    meta = card_store.get(meta["id"])
    meta["status"] = "stale"
    meta["errors"] = ["旧错误"]
    card_store.save(meta)

    updated = card_store.set_reviewed(meta["id"], True)

    assert updated["status"] == "done"
    assert updated["errors"] == []


def test_set_reviewed_requires_entries(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Reject reviewing a card that has no extracted fields."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    with pytest.raises(CardError, match="识别字段"):
        card_store.set_reviewed(meta["id"], True)


def test_update_fields_persists_values_and_label(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Write edited fields back while keeping internal entry keys."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)

    updated = card_store.update_fields(
        meta["id"],
        [{"name": "李娜", "company": "新公司", "mobile": "13900139000"}],
    )

    entry = updated["entries"][0]
    assert entry["name"] == "李娜"
    assert entry["company"] == "新公司"
    assert entry["mobile"] == "13900139000"
    assert entry["confidence"] == 0.61
    assert entry["needs_review"] is True
    assert entry["review_reasons"] == ["手机号置信度偏低"]
    assert updated["label"] == "李娜 · 新公司"


def test_update_fields_rejects_unknown_field(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Reject fields outside the exported field list."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)

    with pytest.raises(CardError, match="不支持的字段"):
        card_store.update_fields(meta["id"], [{"unknown": "x"}])


def test_update_fields_rejects_reviewed_card(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Refuse field edits once the card is reviewed."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)
    card_store.set_reviewed(meta["id"], True)

    with pytest.raises(CardError, match="已复核"):
        card_store.update_fields(meta["id"], [{"name": "李娜"}])


def test_add_upload_clears_reviewed_state(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
) -> None:
    """Return a reviewed card to unreviewed when its images change."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _seed_entry(card_store, meta)
    card_store.set_reviewed(meta["id"], True)

    updated = card_store.add_upload(meta["id"], second_image_bytes, "back.png")

    assert updated["reviewed"] is False
    assert updated["reviewed_at"] == ""
    assert updated["status"] == "stale"


def test_public_list_entries_expose_data_view_fields(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Include the fields the data-view list needs in the light payload."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    meta["entries"] = [
        {
            "entry_index": 1,
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
            "main_business": "国际物流与货运代理",
            "mobile": "13800138000",
            "wechat": "zhangwei_tech",
            "qr_wx": "https://u.wechat.com/abc",
        }
    ]

    public = card_store.public(meta)

    assert public["entries"] == [
        {
            "entry_index": 1,
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
            "main_business": "国际物流与货运代理",
            "mobile": "13800138000",
            "wechat": "zhangwei_tech",
            "has_qr": True,
        }
    ]


def test_public_detail_strips_legacy_qr_prefix(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Strip legacy prefixes from QR links in detail payloads."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    meta["entries"] = [
        {
            "entry_index": 1,
            "name": "张伟",
            "qr_wx": "个人微信 https://u.wechat.com/abc",
        }
    ]

    detail = card_store.public(meta, detail=True)

    assert detail["entries"][0]["qr_wx"] == "https://u.wechat.com/abc"


def test_delete_card_moves_directory_to_trash(
    isolated_config,
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Move the whole card directory into the trash instead of deleting."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    card_dir = card_store.card_dir(meta["id"])

    card_store.delete_card(meta["id"])

    assert not card_dir.exists()
    assert any(
        path.name.startswith(meta["id"])
        for path in isolated_config.TRASH_DIR.iterdir()
    )


def test_get_missing_card_raises(
    card_store: CardStore,
) -> None:
    """Raise `CardNotFound` for an unknown but well-formed card ID."""
    with pytest.raises(CardNotFound):
        card_store.get("0" * 64)


def test_meta_json_is_readable_utf8(
    card_store: CardStore,
    image_bytes: bytes,
) -> None:
    """Write `meta.json` as UTF-8 JSON that can be read back."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    path = card_store.card_dir(meta["id"]) / "meta.json"

    data = json.loads(path.read_text(encoding="utf-8"))

    assert data["id"] == meta["id"]
