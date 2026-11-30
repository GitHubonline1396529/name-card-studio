"""Evaluate field accuracy on a small hand-labelled sample.

Prepare a labels file with one object per image; only the fields you list are
scored:

    [
      {
        "file": "card_01.jpg",
        "expected": {
          "name": "张三",
          "company": "北京示例科技有限公司",
          "mobile": "13800138000"
        }
      }
    ]

`python tests/card_factory.py` writes such a file next to its generated
photos. Hand-labelled real cards can live in `input/labels.json`.

Usage:
    python scripts/run_eval.py                    # read samples/labels.json
    python scripts/run_eval.py --no-llm           # score rules only
    python scripts/run_eval.py --labels input/labels.json --no-llm
    python scripts/run_eval.py --report output/report.md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src import config
from src.llm import extractor as llm_extract
from src.llm.local_server import LocalServerManager
from src.pipeline import fields, merge, preprocess, qr
from src.pipeline import ocr as ocr_engine
from src.providers import ProviderStore, select_llm_config
from src.providers.models import LLMConfig

REPORT_FIELDS = [
    "name",
    "company",
    "department",
    "title",
    "mobile",
    "landline",
    "fax",
    "email",
    "website",
    "wechat",
    "qr_wx_type",
    "qr_wx",
    "address",
]


def evaluate(
    labels: list[dict],
    base_dir: Path,
    use_llm: bool,
    cfg: LLMConfig | None = None,
) -> tuple[dict, list[str]]:
    """Score extraction against the labelled expectations.

    Args:
        labels: Entries with a file name and the expected field values.
        base_dir: Directory holding the labelled images.
        use_llm: Whether the LLM pass is part of the run.
        cfg: Selected provider settings; `None` keeps rules only.

    Returns:
        Per-field statistics plus timing and backend details, and a list of
        report lines describing every mistake.
    """
    extractor = llm_extract.LLMExtractor(cfg) if (use_llm and cfg) else None

    stats = {
        f: {"correct": 0, "total": 0, "false_positive": 0}
        for f in REPORT_FIELDS
    }
    lines: list[str] = []
    started = time.perf_counter()
    card_times: list[float] = []

    for item in labels:
        path = base_dir / item["file"]
        if not path.exists():
            lines.append(f"⚠ 找不到图片：{path}")
            continue
        card_started = time.perf_counter()
        prep = preprocess.prepare(path)
        ocr = ocr_engine.run(prep.image)
        rule = fields.extract(ocr.full_text)
        llm = (
            extractor.extract(ocr.full_text, rule.values) if extractor else None
        )
        result = merge.merge(
            ocr.full_text, rule, llm, ocr.mean_score, ocr.min_score
        )
        qr.fill_record(result.record, qr.scan(prep.image_hd))
        card_s = time.perf_counter() - card_started
        card_times.append(card_s)

        lines.append(
            f"\n## {item['file']}  置信度 {result.confidence}"
            f"  OCR {ocr.mean_score:.3f}  耗时 {card_s:.1f}s"
        )
        for field in REPORT_FIELDS:
            expected = (item.get("expected") or {}).get(field, "")
            actual = result.record.get(field, "")
            if not expected:
                if actual:
                    stats[field]["false_positive"] += 1
                    lines.append(
                        f"- {config.FIELD_HEADERS[field]}: 多识别 → {actual}"
                    )
                continue
            stats[field]["total"] += 1
            ok = merge.norm(expected) == merge.norm(actual)
            if ok:
                stats[field]["correct"] += 1
                lines.append(f"- {config.FIELD_HEADERS[field]}: ✅ {actual}")
            else:
                lines.append(
                    f"- {config.FIELD_HEADERS[field]}: ❌ "
                    f"期望 `{expected}` 实际 `{actual}`"
                )

    if extractor:
        extractor.close()

    stats["_elapsed"] = time.perf_counter() - started
    stats["_cards"] = card_times
    stats["_backend"] = cfg.backend if cfg else "rule"
    stats["_model"] = cfg.model if cfg else ""
    return stats, lines


def main() -> int:
    """Run the evaluation and print a summary.

    Returns:
        Process exit code, `1` when labelled images are missing.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--labels",
        type=Path,
        default=ROOT / "samples" / "labels.json",
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=None,
        help="图片所在目录；默认与标注文件同目录",
    )
    parser.add_argument(
        "--provider",
        default=None,
        help="Provider ID 或名称；省略时按优先级选择",
    )
    parser.add_argument(
        "--llm",
        default=None,
        help="旧别名：接受 Provider ID、auto 或 off",
    )
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()

    labels_path = (
        args.labels if args.labels.is_absolute() else ROOT / args.labels
    )
    if not labels_path.exists():
        print(
            f"未找到 {labels_path}，先运行 python tests/card_factory.py "
            "生成样例，或用 --labels 指定标注文件。"
        )
        return 2

    selected = args.provider or args.llm
    use_llm = not args.no_llm and selected != "off"
    provider = None if selected in (None, "off", "auto") else selected
    store = ProviderStore()
    manager = LocalServerManager(store)
    cfg = None
    if use_llm:
        try:
            cfg = select_llm_config(provider, store=store)
            if cfg.is_local:
                manager.ensure_running(cfg.backend)
                cfg = manager.resolve_model(cfg)
        except Exception as exc:
            print(f"错误：{exc}")
            return 2

    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    base_dir = args.dir or labels_path.parent
    if not base_dir.is_absolute():
        base_dir = ROOT / base_dir
    try:
        stats, detail = evaluate(labels, base_dir, use_llm=use_llm, cfg=cfg)
    finally:
        manager.stop_all()

    print(f"\n后端 {stats['_backend']} / {stats['_model']}")
    print("\n字段准确率")
    print("-" * 46)
    total_ok = total_all = 0
    for field in REPORT_FIELDS:
        s = stats[field]
        if not s["total"]:
            continue
        acc = s["correct"] / s["total"]
        total_ok += s["correct"]
        total_all += s["total"]
        extra = f"  误报 {s['false_positive']}" if s["false_positive"] else ""
        print(
            f"{config.FIELD_HEADERS[field]:<4} "
            f"{s['correct']}/{s['total']}  {acc:6.1%}{extra}"
        )
    if total_all:
        print("-" * 46)
        print(
            f"{'总体':<5} {total_ok}/{total_all}  {total_ok / total_all:6.1%}"
        )
    print(f"用时 {stats['_elapsed']:.1f}s")
    cards = stats.get("_cards") or []
    if cards:
        print(f"单卡平均 {sum(cards) / len(cards):.1f}s（含 OCR 与二维码）")

    body = "\n".join(detail)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            "# 名片字段评估报告\n" + body + "\n", encoding="utf-8"
        )
        print(f"明细已写入 {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
