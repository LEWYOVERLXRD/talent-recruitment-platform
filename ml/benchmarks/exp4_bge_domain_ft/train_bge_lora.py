"""Exp4: domain contrastive fine-tuning of BAAI/bge-small-zh-v1.5.

Loss: in-batch InfoNCE / MultipleNegativesRankingLoss with hard negatives:
for each anchor (jd_text), candidates are all positives and hard negatives in
the batch; the positive is at its own index. Temperature default 0.05.

Backends
--------
- ``torch``: real fine-tuning of sentence embedding model with LoRA (peft) or
  full fine-tuning; lazy imports of torch / transformers / peft.
- ``toy``: pure numpy deterministic InfoNCE training on hashing embeddings,
  learning a lightweight linear adapter (``toy_adapter.npz``). Used for CPU
  smoke tests without torch.

Smoke::

    python ml/benchmarks/exp4_bge_domain_ft/train_bge_lora.py --smoke --out-dir /tmp/exp4_smoke

GPU::

    python ml/benchmarks/exp4_bge_domain_ft/train_bge_lora.py \
        --base-model BAAI/bge-small-zh-v1.5 --strategy lora --lora-r 8 \
        --epochs 3 --batch-size 32 --out-dir results/exp4_bge
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    configure_torch_threads,  # noqa: E402
    dir_size_bytes,
    hash_embed_one,
    load_jsonl,
    l2_normalize,
    sha256_file,
    write_json,
)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_OUT_DIR = _REPO_ROOT / ".tmp" / "exp4_bge"
BGE_MODEL = "BAAI/bge-small-zh-v1.5"
TOY_DIM = 64


# ---------------------------------------------------------------------------
# Toy numpy InfoNCE adapter (CPU smoke)
# ---------------------------------------------------------------------------


def _hash_matrix(texts: Sequence[str], dim: int = TOY_DIM) -> np.ndarray:
    return np.stack([hash_embed_one(t, dim=dim) for t in texts], axis=0).astype(np.float64)


def _normalize_rows(x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    norms = np.where(norms > 1e-12, norms, 1.0)
    return x / norms, norms


def _infonce_loss_and_grads(
    xa: np.ndarray,
    xp: np.ndarray,
    xn: np.ndarray,
    W: np.ndarray,
    temperature: float,
) -> Tuple[float, np.ndarray, Dict[str, float]]:
    """One InfoNCE step; returns loss, dW and diagnostics (numpy, float64).

    Model: e(x) = normalize(x @ W); candidates = [positives; hard negatives].
    """
    A_raw = xa @ W
    P_raw = xp @ W
    N_raw = xn @ W
    A, norm_a = _normalize_rows(A_raw)
    P, norm_p = _normalize_rows(P_raw)
    N, norm_n = _normalize_rows(N_raw)
    C = np.concatenate([P, N], axis=0)  # (2B, d)
    B = A.shape[0]
    logits = (A @ C.T) / temperature
    logits_max = logits.max(axis=1, keepdims=True)
    exp_logits = np.exp(logits - logits_max)
    sum_exp = exp_logits.sum(axis=1, keepdims=True)
    probs = exp_logits / sum_exp
    log_probs_diag = np.log(np.clip(probs[np.arange(B), np.arange(B)], 1e-300, None))
    loss = float(-log_probs_diag.mean())
    dlogits = probs.copy()
    dlogits[np.arange(B), np.arange(B)] -= 1.0
    dlogits /= (B * temperature)

    dA = dlogits @ C  # (B, d) through normalized anchor
    dC = dlogits.T @ A  # (2B, d)
    # backprop through L2 normalisation: dx = (dy - y*(dy.y)) / norm
    dA_raw = (dA - A * np.sum(dA * A, axis=1, keepdims=True)) / norm_a
    dP_n = dC[:B]
    dN_n = dC[B:]
    dP_raw = (dP_n - P * np.sum(dP_n * P, axis=1, keepdims=True)) / norm_p
    dN_raw = (dN_n - N * np.sum(dN_n * N, axis=1, keepdims=True)) / norm_n
    dW = xa.T @ dA_raw + xp.T @ dP_raw + xn.T @ dN_raw

    with np.errstate(divide="ignore", invalid="ignore"):
        pos_sim = float(np.mean(np.sum(A * P, axis=1)))
        neg_sim = float(np.mean(np.sum(A * N, axis=1)))
    diag = {
        "pos_cos": pos_sim,
        "hard_neg_cos": neg_sim,
        "train_acc": float(np.mean(logits.argmax(axis=1) == np.arange(B))),
    }
    return loss, dW, diag


def train_toy_adapter(
    triplets: Sequence[Dict[str, Any]],
    dim: int = TOY_DIM,
    epochs: int = 3,
    batch_size: int = 32,
    lr: float = 0.05,
    temperature: float = 0.05,
    seed: int = 42,
    max_triplets: Optional[int] = None,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Deterministically train a linear adapter W on hash embeddings via InfoNCE."""
    rows = list(triplets)
    if max_triplets is not None:
        rows = rows[:max_triplets]
    jd = _hash_matrix([r["jd_text"] for r in rows], dim=dim)
    pos = _hash_matrix([r["pos_resume"] for r in rows], dim=dim)
    neg = _hash_matrix([r["hard_neg_resume"] for r in rows], dim=dim)
    n = len(rows)
    rng = np.random.default_rng(seed)
    W = np.eye(dim, dtype=np.float64)
    init_loss, _, init_diag = _infonce_loss_and_grads(
        jd[: min(batch_size, n)], pos[: min(batch_size, n)], neg[: min(batch_size, n)], W, temperature
    )
    steps = 0
    last_diag: Dict[str, float] = init_diag
    for _epoch in range(epochs):
        perm = rng.permutation(n)
        for start in range(0, n, batch_size):
            idx = perm[start : start + batch_size]
            if len(idx) < 2:
                continue
            loss, dW, diag = _infonce_loss_and_grads(jd[idx], pos[idx], neg[idx], W, temperature)
            # gradient clipping for stability
            grad_norm = float(np.linalg.norm(dW))
            max_norm = 5.0
            if grad_norm > max_norm:
                dW *= max_norm / grad_norm
            W -= lr * dW
            last_diag = diag
            steps += 1
    final_loss, _, final_diag = _infonce_loss_and_grads(jd, pos, neg, W, temperature)
    info = {
        "backend": "toy_numpy",
        "dim": int(dim),
        "epochs": int(epochs),
        "batch_size": int(batch_size),
        "lr": float(lr),
        "temperature": float(temperature),
        "seed": int(seed),
        "n_triplets": n,
        "steps": steps,
        "init_batch_loss": float(init_loss),
        "final_full_loss": float(final_loss),
        "final_pos_cos": final_diag["pos_cos"],
        "final_hard_neg_cos": final_diag["hard_neg_cos"],
        "final_train_acc": final_diag["train_acc"],
        "trainable_params": int(dim * dim),
    }
    return W, info


