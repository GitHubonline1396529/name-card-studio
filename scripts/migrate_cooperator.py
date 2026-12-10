"""One-shot normalization of legacy card metadata for `cooperator`.

The migration is idempotent: cards that already carry a string `cooperator`
are skipped. Missing or malformed values are replaced with an empty string,
which means "unassigned"; the script never assigns a card to a user.

Usage:
    python scripts/migrate_cooperator.py --dry-run
    python scripts/migrate_cooperator.py
    python scripts/migrate_cooperator.py --no-backup

Stop the WebUI before a real run and keep the backup until the new version
has been checked.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config
from src.core.fs import atomic_json


def plan(meta: dict) -> dict:
    """Return the `cooperator` field to add or normalize for one card.

    Args:
        meta: Decoded `meta.json` object.

    Returns:
        An empty dict when the card already has a string `cooperator`, or a
        mapping that resets a missing or malformed value to an empty string.
    """
    value = meta.get(config.COOPERATOR_FIELD)
    if config.COOPERATOR_FIELD in meta and isinstance(value, str):
        return {}
    return {config.COOPERATOR_FIELD: config.COOPERATOR_DEFAULT}


def migrate_card(path: Path) -> tuple[dict, dict] | None:
    """Plan the changes of one card file without writing it.

    Args:
        path: Path to a `meta.json` file.

    Returns:
        A `(meta, changes)` pair, or `None` when the file is unreadable.
    """
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(meta, dict) or not meta.get("id"):
        return None
    return meta, plan(meta)


def backup_data() -> Path:
    """Copy the card library and its index into a timestamped directory.

    Returns:
        The backup directory. Only `cards/` and `index.json` are copied;
        thumbnails and the auth database are not needed to undo this
        metadata-only migration.
    """
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = config.DATA_DIR / "backups" / f"cooperator-{stamp}"
    target.mkdir(parents=True, exist_ok=True)
    if config.CARDS_DIR.exists():
        shutil.copytree(config.CARDS_DIR, target / "cards")
    if config.INDEX_PATH.exists():
        shutil.copy2(config.INDEX_PATH, target / "index.json")
    return target


def run(dry_run: bool, backup: bool) -> int:
    """Normalize the `cooperator` field on every readable card.

    Args:
        dry_run: Only report the cards that would change.
        backup: Copy the library before writing anything.

    Returns:
        Process exit code, zero when every card was processed.
    """
    cards_dir = config.CARDS_DIR
    if not cards_dir.exists():
        print(f"卡片目录不存在：{cards_dir}")
        return 1

    plans: list[tuple[Path, dict, dict]] = []
    unreadable = 0
    for meta_path in sorted(cards_dir.glob("*/meta.json")):
        result = migrate_card(meta_path)
        if result is None:
            unreadable += 1
            continue
        meta, changes = result
        if changes:
            plans.append((meta_path, meta, changes))

    if dry_run:
        print(f"预览：{len(plans)} 张卡片需要补齐，{unreadable} 张无法读取。")
        for path, meta, changes in plans[:10]:
            fields = "、".join(changes)
            print(f"  {meta.get('id', path.parent.name)[:16]}  {fields}")
        if len(plans) > 10:
            print(f"  ... 还有 {len(plans) - 10} 张")
        return 0 if not unreadable else 1

    if not plans:
        print(f"没有需要补齐的卡片，跳过 {unreadable} 张无法读取的卡片。")
        return 0 if not unreadable else 1

    if backup:
        target = backup_data()
        print(f"已备份到：{target}")

    failed = 0
    for path, meta, changes in plans:
        try:
            meta.update(changes)
            atomic_json(path, meta)
        except Exception as exc:
            failed += 1
            print(f"  写入失败 {path.parent.name}: {exc}")

    print(
        f"补齐完成：更新 {len(plans) - failed} 张，失败 {failed} 张，"
        f"跳过 {unreadable} 张无法读取的卡片。"
    )
    return 0 if not failed and not unreadable else 1


def main(argv: list[str] | None = None) -> int:
    """Parse command line options and run the migration."""
    parser = argparse.ArgumentParser(
        description="为旧卡补齐 cooperator 字段，默认保持未指派"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只显示会改哪些卡片，不写文件也不备份",
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="真实迁移前不复制 data/cards 与 index.json",
    )
    args = parser.parse_args(argv)
    return run(dry_run=args.dry_run, backup=not args.no_backup)


if __name__ == "__main__":
    raise SystemExit(main())
