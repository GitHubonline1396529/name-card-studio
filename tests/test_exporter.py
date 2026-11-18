"""Tests for the Excel export: sheets, headers, duplicates and fallback."""

from __future__ import annotations

from openpyxl import load_workbook

from src import config, exporter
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
    _add_entry(card_store, meta, name="张伟", mobile="13800138000")

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    workbook = load_workbook(path)

    assert workbook.sheetnames == [config.DATA_SHEET, config.OCR_SHEET]
    sheet = workbook[config.DATA_SHEET]
    headers = [cell.value for cell in sheet[1]]
    assert headers == config.EXPORT_HEADERS
    assert sheet.max_row == 2
    assert sheet.cell(row=2, column=1).value == meta["id"]
    assert sheet.cell(row=2, column=2).value == "张伟"


def test_export_writes_relationship_columns(
    card_store: CardStore,
    image_bytes: bytes,
    tmp_path,
) -> None:
    """Place the manual relationship values after the business field."""
    meta, _ = card_store.create_card([(image_bytes, "front.png")])
    _add_entry(card_store, meta, name="张伟")
    meta = card_store.get(meta["id"])
    meta["wechat_contact"] = "已加"
    meta["nature"] = "潜在客户"
    card_store.save(meta)

    path = exporter.export_cards(card_store, tmp_path / "out.xlsx")
    sheet = load_workbook(path)[config.DATA_SHEET]
    headers = [cell.value for cell in sheet[1]]
    business_col = headers.index("公司主营业务")
    assert headers[business_col + 1] == "微信联系状态"
    assert headers[business_col + 2] == "性质"
    assert (
        sheet.cell(row=2, column=headers.index("微信联系状态") + 1).value
        == "已加"
    )
    assert (
        sheet.cell(row=2, column=headers.index("性质") + 1).value == "潜在客户"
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
    _add_entry(card_store, first, name="张伟", mobile="13800138000")
    _add_entry(card_store, second, name="李娜", mobile="13800138000")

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
    _add_entry(card_store, meta, name="张伟")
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
    _add_entry(card_store, meta, name="张伟")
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
