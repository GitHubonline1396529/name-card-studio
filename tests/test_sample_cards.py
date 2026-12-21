"""Tests for the fictional double-sided sample card generator."""

from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
from PIL import Image
from scripts import generate_sample_cards as sample_cards


def test_catalog_has_thirty_unique_double_sided_cards() -> None:
    """Provide 30 unique cards with disjoint front and back content."""
    specs = sample_cards.CARD_SPECS

    assert len(specs) == 30
    assert len({spec.number for spec in specs}) == 30
    assert len({spec.slug for spec in specs}) == 30
    for spec in specs:
        front, back = sample_cards._resolve_split(spec)
        present = set(sample_cards._present_contacts(spec))
        front_keys = set(front["contacts"])
        back_keys = set(back["contacts"])
        assert front_keys | back_keys == present
        assert not (front_keys & back_keys)
        qr_indices = set(range(len(spec.qrs)))
        front_qrs = set(front["qrs"])
        back_qrs = set(back["qrs"])
        assert front_qrs | back_qrs == qr_indices
        assert not (front_qrs & back_qrs)
        for side, conf in (("front", front), ("back", back)):
            face = sample_cards._build_face(spec, side, conf)
            visible = (
                face["name"]
                or face["company"]
                or face["role"]
                or face["lines"]
                or face["qrs"]
                or face["slogan"]
            )
            assert visible, f"card {spec.number} {side} has no content"
        assert spec.notes
        assert spec.contacts.get("mobile", "").strip()


def test_sample_contacts_and_qrs_use_fictional_placeholders() -> None:
    """Keep emails, websites and QR payloads on example or fake domains."""
    for spec in sample_cards.CARD_SPECS:
        email = spec.contacts.get("email", "")
        if email:
            assert email.endswith("@example.com")
        website = spec.contacts.get("website", "")
        if website:
            assert website.startswith("www.example.com")
        for kind, payload, _ in spec.qrs:
            if kind == "website":
                assert payload.startswith("https://www.example.com/")
            elif kind == "personal":
                assert payload.startswith("https://u.wechat.com/")
            else:
                assert payload.startswith(
                    "https://work.weixin.qq.com/ca/ca1000"
                )


def test_expected_labels_normalize_names_and_weird_cases() -> None:
    """Normalize contacts while preserving deliberately odd names."""
    labels = [
        sample_cards.expected_labels(spec) for spec in sample_cards.CARD_SPECS
    ]
    by_slug = {
        spec.slug: labels[index]
        for index, spec in enumerate(sample_cards.CARD_SPECS)
    }

    assert by_slug["zhou_yi"]["name"] == "周一"
    assert by_slug["xia_tian"]["name"] == "夏天"
    assert by_slug["ouyang_yiyi"]["name"] == "欧阳一一"
    assert by_slug["li_di"]["name"] == "李頔"
    assert by_slug["li_alice"]["name"] == "李 Alice"
    assert by_slug["a_lan"]["company"] == ""
    assert by_slug["a_lan"]["title"] == "独立摄影师"
    assert by_slug["zhang_mingyuan"]["mobile"] == "13800138001"
    assert by_slug["zhang_mingyuan"]["landline"] == "010-00001001"
    assert by_slug["zhang_mingyuan"]["website"] == "example.com/beichen"
    assert by_slug["zhao_wenbo"]["qr_wx_type"] == "个人微信+企业微信"
    assert by_slug["murong_yunshu"]["qr_wx_type"] == "企业微信+个人微信"
    assert by_slug["lin_xiaotong"]["qr_wx_type"] == ""


def test_render_face_uses_landscape_and_vertical_sizes() -> None:
    """Render landscape cards plus one tall vertical card."""
    overview = sample_cards.CARD_SPECS[0]
    front = sample_cards.render_face(overview, "front")
    back = sample_cards.render_face(overview, "back")
    vertical = sample_cards.CARD_SPECS[26]

    assert front.size == (sample_cards.CARD_W, sample_cards.CARD_H)
    assert back.size == (sample_cards.CARD_W, sample_cards.CARD_H)
    assert not np.array_equal(np.array(front), np.array(back))
    assert vertical.layout == "vertical"
    assert sample_cards.render_face(vertical, "front").size == (
        sample_cards.VERTICAL_W,
        sample_cards.VERTICAL_H,
    )


def test_make_card_photo_is_deterministic_and_scan_stays_flat() -> None:
    """Keep photo simulation reproducible and skip warping for scans."""
    card = sample_cards.render_face(sample_cards.CARD_SPECS[0], "front")

    first = sample_cards.make_card_photo(card, random.Random(7), "desk_warm")
    second = sample_cards.make_card_photo(card, random.Random(7), "desk_warm")
    scan = sample_cards.make_card_photo(card, random.Random(7), "scan")

    assert np.array_equal(first, second)
    assert scan.shape == (sample_cards.CARD_H, sample_cards.CARD_W, 3)
    assert first.shape == (1200, 1600, 3)


def test_write_samples_writes_paired_files_and_labels(tmp_path: Path) -> None:
    """Write front/back JPEG pairs with labels listing both sides."""
    specs = [
        sample_cards.CARD_SPECS[0],
        sample_cards.CARD_SPECS[20],
        sample_cards.CARD_SPECS[26],
    ]

    paths = sample_cards.write_samples(tmp_path, seed=5, specs=specs)

    assert len(paths) == 6
    assert all(path.exists() for path in paths)
    labels = json.loads((tmp_path / "labels.json").read_text("utf-8"))
    assert [item["id"] for item in labels] == [
        "01_zhang_mingyuan",
        "21_zhou_yi",
        "27_sato_kenta",
    ]
    for item in labels:
        assert Path(tmp_path / item["front"]).exists()
        assert Path(tmp_path / item["back"]).exists()
        assert item["files"] == [item["front"], item["back"]]
        assert item["file"] == item["front"]
        assert item["expected"] == sample_cards.expected_labels(
            next(
                spec
                for spec in specs
                if f"{spec.number:02d}_{spec.slug}" == item["id"]
            )
        )
    for path in paths:
        with Image.open(path) as image:
            assert image.size[0] >= 570
