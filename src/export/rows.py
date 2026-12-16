"""Row writers for the data and OCR sheets."""

from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.worksheet import Worksheet

from .. import config
from ..core import marks, review
from ..pipeline import fields
from .duplicates import dup_keys
from .styles import BORDER, DUP_FILL, REVIEW_FILL, WRAP_HEADERS

DATA_HEADERS = ["ID", "图片", "OCR 原文"]


def model_label(meta: dict) -> str:
    """Join the model, provider and prompt version into one display string."""
    llm = meta.get("llm") or {}
    provider = llm.get("provider_name") or llm.get("backend") or ""
    return " ".join(
        part
        for part in (
            llm.get("model", ""),
            f"({provider})" if provider else "",
            llm.get("prompt_version", ""),
        )
        if part
    )


def display_time(meta: dict) -> str:
    """Format the recognition timestamp for display."""
    llm = meta.get("llm") or {}
    return (llm.get("when") or meta.get("updated_at") or "")[:16].replace(
        "T", " "
    )


def _display_user(username: object, labels: dict[str, str] | None) -> str:
    """Return an account label, falling back to the login name."""
    name = str(username or "")
    if not name:
        return ""
    return (labels or {}).get(name) or name


def write_data_row(
    ws: Worksheet,
    row: int,
    meta: dict,
    entry: dict,
    headers: list[str],
    *,
    image_count: int,
    image_paths: list[str],
    first_abs: str,
    owners: dict[str, set[str]],
    user_labels: dict[str, str] | None = None,
) -> None:
    """Write one entry row to the data sheet."""
    card_id = meta["id"]
    dup = [key for key in dup_keys(entry) if len(owners.get(key, ())) > 1]
    entry_reasons = review.entry_review_reasons(meta, entry)
    entry_needs_review = review.entry_needs_review(meta, entry)
    summary = marks.mark_summary(meta)
    values = [card_id]
    values += [
        fields.clean_qr_wx(entry.get(name, ""))
        if name == "qr_wx"
        else entry.get(name, "")
        for name in config.FIELDS
    ]
    values.append(config.relationship_value(meta, "nature"))
    values.append(
        _display_user(meta.get(config.COOPERATOR_FIELD, ""), user_labels)
    )
    values += [
        "、".join(_display_user(user, user_labels) for user in summary[status])
        for status in config.WECHAT_MARK_OPTIONS
    ]
    values += [
        image_count,
        "\n".join(image_paths),
        round(float(entry.get("confidence") or 0.0), 2),
        "是" if entry_needs_review else "否",
        _display_user(meta.get("reviewer", ""), user_labels),
        _display_user(meta.get("created_by", ""), user_labels),
        "；".join(entry_reasons),
        display_time(meta),
        model_label(meta),
        "是" if dup else "否",
    ]
    for col, value in enumerate(values, start=1):
        cell = ws.cell(row=row, column=col, value=value)
        cell.border = BORDER
        cell.alignment = Alignment(
            vertical="top", wrap_text=headers[col - 1] in WRAP_HEADERS
        )
        if dup:
            cell.fill = DUP_FILL
        elif entry_needs_review:
            cell.fill = REVIEW_FILL
    ws.cell(row=row, column=headers.index("置信度") + 1).number_format = "0.00"
    img_cell = ws.cell(row=row, column=headers.index("图片") + 1)
    if first_abs:
        img_cell.hyperlink = first_abs
        img_cell.font = Font(color="1F4E79", underline="single")
    ws.row_dimensions[row].height = 30


def write_ocr_rows(
    ws: Worksheet,
    start_row: int,
    meta: dict,
    images: list[dict],
    load_ocr,
) -> int:
    """Write OCR text rows and return the next free row number."""
    row = start_row
    for idx, image in enumerate(images, start=1):
        data = load_ocr(meta, image) or {}
        lines = [
            (line.get("text") or "")
            for line in (data.get("ocr") or {}).get("lines", [])
        ]
        ws.cell(row=row, column=1, value=meta["id"]).border = BORDER
        image_name = image.get("original_name") or image.get("file", "")
        ws.cell(
            row=row,
            column=2,
            value=f"{idx}. {image_name}",
        ).border = BORDER
        cell = ws.cell(row=row, column=3, value="\n".join(lines))
        cell.alignment = Alignment(vertical="top", wrap_text=True)
        cell.border = BORDER
        row += 1
    return row


def new_workbook(headers: list[str]) -> tuple[Workbook, Worksheet, Worksheet]:
    """Create a workbook with styled data and OCR sheets."""
    from .styles import style_header

    wb = Workbook()
    ws = wb.active
    ws.title = config.DATA_SHEET
    style_header(ws, headers)

    ocr_ws = wb.create_sheet(config.OCR_SHEET)
    style_header(ocr_ws, DATA_HEADERS)
    ocr_ws.column_dimensions["C"].width = 100
    return wb, ws, ocr_ws
