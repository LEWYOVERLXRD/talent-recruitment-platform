"""Exp1: skill extraction benchmark with backbone / LoRA / multi-seed support.

Full GPU mode (torch + transformers [+ peft for LoRA])::

    python ml/benchmarks/exp1_skill_ner/run_exp1.py \
        --models hfl/rbt3 hfl/chinese-roberta-wwm-ext hfl/chinese-macbert-base \
        --strategies full lora --lora-r 8 --lora-targets qv \
        --seeds 42,43,44,45,46 --out-dir results/exp1

CPU smoke mode (pure python, deterministic toy heuristic, no torch needed)::

    python ml/benchmarks/exp1_skill_ner/run_exp1.py --smoke --out-dir /tmp/exp1_smoke

All heavy ML imports are lazy and only executed in the ``torch`` backend.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    Timer,
    configure_torch_threads,
    dir_size_bytes,
    latency_stats,
    load_json,
    load_jsonl,
    sha256_file,
    write_json,
)
from ml.benchmarks.exp1_skill_ner.heuristics import predict_toy  # noqa: E402
from ml.benchmarks.exp1_skill_ner.skill_vocab import (  # noqa: E402
    ALIAS_TO_SKILL,
    SKILL_ALIASES,
    canonicalize_skill,
    find_alias_spans,
)
from ml.benchmarks.metrics import CONTEXT_LABELS, evaluate_docs  # noqa: E402

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_OUT_DIR = _REPO_ROOT / ".tmp" / "exp1_runs"
ALL_MODELS = ["hfl/rbt3", "hfl/chinese-roberta-wwm-ext", "hfl/chinese-macbert-base"]
DEFAULT_SEEDS = [42, 43, 44, 45, 46]

# Approximate architecture metadata used ONLY by the toy smoke backend to report
# plausible parameter counts when no real model is loaded.
MODEL_SPECS: Dict[str, Dict[str, int]] = {
    "hfl/rbt3": {"total_params": 37_700_000, "hidden": 768, "intermediate": 3072, "layers": 4},
    "hfl/chinese-roberta-wwm-ext": {"total_params": 102_300_000, "hidden": 768, "intermediate": 3072, "layers": 12},
    "hfl/chinese-macbert-base": {"total_params": 102_300_000, "hidden": 768, "intermediate": 3072, "layers": 12},
}

# Token classification label schema (character-level spans -> wordpiece tokens)
BIOLABELS = ["O"]
for _lbl in ["explicit_use", "team_other", "negation", "learning_plan"]:
    BIOLABELS.append(f"B_{_lbl}")
    BIOLABELS.append(f"I_{_lbl}")
LABEL2ID = {lbl: i for i, lbl in enumerate(BIOLABELS)}
ID2LABEL = {i: lbl for lbl, i in LABEL2ID.items()}

LORA_TARGETS = {
    "qv": ["query", "value"],
    "qkvo_ffn": ["query", "key", "value", "dense"],
}


def estimate_lora_params(spec: Dict[str, int], r: int, targets: str) -> int:
    h = spec["hidden"]
    inter = spec["intermediate"]
    layers = spec["layers"]
    per_layer = 0
    if targets == "qv":
        per_layer = 2 * (h * r + r * h)
    elif targets == "qkvo_ffn":
        per_layer = 4 * (h * r + r * h) + 2 * (h * r + r * inter)
    else:
        raise ValueError(targets)
    return per_layer * layers


def make_run_id(model: str, strategy: str, lora_r: Optional[int], targets: Optional[str], seed: int) -> str:
    safe_model = model.replace("/", "_").replace("-", "_")
    if strategy == "lora":
        return f"{safe_model}_lora_r{lora_r}_{targets}_seed{seed}"
    return f"{safe_model}_full_seed{seed}"


def eval_toy(
    test_docs: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], Dict[str, List[Dict[str, Any]]], List[float]]:
    from ml.benchmarks.metrics import evaluate_docs as _eval

    pred_docs: Dict[str, List[Dict[str, Any]]] = {}
    latencies: List[float] = []
    for doc in test_docs:
        t0 = time.perf_counter()
        preds = predict_toy(doc["text"])
        latencies.append((time.perf_counter() - t0) * 1000.0)
        pred_docs[doc["id"]] = preds
    metrics = _eval(test_docs, pred_docs, skills=list(SKILL_ALIASES.keys()))
    return metrics, pred_docs, latencies


# ---------------------------------------------------------------------------
# Torch backend (lazy imports)
# ---------------------------------------------------------------------------


def _require_torch(need_peft: bool) -> Tuple[Any, Any, Any]:
    try:
        import torch  # type: ignore
        import transformers  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on optional heavy deps
        raise SystemExit(
            "Exp1 torch backend requires torch and transformers "
            "(and peft for --strategies lora). Install them or use --smoke. "
            f"Import error: {exc}"
        ) from exc
    peft = None
    if need_peft:
        try:
            import peft  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise SystemExit(
                "Exp1 LoRA strategy requires peft. Install peft or use --strategy full / --smoke. "
                f"Import error: {exc}"
            ) from exc
    return torch, transformers, peft


def _char_labels_for_doc(doc: Dict[str, Any]) -> List[int]:
    labels = [0] * len(doc["text"])
    for m in doc["mentions"]:
        label = m["label"]
        if label not in CONTEXT_LABELS or label == "no_skill":
            continue
        b_id = LABEL2ID[f"B_{label}"]
        i_id = LABEL2ID[f"I_{label}"]
        s, e = int(m["start"]), int(m["end"])
        labels[s] = b_id
        for pos in range(s + 1, e):
            labels[pos] = i_id
    return labels


def _encode_docs(tokenizer: Any, docs: List[Dict[str, Any]], max_len: int) -> List[Dict[str, Any]]:
    encs = []
    for doc in docs:
        text = doc["text"]
        char_labels = _char_labels_for_doc(doc)
        enc = tokenizer(
            text,
            return_offsets_mapping=True,
            truncation=True,
            max_length=max_len,
            add_special_tokens=True,
        )
        offsets = enc["offset_mapping"]
        labels: List[int] = []
        for (s, e), special in zip(offsets, enc.sequence_ids()):
            if special != 0 or s == e:
                labels.append(-100)
                continue
            lab = 0
            if s < len(char_labels):
                lab = char_labels[s]
                if lab == 0:
                    for p in range(s, min(e, len(char_labels))):
                        if char_labels[p] != 0:
                            lab = char_labels[p]
                            # inside-token continuation -> I label if B
                            if ID2LABEL[lab].startswith("B_"):
                                lab = LABEL2ID["I_" + ID2LABEL[lab][2:]]
                            break
            labels.append(lab)
        enc.pop("offset_mapping", None)
        enc["labels"] = labels
        enc["doc_id"] = doc["id"]
        encs.append(enc)
    return encs


def _decode_predictions(text: str, offsets: Sequence[Tuple[int, int]], label_ids: Sequence[int]) -> List[Dict[str, Any]]:
    preds: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None

    def flush() -> None:
        nonlocal cur
        if cur is None:
            return
        s, e, ctx = cur["start"], cur["end"], cur["context"]
        raw = text[s:e]
        skill = ALIAS_TO_SKILL.get(raw)
        if skill is None:
            hits = find_alias_spans(text[s:e])
            if hits:
                skill = hits[0]["skill"]
                s = s + int(hits[0]["start"])
                e = s + (int(hits[0]["end"]) - int(hits[0]["start"]))
            else:
                skill = canonicalize_skill(raw)
        preds.append({"start": int(s), "end": int(e), "skill": skill, "context": ctx, "text": raw})
        cur = None

    for (s, e), lid in zip(offsets, label_ids):
        name = ID2LABEL[int(lid)]
        if name == "O" or name == "IGNORE" or s == e:
            flush()
            continue
        prefix, ctx = name.split("_", 1)
        if prefix == "B_" or cur is None or cur["context"] != ctx or cur["last_end"] != s:
            flush()
            cur = {"start": s, "end": e, "context": ctx, "last_end": e}
        else:
            cur["end"] = e
            cur["last_end"] = e
    flush()
    return preds


def _predict_torch(
    model: Any,
    tokenizer: Any,
    docs: List[Dict[str, Any]],
    torch: Any,
    device: str,
    max_len: int,
    batch_size: int = 16,
) -> List[List[Dict[str, Any]]]:
    model.eval()
    results: List[List[Dict[str, Any]]] = []
    with torch.no_grad():
        for i in range(0, len(docs), batch_size):
            batch_docs = docs[i : i + batch_size]
            for doc in batch_docs:
                enc = tokenizer(
                    doc["text"],
                    return_offsets_mapping=True,
                    truncation=True,
                    max_length=max_len,
                    add_special_tokens=True,
                )
                offsets = enc["offset_mapping"]
                input_ids = torch.tensor([enc["input_ids"]], dtype=torch.long, device=device)
                attn = torch.tensor([enc["attention_mask"]], dtype=torch.long, device=device)
                logits = model(input_ids=input_ids, attention_mask=attn).logits[0]
                label_ids = logits.argmax(dim=-1).tolist()
                results.append(_decode_predictions(doc["text"], offsets, label_ids))
    return results


def train_and_eval_torch(
    args: argparse.Namespace,
    train_docs: List[Dict[str, Any]],
    test_docs: List[Dict[str, Any]],
    model_name: str,
    strategy: str,
    seed: int,
) -> Dict[str, Any]:
    need_peft = strategy == "lora"
    torch, transformers, peft = _require_torch(need_peft)
    configure_torch_threads()
    from torch.utils.data import DataLoader  # type: ignore

    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    tokenizer = transformers.AutoTokenizer.from_pretrained(model_name)
    encs = _encode_docs(tokenizer, train_docs, args.max_len)

    def collate(batch: List[Dict[str, Any]]) -> Dict[str, Any]:
        max_len = max(len(b["input_ids"]) for b in batch)
        input_ids, attn, labels = [], [], []
        for b in batch:
            pad = max_len - len(b["input_ids"])
            input_ids.append(b["input_ids"] + [tokenizer.pad_token_id] * pad)
            attn.append(b["attention_mask"] + [0] * pad)
            labels.append(b["labels"] + [-100] * pad)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }

    gen = torch.Generator()
    gen.manual_seed(seed)
    loader = DataLoader(encs, batch_size=args.batch_size, shuffle=True, collate_fn=collate, generator=gen)

    _model_kwargs = dict(num_labels=len(BIOLABELS), id2label=ID2LABEL, label2id=LABEL2ID)
    try:
        # transformers >= 5 enables Hub kernels by default; keep 100% offline/local.
        model = transformers.AutoModelForTokenClassification.from_pretrained(
            model_name, use_kernels=False, **_model_kwargs
        )
    except TypeError:  # older transformers without use_kernels kwarg
        model = transformers.AutoModelForTokenClassification.from_pretrained(
            model_name, **_model_kwargs
        )
    if strategy == "lora":
        lora_cfg = peft.LoraConfig(
            task_type=peft.TaskType.TOKEN_CLS,
            r=args.lora_r,
            lora_alpha=2 * args.lora_r,
            lora_dropout=0.1,
            target_modules=LORA_TARGETS[args.lora_targets],
            bias="none",
        )
        model = peft.get_peft_model(model, lora_cfg)
    model.to(device)

    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lora_lr if need_peft else args.lr, weight_decay=0.01)
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    model.train()
    final_loss = 0.0
    for _epoch in range(args.epochs):
        for batch in loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            optimizer.zero_grad()
            out = model(**batch)
            loss = out.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            final_loss = float(loss.detach().cpu())
    train_time_s = time.perf_counter() - t0
    peak_gpu_mem_mb = (
        float(torch.cuda.max_memory_allocated() / (1024 * 1024)) if torch.cuda.is_available() else 0.0
    )

    # checkpoint bytes
    checkpoint_bytes = 0
    if strategy == "lora":
        ckpt_dir = Path(args.out_dir) / "checkpoints" / make_run_id(model_name, strategy, args.lora_r, args.lora_targets, seed)
        ckpt_dir.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(ckpt_dir)
        checkpoint_bytes = dir_size_bytes(ckpt_dir)
    else:
        for p in model.state_dict().values():
            if hasattr(p, "numel"):
                checkpoint_bytes += int(p.numel() * p.element_size())
        if args.save_ckpts:
            ckpt_dir = Path(args.out_dir) / "checkpoints" / make_run_id(model_name, strategy, None, None, seed)
            ckpt_dir.mkdir(parents=True, exist_ok=True)
            torch.save(model.state_dict(), ckpt_dir / "model.pt")

    # predictions + latencies (batch=1)
    preds = _predict_torch(model, tokenizer, test_docs, torch, device, args.max_len)
    pred_docs = {doc["id"]: preds[i] for i, doc in enumerate(test_docs)}
    metrics = evaluate_docs(test_docs, pred_docs, skills=list(SKILL_ALIASES.keys()))

    lat = {"cpu": None, "gpu": None}
    lat_device = device
    for i, doc in enumerate(test_docs[: args.latency_docs]):
        enc = tokenizer(doc["text"], return_tensors="pt", truncation=True, max_length=args.max_len).to(device)
        if torch.cuda.is_available() and device == "cuda":
            torch.cuda.synchronize()
        t0 = time.perf_counter()
        with torch.no_grad():
            model(**enc)
        if torch.cuda.is_available() and device == "cuda":
            torch.cuda.synchronize()
        lat.setdefault("_gpu_times", []).append((time.perf_counter() - t0) * 1000.0)
    if lat_device == "cuda":
        lat["gpu"] = latency_stats(lat.pop("_gpu_times", []))
    else:
        lat["cpu"] = latency_stats(lat.pop("_gpu_times", []))
    # CPU latency measurement when trained on GPU: move a copy to CPU briefly
    if device == "cuda":
        model_cpu = model.to("cpu")
        cpu_times: List[float] = []
        for doc in test_docs[: min(args.latency_docs, 20)]:
            enc = tokenizer(doc["text"], return_tensors="pt", truncation=True, max_length=args.max_len)
            t0 = time.perf_counter()
            with torch.no_grad():
                model_cpu(**enc)
            cpu_times.append((time.perf_counter() - t0) * 1000.0)
        lat["cpu"] = latency_stats(cpu_times)
        model.to(device)

    return {
        "pred_docs": pred_docs,
        "metrics": metrics,
        "latency": lat,
        "train": {
            "train_docs": len(train_docs),
            "epochs": args.epochs,
            "train_time_s": train_time_s,
            "peak_gpu_mem_mb": peak_gpu_mem_mb,
            "trainable_params": int(trainable),
            "total_params": int(total),
            "trainable_ratio": trainable / total if total else 0.0,
            "checkpoint_bytes": int(checkpoint_bytes),
            "final_train_loss": final_loss,
        },
        "backend": "torch",
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exp1 skill NER training/evaluation")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--models", nargs="+", default=None, help="backbone model ids")
    parser.add_argument("--strategies", nargs="+", choices=["full", "lora"], default=None)
    parser.add_argument("--lora-r", type=int, choices=[4, 8, 16], default=8)
    parser.add_argument("--lora-targets", choices=["qv", "qkvo_ffn"], default="qv")
    parser.add_argument("--seeds", default=None, help="comma separated seeds, default 42,43,44,45,46")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=5e-5)
    parser.add_argument("--lora-lr", type=float, default=1e-3, help="Learning rate for LoRA adapters (higher than full fine-tune lr)")
    parser.add_argument("--max-len", type=int, default=256)
    parser.add_argument("--latency-docs", type=int, default=68)
    parser.add_argument("--backend", choices=["auto", "torch", "toy"], default="auto")
    parser.add_argument("--smoke", action="store_true", help="CPU deterministic toy smoke mode (no torch needed)")
    parser.add_argument("--save-ckpts", action="store_true", help="persist full checkpoints (large)")
    return parser.parse_args(argv)


def resolve_config(args: argparse.Namespace) -> argparse.Namespace:
    if args.smoke:
        if args.models is None:
            args.models = ["hfl/rbt3"]
        if args.strategies is None:
            args.strategies = ["lora"]
        if args.seeds is None:
            args.seeds = "42"
        args.epochs = min(args.epochs, 1)
    else:
        if args.models is None:
            args.models = list(ALL_MODELS)
        if args.strategies is None:
            args.strategies = ["full", "lora"]
        if args.seeds is None:
            args.seeds = ",".join(str(s) for s in DEFAULT_SEEDS)
    if args.backend == "auto":
        args.backend = "toy" if args.smoke else "torch"
    return args


def run_one(
    args: argparse.Namespace,
    train_docs: List[Dict[str, Any]],
    test_docs: List[Dict[str, Any]],
    model_name: str,
    strategy: str,
    seed: int,
    dataset_sha256: str,
) -> Dict[str, Any]:
    run_id = make_run_id(model_name, strategy, args.lora_r if strategy == "lora" else None,
                         args.lora_targets if strategy == "lora" else None, seed)
    if args.backend == "toy":
        with Timer() as train_timer:
            # tiny deterministic "fit" pass over the training split (toy backend)
            for doc in train_docs:
                predict_toy(doc["text"])
        spec = MODEL_SPECS.get(model_name, MODEL_SPECS["hfl/rbt3"])
        if strategy == "lora":
            trainable = estimate_lora_params(spec, args.lora_r, args.lora_targets)
            checkpoint_bytes = trainable * 4 + 4096
        else:
            trainable = spec["total_params"]
            checkpoint_bytes = spec["total_params"] * 4
        total = spec["total_params"]
        latencies: List[float] = []
        pred_docs: Dict[str, List[Dict[str, Any]]] = {}
        for doc in test_docs:
            t0 = time.perf_counter()
            preds = predict_toy(doc["text"])
            latencies.append(max(1e-6, (time.perf_counter() - t0) * 1000.0))
            pred_docs[doc["id"]] = preds
        metrics = evaluate_docs(test_docs, pred_docs, skills=list(SKILL_ALIASES.keys()))
        train_info = {
            "train_docs": len(train_docs),
            "epochs": args.epochs,
            "train_time_s": train_timer.elapsed_s,
            "peak_gpu_mem_mb": 0.0,
            "trainable_params": int(trainable),
            "total_params": int(total),
            "trainable_ratio": trainable / total if total else 0.0,
            "checkpoint_bytes": int(checkpoint_bytes),
            "final_train_loss": None,
            "notes": "toy heuristic smoke backend; param counts estimated from architecture metadata",
        }
        latency = {"cpu": latency_stats(latencies), "gpu": None}
        backend = "toy_heuristic"
    else:
        res = train_and_eval_torch(args, train_docs, test_docs, model_name, strategy, seed)
        metrics = res["metrics"]
        train_info = res["train"]
        latency = res["latency"]
        backend = res["backend"]

    run = {
        "run_id": run_id,
        "experiment": "exp1_skill_ner",
        "dataset": "resume_skill_v2",
        "dataset_sha256": dataset_sha256,
        "backend": backend,
        "model": model_name,
        "strategy": strategy,
        "lora_r": args.lora_r if strategy == "lora" else None,
        "lora_targets": args.lora_targets if strategy == "lora" else None,
        "seed": seed,
        "config": {
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "lr": args.lr,
            "max_len": args.max_len,
            "smoke": bool(args.smoke),
        },
        "train": train_info,
        "metrics": {k: v for k, v in metrics.items() if k != "per_doc"},
        "latency": latency,
        "per_doc": metrics["per_doc"],
    }
    return run


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = resolve_config(parse_args(argv))
    data_dir = Path(args.data_dir)
    jsonl_path = data_dir / "resume_skill_v2.jsonl"
    if not jsonl_path.exists():
        raise SystemExit(f"Dataset not found: {jsonl_path}. Run gen_dataset.py first.")
    docs = load_jsonl(jsonl_path)
    train_docs = [d for d in docs if d["split"] == "train"]
    test_docs = [d for d in docs if d["split"] == "test"]
    seeds = [int(s.strip()) for s in str(args.seeds).split(",") if s.strip()]
    dataset_sha = sha256_file(jsonl_path)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    written: List[str] = []
    for model_name in args.models:
        for strategy in args.strategies:
            for seed in seeds:
                run = run_one(args, train_docs, test_docs, model_name, strategy, seed, dataset_sha)
                path = out_dir / f"run_{run['run_id']}.json"
                write_json(path, run)
                written.append(str(path))
                m = run["metrics"]
                print(
                    json.dumps(
                        {
                            "run_id": run["run_id"],
                            "backend": run["backend"],
                            "boundary_f1": round(m["boundary_f1"], 4),
                            "e2e_micro_f1": round(m["e2e_micro_f1"], 4),
                            "context_accuracy": round(m["context_accuracy"], 4),
                            "neg_plan_fp_rate": round(m["neg_plan_fp_rate"], 4),
                            "explicit_usage_recall": round(m["explicit_usage_recall"], 4),
                            "train_time_s": round(run["train"]["train_time_s"], 4),
                        },
                        ensure_ascii=False,
                    )
                )
    print(f"wrote {len(written)} run files to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
