# -*- coding: utf-8 -*-
"""汇总三系统结果 → ml/lora_compare/artifacts/results.json（机器可读）+ markdown 摘要。

用法（仓库根目录）：
  python ml/lora_compare/collect_results.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # 仓库根目录
sys.path.insert(0, str(ROOT))

OUT = Path(__file__).resolve().parent / "artifacts"


def main() -> int:
    results = {}
    for name in ("A_dict", "full", "lora"):
        path = OUT / f"results_{name}.json"
        results[name] = json.loads(path.read_text(encoding="utf-8"))

    def m(name):
        return results[name]["metrics_challenge_test"]

    summary = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "protocol": "ml/lora_compare/PROTOCOL_LORA.md v1.0.1",
        "test_set": "ml/lora_compare/challenge splits/test.json（39 文档 / 45 金标提及；五类标签 10/10/10/10/5）",
        "systems": {
            "A_dict": {
                "e2e_micro_f1": m("A_dict")["e2e_micro_f1"],
                "negplan_to_use_fp": m("A_dict")["negplan_to_use_fp"],
                "explicit_use_recall": m("A_dict")["explicit_use_recall"],
                "trainable_params": 0,
                "checkpoint_bytes": 0,
                "train_wall_seconds": 0.0,
            },
            "FULL_finetune": {
                "e2e_micro_f1": m("full")["e2e_micro_f1"],
                "negplan_to_use_fp": m("full")["negplan_to_use_fp"],
                "explicit_use_recall": m("full")["explicit_use_recall"],
                "trainable_params": results["full"]["parameters"]["trainable_params"],
                "checkpoint_bytes": results["full"]["checkpoint"]["bytes"],
                "train_wall_seconds": results["full"]["training"]["train_wall_seconds"],
            },
            "LORA_frozen_base": {
                "e2e_micro_f1": m("lora")["e2e_micro_f1"],
                "negplan_to_use_fp": m("lora")["negplan_to_use_fp"],
                "explicit_use_recall": m("lora")["explicit_use_recall"],
                "trainable_params": results["lora"]["parameters"]["trainable_params"],
                "checkpoint_bytes": results["lora"]["checkpoint"]["bytes"],
                "train_wall_seconds": results["lora"]["training"]["train_wall_seconds"],
            },
        },
        "readback_consistency": {
            "full": results["full"]["readback_consistency"]["identical"],
            "lora": results["lora"]["readback_consistency"]["identical"],
        },
        "cpu_vram": "N/A（纯 CPU 运行，无显存指标）",
        "details": results,
    }
    out = OUT / "results.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# LoRA 对照结果摘要（挑战测试集）",
        "",
        "| 系统 | e2e micro F1 | negplan误报(分子/分母) | use召回(分子/分母) | 可训练参数 | 检查点字节 | 训练耗时(s) | 回读一致 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for key, label in (("A_dict", "A 词典基线"), ("FULL_finetune", "FULL 全量微调"), ("LORA_frozen_base", "LORA 冻结基座")):
        s = summary["systems"][key]
        rb = "—" if key == "A_dict" else str(summary["readback_consistency"]["full" if key == "FULL_finetune" else "lora"])
        lines.append(
            f"| {label} | {s['e2e_micro_f1']:.4f} | {s['negplan_to_use_fp']['numerator']}/{s['negplan_to_use_fp']['denominator']} | "
            f"{s['explicit_use_recall']['numerator']}/{s['explicit_use_recall']['denominator']} | "
            f"{s['trainable_params']:,} | {s['checkpoint_bytes']:,} | {s['train_wall_seconds']} | {rb} |"
        )
    text = "\n".join(lines)
    print(text)
    print(f"\n[collect] 机器可读结果：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
