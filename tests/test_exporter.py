"""Tests for the Excel export: sheets, headers, duplicates and fallback."""

from __future__ import annotations

from openpyxl import load_workbook

from src import config, exporter
from src.auth.store import AuthStore
from src.storage.card_store import CardStore


def _add_entry(store: CardStore, meta: dict, **values: object) -> None:
    entry = {
        "entry_index": 1,
        **dict.fromkeys(config.FIELDS, ""),
        "confidence": 0.9,
        "needs_review": False,
        "review_reasons": [],
    }
    entry.update(values)
    meta["entries"] = [entry]
    meta["status"] = "done"
    meta["llm"] = {
        "backend": "siliconflow",
        "model": "test-model",
        "prompt_version": "v8",
        "when": "2026-01-01T10:00:00+08:00",
    }
    store.save(meta)


def test_export_creates_data_and_ocr_sheets(
    card_store: CardStore,
    image_bytes: bytes,
    tmp_path,
) -> None:
    """Write both sheets with the documented header order."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _add_entry(card_store, meta, name="张三", mobile="13800138000")

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    workbook = load_workbook(path)

    assert workbook.sheetnames == [config.DATA_SHEET, config.OCR_SHEET]
    sheet = workbook[config.DATA_SHEET]
    headers = [cell.value for cell in sheet[1]]
    assert headers == config.EXPORT_HEADERS
    assert sheet.max_row == 2
    assert sheet.cell(row=2, column=1).value == meta["id"]
    assert sheet.cell(row=2, column=2).value == "张三"


def test_export_writes_nature_and_salesperson_columns(
    card_store: CardStore,
    image_bytes: bytes,
    tmp_path,
) -> None:
    """Replace the old WeChat column with one column per salesperson status."""
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="alice"
    )
    _add_entry(card_store, meta, name="张三")
    card_store.set_nature(meta["id"], "潜在客户")
    card_store.set_cooperator(meta["id"], "carol")
    card_store.set_wechat_mark(meta["id"], "alice", "已加")
    card_store.set_wechat_mark(meta["id"], "bob", "待通过")
    card_store.set_reviewed(meta["id"], True, reviewer="alice")

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    sheet = load_workbook(path)[config.DATA_SHEET]
    headers = [cell.value for cell in sheet[1]]
    business_col = headers.index("公司主营业务")
    assert headers[business_col + 1] == "性质"
    assert headers[business_col + 2] == "合作业务员"
    assert headers[business_col + 3 : business_col + 7] == [
        "已加销售员",
        "待通过销售员",
        "已拒绝销售员",
        "未加销售员",
    ]
    assert "微信联系状态" not in headers
    assert (
        sheet.cell(row=2, column=headers.index("性质") + 1).value == "潜在客户"
    )
    assert (
        sheet.cell(row=2, column=headers.index("合作业务员") + 1).value
        == "carol"
    )
    assert (
        sheet.cell(row=2, column=headers.index("已加销售员") + 1).value
        == "alice"
    )
    assert (
        sheet.cell(row=2, column=headers.index("待通过销售员") + 1).value
        == "bob"
    )
    assert (
        sheet.cell(row=2, column=headers.index("已拒绝销售员") + 1).value
        is None
    )
    assert headers.index("复核员") == headers.index("需复核") + 1
    assert headers.index("上传者") == headers.index("复核员") + 1
    assert (
        sheet.cell(row=2, column=headers.index("复核员") + 1).value == "alice"
    )
    assert (
        sheet.cell(row=2, column=headers.index("上传者") + 1).value == "alice"
    )


def test_export_joins_multiple_users_in_sorted_order(
    card_store: CardStore,
    image_bytes: bytes,
    tmp_path,
) -> None:
    """Usernames in one salesperson column are sorted and joined with `、`."""
    first, _ = card_store.create_card([(image_bytes, "front.png")])
    _add_entry(card_store, first, name="张三")
    for username in ("carol", "alice"):
        card_store.set_wechat_mark(first["id"], username, "已加")

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    sheet = load_workbook(path)[config.DATA_SHEET]
    headers = [cell.value for cell in sheet[1]]

    assert (
        sheet.cell(row=2, column=headers.index("已加销售员") + 1).value
        == "alice、carol"
    )


def test_export_uses_display_names_for_all_user_columns(
    card_store: CardStore,
    image_bytes: bytes,
    tmp_path,
) -> None:
    """Ownership, collaborator and mark columns show account labels."""
    auth = AuthStore()
    auth.create_user("su", "password123", role="su", must_change_password=False)
    auth.create_user(
        "alice",
        "password123",
        display_name="Alice Chen",
        must_change_password=False,
    )
    auth.create_user(
        "bob",
        "password123",
        display_name="鲍勃",
        must_change_password=False,
    )
    auth.create_user(
        "carol",
        "password123",
        display_name="Carol Wang",
        must_change_password=False,
    )
    meta, _ = card_store.create_card(
        [(image_bytes, "front.png")], created_by="su"
    )
    _add_entry(card_store, meta, name="张三")
    card_store.set_cooperator(meta["id"], "carol")
    card_store.set_wechat_mark(meta["id"], "alice", "已加")
    card_store.set_wechat_mark(meta["id"], "bob", "待通过")
    card_store.set_wechat_mark(meta["id"], "ghost", "已拒绝")
    card_store.set_wechat_mark(meta["id"], "su", "未加")
    card_store.set_reviewed(meta["id"], True, reviewer="bob")

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    sheet = load_workbook(path)[config.DATA_SHEET]
    headers = [cell.value for cell in sheet[1]]
    expected = {
        "合作业务员": "Carol Wang",
        "已加销售员": "Alice Chen",
        "待通过销售员": "鲍勃",
        "已拒绝销售员": "ghost",
        "未加销售员": "系统管理员",
        "复核员": "鲍勃",
        "上传者": "系统管理员",
    }

    for header, label in expected.items():
        assert (
            sheet.cell(row=2, column=headers.index(header) + 1).value == label
        )


def test_export_marks_duplicates_across_cards(
    card_store: CardStore,
    image_bytes: bytes,
    second_image_bytes: bytes,
    tmp_path,
) -> None:
    """Mark both rows when two cards share the same mobile number."""
    first, _ = card_store.create_card([(image_bytes, "a.png")])
    second, _ = card_store.create_card([(second_image_bytes, "b.png")])
    _add_entry(card_store, first, name="张三", mobile="13800138000")
    _add_entry(card_store, second, name="李四", mobile="13800138000")

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    sheet = load_workbook(path)[config.DATA_SHEET]
    dup_column = config.EXPORT_HEADERS.index("重复") + 1

    assert sheet.cell(row=2, column=dup_column).value == "是"
    assert sheet.cell(row=3, column=dup_column).value == "是"


def test_export_clears_review_columns_for_reviewed_cards(
    card_store: CardStore,
    image_bytes: bytes,
    tmp_path,
) -> None:
    """Export a reviewed card as not needing review, without reasons."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _add_entry(card_store, meta, name="张三")
    meta = card_store.get(meta["id"])
    meta["entries"][0]["needs_review"] = True
    meta["entries"][0]["review_reasons"] = ["手机号置信度偏低"]
    card_store.save(meta)
    card_store.set_reviewed(meta["id"], True)

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    sheet = load_workbook(path)[config.DATA_SHEET]
    headers = [cell.value for cell in sheet[1]]

    assert sheet.cell(row=2, column=headers.index("需复核") + 1).value == "否"
    assert sheet.cell(row=2, column=headers.index("复核原因") + 1).value is None


def test_export_uses_timestamped_file_when_target_locked(
    monkeypatch,
    card_store: CardStore,
    image_bytes: bytes,
    tmp_path,
) -> None:
    """Write a timestamped workbook when the target file is locked."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _add_entry(card_store, meta, name="张三")
    target = tmp_path / "out.xlsx"

    from openpyxl import Workbook

    from src.export import rows as export_rows

    workbook = Workbook()
    original_save = workbook.save

    def flaky_save(filename):
        if str(filename).endswith(".tmp.xlsx"):
            raise PermissionError("locked")
        original_save(filename)

    monkeypatch.setattr(workbook, "save", flaky_save)
    monkeypatch.setattr(export_rows, "Workbook", lambda: workbook)

    path = exporter.export_cards(card_store, target)

    assert path != target
    assert path.name.startswith("out_")
