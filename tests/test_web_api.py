"""Tests for the data-view HTTP payloads and QR image route."""

from __future__ import annotations

import io

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from src.pipeline import qr
from src.storage.card_store import CardStore
from src.web.app import create_app

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
WECHAT_LINK = "https://u.wechat.com/EJ3kL9mNpQ2rS8tUvWxY"


def _seed_card(card_store: CardStore, image_bytes: bytes) -> tuple[str, dict]:
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    meta["entries"] = [
        {
            "entry_index": 1,
            "name": "张伟",
            "company": "上海斗鹰国际物流有限公司",
            "main_business": "国际物流与货运代理",
            "mobile": "13800138000",
            "wechat": "zhangwei_tech",
            "qr_wx": WECHAT_LINK,
        }
    ]
    card_store.save(meta)
    return meta["id"], meta


def _make_client() -> TestClient:
    return TestClient(create_app())


def test_index_and_view_modules_are_served(isolated_config) -> None:
    """Serve the SPA shell and both frontend modules."""
    client = _make_client()

    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/data-view.js").status_code == 200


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
    assert entry["name"] == "张伟"
    assert entry["company"] == "上海斗鹰国际物流有限公司"
    assert entry["main_business"] == "国际物流与货运代理"
    assert entry["mobile"] == "13800138000"
    assert entry["wechat"] == "zhangwei_tech"
    assert entry["has_qr"] is True
    card = response.json()["cards"][0]
    assert card["id"] == card_id
    assert card["wechat_contact"] == "未标记"
    assert card["nature"] == "未标记"


def test_update_relationship_persists_card_fields(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Patch the relationship fields and expose them in list payloads."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    response = client.patch(
        f"/api/cards/{card_id}/relationship",
        json={"wechat_contact": "已加", "nature": "潜在客户"},
    )

    assert response.status_code == 200
    card = response.json()["card"]
    assert card["wechat_contact"] == "已加"
    assert card["nature"] == "潜在客户"
    listed = client.get("/api/cards").json()["cards"][0]
    assert listed["wechat_contact"] == "已加"
    assert listed["nature"] == "潜在客户"


def test_update_relationship_accepts_new_wechat_statuses(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Accept the pending and rejected WeChat contact statuses."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    for value in ("待通过", "已拒绝"):
        response = client.patch(
            f"/api/cards/{card_id}/relationship",
            json={"wechat_contact": value},
        )
        assert response.status_code == 200
        assert response.json()["card"]["wechat_contact"] == value

    assert card_store.get(card_id)["wechat_contact"] == "已拒绝"


def test_update_relationship_rejects_invalid_values(
    card_store: CardStore, image_bytes: bytes
) -> None:
    """Reject unknown fields and values with a 400 response."""
    card_id, _ = _seed_card(card_store, image_bytes)
    client = _make_client()

    unknown_value = client.patch(
        f"/api/cards/{card_id}/relationship",
        json={"nature": "随便写"},
    )
    unknown_field = client.patch(
        f"/api/cards/{card_id}/relationship",
        json={"unknown": "未标记"},
    )

    assert unknown_value.status_code == 400
    assert unknown_field.status_code == 400


def test_stats_exposes_relationship_options(card_store: CardStore) -> None:
    """Return the allowed values for the data-view relationship controls."""
    response = _make_client().get("/api/stats")

    assert response.status_code == 200
    options = response.json()["relationship_options"]
    assert options["wechat_contact"] == [
        "已加",
        "待通过",
        "已拒绝",
        "未加",
        "未标记",
    ]
    assert options["nature"][-1] == "未标记"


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
                    "name": "李娜",
                    "company": "新公司",
                    "mobile": "13900139000",
                }
            ]
        },
    )

    assert response.status_code == 200
    card = response.json()["card"]
    assert card["entries"][0]["name"] == "李娜"
    assert card["entries"][0]["company"] == "新公司"
    assert card["entries"][0]["confidence"] == 0.8
    assert card["label"] == "李娜 · 新公司"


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
    assert card["needs_review"] is False
    assert card["review_reasons"] == []
    listed = client.get("/api/cards").json()["cards"][0]
    assert listed["reviewed"] is True
    assert listed["needs_review"] is False

    rejected = client.patch(
        f"/api/cards/{card_id}/fields",
        json={"entries": [{"name": "李娜"}]},
    )
    assert rejected.status_code == 400

    unreviewed = client.patch(
        f"/api/cards/{card_id}/review", json={"reviewed": False}
    )
    assert unreviewed.status_code == 200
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
