"""Exp4 evaluation: original BGE vs domain-fine-tuned BGE on Exp3 frozen test set.

Evaluates four configurations on the 24 frozen test jobs (240 candidates):
- orig BGE single-vector
- domain-FT BGE single-vector
- orig BGE + TF-IDF + structured skill 3-way fusion
- domain-FT BGE + TF-IDF + structured skill 3-way fusion

Reports Recall@5 / Recall@10 / MRR@10 / NDCG@5 / NDCG@10 with paired bootstrap
95% CI and p-values (delta = FT - orig).

Smoke (CPU, hashing + toy numpy adapter)::

    python ml/benchmarks/exp4_bge_domain_ft/eval_bge_comparison.py --smoke --out-dir /tmp/exp4_eval

GPU::

    python ml/benchmarks/exp4_bge_domain_ft/eval_bge_comparison.py \
        --orig-backend hf --ft-backend hf --ft-adapter results/exp4_bge/adapter \
        --out-dir results/exp4_eval
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    configure_torch_threads,  # noqa: E402
    load_jsonl,
    md_table,
    sha256_file,
    write_json,
)
from ml.benchmarks.exp3_hybrid_recall_faiss.run_exp3_recall import (  # noqa: E402
    BGE_MODEL,
    BGE_QUERY_PREFIX,
    METRIC_NAMES,
    HashEmbedder,
    bootstrap_system_metrics,
    embedding_score_matrix,
    evaluate_rankings,
    fused_score_matrix,
    load_dataset,
    minmax_normalize,
    normalize_matrices,
    paired_bootstrap_systems,
    skill_score_matrix,
    tfidf_score_matrix,
)
from ml.benchmarks.exp4_bge_domain_ft.train_bge_lora import (  # noqa: E402
    ToyAdapterEmbedder,
    load_toy_adapter,
    train_toy_adapter,
)

DEFAULT_EXP3_DATA_DIR = (
    Path(__file__).resolve().parents[1] / "exp3_hybrid_recall_faiss" / "data"
)
DEFAULT_EXP4_DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_OUT_DIR = _REPO_ROOT / ".tmp" / "exp4_eval"


class HFEmbedderWithAdapter:
    """BGE encoder (optionally with a PEFT LoRA adapter) via transformers (lazy)."""

    is_fallback = False

    def __init__(self, base_model: str, adapter_path: Optional[str] = None) -> None:
        try:
            import torch  # type: ignore
            import transformers  # type: ignore
        except Exception as exc:  # pragma: no cover - optional heavy deps
            raise SystemExit(
                "BGE HF embedder requires torch and transformers. "
                "Use --smoke / hash backends or install dependencies. "
                f"Import error: {exc}"
            ) from exc
        configure_torch_threads()
        self.torch = torch
        self.base_model = base_model
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(base_model)
        try:
            model = transformers.AutoModel.from_pretrained(base_model, use_kernels=False)
        except TypeError:  # older transformers without use_kernels kwarg
            model = transformers.AutoModel.from_pretrained(base_model)
        if adapter_path:
            try:
                import peft  # type: ignore
            except Exception as exc:  # pragma: no cover
                raise SystemExit(f"Loading a LoRA adapter requires peft: {exc}") from exc
            model = peft.PeftModel.from_pretrained(model, adapter_path)
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = model.to(self.device)
        self.model.eval()
        self.name = (
            f"hf_bge{'_lora' if adapter_path else ''}:{base_model}"
        )

    def encode(self, texts: Sequence[str], is_query: bool = False) -> np.ndarray:
        torch = self.torch
        inputs = [BGE_QUERY_PREFIX + t for t in texts] if is_query else list(texts)
        embs: List[np.ndarray] = []
        batch = 64
        with torch.no_grad():
            for i in range(0, len(inputs), batch):
                enc = self.tokenizer(
                    inputs[i : i + batch],
                    padding=True,
                    truncation=True,
                    max_length=256,
                    return_tensors="pt",
                ).to(self.device)
                out = self.model(**enc)
                cls = out.last_hidden_state[:, 0, :]
                cls = torch.nn.functional.normalize(cls, p=2, dim=-1)
                embs.append(cls.cpu().numpy().astype(np.float32))
        return np.concatenate(embs, axis=0) if embs else np.zeros((0, 512), dtype=np.float32)


def _get_orig_embedder(backend: str, model_name: str, smoke: bool) -> Any:
    if backend == "hash":
        return HashEmbedder()
    if backend == "hf":
        return HFEmbedderWithAdapter(model_name, adapter_path=None)
    if backend == "auto":
        if smoke:
            return HashEmbedder()
        return HFEmbedderWithAdapter(model_name, adapter_path=None)
    raise ValueError(backend)


def _get_ft_embedder(
    args: argparse.Namespace,
    orig_default: bool = False,
) -> Any:
    backend = args.ft_backend
    if backend == "auto":
        backend = "toy_adapter" if args.smoke else "hf"
    if backend == "hf":
        if not args.ft_adapter:
            raise SystemExit(
                "ft-backend hf requires --ft-adapter (LoRA adapter dir or full weights dir from train_bge_lora.py)"
            )
        return HFEmbedderWithAdapter(args.base_model, adapter_path=args.ft_adapter)
    if backend == "toy_adapter":
        if args.ft_adapter:
            p = Path(args.ft_adapter)
            if p.suffix == ".npz":
                return ToyAdapterEmbedder(load_toy_adapter(p))
            if p.is_dir() and (p / "toy_adapter.npz").exists():
                return ToyAdapterEmbedder(load_toy_adapter(p / "toy_adapter.npz"))
            raise SystemExit(
                f"toy_adapter backend expects a toy_adapter.npz or directory, got {args.ft_adapter}"
            )
        triplets_path = Path(args.exp4_data_dir) / "bge_train_triplets.jsonl"
        if not triplets_path.exists():
            raise SystemExit(f"Triplets not found for toy adapter training: {triplets_path}")
        triplets = load_jsonl(triplets_path)
        W, _info = train_toy_adapter(
            triplets,
            dim=64,
            epochs=3,
            batch_size=32,
            lr=0.05,
            temperature=0.05,
            seed=42,
            max_triplets=256 if args.smoke else None,
        )
        return ToyAdapterEmbedder(W, name="toy_numpy_domain_adapter_auto")
    if backend == "hash":
        return HashEmbedder()
    raise ValueError(backend)


def _fmt_ci(entry: Dict[str, Any]) -> str:
    return f"{entry['mean']:.4f} [{entry['ci95_lo']:.4f}, {entry['ci95_hi']:.4f}]"


def render_md(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Exp4 原始 BGE vs 领域微调 BGE 对比评测\n\n")
    cfg = result["config"]
    lines.append(
        f"- 评测集: Exp3 冻结 `test` 集 ({result['n_test_jobs']} jobs, {result['n_candidates']} candidates)\n"
        f"- original embedder: `{cfg['orig_embedder_name']}` (backend={cfg['orig_backend']})\n"
        f"- fine-tuned embedder: `{cfg['ft_embedder_name']}` (backend={cfg['ft_backend']}, adapter={cfg['ft_adapter'] or 'auto-toy'})\n"
        f"- 三路融合权重 (w_vec, w_skill, w_tfidf): ({cfg['fusion_weights']['w_vec']:.2f}, "
        f"{cfg['fusion_weights']['w_skill']:.2f}, {cfg['fusion_weights']['w_tfidf']:.2f}); "
        f"bootstrap={cfg['n_boot']} resamples over test jobs\n"
        f"- embedding fallback: orig={cfg['orig_fallback']}, ft={cfg['ft_fallback']}\n\n"
    )
    lines.append("## 1. 系统指标 (mean [95% bootstrap CI])\n\n")
    headers = ["system", *METRIC_NAMES]
    rows = []
    for name, block in result["systems"].items():
        ci = block["bootstrap_ci"]
        rows.append([name, *[_fmt_ci(ci[k]) for k in METRIC_NAMES]])
    lines.append(md_table(headers, rows))
    lines.append("\n## 2. Paired Bootstrap 显著性 (delta = FT - orig)\n\n")
    headers = ["comparison", "metric", "delta [95% CI]", "p-value", "sig (p<0.05)"]
    rows = []
    for p in result["paired_bootstrap"]:
        for metric in METRIC_NAMES:
            t = p[metric]
            rows.append(
                [
                    p["pair_label"],
                    metric,
                    f"{t['delta']:+.4f} [{t['ci95_lo']:+.4f}, {t['ci95_hi']:+.4f}]",
                    f"{t['p_value']:.4f}",
                    "yes" if t["significant_0.05"] else "no",
                ]
            )
    lines.append(md_table(headers, rows))
    lines.append(
        "\n说明：单向量路仅使用 BGE 余弦相似度（按岗位候选集 min-max 归一化）；"
        "融合路使用 `w_vec * norm(BGE) + w_skill * norm(skill) + w_tfidf * norm(tfidf)`。"
        "Recall/MRR 以 grade>=1 为相关，NDCG 增益 = 2^grade - 1；p 值为基于 test 岗位配对 bootstrap 的双侧符号检验。\n"
    )
    return "".join(lines)


def parse_weights(value: str) -> Tuple[float, float, float]:
    parts = [float(x) for x in str(value).split(",")]
    if len(parts) != 3:
        raise SystemExit("--fusion-weights expects three comma separated numbers w_vec,w_skill,w_tfidf")
    total = sum(parts)
    if abs(total - 1.0) > 1e-6:
        if total <= 0:
            raise SystemExit("--fusion-weights must sum to a positive value")
        parts = [p / total for p in parts]
    return parts[0], parts[1], parts[2]


def run_eval(args: argparse.Namespace) -> Dict[str, Any]:
    exp3_dir = Path(args.exp3_data_dir)
    jobs, cands = load_dataset(exp3_dir)
    cand_ids = [c["id"] for c in cands]
    test_jobs = [j for j in jobs if j["split"] == "test"]
    test_ids = [j["id"] for j in test_jobs]
    if not test_jobs:
        raise SystemExit("No test jobs in recall_bench_v2")

    orig_embedder = _get_orig_embedder(args.orig_backend, args.base_model, args.smoke)
    ft_embedder = _get_ft_embedder(args)

    tfidf_mat = tfidf_score_matrix(test_jobs, cands)
    skill_mat = skill_score_matrix(test_jobs, cands)
    orig_bge_mat = embedding_score_matrix(test_jobs, cands, orig_embedder)
    ft_bge_mat = embedding_score_matrix(test_jobs, cands, ft_embedder)

    norm_orig = normalize_matrices({"tfidf": tfidf_mat, "skill": skill_mat, "bge": orig_bge_mat})
    norm_ft = normalize_matrices({"tfidf": tfidf_mat, "skill": skill_mat, "bge": ft_bge_mat})
    weights = parse_weights(args.fusion_weights)

    score_mats = {
        "orig_bge_only": norm_orig["bge"],
        "ft_bge_only": norm_ft["bge"],
        "orig_bge_fusion": fused_score_matrix(norm_orig, test_ids, weights),
        "ft_bge_fusion": fused_score_matrix(norm_ft, test_ids, weights),
    }
    evals = {name: evaluate_rankings(test_jobs, cand_ids, mat) for name, mat in score_mats.items()}
    systems: Dict[str, Any] = {}
    for i, (name, ev) in enumerate(evals.items()):
        systems[name] = {
            "means": ev["means"],
            "bootstrap_ci": bootstrap_system_metrics(
                ev["per_job"], n_boot=args.n_boot, seed=args.seed + i * 41
            ),
            "per_job": ev["per_job"],
        }

    comparison_pairs = [
        ("ft_bge_only", "orig_bge_only", "FT single vs orig single"),
        ("ft_bge_fusion", "orig_bge_fusion", "FT fusion vs orig fusion"),
        ("ft_bge_only", "orig_bge_fusion", "FT single vs orig fusion"),
        ("ft_bge_fusion", "orig_bge_only", "FT fusion vs orig single"),
    ]
    paired: List[Dict[str, Any]] = []
    for k, (a, b, label) in enumerate(comparison_pairs):
        stats = paired_bootstrap_systems(
            systems[a]["per_job"],
            systems[b]["per_job"],
            n_boot=args.n_boot,
            seed=args.seed + 5000 + k * 97,
        )
        paired.append({"pair": [a, b], "pair_label": label, **stats})

    return {
        "experiment": "exp4_bge_domain_ft_eval",
        "dataset": "recall_bench_v2",
        "dataset_sha256": {
            "jobs": sha256_file(exp3_dir / "recall_bench_v2_jobs.jsonl"),
            "candidates": sha256_file(exp3_dir / "recall_bench_v2_candidates.jsonl"),
        },
        "n_test_jobs": len(test_jobs),
        "n_candidates": len(cands),
        "config": {
            "orig_backend": args.orig_backend,
            "orig_embedder_name": orig_embedder.name,
            "orig_fallback": bool(getattr(orig_embedder, "is_fallback", False)),
            "ft_backend": args.ft_backend,
            "ft_embedder_name": ft_embedder.name,
            "ft_fallback": bool(getattr(ft_embedder, "is_fallback", False)),
            "ft_adapter": args.ft_adapter,
            "base_model": args.base_model,
            "fusion_weights": {
                "w_vec": weights[0],
                "w_skill": weights[1],
                "w_tfidf": weights[2],
            },
            "n_boot": args.n_boot,
            "seed": args.seed,
            "smoke": bool(args.smoke),
        },
        "systems": systems,
        "paired_bootstrap": paired,
    }


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exp4 BGE domain-FT evaluation on Exp3 test set")
    parser.add_argument("--exp3-data-dir", default=str(DEFAULT_EXP3_DATA_DIR))
    parser.add_argument("--exp4-data-dir", default=str(DEFAULT_EXP4_DATA_DIR))
    parser.add_argument("--base-model", default=BGE_MODEL)
    parser.add_argument("--orig-backend", choices=["auto", "hf", "hash"], default="auto")
    parser.add_argument("--ft-backend", choices=["auto", "hf", "toy_adapter", "hash"], default="auto")
    parser.add_argument("--ft-adapter", default=None, help="LoRA adapter dir / toy_adapter.npz")
    parser.add_argument("--fusion-weights", default="0.34,0.33,0.33")
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261120)
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--smoke", action="store_true", help="CPU smoke with hash embedder + toy adapter")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    result = run_eval(args)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "exp4_eval_results.json", result)
    (out_dir / "exp4_eval_summary.md").write_text(render_md(result), encoding="utf-8", newline="\n")
    print(
        json.dumps(
            {
                "out_dir": str(out_dir),
                "orig_embedder": result["config"]["orig_embedder_name"],
                "ft_embedder": result["config"]["ft_embedder_name"],
                "test_metrics": {
                    name: {k: round(v, 4) for k, v in block["means"].items()}
                    for name, block in result["systems"].items()
                },
                "key_deltas": {
                    p["pair_label"]: {
                        "recall@5": round(p["recall@5"]["delta"], 4),
                        "mrr@10": round(p["mrr@10"]["delta"], 4),
                        "ndcg@10": round(p["ndcg@10"]["delta"], 4),
                        "p_value_ndcg@10": round(p["ndcg@10"]["p_value"], 4),
                    }
                    for p in result["paired_bootstrap"][:2]
                },
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
