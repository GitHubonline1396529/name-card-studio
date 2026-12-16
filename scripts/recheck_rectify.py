"""Audit the rectified-OCR fallback against a local card library.

Every image is recognised again without touching `data/`: no `meta.json`,
`ocr/*.json` or `combined.txt` is rewritten. The report shows which images
would switch to the unrectified photo and how the recognised text grows.

Usage:
    python scripts/recheck_rectify.py --limit 20
    python scripts/recheck_rectify.py --suspect-only --json report.json

The script calls `CardService._recognize` on purpose: it is the code path
under audit, and a copy here would drift from production behaviour.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace


def _load(path: Path) -> dict:
    """Read a JSON document from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


def _chars(data: dict) -> int:
    """Count recognised characters in a stored OCR record."""
    lines = (data.get("ocr") or {}).get("lines") or []
    return sum(len(line.get("text") or "") for line in lines)


def _suspect_by_record(data: dict, preprocess: ModuleType) -> bool:
    """Reuse stored geometry and line boxes as a cheap prefilter."""
    meta = data.get("preprocess") or {}
    if not meta.get("rectified"):
        return False
    size = tuple(meta.get("work_size") or (0, 0))
    stub = SimpleNamespace(
        rectified=True,
        quad_ratio=float(meta.get("quad_ratio") or 0.0),
        work_size=size,
    )
    boxes = [
        line.get("box") or []
        for line in (data.get("ocr") or {}).get("lines") or []
    ]
    return preprocess.rectify_suspicion(stub, boxes) is not None


def main() -> int:
    """Run the audit and print a summary."""
    parser = argparse.ArgumentParser(
        description="Audit the rectified-OCR fallback without writing data."
    )
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--suspect-only", action="store_true")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    sys.path.insert(0, str(root))
    from src.pipeline import preprocess
    from src.services import card_service

    cards_dir = root / "data" / "cards"
    rows: list[dict] = []
    for meta_path in sorted(cards_dir.glob("*/meta.json")):
        card = meta_path.parent
        for image in _load(meta_path).get("images") or []:
            record_path = card / "ocr" / f"{image['sha256']}.json"
            if not record_path.is_file():
                continue
            stored = _load(record_path)
            if args.suspect_only and not _suspect_by_record(stored, preprocess):
                continue
            path = card / image["file"]
            started = time.perf_counter()
            prepared = preprocess.prepare(path)
            chosen, result, fallback = card_service._recognize(prepared, path)
            rows.append(
                {
                    "card": card.name,
                    "sha": image["sha256"],
                    "fallback": fallback,
                    "rectified": chosen.rectified,
                    "stored": _chars(stored),
                    "chars": len(result.full_text),
                    "seconds": round(time.perf_counter() - started, 2),
                }
            )
            if args.limit and len(rows) >= args.limit:
                break
        if args.limit and len(rows) >= args.limit:
            break

    if not rows:
        print("no OCR records matched")
        return 0

    switched = [r for r in rows if r["fallback"]]
    deltas = sorted(r["chars"] - r["stored"] for r in rows)
    print("records:", len(rows))
    print("fallback:", len(switched))
    for reason in ("area", "aspect", "edge"):
        count = sum(1 for r in switched if r["fallback"] == reason)
        if count:
            print(f"  {reason}: {count}")
    print(
        "chars delta min/median/max:",
        deltas[0],
        deltas[len(deltas) // 2],
        deltas[-1],
    )
    print(
        "seconds avg:",
        round(sum(r["seconds"] for r in rows) / len(rows), 2),
    )
    lost = [r for r in rows if r["chars"] < r["stored"]]
    print("records with less text than stored:", len(lost))

    if args.json:
        args.json.write_text(
            json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        print("wrote", args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
