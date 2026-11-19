"""Excel styling constants and header formatting."""

from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

HEADER_FILL = PatternFill("solid", fgColor="305496")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
REVIEW_FILL = PatternFill("solid", fgColor="FFF2CC")
DUP_FILL = PatternFill("solid", fgColor="FCE4D6")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

WIDTHS: dict[str, int] = {
    "ID": 44,
    "姓名": 10,
    "公司": 34,
    "部门": 12,
    "职位": 14,
    "手机": 17,
    "座机": 16,
    "传真": 16,
    "邮箱": 30,
    "网址": 26,
    "微信": 16,
    "微信二维码类型": 18,
    "微信二维码": 46,
    "地址": 46,
    "公司主营业务": 46,
    "性质": 12,
    "已加销售员": 14,
    "待通过销售员": 14,
    "已拒绝销售员": 14,
    "未加销售员": 14,
    "图片数": 8,
    "图片": 46,
    "置信度": 9,
    "需复核": 9,
    "复核员": 12,
    "上传者": 12,
    "复核原因": 42,
    "识别时间": 18,
    "模型": 26,
    "重复": 8,
}

WRAP_HEADERS = {
    "ID",
    "公司",
    "地址",
    "公司主营业务",
    "复核原因",
    "微信二维码",
    "图片",
    "模型",
}


def style_header(ws: Worksheet, headers: list[str]) -> None:
    """Write a styled, frozen header row to `ws`."""
    for idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=idx, value=header)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        cell.border = BORDER
        ws.column_dimensions[get_column_letter(idx)].width = WIDTHS.get(
            header, 16
        )
    ws.row_dimensions[1].height = 28
    ws.freeze_panes = "B2"
