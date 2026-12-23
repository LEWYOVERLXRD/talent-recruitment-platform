# -*- coding: utf-8 -*-
"""评测 CLI（评测组；PROTOCOL §8 口径，所有实验共用）。

用法（仓库根目录）：
  # 完整评测：金标 + 预测 -> report JSON + markdown 摘要
  python -m ml.evaluation.run_eval --gold ml/data/samples/samples.jsonl \
      --pred ml/experiments/artifacts/pred_A_dict.jsonl \
      --split ml/data/splits/test.json \
      --out ml/experiments/artifacts/report_A_dict.json \
      [--timing ml/experiments/artifacts/timing_A_dict.json]

  # 冻结验收：仅金标完整性 + 跨分区泄漏（--pred 可省略）
  python -m ml.evaluation.run_eval --gold ml/data/samples/samples.jsonl --validate-only
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ml.evaluation import metrics
from ml.evaluation.normalize import normalize


def load_jsonl(path: str | Path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def load_split_ids(path: str | Path) -> set[str]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = data["ids"] if isinstance(data, dict) else data
    return {str(x) for x in ids}


def validate_only(gold_path: str) -> dict:
    gold = load_jsonl(gold_path)
    errors = metrics.validate_dataset(gold)
    split_dir = Path(gold_path).parent / "splits"
    leak = []
    if split_dir.exists():
        split_records = {}
        for split in ("train", "dev", "test"):
            p = split_dir / f"{split}.json"
            if p.exists():
                ids = load_split_ids(p)
                split_records[split] = [s for s in gold if str(s["id"]) in ids]
        leak = metrics.cross_partition_leak(split_records) if split_records else []
    # 全量文本重复（不区分分区时也检查 normalize 重复计数）
    norm_counts: dict[str, int] = {}
    for s in gold:
        norm_counts[normalize(s["text"])] = norm_counts.get(normalize(s["text"]), 0) + 1
    dup_texts = {k: v for k, v in norm_counts.items() if v > 1}
    return {
        "n_samples": len(gold),
        "valid": not errors and not leak,
        "n_errors": len(errors),
        "errors": errors[:20],
        "cross_partition_duplicates": leak,
        "duplicate_texts_within_partitions": {k: v for k, v in dup_texts.items()},
    }


def markdown_summary(report: dict, timing: dict | None, split: str | None) -> str:
    lines: list[str] = []
    lines.append(f"# 评测摘要（split={split or 'ALL'}）")
    lines.append("")
    lines.append(f"- 金标文档数：{report['n_gold_documents']}；预测条数：{report['n_predictions']}")
    b, e = report["boundary"], report["e2e"]
    lines.append(f"- 边界 micro P/R/F1：{b['precision']:.4f} / {b['recall']:.4f} / {b['f1']:.4f}（tp={b['tp']} fp={b['fp']} fn={b['fn']}）")
    lines.append(f"- 端到端 micro P/R/F1：{e['precision']:.4f} / {e['recall']:.4f} / {e['f1']:.4f}（tp={e['tp']} fp={e['fp']} fn={e['fn']}）")
    lines.append("")
    lines.append("| label | 金标数 | e2e P | e2e R | e2e F1 | 金标片段F1 |")
    lines.append("|---|---|---|---|---|---|")
    ctx = report["gold_span_context"]["per_label"]
    for label in metrics.LABELS:
        pl = e["per_label"][label]
        cl = ctx[label]
        lines.append(
            f"| {label} | {pl['gold_count']} | {pl['precision']:.4f} | {pl['recall']:.4f} | {pl['f1']:.4f} | {cl['f1']:.4f} |"
        )
    g = report["gold_span_context"]
    lines.append("")
    lines.append(
        f"- 金标片段语境 accuracy：{g['accuracy']:.4f}（{g['n_gold_labeled_mentions']} 条金标，漏检 {g['missing_preds']}）"
    )
    np_ = report["negplan_to_use_fp_rate"]
    ur = report["explicit_use_recall"]
    lines.append(
        f"- 否定/计划误报为已使用率：{np_['rate']:.4f}（{np_['numerator']}/{np_['denominator']}）"
    )
    lines.append(f"- 明确使用召回率：{ur['rate']:.4f}（{ur['numerator']}/{ur['denominator']}）")
    if timing:
        lines.append("")
        lines.append(
            f"- 推理耗时：mean {timing.get('mean_ms')} ms/样本，p95 {timing.get('p95_ms')} ms，device={timing.get('device')}"
        )
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="技能提及评测（PROTOCOL §8）")
    ap.add_argument("--gold", required=True, help="samples.jsonl")
    ap.add_argument("--pred", default=None, help="预测 JSONL（§7 格式；--validate-only 时可省略）")
    ap.add_argument("--split", default=None, help="ml/data/splits/<split>.json（只评该分区）")
    ap.add_argument("--out", default=None, help="报告 JSON 输出路径")
    ap.add_argument("--timing", default=None, help="timing JSON（合并进报告）")
    ap.add_argument("--validate-only", action="store_true", help="仅做金标完整性+泄漏检查")
    args = ap.parse_args(argv)

    if args.validate_only:
        result = validate_only(args.gold)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["valid"] else 1

    if not args.pred:
        print("[run_eval] 缺 --pred（或使用 --validate-only）", file=sys.stderr)
        return 2

    gold = load_jsonl(args.gold)
    preds = load_jsonl(args.pred)
    split_name = None
    if args.split:
        ids = load_split_ids(args.split)
        gold = [s for s in gold if str(s["id"]) in ids]
        preds_in = [r for r in preds if str(r["doc_id"]) in ids]
        preds_out = len(preds) - len(preds_in)
        if preds_out:
            print(f"[run_eval] 警告：{preds_out} 条预测 doc_id 不在 split 内，已排除", file=sys.stderr)
        preds = preds_in
        split_name = Path(args.split).stem

    report = metrics.summarize(gold, preds)
    timing = None
    if args.timing and Path(args.timing).exists():
        timing = json.loads(Path(args.timing).read_text(encoding="utf-8"))
        report["timing"] = timing

    text = markdown_summary(report, timing, split_name)
    print(text)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "split": split_name, **report}
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[run_eval] 报告已写入：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
