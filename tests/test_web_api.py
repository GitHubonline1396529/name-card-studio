"""Tests for the data-view HTTP payloads and QR image route."""

from __future__ import annotations

import io
import time

import numpy as np
from PIL import Image

from src.auth.store import AuthStore
from src.pipeline import qr
from src.services.card_service import CardService
from src.storage.card_store import CardStore
from webclient import make_web_client

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
WECHAT_LINK = "https://u.wechat.com/EJ3kL9mNpQ2rS8tUvWxY"


def _seed_card(card_store: CardStore, image_bytes: bytes) -> tuple[str, dict]:
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    meta["entries"] = [
        {
            "entry_index": 1,
            "name": "张三",
            "company": "上海示例国际物流有限公司",
            "main_business": "国际物流与货运代理",
            "mobile": "13800138000",
            "wechat": "zhangsan_tech",
            "qr_wx": WECHAT_LINK,
        }
    ]
    card_store.save(meta)
    return meta["id"], meta


def _make_client():
    return make_web_client()


def test_index_and_view_modules_are_served(isolated_config) -> None:
    """Serve the SPA shell and both frontend modules."""
    client = _make_client()

    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/data-view.js").status_code == 200


def test_static_assets_require_revalidation(isolated_config) -> None:
    """Keep the ETag but force a revalidation so phones update."""
    client = _make_client()

    response = client.get("/static/boot-errors.js")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


def test_pages_use_versioned_static_assets(isolated_config) -> None:
    """Pages load assets from a build-scoped prefix with a long cache."""
    from src.web import assets

    client = _make_client()
    build = assets.build_id()

    page = client.get("/")
    assert f"/static/{build}/app.js" in page.text

    from fastapi.testclient import TestClient

    from src.web.app import create_app

    anonymous = TestClient(create_app())
    login = anonymous.get("/login")
    assert f"/static/{build}/login.js" in login.text

    asset = client.get(f"/static/{build}/app.js")
    assert asset.status_code == 200
    assert "immutable" in asset.headers["cache-control"]

    stale = client.get("/static/deadbeef/app.js")
    assert stale.status_code == 404


def test_build_id_tracks_frontend_changes(tmp_path, monkeypatch) -> None:
    """Changing a frontend file produces a new static prefix."""
    from src.web import assets

    source = tmp_path / "app.js"
    source.write_text("first", encoding="utf-8")
    monkeypatch.setattr(assets, "WEB_DIR", tmp_path)

    first = assets.build_id()
    source.write_text("second", encoding="utf-8")

    assert first != assets.build_id()


def test_index_injects_configured_theme(isolated_config, monkeypatch) -> None:
    """Replace the theme placeholder with the configured default."""
    from dataclasses import replace

    from src import config

    app_config = replace(
        config.APP_CONFIG,
        web=replace(config.APP_CONFIG.web, theme="dark"),
    )
    monkeypatch.setattr(config, "APP_CONFIG", app_config)

    html = _make_client().get("/").text

    assert 'data-theme-default="dark"' in html
    assert "__APP_THEME__" not in html


