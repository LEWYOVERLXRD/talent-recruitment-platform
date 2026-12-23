# -*- coding: utf-8 -*-
"""LoRA 对照实验入口（lora_compare；PROTOCOL_LORA.md §3/§4 预注册实现）。

用法（仓库根目录，纯 CPU）：
  python ml/lora_compare/run_experiment.py --system full --seed 42
  python ml/lora_compare/run_experiment.py --system lora --seed 42

- 训练数据：父 train(237) ∪ 挑战 train；验证：父 dev(50) ∪ 挑战 dev；测试：挑战 test（主口径）+ 父 test（参考）
- 模型选择：dev 端到端 F1（evaluation.metrics.compute_e2e_f1，与父实验同一实现），max
- 超参（预注册）：epochs=5, batch=8, max_len=160, AdamW；full lr=3e-5，lora lr=1e-3
- 回读一致性验收：磁盘重载后重推理，预测记录须与训练期最优模型逐条一致
- 产物：ml/lora_compare/artifacts/{full_ckpt|lora_ckpt}/、pred_*_challenge.jsonl、results_<system>.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch

ML_ROOT = Path(__file__).resolve().parents[1]  # ml/
ROOT = ML_ROOT.parent  # 仓库根目录
sys.path.insert(0, str(ROOT))

from ml.experiments import common
from ml.experiments.model import SkillModel, build_pretrained_backbone
from ml.experiments.predict import run_inference, write_timing
from ml.experiments.train import collate, compute_loss, make_batches, prepare_samples
from ml.evaluation import metrics

BASE_MODEL = "hfl/rbt3"  # 固定基座：本地缓存，与父实验同一快照（sha 0aa0527f…bf75c）
EPOCHS = 5
BATCH_SIZE = 8
MAX_LEN = 160
LR = {"full": 3e-5, "lora": 1e-3}
SYSTEM_NAME = {"full": "FULL_finetune", "lora": "LORA_frozen_base"}


def load_rows(path: Path) -> list[dict]:
    return common.load_jsonl(path)


def load_ids(path: Path) -> set[str]:
    return set(common.load_split_ids(path))


def record_key(r: dict) -> tuple:
    return (r["doc_id"], r["skill"], r["start"], r["end"], r["label"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=["full", "lora"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--outdir", default=str(Path(__file__).resolve().parent / "artifacts"))
    args = ap.parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    system = args.system
    seed = args.seed

    # ---------------- 数据（两系统完全相同：同文件、同拼接、同序） ----------------
    parent_rows = load_rows(ML_ROOT / "data" / "samples" / "samples.jsonl")
    ch_rows = load_rows(Path(__file__).resolve().parent / "challenge" / "challenge_all.jsonl")
    p_train = load_ids(ML_ROOT / "data" / "splits" / "train.json")
    p_dev = load_ids(ML_ROOT / "data" / "splits" / "dev.json")
    p_test = load_ids(ML_ROOT / "data" / "splits" / "test.json")
    c_splits = Path(__file__).resolve().parent / "challenge" / "splits"
    c_train, c_dev, c_test = load_ids(c_splits / "train.json"), load_ids(c_splits / "dev.json"), load_ids(c_splits / "test.json")

    train_rows = [r for r in parent_rows if r["id"] in p_train] + [r for r in ch_rows if r["id"] in c_train]
    dev_rows = [r for r in parent_rows if r["id"] in p_dev] + [r for r in ch_rows if r["id"] in c_dev]
    test_ch = [r for r in ch_rows if r["id"] in c_test]
    test_parent = [r for r in parent_rows if r["id"] in p_test]

    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, use_fast=True)

    # ---------------- 模型构建（固定基座） ----------------
    common.set_seed(seed)
    if system == "lora":
        from ml.lora_compare.lora_model import build_lora_model, freeze_base, load_adapter, param_stats, save_adapter

        model, lora_meta = build_lora_model(lambda: build_pretrained_backbone(BASE_MODEL))
        stats = param_stats(model)
    else:
        from ml.lora_compare.lora_model import load_full, param_stats, save_full

        model = SkillModel(build_pretrained_backbone(BASE_MODEL))
        lora_meta = None
        stats = param_stats(model)

    prepared_train, st_train = prepare_samples(train_rows, tokenizer, MAX_LEN)
    prepared_dev, st_dev = prepare_samples(dev_rows, tokenizer, MAX_LEN)
    pad_id = getattr(tokenizer, "pad_token_id", 0) or 0

    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR[system])

    def gold_flat(rows):
        return [{"doc_id": str(s["id"]), "start": m["start"], "end": m["end"], "label": m["label"]}
                for s in rows for m in s.get("mentions") or [] if m.get("label") is not None]

    # ---------------- 训练（两系统共用循环，仅 lr 不同；批序由 seed 决定，完全一致） ----------------
    history = []
    best_f1 = None
    best_state = None
    t_train_start = time.perf_counter()
    for epoch in range(1, EPOCHS + 1):
        model.train()
        batches = make_batches(prepared_train, BATCH_SIZE, shuffle=True, seed=seed * 1000 + epoch)
        ep_loss = n_b = 0
        for batch in batches:
            optimizer.zero_grad()
            input_ids, attention, bio, spans, ctx_gold = collate(batch, pad_id)
            loss, span_loss, ctx_loss = compute_loss(model, (input_ids, attention, bio, spans, ctx_gold), pad_id)
            loss.backward()
            optimizer.step()
            ep_loss += loss.item()
            n_b += 1
        model.eval()
        with torch.no_grad():
            dev_batches = make_batches(prepared_dev, BATCH_SIZE, shuffle=False, seed=0)
            dl = dn = 0
            for batch in dev_batches:
                input_ids, attention, bio, spans, ctx_gold = collate(batch, pad_id)
                loss, _, _ = compute_loss(model, (input_ids, attention, bio, spans, ctx_gold), pad_id)
                dl += loss.item()
                dn += 1
            dev_records, _ = run_inference(model, tokenizer, dev_rows, "eval", max_len=MAX_LEN)
            dev_f1 = metrics.compute_e2e_f1(gold_flat(dev_rows), dev_records)["e2e_f1"]
        history.append({
            "epoch": epoch,
            "train_loss": round(ep_loss / max(n_b, 1), 6),
            "dev_loss": round(dl / max(dn, 1), 6),
            "dev_e2e_f1": round(dev_f1, 6),
        })
        if best_f1 is None or dev_f1 > best_f1:
            best_f1 = dev_f1
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    train_seconds = time.perf_counter() - t_train_start
    assert best_state is not None
    model.load_state_dict(best_state)
    model.eval()

    # ---------------- 保存检查点（增量文件大小在此分叉） ----------------
    config = {
        "system": SYSTEM_NAME[system], "base_model": BASE_MODEL,
        "seed": seed, "epochs": EPOCHS, "batch_size": BATCH_SIZE, "max_len": MAX_LEN,
        "lr": LR[system], "train_rows": len(train_rows), "dev_rows": len(dev_rows),
        "selection": "dev_e2e_f1(max)", "best_dev_e2e_f1": round(best_f1, 6),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    if system == "lora":
        ckpt_path = outdir / "lora_ckpt" / "adapter.pt"
        info = save_adapter(model, ckpt_path, {**config, **(lora_meta or {})})
    else:
        ckpt_path = outdir / "full_ckpt" / "model.pt"
        info = save_full(model, ckpt_path, config)
    ckpt_bytes = ckpt_path.stat().st_size

    # ---------------- 训练期最优模型的预测（挑战 test + 父 test 参考） ----------------
    with torch.no_grad():
        preds_ch, ms_ch = run_inference(model, tokenizer, test_ch, SYSTEM_NAME[system], max_len=MAX_LEN)
        preds_parent, ms_parent = run_inference(model, tokenizer, test_parent, SYSTEM_NAME[system], max_len=MAX_LEN)

    pred_path = outdir / f"pred_{system}_challenge.jsonl"
    with open(pred_path, "w", encoding="utf-8", newline="\n") as f:
        for r in preds_ch:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_timing(outdir / f"timing_{system}_challenge.json", SYSTEM_NAME[system], ms_ch,
                device="cpu", peak_memory=common.peak_memory_stats("cpu"))
    with open(outdir / f"pred_{system}_parent_test.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in preds_parent:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # ---------------- 回读一致性验收（磁盘重载 → 重推理 → 逐条比对） ----------------
    if system == "lora":
        reloaded, _ = build_lora_model(lambda: build_pretrained_backbone(BASE_MODEL))
        load_adapter(reloaded, ckpt_path)
    else:
        reloaded, _ = load_full(lambda: build_pretrained_backbone(BASE_MODEL), ckpt_path)
    reloaded.eval()
    with torch.no_grad():
        reload_preds_ch, _ = run_inference(reloaded, tokenizer, test_ch, SYSTEM_NAME[system], max_len=MAX_LEN)
    readback_ok = [record_key(r) for r in reload_preds_ch] == [record_key(r) for r in preds_ch]
    readback_detail = {
        "n_records_in_memory": len(preds_ch),
        "n_records_reloaded": len(reload_preds_ch),
        "identical": readback_ok,
    }

    # ---------------- 评测（父 evaluation 零改动） ----------------
    report = metrics.summarize(test_ch, preds_ch)
    negplan = report["negplan_to_use_fp_rate"]
    use_recall = report["explicit_use_recall"]

    results = {
        "system": SYSTEM_NAME[system],
        "protocol": "ml/lora_compare/PROTOCOL_LORA.md v1.0.1",
        "seed": seed,
        "data": {
            "train_rows": len(train_rows), "dev_rows": len(dev_rows),
            "challenge_test_rows": len(test_ch), "challenge_test_mentions": report["gold_label_counts"],
            "parent_test_rows": len(test_parent),
        },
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
        "parent_test_reference": {
            "e2e_micro_f1": metrics.summarize(test_parent, preds_parent)["e2e"]["f1"],
        },
        "training": {
            "epochs": EPOCHS, "lr": LR[system], "batch_size": BATCH_SIZE, "max_len": MAX_LEN,
            "train_wall_seconds": round(train_seconds, 3),
            "per_epoch": history,
            "best_dev_e2e_f1": round(best_f1, 6),
            "train_mentions": st_train,
        },
        "parameters": {**stats, "lora_meta": lora_meta},
        "checkpoint": {**info, "path": str(ckpt_path), "bytes": ckpt_bytes},
        "readback_consistency": readback_detail,
        "inference_timing": {
            "challenge_test_mean_ms": round(sum(ms_ch) / len(ms_ch), 3) if ms_ch else 0.0,
            "device": "cpu",
            "peak_vram_mb": "N/A (CPU 运行，无显存指标)",
        },
        "env": common.env_info("cpu"),
        "argv": sys.argv[1:],
    }
    out_json = outdir / f"results_{system}.json"
    out_json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[{system}] 训练 {train_seconds:.1f}s，best dev e2e F1={best_f1:.4f}")
    print(f"[{system}] 挑战测试集 e2e F1={report['e2e']['f1']:.4f}，"
          f"negplan误报 {negplan['numerator']}/{negplan['denominator']}，"
          f"use召回 {use_recall['numerator']}/{use_recall['denominator']}")
    print(f"[{system}] 可训练参数 {stats['trainable_params']:,} / 冻结 {stats['frozen_params']:,}，"
          f"ckpt {ckpt_bytes:,} B，回读一致 {readback_ok}")
    print(f"[{system}] 结果：{out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
