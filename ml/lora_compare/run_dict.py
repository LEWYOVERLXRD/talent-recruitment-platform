# -*- coding: utf-8 -*-
"""词典基线在挑战测试集上的运行与评测（lora_compare；父 dict_baseline/rule_context 零改动）。

用法（仓库根目录）：
  python ml/lora_compare/run_dict.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parents[1]  # ml/
ROOT = ML_ROOT.parent  # 仓库根目录
sys.path.insert(0, str(ROOT))

from ml.experiments import dict_baseline
from ml.experiments import common
from ml.evaluation import metrics

CH = Path(__file__).resolve().parent / "challenge"
OUT = Path(__file__).resolve().parent / "artifacts"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    argv = [
        "--vocab", str(ML_ROOT / "data" / "skill_vocab.json"),
        "--samples", str(CH / "challenge_all.jsonl"),
        "--split", str(CH / "splits" / "test.json"),
        "--out", str(OUT / "pred_A_dict_challenge.jsonl"),
        "--timing-out", str(OUT / "timing_A_dict_challenge.json"),
    ]
    rc = dict_baseline.main(argv)
    if rc != 0:
        return rc

    rows = common.load_jsonl(CH / "challenge_all.jsonl")
    test_ids = set(common.load_split_ids(CH / "splits" / "test.json"))
    test_rows = [r for r in rows if r["id"] in test_ids]
    preds = common.load_jsonl(OUT / "pred_A_dict_challenge.jsonl")
    report = metrics.summarize(test_rows, preds)
    negplan = report["negplan_to_use_fp_rate"]
    use_recall = report["explicit_use_recall"]

    results = {
        "system": "A_dict_baseline",
        "protocol": "ml/lora_compare/PROTOCOL_LORA.md v1.0.1",
        "rules_modified": False,
        "metrics_challenge_test": {
            "e2e_micro_f1": report["e2e"]["f1"],
            "e2e_precision": report["e2e"]["precision"],
            "e2e_recall": report["e2e"]["recall"],
            "boundary_micro_f1": report["boundary"]["f1"],
            "gold_span_context_accuracy": report["gold_span_context"]["accuracy"],
            "negplan_to_use_fp": {"numerator": negplan["numerator"], "denominator": negplan["denominator"],
                                   "rate": negplan["rate"]},
            "explicit_use_recall": {"numerator": use_recall["numerator"], "denominator": use_recall["denominator"],
                                     "rate": use_recall["rate"]},
        },
        "data": {"challenge_test_rows": len(test_rows),
                 "challenge_test_mentions": report["gold_label_counts"]},
        "parameters": {"trainable_params": 0, "frozen_params": 0, "total_params": 0, "lora_meta": None},
        "checkpoint": {"path": None, "bytes": 0},
        "training": {"train_wall_seconds": 0.0},
        "inference_timing": {"device": "cpu", "peak_vram_mb": "N/A (CPU 运行，无显存指标)"},
        "env": common.env_info("cpu"),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    out = OUT / "results_A_dict.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[A_dict] 挑战测试集 e2e F1={report['e2e']['f1']:.4f}，"
          f"negplan误报 {negplan['numerator']}/{negplan['denominator']}，"
          f"use召回 {use_recall['numerator']}/{use_recall['denominator']}")
    print(f"[A_dict] 结果：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
