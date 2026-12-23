# -*- coding: utf-8 -*-
"""训练入口：smoke / jobft(B) / resumeft(C)。

用法（仓库根目录，须先冻结测试集，见 PROTOCOL §5）：
  python -m ml.experiments.train --mode smoke --seed 42 --epochs 3 --batch-size 16 --lr 1e-3
  python -m ml.experiments.train --mode jobft --seed 42 --epochs 3 --batch-size 8 --lr 3e-5
  python -m ml.experiments.train --mode resumeft --seed 42 --epochs 3 --batch-size 8 --lr 3e-5

- smoke：随机小配置 + 字符 tokenizer，简历 train split 训 span+context 两头（system=smoke_random）。
- jobft(B)：预训练 backbone（默认 hfl/rbt3），仅在 ml/data/job_proxy 上训 span 头（无语境监督）。
- resumeft(C)：同 backbone，train split 训两头；按 dev e2e F1 选模型
  （惰性导入 evaluation.metrics，评测组并行开发，不可用时退化为 dev loss 并记录）。

产物：ml/experiments/artifacts/<mode>_ckpt/（config.json + model.pt [+ char_tokenizer.json]）
      ml/experiments/artifacts/<mode>_train_log.json
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from pathlib import Path

import torch
import torch.nn.functional as F

ML_ROOT = Path(__file__).resolve().parents[1]  # ml/
REPO_ROOT = ML_ROOT.parent
sys.path.insert(0, str(REPO_ROOT))

from ml.experiments import common, predict as predict_mod
from ml.experiments.model import (
    SkillModel,
    build_pretrained_backbone,
    build_tiny_backbone,
    save_checkpoint,
)

DATA_DIR = ML_ROOT / "data"
TEST_MANIFEST = DATA_DIR / "splits" / "test_manifest.json"

SYSTEM_NAMES = {"smoke": "smoke_random", "jobft": "B_jobft", "resumeft": "C_resumeft"}

MODE_DEFAULTS = {
    "smoke": {"epochs": 3, "batch_size": 16, "lr": 1e-3, "max_len": 128},
    "jobft": {"epochs": 3, "batch_size": 8, "lr": 3e-5, "max_len": 128},
    "resumeft": {"epochs": 3, "batch_size": 8, "lr": 3e-5, "max_len": 128},
}

EVALUATOR_CANDIDATES = ["compute_e2e_f1", "e2e_f1", "compute_metrics", "evaluate"]


# ---------------------------------------------------------------- 评测模块惰性导入（评测组并行开发）

def load_e2e_evaluator():
    """返回 (fn, None) 或 (None, 原因)。约定签名 fn(gold_flat, pred_flat) -> dict，
    gold/pred 为 [{doc_id,start,end,label}] 扁平列表（PROTOCOL §8 端到端口径）。"""
    try:
        mod = importlib.import_module("ml.evaluation.metrics")
    except ImportError as e:
        return None, f"ml.evaluation.metrics 不可导入：{e}"
    for name in EVALUATOR_CANDIDATES:
        fn = getattr(mod, name, None)
        if callable(fn):
            return fn, None
    return None, "ml.evaluation.metrics 存在但未找到已知入口函数（候选：" + ", ".join(EVALUATOR_CANDIDATES) + "）"


def call_e2e_evaluator(fn, dev_samples: list[dict], records: list[dict]):
    """调用评测函数并抽取 micro F1；任何异常向上抛由调用方退化处理。"""
    gold = [
        {"doc_id": str(s["id"]), "start": m["start"], "end": m["end"], "label": m["label"]}
        for s in dev_samples
        for m in (s.get("mentions") or [])
        if m.get("label") is not None
    ]
    pred = [
        {"doc_id": r["doc_id"], "start": r["start"], "end": r["end"], "label": r["label"]}
        for r in records
    ]
    metrics = fn(gold, pred)
    if not isinstance(metrics, dict):
        raise TypeError(f"评测函数返回类型 {type(metrics).__name__}，预期 dict")
    for key in ("e2e_f1", "f1", "micro_f1", "overall_f1"):
        if key in metrics:
            return float(metrics[key])
    raise KeyError(f"评测结果 dict 中未找到 F1 键（keys={list(metrics.keys())}）")


# ---------------------------------------------------------------- 样本准备与批处理

def prepare_samples(samples: list[dict], tokenizer, max_len: int) -> list[dict]:
    """编码为训练记录：input_ids / attention_mask / bio 标签（-100=不监督）/
    金标 token 级 ctx_spans（teacher forcing）与 ctx 金标标签（缺 label 的 mention 跳过语境监督）。"""
    prepared = []
    n_span_mentions = 0
    n_ctx_mentions = 0
    for s in samples:
        enc = predict_mod.encode_texts(tokenizer, [s["text"]], max_len=max_len)
        input_ids = list(enc["input_ids"][0])
        attention = list(enc["attention_mask"][0])
        offsets = [tuple(x) for x in enc["offset_mapping"][0]]
        special = enc.get("special_tokens_mask")
        special = special[0] if special else None
        bio = []
        for i in range(len(input_ids)):
            is_special = bool(special[i]) if special and i < len(special) else (offsets[i][0] >= offsets[i][1])
            bio.append(-100 if is_special else common.BIO2ID["O"])
        ctx_spans: list[tuple[int, int]] = []
        ctx_gold: list[int] = []
        for m in s.get("mentions") or []:
            sp = common.char_span_to_token_span(offsets, m["start"], m["end"])
            if sp is None:
                continue
            ts, te = sp
            for i in range(ts, te):
                bio[i] = common.BIO2ID["B"] if i == ts else common.BIO2ID["I"]
            n_span_mentions += 1
            if m.get("label") is not None:
                ctx_spans.append((ts, te))
                ctx_gold.append(common.CTX2ID[m["label"]])
                n_ctx_mentions += 1
        prepared.append(
            {
                "id": str(s["id"]),
                "input_ids": input_ids,
                "attention_mask": attention,
                "bio": bio,
                "ctx_spans": ctx_spans,
                "ctx_gold": ctx_gold,
            }
        )
    return prepared, {"n_span_mentions": n_span_mentions, "n_ctx_mentions": n_ctx_mentions}


def make_batches(prepared: list[dict], batch_size: int, shuffle: bool, seed: int) -> list[list[dict]]:
    items = list(prepared)
    if shuffle:
        import random

        rng = random.Random(seed)
        rng.shuffle(items)
    return [items[i : i + batch_size] for i in range(0, len(items), batch_size)]


def collate(batch: list[dict], pad_id: int):
    B = len(batch)
    T = max(len(b["input_ids"]) for b in batch)
    input_ids = torch.full((B, T), pad_id, dtype=torch.long)
    attention = torch.zeros((B, T), dtype=torch.long)
    bio = torch.full((B, T), -100, dtype=torch.long)
    for i, b in enumerate(batch):
        L = len(b["input_ids"])
        input_ids[i, :L] = torch.tensor(b["input_ids"], dtype=torch.long)
        attention[i, :L] = torch.tensor(b["attention_mask"], dtype=torch.long)
        bio[i, :L] = torch.tensor(b["bio"], dtype=torch.long)
    spans = [list(b["ctx_spans"]) for b in batch]
    ctx_gold = [g for b in batch for g in b["ctx_gold"]]
    return input_ids, attention, bio, spans, ctx_gold


def compute_loss(model, batch, pad_id):
    input_ids, attention, bio, spans, ctx_gold = batch
    out = model(input_ids=input_ids, attention_mask=attention, spans=spans)
    span_logits = out["token_logits"]
    span_loss = F.cross_entropy(
        span_logits.reshape(-1, len(common.BIO_TAGS)), bio.reshape(-1), ignore_index=-100
    )
    ctx_loss = None
    if ctx_gold:
        ctx_logits = out["context_logits"]
        if ctx_logits is not None and ctx_logits.shape[0] == len(ctx_gold):
            ctx_loss = F.cross_entropy(
                ctx_logits,
                torch.tensor(ctx_gold, dtype=torch.long, device=ctx_logits.device),
            )
    loss = span_loss if ctx_loss is None else span_loss + ctx_loss
    return loss, span_loss, ctx_loss


# ---------------------------------------------------------------- 训练主循环（可被单测复用）

def train_run(
    mode: str,
    samples_train: list[dict],
    samples_dev: list[dict] | None,
    tokenizer,
    backbone: torch.nn.Module,
    seed: int,
    epochs: int,
    batch_size: int,
    lr: float,
    max_len: int,
    outdir: Path,
    model_name: str | None,
    evaluator_fn=None,
    evaluator_note: str | None = None,
    device: str | torch.device = "cpu",
) -> dict:
    system_name = SYSTEM_NAMES[mode]
    outdir = Path(outdir)
    ckpt_dir = outdir / f"{mode}_ckpt"
    common.set_seed(seed)
    device = common.ensure_device(device)  # 显式设备：非法/不可用直接抛错，不静默回退
    model = SkillModel(backbone)
    model.to(device)  # 模型与批次同设备（见训练循环 .to(device)）
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    pad_id = getattr(tokenizer, "pad_token_id", 0) or 0

    prepared_train, stats_train = prepare_samples(samples_train, tokenizer, max_len)
    prepared_dev, stats_dev = (
        prepare_samples(samples_dev, tokenizer, max_len) if samples_dev else ([], {"n_span_mentions": 0, "n_ctx_mentions": 0})
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr)

    # 模型选择准则：resumeft 用 dev e2e F1（评测模块可用时），否则 dev loss；
    # smoke/jobft 用最后 epoch（链路验证 / 无 dev 集监督）。
    if mode == "resumeft" and samples_dev:
        if evaluator_fn is not None:
            criterion, better = "dev_e2e_f1", "max"
        else:
            criterion, better = "dev_loss", "min"
    else:
        criterion, better = "last_epoch", None

    history = []
    best = None
    best_state = None
    t_start = time.time()

    def batch_to_device(batch):
        """collate 后把张量搬到训练设备（模型与批次同设备的唯一入口，训练/dev 两路共用）。"""
        input_ids, attention, bio, spans, ctx_gold = collate(batch, pad_id)
        return (input_ids.to(device), attention.to(device), bio.to(device), spans, ctx_gold)

    for epoch in range(1, epochs + 1):
        model.train()
        batches = make_batches(prepared_train, batch_size, shuffle=True, seed=seed * 1000 + epoch)
        ep_loss = ep_span = ep_ctx = 0.0
        n_b = 0
        for batch in batches:
            optimizer.zero_grad()
            loss, span_loss, ctx_loss = compute_loss(model, batch_to_device(batch), pad_id)
            loss.backward()
            optimizer.step()
            ep_loss += loss.item()
            ep_span += span_loss.item()
            ep_ctx += ctx_loss.item() if ctx_loss is not None else 0.0
            n_b += 1
        entry = {
            "epoch": epoch,
            "train_loss": round(ep_loss / max(n_b, 1), 6),
            "train_span_loss": round(ep_span / max(n_b, 1), 6),
            "train_ctx_loss": round(ep_ctx / max(n_b, 1), 6),
            "epoch_seconds": None,
        }
        if samples_dev and prepared_dev:
            model.eval()
            with torch.no_grad():
                dev_batches = make_batches(prepared_dev, batch_size, shuffle=False, seed=0)
                dl = ds = dc = 0.0
                dn = 0
                for batch in dev_batches:
                    loss, span_loss, ctx_loss = compute_loss(model, batch_to_device(batch), pad_id)
                    dl += loss.item()
                    ds += span_loss.item()
                    dc += ctx_loss.item() if ctx_loss is not None else 0.0
                    dn += 1
                entry["dev_loss"] = round(dl / max(dn, 1), 6)
                entry["dev_span_loss"] = round(ds / max(dn, 1), 6)
                entry["dev_ctx_loss"] = round(dc / max(dn, 1), 6)
            if evaluator_fn is not None and mode == "resumeft":
                try:
                    records, _ = predict_mod.run_inference(
                        model, tokenizer, samples_dev, system_name, max_len=max_len
                    )
                    entry["dev_e2e_f1"] = round(call_e2e_evaluator(evaluator_fn, samples_dev, records), 6)
                except Exception as e:  # 评测模块接口未就绪：本 epoch 无 F1，整体退化为 dev loss
                    entry["dev_e2e_f1"] = None
                    entry["dev_e2e_f1_error"] = f"{type(e).__name__}: {e}"
        t_ep = time.time() - t_start
        entry["epoch_seconds"] = round(t_ep, 3)
        history.append(entry)

        if criterion == "dev_e2e_f1" and entry.get("dev_e2e_f1") is not None:
            score = entry["dev_e2e_f1"]
        elif criterion == "dev_loss":
            score = entry.get("dev_loss")
        else:
            score = None
        if better == "max" and score is not None and (best is None or score > best):
            best, best_state, best_epoch = score, _clone_state(model), epoch
        elif better == "min" and score is not None and (best is None or score < best):
            best, best_state, best_epoch = score, _clone_state(model), epoch
    duration = time.time() - t_start

    if best_state is not None:
        model.load_state_dict(best_state)
        final_epoch_saved = best_epoch
    else:
        final_epoch_saved = epochs

    config = {
        "mode": mode,
        "system_name": system_name,
        "tokenizer": "char" if hasattr(tokenizer, "itos") else "hf",
        "backbone": "tiny" if hasattr(tokenizer, "itos") else (model_name or "hfl/rbt3"),
        "vocab_size": tokenizer.vocab_size,
        "max_len": max_len,
        "bio_tags": common.BIO_TAGS,
        "context_labels": common.CONTEXT_LABELS,
        "seed": seed,
        "trained_on": str(device),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    save_checkpoint(model, ckpt_dir, config)
    if hasattr(tokenizer, "itos"):
        tokenizer.save(ckpt_dir / "char_tokenizer.json")

    log = {
        "mode": mode,
        "system_name": system_name,
        "seed": seed,
        "epochs": epochs,
        "batch_size": batch_size,
        "lr": lr,
        "max_len": max_len,
        "model_name": model_name,
        "data": {
            "n_train_samples": len(samples_train),
            "n_dev_samples": len(samples_dev or []),
            "train_mentions": stats_train,
            "dev_mentions": stats_dev,
        },
        "per_epoch": history,
        "model_selection": {
            "criterion": criterion,
            "evaluator_available": evaluator_fn is not None,
            "evaluator_note": evaluator_note,
            "best_score": best,
            "saved_epoch": final_epoch_saved,
        },
        "device": str(device),
        "peak_memory": common.peak_memory_stats(device),
        "duration_seconds": round(duration, 3),
        "env": common.env_info(device),
        "argv": sys.argv[1:],
    }
    log_path = outdir / f"{mode}_train_log.json"
    outdir.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    peak = log["peak_memory"]
    peak_desc = (
        f"peak VRAM {peak['peak_vram_mb']} MB"
        if peak.get("peak_vram_mb") is not None
        else f"peak RSS {peak.get('cpu_peak_rss_mb')} MB"
    )
    print(
        f"[train:{mode}] 完成：{epochs} epochs，{round(duration,1)}s，device={device}，{peak_desc}，"
        f"ckpt={ckpt_dir}，log={log_path}"
    )
    return log


def _clone_state(model) -> dict:
    return {k: v.detach().clone() for k, v in model.state_dict().items()}


# ---------------------------------------------------------------- CLI 与真实数据门槛

def check_data_ready() -> list[str]:
    """真实训练门槛（PROTOCOL §5：test_manifest.json 存在 = 测试集冻结）。返回缺失文件列表。"""
    missing = []
    if not TEST_MANIFEST.exists():
        missing.append(str(TEST_MANIFEST.relative_to(ML_ROOT)))
    return missing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="技能抽取模型训练（smoke/jobft/resumeft）")
    ap.add_argument("--mode", required=True, choices=["smoke", "jobft", "resumeft"])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--epochs", type=int, default=None)
    ap.add_argument("--batch-size", type=int, default=None)
    ap.add_argument("--lr", type=float, default=None)
    ap.add_argument("--outdir", default=str(ML_ROOT / "experiments" / "artifacts"))
    ap.add_argument("--model", default="hfl/rbt3", help="预训练 backbone（jobft/resumeft）")
    ap.add_argument("--max-len", type=int, default=None)
    ap.add_argument(
        "--device",
        default="auto",
        help="显式设备：auto|cpu|cuda|cuda:N（默认 auto；显式指定 CUDA 而 CUDA 不可用会直接报错）",
    )
    args = ap.parse_args(argv)

    defaults = MODE_DEFAULTS[args.mode]
    epochs = args.epochs if args.epochs is not None else defaults["epochs"]
    batch_size = args.batch_size if args.batch_size is not None else defaults["batch_size"]
    lr = args.lr if args.lr is not None else defaults["lr"]
    max_len = args.max_len if args.max_len is not None else defaults["max_len"]

    missing = check_data_ready()
    if missing:
        print(
            f"[train:{args.mode}] 真实训练门槛未满足（PROTOCOL §5：测试集须先冻结）：缺 {missing}。"
            "数据/标注拆分组并行开发中，数据冻结后再运行 smoke/jobft/resumeft。",
            file=sys.stderr,
        )
        return 2

    if args.mode in ("smoke", "resumeft"):
        samples_path = DATA_DIR / "samples" / "samples.jsonl"
        train_ids = common.load_split_ids(DATA_DIR / "splits" / "train.json")
        dev_ids = common.load_split_ids(DATA_DIR / "splits" / "dev.json")
        samples = common.load_jsonl(samples_path)
        samples_train = common.filter_by_ids(samples, train_ids)
        samples_dev = common.filter_by_ids(samples, dev_ids)
    else:  # jobft：仅边界监督的岗位代理语料（PROTOCOL §6）
        samples_path = DATA_DIR / "job_proxy" / "job_proxy.jsonl"
        samples_train = common.load_jsonl(samples_path)
        samples_dev = None

    if args.mode == "smoke":
        tokenizer = common.CharTokenizer.build([s["text"] for s in samples_train])
        backbone = build_tiny_backbone(tokenizer.vocab_size)
        model_name = None
    else:
        from transformers import AutoTokenizer

        tokenizer = AutoTokenizer.from_pretrained(args.model, use_fast=True)
        backbone = build_pretrained_backbone(args.model)
        model_name = args.model

    evaluator_fn, note = (None, None)
    if args.mode == "resumeft":
        evaluator_fn, note = load_e2e_evaluator()
        if evaluator_fn is None:
            print(f"[train:resumeft] 评测模块不可用，退化为按 dev loss 选模型：{note}", file=sys.stderr)

    log = train_run(
        args.mode,
        samples_train,
        samples_dev,
        tokenizer,
        backbone,
        seed=args.seed,
        epochs=epochs,
        batch_size=batch_size,
        lr=lr,
        max_len=max_len,
        outdir=Path(args.outdir),
        model_name=model_name,
        evaluator_fn=evaluator_fn,
        evaluator_note=note,
        device=args.device,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
