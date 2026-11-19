"""Tests for the per-user WeChat mark helpers."""

from __future__ import annotations

import pytest

from src.core import marks


def _meta(**marks_value: object) -> dict:
    return {"id": "x", "wechat_marks": marks_value or {}}


def test_missing_user_is_unmarked() -> None:
    """A card without a record for the viewer reports the unset value."""
    meta = _meta()

    assert marks.user_mark(meta, "alice") == "未标记"
    assert marks.marked_users(meta, "alice") is False


def test_set_and_update_one_user_keeps_a_timestamp() -> None:
    """Setting a status stores it with an update time; repeats are no-ops."""
    meta = _meta()

    assert marks.set_user_mark(meta, "alice", "已加") is True
    record = meta["wechat_marks"]["alice"]
    assert record["status"] == "已加"
    assert record["updated_at"]

    assert marks.set_user_mark(meta, "alice", "已加") is False
    assert marks.set_user_mark(meta, "alice", "待通过") is True
    assert marks.user_mark(meta, "alice") == "待通过"


def test_unset_removes_the_record() -> None:
    """Choosing unmarked deletes the entry instead of storing a value."""
    meta = _meta()

    marks.set_user_mark(meta, "alice", "已拒绝")
    assert marks.set_user_mark(meta, "alice", "未标记") is True

    assert "alice" not in meta["wechat_marks"]
    assert marks.set_user_mark(meta, "alice", "未标记") is False


def test_marks_are_independent_per_user() -> None:
    """Two users can hold different statuses on one card."""
    meta = _meta()

    marks.set_user_mark(meta, "alice", "已加")
    marks.set_user_mark(meta, "bob", "待通过")

    assert marks.user_mark(meta, "alice") == "已加"
    assert marks.user_mark(meta, "bob") == "待通过"
    assert marks.mark_summary(meta) == {
        "已加": ["alice"],
        "待通过": ["bob"],
        "已拒绝": [],
        "未加": [],
    }


def test_summary_sorts_usernames() -> None:
    """The four exported lists have a stable order."""
    meta = _meta()

    for username in ("carol", "alice", "bob"):
        marks.set_user_mark(meta, username, "未加")

    assert marks.mark_summary(meta)["未加"] == ["alice", "bob", "carol"]


def test_invalid_status_and_missing_username_are_rejected() -> None:
    """Only the documented statuses and real usernames are accepted."""
    meta = _meta()

    with pytest.raises(ValueError):
        marks.set_user_mark(meta, "alice", "随便写")
    with pytest.raises(ValueError):
        marks.set_user_mark(meta, "", "已加")


def test_malformed_records_are_ignored() -> None:
    """Bad legacy payloads do not break reads or summaries."""
    meta = {
        "wechat_marks": {
            "alice": {"status": "已加", "updated_at": "2026-11-19"},
            "bob": {"status": "未知"},
            "carol": "已加",
        }
    }

    assert marks.user_mark(meta, "alice") == "已加"
    assert marks.user_mark(meta, "bob") == "未标记"
    assert marks.mark_summary(meta)["已加"] == ["alice"]