def test_list_cards_returns_data_view_fields(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Expose the fields the data-view list needs in the light payload."""
    card_id, _ = _seed_card(card_store, image_bytes)

    response = _make_client().get("/api/cards")

    assert response.status_code == 200
    entry = response.json()["cards"][0]["entries"][0]
    assert entry["name"] == "张三"
    assert entry["company"] == "上海示例国际物流有限公司"
    assert entry["main_business"] == "国际物流与货运代理"
    assert entry["mobile"] == "13800138000"
    assert entry["wechat"] == "zhangsan_tech"
    assert entry["has_qr"] is True
    card = response.json()["cards"][0]
    assert card["id"] == card_id
    assert card["wechat_contact"] == "未标记"
    assert card["nature"] == "未标记"


def test_update_wechat_mark_persists_per_user(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Store the caller's mark under their username and derive the summary."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    response = client.patch(
        f"/api/cards/{card_id}/wechat-mark", json={"status": "已加"}
    )

    assert response.status_code == 200
    card = response.json()["card"]
    assert card["my_wechat_contact"] == "已加"
    assert card["wechat_contact"] == "已加"
    assert card["wechat_mark_summary"]["已加"] == ["su"]
    assert card["entries"][0]["name"] == "张三"
    stored = card_store.get(card_id)
    assert stored["wechat_marks"]["su"]["status"] == "已加"
    assert stored["wechat_contact"] == "未标记"
    listed = client.get("/api/cards").json()["cards"][0]
    assert listed["my_wechat_contact"] == "已加"


def test_unset_wechat_mark_removes_the_record(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Choosing unmarked deletes the user entry instead of storing a value."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()
    client.patch(f"/api/cards/{card_id}/wechat-mark", json={"status": "已加"})

    response = client.patch(
        f"/api/cards/{card_id}/wechat-mark", json={"status": "未标记"}
    )

    assert response.status_code == 200
    assert response.json()["card"]["my_wechat_contact"] == "未标记"
    assert card_store.get(card_id)["wechat_marks"] == {}


def test_wechat_marks_are_independent_between_users(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Two accounts can hold different statuses on the same card."""
    card_id, _ = _seed_card(card_store, image_bytes)
    store = AuthStore()
    store.create_user("alice", "password123", must_change_password=False)
    store.create_user("bob", "password123", must_change_password=False)
    alice = make_web_client("alice", "password123")
    bob = make_web_client("bob", "password123")

    alice.patch(f"/api/cards/{card_id}/wechat-mark", json={"status": "已加"})
    bob.patch(f"/api/cards/{card_id}/wechat-mark", json={"status": "待通过"})

    summary = bob.get("/api/cards").json()["cards"][0]["wechat_mark_summary"]
    assert summary["已加"] == ["alice"]
    assert summary["待通过"] == ["bob"]
    alice_card = alice.get(f"/api/cards/{card_id}").json()
    bob_card = bob.get(f"/api/cards/{card_id}").json()
    assert alice_card["my_wechat_contact"] == "已加"
    assert bob_card["my_wechat_contact"] == "待通过"


def test_update_nature_keeps_one_card_level_value(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Nature stays shared by every user."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    response = client.patch(
        f"/api/cards/{card_id}/nature", json={"nature": "潜在客户"}
    )

    assert response.status_code == 200
    assert response.json()["card"]["nature"] == "潜在客户"
    assert card_store.get(card_id)["nature"] == "潜在客户"


def test_relationship_route_keeps_old_clients_working(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """The previous combined route maps WeChat to the caller's own mark."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    response = client.patch(
        f"/api/cards/{card_id}/relationship",
        json={"wechat_contact": "已加", "nature": "潜在客户"},
    )

    assert response.status_code == 200
    card = response.json()["card"]
    assert card["my_wechat_contact"] == "已加"
    assert card["nature"] == "潜在客户"
    stored = card_store.get(card_id)
    assert stored["wechat_marks"]["su"]["status"] == "已加"
    assert stored["wechat_contact"] == "未标记"


def test_update_relationship_rejects_invalid_values(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Reject unknown fields and values with a 400 response."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    unknown_value = client.patch(
        f"/api/cards/{card_id}/nature",
        json={"nature": "随便写"},
    )
    unknown_field = client.patch(
        f"/api/cards/{card_id}/wechat-mark",
        json={"status": "随便写"},
    )
    empty = client.patch(
        f"/api/cards/{card_id}/relationship",
        json={"unknown": "未标记"},
    )

    assert unknown_value.status_code == 400
    assert unknown_field.status_code == 400
    assert empty.status_code == 400


def test_stats_exposes_mark_and_nature_options(card_store: CardStore) -> None:
    """Return the per-user mark choices and the card-level nature choices."""
    response = _make_client().get("/api/stats")

    assert response.status_code == 200
    payload = response.json()
    assert payload["wechat_mark_options"] == [
        "已加",
        "待通过",
        "已拒绝",
        "未加",
        "未标记",
    ]
    assert payload["nature_options"][-1] == "未标记"
    assert payload["relationship_options"]["nature"][-1] == "未标记"


def test_stats_summary_counts_taskbar_values(
    card_store: CardStore, image_bytes: bytes, second_image_bytes: bytes
) -> None:
    """Report pending, duplicate and needs-review counts for the taskbar."""
    first, _ = card_store.create_card([(image_bytes, "a.png")])
    first["status"] = "done"
    first["needs_review"] = True
    first["entries"] = [{"entry_index": 1, "mobile": "13800138000"}]
    card_store.save(first)

    second, _ = card_store.create_card([(second_image_bytes, "b.png")])
    second["status"] = "ocr_done"
    second["entries"] = [{"entry_index": 1, "mobile": "13800138000"}]
    card_store.save(second)

    payload = _make_client().get("/api/stats/summary").json()

    assert payload["pending"] == 1
    assert payload["duplicates"] == 1
    assert payload["needs_review"] == 1
    assert payload["total"] == 2


def test_update_fields_persists_edited_values(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Patch entry fields and return the refreshed detail payload."""
    card_id, _ = _seed_card(card_store, image_bytes)
    meta = card_store.get(card_id)
    meta["status"] = "done"
    meta["entries"][0]["confidence"] = 0.8
    card_store.save(meta)
    client = _make_client()

    response = client.patch(
        f"/api/cards/{card_id}/fields",
        json={
            "entries": [
                {
                    "name": "李四",
                    "company": "新公司",
                    "mobile": "13900139000",
                }
            ]
        },
    )

    assert response.status_code == 200
    card = response.json()["card"]
    assert card["entries"][0]["name"] == "李四"
    assert card["entries"][0]["company"] == "新公司"
    assert card["entries"][0]["confidence"] == 0.8
    assert card["label"] == "李四 · 新公司"


def test_update_fields_rejects_unknown_field(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Reject fields outside the documented field list."""
    card_id, _ = _seed_card(card_store, image_bytes)

    response = _make_client().patch(
        f"/api/cards/{card_id}/fields",
        json={"entries": [{"unknown": "x"}]},
    )

    assert response.status_code == 400


def test_review_hides_badge_and_locks_fields(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Mark a card reviewed, hide its reasons and reject later edits."""
    card_id, _ = _seed_card(card_store, image_bytes)
    meta = card_store.get(card_id)
    meta["status"] = "done"
    meta["entries"][0]["needs_review"] = True
    meta["entries"][0]["review_reasons"] = ["手机号置信度偏低"]
    card_store.save(meta)
    client = _make_client()

    reviewed = client.patch(
        f"/api/cards/{card_id}/review", json={"reviewed": True}
    )

    assert reviewed.status_code == 200
    card = reviewed.json()["card"]
    assert card["reviewed"] is True
    assert card["reviewer"] == "su"
    assert card["needs_review"] is False
    assert card["review_reasons"] == []
    listed = client.get("/api/cards").json()["cards"][0]
    assert listed["reviewed"] is True
    assert listed["reviewer"] == "su"
    assert listed["needs_review"] is False

    rejected = client.patch(
        f"/api/cards/{card_id}/fields",
        json={"entries": [{"name": "李四"}]},
    )
    assert rejected.status_code == 400

    unreviewed = client.patch(
        f"/api/cards/{card_id}/review", json={"reviewed": False}
    )
    assert unreviewed.status_code == 200
    assert unreviewed.json()["card"]["reviewer"] == ""
    assert unreviewed.json()["card"]["needs_review"] is True
    assert unreviewed.json()["card"]["review_reasons"] == ["手机号置信度偏低"]


def test_review_requires_entries(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Reject reviewing a card that has no extracted fields."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    response = _make_client().patch(
        f"/api/cards/{meta['id']}/review", json={"reviewed": True}
    )

    assert response.status_code == 400


def test_reprocess_rejects_reviewed_card(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Refuse a fresh OCR pass while the card is reviewed."""
    card_id, _ = _seed_card(card_store, image_bytes)
    meta = card_store.get(card_id)
    meta["status"] = "done"
    card_store.save(meta)
    card_store.set_reviewed(card_id, True)

    response = _make_client().post(f"/api/cards/{card_id}/reprocess")

    assert response.status_code == 400


def _wait_job(client, job_id: str, timeout: float = 10.0) -> dict:
    """Poll a background job until it finishes or the timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in {"done", "error"}:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} did not finish")


def _stub_ocr(service, card_id: str, text: str) -> None:
    """Replace OCR with a writer that only stores combined text."""
    service.store.save_combined_text(card_id, text)
    meta = service.store.get(card_id)
    meta["status"] = "ocr_done"
    meta["single_confirmed"] = True
    service.store.save(meta)


def test_reprocess_runs_ocr_and_extraction(
    card_store: CardStore,
    image_bytes: bytes,
    sample_text: str,
    monkeypatch,
) -> None:
    """The detail reprocess action refreshes OCR text and writes fields."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    card_id = meta["id"]

    def fake_ocr(self, cid, force=False, confirm_single=False):
        _stub_ocr(self, cid, sample_text)
        return self.store.get(cid)

    monkeypatch.setattr(CardService, "run_ocr_for_card", fake_ocr)
    monkeypatch.setattr(
        CardService,
        "_ensure_llm",
        lambda self, provider, exclude=None: (None, "off"),
    )

    client = _make_client()
    response = client.post(f"/api/cards/{card_id}/reprocess")

    assert response.status_code == 200
    job = _wait_job(client, response.json()["job"])
    assert job["state"] == "done", job
    assert job["result"]["rules_only"] is True
    assert job["result"]["ocr_saved"] is True

    fresh = card_store.get(card_id)
    assert fresh["status"] == "done"
    assert fresh["entries"][0]["name"] == "张三"
    assert fresh["entries"][0]["mobile"] == "13800138000"


def test_reprocess_keeps_ocr_text_when_extraction_fails(
    card_store: CardStore,
    image_bytes: bytes,
    sample_text: str,
    monkeypatch,
) -> None:
    """A failed field pass must not discard the OCR text."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    card_id = meta["id"]

    def fake_ocr(self, cid, force=False, confirm_single=False):
        _stub_ocr(self, cid, sample_text)
        return self.store.get(cid)

    def boom(self, cid, extractor):
        raise RuntimeError("boom")

    monkeypatch.setattr(CardService, "run_ocr_for_card", fake_ocr)
    monkeypatch.setattr(
        CardService,
        "_ensure_llm",
        lambda self, provider, exclude=None: (None, "off"),
    )
    monkeypatch.setattr(CardService, "_extract_card", boom)

    client = _make_client()
    response = client.post(f"/api/cards/{card_id}/reprocess")

    assert response.status_code == 200
    job = _wait_job(client, response.json()["job"])
    assert job["state"] == "error"
    assert "boom" in job["error"]
    assert card_store.load_combined_text(card_id) == sample_text
    assert card_store.get(card_id)["status"] == "failed"


def test_card_qr_returns_decodable_png(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Render the stored WeChat link as a scannable PNG."""
    card_id, _ = _seed_card(card_store, image_bytes)

    response = _make_client().get(f"/api/cards/{card_id}/qr/0/0")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/png")
    assert response.content.startswith(PNG_SIGNATURE)
    with Image.open(io.BytesIO(response.content)) as image:
        bgr = np.array(image.convert("RGB"))[:, :, ::-1]
    assert WECHAT_LINK in [code.text for code in qr.scan(bgr).codes]


def test_card_qr_rejects_missing_link(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Return 404 when the entry or link position does not exist."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    assert client.get(f"/api/cards/{card_id}/qr/0/9").status_code == 404
    assert client.get(f"/api/cards/{card_id}/qr/9/0").status_code == 404


def test_card_qr_rejects_card_without_entries(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Return 404 for a card that has not been extracted yet."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    response = _make_client().get(f"/api/cards/{meta['id']}/qr/0/0")

    assert response.status_code == 404


def test_delete_permissions_follow_card_ownership(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """A normal user cannot delete a card created by someone else."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    store = AuthStore()
    store.create_user("alice", "password123", must_change_password=False)
    store.create_user("bob", "password123", must_change_password=False)
    alice = make_web_client("alice", "password123")
    bob = make_web_client("bob", "password123")

    listed = bob.get("/api/cards").json()["cards"][0]
    assert listed["created_by"] == "alice"
    assert listed["can_delete"] is False

    blocked = bob.delete(f"/api/cards/{meta['id']}")
    assert blocked.status_code == 403
    blocked_image = bob.delete(
        f"/api/cards/{meta['id']}/images/{meta['images'][0]['sha256']}"
    )
    assert blocked_image.status_code == 403

    allowed = alice.delete(f"/api/cards/{meta['id']}")
    assert allowed.status_code == 200


def test_admin_can_delete_any_card(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Administrators bypass the ownership check."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    store = AuthStore()
    store.create_user(
        "admin1",
        "password123",
        role="admin",
        must_change_password=False,
    )
    admin = make_web_client("admin1", "password123")

    listed = admin.get("/api/cards").json()["cards"][0]
    assert listed["can_delete"] is True
    assert admin.delete(f"/api/cards/{meta['id']}").status_code == 200


def test_non_canonical_duplicate_is_deletable_by_any_user(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
) -> None:
    """Duplicate exception: the later card can be removed by a bystander."""
    first, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    second, _ = card_store.create_card(
        [(second_image_bytes, "back.png")], created_by="alice"
    )
    for meta, created_at in (
        (first, "2026-01-01T10:00:00+08:00"),
        (second, "2026-01-02T10:00:00+08:00"),
    ):
        stored = card_store.get(meta["id"])
        stored["created_at"] = created_at
        stored["entries"] = [{"entry_index": 1, "mobile": "13800138000"}]
        card_store.save(stored)

    store = AuthStore()
    store.create_user("bob", "password123", must_change_password=False)
    bob = make_web_client("bob", "password123")
    cards = {card["id"]: card for card in bob.get("/api/cards").json()["cards"]}

    assert cards[first["id"]]["is_duplicate"] is False
    assert cards[first["id"]]["can_delete"] is False
    assert cards[second["id"]]["is_duplicate"] is True
    assert cards[second["id"]]["duplicate_of"] == first["id"]
    assert cards[second["id"]]["can_delete"] is True

    assert bob.delete(f"/api/cards/{first['id']}").status_code == 403
    assert bob.delete(f"/api/cards/{second['id']}").status_code == 200


def test_upload_does_not_start_ocr(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
    monkeypatch,
) -> None:
    """Uploading two images only stores the card and leaves OCR idle."""

    def fail_ocr(*args, **kwargs):
        raise AssertionError("upload must not run OCR")

    monkeypatch.setattr(CardService, "run_ocr_for_card", fail_ocr)
    client = _make_client()

    response = client.post(
        "/api/cards",
        files=[
            ("files", ("front.png", image_bytes, "image/png")),
            ("files", ("back.png", second_image_bytes, "image/png")),
        ],
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["created"] is True
    assert "job" not in payload
    stored = card_store.get(payload["card"]["id"])
    assert stored["status"] == "ocr_pending"
    assert client.get("/api/jobs?active=1").json()["jobs"] == []


def test_add_images_does_not_start_ocr(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
    monkeypatch,
) -> None:
    """Adding the second image leaves the card waiting for a manual batch."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])

    def fail_ocr(*args, **kwargs):
        raise AssertionError("upload must not run OCR")

    monkeypatch.setattr(CardService, "run_ocr_for_card", fail_ocr)
    client = _make_client()

    response = client.post(
        f"/api/cards/{meta['id']}/images",
        files=[("files", ("back.png", second_image_bytes, "image/png"))],
    )

    assert response.status_code == 200, response.text
    assert "job" not in response.json()
    assert card_store.get(meta["id"])["status"] == "ocr_pending"
    assert client.get("/api/jobs?active=1").json()["jobs"] == []


def test_summary_counts_unrecognized_cards(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """A single-image upload counts as pending until a batch runs."""
    card_store.create_card([(image_bytes, "front.png")])

    summary = _make_client().get("/api/stats/summary").json()

    assert summary["pending"] == 1


def test_card_endpoints_reuse_warmed_cache(
    card_store: CardStore, image_bytes: bytes, monkeypatch
) -> None:
    """Serve list, detail, stats and writes without rereading metadata."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()
    assert client.get("/api/cards").status_code == 200
    assert client.get(f"/api/cards/{card_id}").status_code == 200
    assert client.get("/api/stats").status_code == 200
    assert client.get("/api/stats/summary").status_code == 200

    def fail(*_args, **_kwargs):
        raise AssertionError("metadata was read from disk")

    monkeypatch.setattr(CardStore, "_read_meta", fail)

    assert client.get("/api/cards").status_code == 200
    assert client.get(f"/api/cards/{card_id}").status_code == 200
    assert client.get("/api/stats").status_code == 200
    assert client.get("/api/stats/summary").status_code == 200
    updated = client.patch(
        f"/api/cards/{card_id}/nature", json={"nature": "潜在客户"}
    )
    assert updated.status_code == 200
    assert updated.json()["card"]["nature"] == "潜在客户"
    listed = client.get("/api/cards").json()["cards"][0]
    assert listed["nature"] == "潜在客户"
    assert client.delete(f"/api/cards/{card_id}").status_code == 200
    assert client.get("/api/cards").json()["total"] == 0


def test_duplicate_cache_reused_and_invalidated(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
    monkeypatch,
) -> None:
    """Reuse the duplicate map until entries change, not on every request."""
    from src.core import duplicates

    first, _ = card_store.create_card([(image_bytes, "front.png")])
    second, _ = card_store.create_card([(second_image_bytes, "back.png")])
    for created_at, meta in (
        ("2026-01-01T10:00:00+08:00", first),
        ("2026-01-02T10:00:00+08:00", second),
    ):
        stored = card_store.get(meta["id"])
        stored["status"] = "done"
        stored["created_at"] = created_at
        stored["entries"] = [{"entry_index": 1, "mobile": "13800138000"}]
        card_store.save(stored)

    client = _make_client()
    calls = 0
    original = duplicates.duplicate_index

    def counted(cards):
        nonlocal calls
        calls += 1
        return original(cards)

    monkeypatch.setattr(duplicates, "duplicate_index", counted)

    assert client.get("/api/stats/summary").json()["duplicates"] == 1
    assert calls == 1
    assert client.get("/api/cards").status_code == 200
    detail = client.get(f"/api/cards/{second['id']}").json()
    assert detail["is_duplicate"] is True
    assert detail["duplicate_of"] == first["id"]
    assert calls == 1

    marked = client.patch(
        f"/api/cards/{first['id']}/wechat-mark", json={"status": "已加"}
    )
    assert marked.status_code == 200
    assert client.get("/api/stats/summary").json()["duplicates"] == 1
    assert calls == 1

    edited = client.patch(
        f"/api/cards/{second['id']}/fields",
        json={"entries": [{"mobile": "13900139000"}]},
    )
    assert edited.status_code == 200
    assert client.get("/api/stats/summary").json()["duplicates"] == 0
    assert calls == 2


def test_list_cards_supports_compact_views(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Return only the fields each frontend list needs while keeping default."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    archive = client.get("/api/cards", params={"view": "archive"}).json()
    archive_card = archive["cards"][0]
    assert archive_card["id"] == card_id
    assert archive_card["entries"] == [
        {"name": "张三", "company": "上海示例国际物流有限公司"}
    ]
    assert list(archive_card["images"][0]) == ["thumb_url"]
    assert "wechat_contact" not in archive_card
    assert "main_business" not in archive_card["entries"][0]
    assert isinstance(archive["revision"], int)

    data = client.get("/api/cards", params={"view": "data"}).json()
    data_card = data["cards"][0]
    assert data_card["entries"][0]["main_business"] == "国际物流与货运代理"
    assert data_card["entries"][0]["has_qr"] is True
    assert data_card["can_delete"] is True
    assert "images" not in data_card
    assert "review_reasons" not in data_card

    full = client.get("/api/cards").json()["cards"][0]
    assert "wechat_contact" in full
    assert full["images"][0]["image_url"].endswith(
        f"/image/{full['images'][0]['sha256']}"
    )


def test_revision_advances_with_list_writes(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Expose a shared revision so polling can skip unchanged full lists."""
    client = _make_client()
    initial = client.get("/api/cards").json()["revision"]
    assert client.get("/api/stats/summary").json()["revision"] == initial

    created = client.post(
        "/api/cards",
        files=[("files", ("front.png", image_bytes, "image/png"))],
    )
    assert created.status_code == 200, created.text
    revision = created.json()["revision"]
    assert revision > initial
    assert client.get("/api/cards").json()["revision"] == revision
    assert client.get("/api/stats/summary").json()["revision"] == revision

    card_id = created.json()["card"]["id"]
    marked = client.patch(
        f"/api/cards/{card_id}/wechat-mark", json={"status": "已加"}
    )
    assert marked.status_code == 200
    assert client.get("/api/stats/summary").json()["revision"] > revision
