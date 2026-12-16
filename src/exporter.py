"""Export the card library to Excel: meta.json is the only data source."""

from __future__ import annotations

import contextlib
import logging
import shutil
from datetime import datetime
from pathlib import Path

from openpyxl.utils import get_column_letter

from . import config
from .auth import AuthStore
from .export import duplicates, rows
from .storage.card_store import CardStore

log = logging.getLogger(__name__)


def _load_user_labels() -> dict[str, str]:
    """Return display-name labels from the existing authentication database."""
    if not config.AUTH_DB_PATH.exists():
        return {}
    try:
        return AuthStore().label_map()
    except Exception as exc:
        log.warning("Could not load user display names: %s", exc)
        return {}


def _backup_daily(path: Path) -> None:
    """Back up the old workbook once per day so history stays recoverable."""
    if not path.exists():
        return
    try:
        config.ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
        target = (
            config.ARCHIVE_DIR
            / f"{path.stem}_{datetime.now():%Y%m%d}{path.suffix}"
        )
        if target.exists():
            return
        shutil.copy2(path, target)
        log.info("Backed up the previous Excel workbook: %s", target)
    except Exception as exc:
        log.warning("Excel backup failed: %s", exc)


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(config.BASE_DIR).as_posix()
    except Exception:
        return str(path)


def export_cards(
    store: CardStore | None = None,
    path: Path | None = None,
    user_labels: dict[str, str] | None = None,
) -> Path:
    """Export every card with entries to the target workbook.

    Args:
        store: Card library to read; defaults to the configured library.
        path: Target workbook; defaults to the configured Excel path.
        user_labels: Login-name to display-label mapping; when omitted, labels
            are read from the existing authentication database if present.
    """
    store = store or CardStore()
    path = Path(path or config.EXCEL_PATH)
    labels = user_labels if user_labels is not None else _load_user_labels()
    cards = [meta for meta in store.iter_cards() if meta.get("entries")]
    cards.sort(key=lambda meta: meta.get("created_at", ""))
    owners = duplicates.build_owners(cards)

    headers = config.EXPORT_HEADERS
    wb, ws, ocr_ws = rows.new_workbook(headers)

    row = 2
    ocr_row = 2
    for meta in cards:
        card_id = meta["id"]
        images = meta.get("images", [])
        image_paths = [
            _rel(store.card_dir(card_id) / image["file"])
            if image.get("file")
            else ""
            for image in images
        ]
        first_abs = ""
        if images and images[0].get("file"):
            first_abs = str(
                (store.card_dir(card_id) / images[0]["file"]).resolve()
            )

        for entry in meta.get("entries") or [{}]:
            rows.write_data_row(
                ws,
                row,
                meta,
                entry,
                headers,
                image_count=len(images),
                image_paths=image_paths,
                first_abs=first_abs,
                owners=owners,
                user_labels=labels,
            )
            row += 1

        ocr_row = rows.write_ocr_rows(
            ocr_ws, ocr_row, meta, images, store.load_ocr
        )

    ws.auto_filter.ref = (
        f"A1:{get_column_letter(len(headers))}{max(row - 1, 1)}"
    )
    ocr_ws.freeze_panes = "A2"

    path.parent.mkdir(parents=True, exist_ok=True)
    _backup_daily(path)
    tmp = path.with_name(path.name + ".tmp.xlsx")
    try:
        wb.save(tmp)
        tmp.replace(path)
        return path
    except PermissionError:
        alt = path.with_name(
            f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}"
        )
        wb.save(alt)
        log.warning("Target Excel is locked, wrote to %s instead", alt)
        with contextlib.suppress(Exception):
            tmp.unlink(missing_ok=True)
        return alt