def load_toy_adapter(path: Path) -> np.ndarray:
    data = np.load(path)
    return np.asarray(data["W"], dtype=np.float64)


class ToyAdapterEmbedder:
    """Hash embedding + learned linear adapter (matches train_toy_adapter)."""

    is_fallback = True

    def __init__(self, W: np.ndarray, name: str = "toy_numpy_domain_adapter") -> None:
        self.W = np.asarray(W, dtype=np.float64)
        self.dim = int(self.W.shape[0])
        self.name = f"{name}_d{self.dim}"

    def encode(self, texts: Sequence[str], is_query: bool = False) -> np.ndarray:
        X = _hash_matrix(texts, dim=self.dim)
        Y = l2_normalize((X @ self.W).astype(np.float32))
        return Y


# ---------------------------------------------------------------------------
# Real torch backend (lazy imports)
# ---------------------------------------------------------------------------


def train_torch(args: argparse.Namespace, triplets: Sequence[Dict[str, Any]], out_dir: Path) -> Dict[str, Any]:
    try:
        import torch  # type: ignore
        import transformers  # type: ignore
    except Exception as exc:  # pragma: no cover - optional heavy deps
        raise SystemExit(
            "Exp4 torch backend requires torch and transformers "
            "(and peft for --strategy lora). Install them or use --smoke. "
            f"Import error: {exc}"
        ) from exc
    peft = None
    if args.strategy == "lora":
        try:
            import peft  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise SystemExit(f"Exp4 LoRA strategy requires peft: {exc}") from exc

    configure_torch_threads()
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    tokenizer = transformers.AutoTokenizer.from_pretrained(args.base_model)
    try:
        base = transformers.AutoModel.from_pretrained(args.base_model, use_kernels=False)
    except TypeError:  # older transformers without use_kernels kwarg
        base = transformers.AutoModel.from_pretrained(args.base_model)
    if args.strategy == "lora":
        target_map = {
            "qv": ["query", "value"],
            "qkvo_ffn": ["query", "key", "value", "dense"],
        }
        lora_cfg = peft.LoraConfig(
            task_type=peft.TaskType.FEATURE_EXTRACTION,
            r=args.lora_r,
            lora_alpha=2 * args.lora_r,
            lora_dropout=0.1,
            target_modules=target_map[args.lora_targets],
            bias="none",
        )
        model = peft.get_peft_model(base, lora_cfg)
    else:
        model = base
    model.to(device)

    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    loss_fn = torch.nn.CrossEntropyLoss()

    def encode(texts: List[str]) -> Any:
        enc = tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=args.max_len,
            return_tensors="pt",
        ).to(device)
        out = model(**enc)
        cls = out.last_hidden_state[:, 0, :]
        return torch.nn.functional.normalize(cls, p=2, dim=-1)

    rows = list(triplets)
    # deterministic epoch order
    gen = torch.Generator()
    gen.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    losses: List[float] = []
    model.train()
    for _epoch in range(args.epochs):
        order = torch.randperm(len(rows), generator=gen).tolist()
        for start in range(0, len(order), args.batch_size):
            batch = [rows[i] for i in order[start : start + args.batch_size]]
            if len(batch) < 2:
                continue
            anchor = encode([r["jd_text"] for r in batch])
            pos = encode([r["pos_resume"] for r in batch])
            neg = encode([r["hard_neg_resume"] for r in batch])
            cands = torch.cat([pos, neg], dim=0)
            logits = (anchor @ cands.T) / args.temperature
            labels = torch.arange(anchor.size(0), device=device)
            loss = loss_fn(logits, labels)
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(float(loss.detach().cpu()))
    train_time_s = time.perf_counter() - t0
    peak_mem = float(torch.cuda.max_memory_allocated() / (1024 * 1024)) if torch.cuda.is_available() else 0.0

    if args.strategy == "lora":
        adapter_dir = out_dir / "adapter"
        adapter_dir.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(adapter_dir)
        artifact_path = adapter_dir
        artifact_bytes = dir_size_bytes(adapter_dir)
    else:
        weights_path = out_dir / "model_full.pt"
        torch.save(model.state_dict(), weights_path)
        artifact_path = weights_path
        artifact_bytes = weights_path.stat().st_size
    return {
        "backend": "torch",
        "device": device,
        "base_model": args.base_model,
        "strategy": args.strategy,
        "lora_r": args.lora_r if args.strategy == "lora" else None,
        "lora_targets": args.lora_targets if args.strategy == "lora" else None,
        "trainable_params": int(trainable),
        "total_params": int(total),
        "trainable_ratio": trainable / total if total else 0.0,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "lr": args.lr,
        "temperature": args.temperature,
        "n_triplets": len(rows),
        "initial_loss": losses[0] if losses else None,
        "final_loss": float(np.mean(losses[-max(1, len(losses) // 5):])) if losses else None,
        "loss_first": losses[0] if losses else None,
        "loss_last": losses[-1] if losses else None,
        "train_time_s": train_time_s,
        "peak_gpu_mem_mb": peak_mem,
        "artifact_path": str(artifact_path),
        "artifact_bytes": int(artifact_bytes),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exp4 BGE domain contrastive fine-tuning")
    parser.add_argument("--data", default=str(DEFAULT_DATA_DIR / "bge_train_triplets.jsonl"))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--base-model", default=BGE_MODEL)
    parser.add_argument("--strategy", choices=["lora", "full"], default="lora")
    parser.add_argument("--lora-r", type=int, choices=[4, 8, 16], default=8)
    parser.add_argument("--lora-targets", choices=["qv", "qkvo_ffn"], default="qv")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--temperature", type=float, default=0.05)
    parser.add_argument("--max-len", type=int, default=128)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--backend", choices=["auto", "torch", "toy"], default="auto")
    parser.add_argument("--smoke", action="store_true", help="CPU numpy toy backend smoke training")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.backend == "auto":
        args.backend = "toy" if args.smoke else "torch"
    data_path = Path(args.data)
    if not data_path.exists():
        raise SystemExit(f"Triplets not found: {data_path}. Run gen_dataset.py first.")
    triplets = load_jsonl(data_path)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.backend == "toy":
        t0 = time.perf_counter()
        W, info = train_toy_adapter(
            triplets,
            dim=TOY_DIM,
            epochs=min(args.epochs, 3) if args.smoke else args.epochs,
            batch_size=min(args.batch_size, 32),
            lr=0.05,
            temperature=args.temperature,
            seed=args.seed,
            max_triplets=256 if args.smoke else None,
        )
        train_time_s = time.perf_counter() - t0
        adapter_path = out_dir / "toy_adapter.npz"
        np.savez(adapter_path, W=W.astype(np.float32))
        summary = {
            "experiment": "exp4_bge_domain_ft",
            "dataset": "bge_train_triplets",
            "dataset_sha256": sha256_file(data_path),
            "smoke": bool(args.smoke),
            "n_triplets_available": len(triplets),
            "train_time_s": train_time_s,
            "adapter_path": str(adapter_path),
            "adapter_bytes": adapter_path.stat().st_size,
            "adapter_sha256": sha256_file(adapter_path),
            "info": info,
        }
        write_json(out_dir / "train_summary.json", summary)
        print(
            json.dumps(
                {
                    "backend": "toy_numpy",
                    "adapter": str(adapter_path),
                    "adapter_bytes": summary["adapter_bytes"],
                    "init_loss": round(info["init_batch_loss"], 4),
                    "final_loss": round(info["final_full_loss"], 4),
                    "train_time_s": round(train_time_s, 4),
                }
            )
        )
        return 0

    summary = train_torch(args, triplets, out_dir)
    summary.update(
        {
            "experiment": "exp4_bge_domain_ft",
            "dataset": "bge_train_triplets",
            "dataset_sha256": sha256_file(data_path),
            "smoke": bool(args.smoke),
        }
    )
    summary["info"] = {k: v for k, v in summary.items() if k != "info"}
    write_json(out_dir / "train_summary.json", summary)
    print(json.dumps({k: summary[k] for k in ["backend", "strategy", "trainable_params", "artifact_bytes", "train_time_s"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
