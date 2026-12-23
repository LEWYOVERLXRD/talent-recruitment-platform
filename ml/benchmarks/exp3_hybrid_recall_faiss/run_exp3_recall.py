"""Exp3: hybrid recall weight search on val + 5-system comparison on test.

Protocol
--------
- Frozen dataset ``recall_bench_v2``: 40 jobs x 240 candidates, graded relevance
  0/1/2; 16 val jobs / 24 test jobs split strictly by job.
- Three base signals per (job, candidate):
    1. TF-IDF char/word cosine (built from candidate corpus, unsupervised)
    2. structured skill match (core coverage 0.75 + bonus coverage 0.25)
    3. dense embedding cosine (BGE-small-zh-v1.5 via sentence-transformers on
       GPU; deterministic hash char-ngram fallback for CPU smoke)
  Every signal is min-max normalised per job before fusion.
- Grid search on val: (w_vec, w_skill, w_tfidf) step 0.05, sum = 1, optimise
  mean NDCG@10 (ties broken by Recall@10, MRR@10, then weight order).
- Independent test comparison of 5 systems: tfidf_only, skill_only, bge_only,
  equal_weight_fusion, val_optimized_fusion, with Recall@5 / Recall@10 /
  MRR@10 / NDCG@5 / NDCG@10 and paired bootstrap CIs / p-values over test jobs.

Smoke::

    python ml/benchmarks/exp3_hybrid_recall_faiss/run_exp3_recall.py --smoke --out-dir /tmp/exp3_smoke
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    configure_torch_threads,  # noqa: E402
    EMBED_FALLBACK_NAME,
    hash_embeddings,
    l2_normalize,
    load_jsonl,
    md_table,
    sha256_file,
    write_json,
)
from ml.benchmarks.exp3_hybrid_recall_faiss.gen_dataset import (  # noqa: E402
    canon_skill,
)

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_OUT_DIR = _REPO_ROOT / ".tmp" / "exp3_runs"
METRIC_NAMES = ["recall@5", "recall@10", "mrr@10", "ndcg@5", "ndcg@10"]
BGE_MODEL = "BAAI/bge-small-zh-v1.5"
BGE_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："
GRID_STEP = 0.05
_ASCII_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+#./-]*")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


# ---------------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------------


def load_dataset(data_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    jobs_path = data_dir / "recall_bench_v2_jobs.jsonl"
    cand_path = data_dir / "recall_bench_v2_candidates.jsonl"
    if not jobs_path.exists() or not cand_path.exists():
        raise SystemExit(
            f"recall_bench_v2 dataset not found in {data_dir}. Run gen_dataset.py first."
        )
    jobs = load_jsonl(jobs_path)
    cands = load_jsonl(cand_path)
    cands = sorted(cands, key=lambda c: c["id"])
    return jobs, cands


# ---------------------------------------------------------------------------
# Ranking metrics
# ---------------------------------------------------------------------------


def ranking_metrics_for_scores(
    scores: np.ndarray,
    cand_ids: Sequence[str],
    qrels: Dict[str, int],
) -> Dict[str, float]:
    """Compute Recall@5/10, MRR@10, NDCG@5/10 from per-candidate scores.

    Ties are broken by candidate id ascending (candidate order is sorted id).
    Relevance >= 1 counts as relevant for Recall/MRR; NDCG gain = 2^grade - 1.
    """
    order = np.argsort(-np.asarray(scores, dtype=np.float64), kind="stable")
    ranked_grades = np.asarray([qrels.get(cand_ids[i], 0) for i in order], dtype=np.int32)
    rel = ranked_grades >= 1
    total_rel = int(np.sum(np.asarray([qrels.get(c, 0) >= 1 for c in cand_ids], dtype=bool)))

    out: Dict[str, float] = {}
    n_cands = len(ranked_grades)
    for k in (5, 10):
        hits = int(np.sum(rel[:k]))
        out[f"recall@{k}"] = hits / total_rel if total_rel > 0 else 0.0
        k_eff = min(k, n_cands)
        if k_eff <= 0:
            out[f"ndcg@{k}"] = 0.0
            continue
        gains = (2.0 ** ranked_grades[:k_eff]) - 1.0
        discounts = 1.0 / np.log2(np.arange(2, k_eff + 2, dtype=np.float64))
        dcg = float(np.sum(gains * discounts))
        ideal_grades = np.sort(np.asarray(list(qrels.values()), dtype=np.int32))[::-1][:k_eff]
        ideal_gains = (2.0 ** ideal_grades) - 1.0
        idcg = float(np.sum(ideal_gains * discounts))
        out[f"ndcg@{k}"] = dcg / idcg if idcg > 0 else 0.0
    first_rel = None
    for rank, is_rel in enumerate(rel[:10], start=1):
        if is_rel:
            first_rel = rank
            break
    out["mrr@10"] = 1.0 / first_rel if first_rel else 0.0
    return out


def evaluate_rankings(
    jobs: Sequence[Dict[str, Any]],
    cand_ids: Sequence[str],
    score_matrix: Dict[str, np.ndarray],
) -> Dict[str, Any]:
    """Return per-job metric dicts and macro means."""
    per_job: List[Dict[str, Any]] = []
    for job in jobs:
        m = ranking_metrics_for_scores(score_matrix[job["id"]], cand_ids, job["qrels"])
        per_job.append({"job_id": job["id"], **m})
    means = {
        metric: float(np.mean([row[metric] for row in per_job])) if per_job else 0.0
        for metric in METRIC_NAMES
    }
    return {"per_job": per_job, "means": means}


def bootstrap_system_metrics(
    per_job: Sequence[Dict[str, Any]], n_boot: int = 1000, seed: int = 20261117
) -> Dict[str, Any]:
    """Bootstrap 95% CI over jobs for each metric."""
    if not per_job:
        return {}
    n = len(per_job)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    out: Dict[str, Any] = {}
    for metric in METRIC_NAMES:
        arr = np.asarray([row[metric] for row in per_job], dtype=np.float64)
        means = arr[idx].mean(axis=1)
        out[metric] = {
            "mean": float(arr.mean()),
            "ci95_lo": float(np.percentile(means, 2.5)),
            "ci95_hi": float(np.percentile(means, 97.5)),
            "n_boot": n_boot,
        }
    return out


def paired_bootstrap_systems(
    per_job_a: Sequence[Dict[str, Any]],
    per_job_b: Sequence[Dict[str, Any]],
    n_boot: int = 1000,
    seed: int = 20261117,
) -> Dict[str, Any]:
    """Paired bootstrap (delta = A - B) per metric over aligned jobs."""
    assert [r["job_id"] for r in per_job_a] == [r["job_id"] for r in per_job_b]
    n = len(per_job_a)
    if n == 0:
        return {}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    out: Dict[str, Any] = {}
    for metric in METRIC_NAMES:
        a = np.asarray([row[metric] for row in per_job_a], dtype=np.float64)
        b = np.asarray([row[metric] for row in per_job_b], dtype=np.float64)
        diffs = (a - b)
        boot_diffs = diffs[idx].mean(axis=1)
        delta = float(diffs.mean())
        p_le = float(np.mean(boot_diffs <= 0))
        p_ge = float(np.mean(boot_diffs >= 0))
        p_value = min(1.0, 2.0 * min(p_le, p_ge))
        out[metric] = {
            "delta": delta,
            "ci95_lo": float(np.percentile(boot_diffs, 2.5)),
            "ci95_hi": float(np.percentile(boot_diffs, 97.5)),
            "p_value": p_value,
            "significant_0.05": bool(p_value < 0.05),
            "n_boot": n_boot,
        }
    return out


# ---------------------------------------------------------------------------
# Signal 1: TF-IDF
# ---------------------------------------------------------------------------


def tokenize_mixed(text: str) -> List[str]:
    text = str(text).lower()
    tokens = [m.group(0) for m in _ASCII_RE.finditer(text)]
    for m in _CJK_RE.finditer(text):
        seg = m.group(0)
        if len(seg) == 1:
            tokens.append(seg)
        else:
            tokens.extend(seg[i : i + 2] for i in range(len(seg) - 1))
    return tokens


class TfidfIndex:
    def __init__(self, corpus_texts: Sequence[str]) -> None:
        tokenized = [tokenize_mixed(t) for t in corpus_texts]
        df: Dict[str, int] = {}
        for toks in tokenized:
            for tok in set(toks):
                df[tok] = df.get(tok, 0) + 1
        self.n_docs = len(corpus_texts)
        self.idf: Dict[str, float] = {
            tok: math.log((1.0 + self.n_docs) / (1.0 + freq)) + 1.0 for tok, freq in df.items()
        }
        self.vectors: List[Dict[str, float]] = [self._vectorize(t) for t in tokenized]

    def _vectorize(self, tokens: Sequence[str]) -> Dict[str, float]:
        tf: Dict[str, float] = {}
        for tok in tokens:
            if tok in self.idf:
                tf[tok] = tf.get(tok, 0.0) + 1.0
        if not tf:
            return {}
        vec = {tok: (1.0 + math.log(cnt)) * self.idf[tok] for tok, cnt in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values()))
        if norm > 0:
            vec = {tok: v / norm for tok, v in vec.items()}
        return vec

    def transform(self, text: str) -> Dict[str, float]:
        return self._vectorize(tokenize_mixed(text))

    @staticmethod
    def cosine(job_vec: Dict[str, float], cand_vec: Dict[str, float]) -> float:
        if not job_vec or not cand_vec:
            return 0.0
        if len(job_vec) > len(cand_vec):
            job_vec, cand_vec = cand_vec, job_vec
        return float(sum(v * cand_vec.get(tok, 0.0) for tok, v in job_vec.items()))


def tfidf_score_matrix(
    jobs: Sequence[Dict[str, Any]], cands: Sequence[Dict[str, Any]]
) -> Dict[str, np.ndarray]:
    index = TfidfIndex([c["text"] for c in cands])
    cand_vecs = index.vectors
    out: Dict[str, np.ndarray] = {}
    for job in jobs:
        qvec = index.transform(job["text"])
        out[job["id"]] = np.asarray(
            [TfidfIndex.cosine(qvec, cv) for cv in cand_vecs], dtype=np.float64
        )
    return out


# ---------------------------------------------------------------------------
# Signal 2: structured skill matching
# ---------------------------------------------------------------------------


def skill_score_for_job(job: Dict[str, Any], cands: Sequence[Dict[str, Any]]) -> np.ndarray:
    core = {canon_skill(s) for s in job.get("core_skills", [])}
    bonus = {canon_skill(s) for s in job.get("bonus_skills", [])}
    scores = np.zeros(len(cands), dtype=np.float64)
    for i, cand in enumerate(cands):
        cskills = {canon_skill(s) for s in cand.get("skills", [])}
        core_cov = len(core & cskills) / len(core) if core else 0.0
        bonus_cov = len(bonus & cskills) / len(bonus) if bonus else 0.0
        scores[i] = 0.75 * core_cov + 0.25 * bonus_cov
    return scores


def skill_score_matrix(
    jobs: Sequence[Dict[str, Any]], cands: Sequence[Dict[str, Any]]
) -> Dict[str, np.ndarray]:
    return {job["id"]: skill_score_for_job(job, cands) for job in jobs}


# ---------------------------------------------------------------------------
# Signal 3: dense embedding
# ---------------------------------------------------------------------------


class HashEmbedder:
    name = EMBED_FALLBACK_NAME
    is_fallback = True
    dim = 512

    def encode(self, texts: Sequence[str], is_query: bool = False) -> np.ndarray:
        return l2_normalize(hash_embeddings(texts, dim=self.dim))


class HFEmbedder:
    """BGE encoder via transformers directly (no sentence-transformers dependency)."""

    is_fallback = False

    def __init__(self, model_name: str = BGE_MODEL, device: Optional[str] = None) -> None:
        try:
            import torch  # type: ignore
            import transformers  # type: ignore
        except Exception as exc:
            raise SystemExit(
                "BGE embedder requires torch and transformers. "
                "Install them or use --embed-backend hash / --smoke. "
                f"Import error: {exc}"
            ) from exc
        configure_torch_threads()
        self.torch = torch
        self.name = f"transformers:{model_name}"
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(model_name)
        try:
            model = transformers.AutoModel.from_pretrained(model_name, use_kernels=False)
        except TypeError:  # older transformers without use_kernels kwarg
            model = transformers.AutoModel.from_pretrained(model_name)
        self.model = model.to(self.device)
        self.model.eval()

    def encode(self, texts: Sequence[str], is_query: bool = False) -> np.ndarray:
        torch = self.torch
        inputs = [BGE_QUERY_PREFIX + t for t in texts] if is_query else list(texts)
        embs = []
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
        if not embs:
            return np.zeros((0, 512), dtype=np.float32)
        return l2_normalize(np.concatenate(embs, axis=0))


def make_embedder(backend: str, model_name: str, smoke: bool) -> Any:
    if backend == "hash":
        return HashEmbedder()
    if backend == "hf":
        return HFEmbedder(model_name)
    if backend == "auto":
        if smoke:
            return HashEmbedder()
        try:
            return HFEmbedder(model_name)
        except SystemExit:
            return HashEmbedder()
    raise ValueError(f"unknown embed backend: {backend}")


def embedding_score_matrix(
    jobs: Sequence[Dict[str, Any]], cands: Sequence[Dict[str, Any]], embedder: Any
) -> Dict[str, np.ndarray]:
    cand_mat = embedder.encode([c["text"] for c in cands], is_query=False)
    job_mat = embedder.encode([j["text"] for j in jobs], is_query=True)
    job_mat = l2_normalize(job_mat)
    cand_mat = l2_normalize(cand_mat)
    sim = job_mat @ cand_mat.T
    return {job["id"]: sim[i].astype(np.float64) for i, job in enumerate(jobs)}


# ---------------------------------------------------------------------------
# Fusion / grid search
# ---------------------------------------------------------------------------


def minmax_normalize(scores: np.ndarray) -> np.ndarray:
    arr = np.asarray(scores, dtype=np.float64)
    lo = float(arr.min()) if arr.size else 0.0
    hi = float(arr.max()) if arr.size else 0.0
    if hi - lo <= 1e-12:
        return np.zeros_like(arr)
    return (arr - lo) / (hi - lo)


def normalize_matrices(matrices: Dict[str, Dict[str, np.ndarray]]) -> Dict[str, Dict[str, np.ndarray]]:
    """Per-job min-max normalisation for every signal."""
    out: Dict[str, Dict[str, np.ndarray]] = {}
    for sig, by_job in matrices.items():
        out[sig] = {jid: minmax_normalize(arr) for jid, arr in by_job.items()}
    return out


def fused_score_matrix(
    norm_signals: Dict[str, Dict[str, np.ndarray]],
    job_ids: Sequence[str],
    weights: Tuple[float, float, float],
) -> Dict[str, np.ndarray]:
    w_vec, w_skill, w_tfidf = weights
    return {
        jid: (
            w_vec * norm_signals["bge"][jid]
            + w_skill * norm_signals["skill"][jid]
            + w_tfidf * norm_signals["tfidf"][jid]
        )
        for jid in job_ids
    }


def grid_search_weights(
    val_jobs: Sequence[Dict[str, Any]],
    cand_ids: Sequence[str],
    norm_val: Dict[str, Dict[str, np.ndarray]],
    step: float = GRID_STEP,
) -> Dict[str, Any]:
    n_steps = int(round(1.0 / step))
    job_ids = [j["id"] for j in val_jobs]
    results: List[Dict[str, Any]] = []
    for vi in range(n_steps + 1):
        for si in range(n_steps + 1 - vi):
            ti = n_steps - vi - si
            weights = (vi / n_steps, si / n_steps, ti / n_steps)
            fused = fused_score_matrix(norm_val, job_ids, weights)
            ev = evaluate_rankings(val_jobs, cand_ids, fused)
            results.append(
                {
                    "weights": {"w_vec": weights[0], "w_skill": weights[1], "w_tfidf": weights[2]},
                    "ndcg@10": ev["means"]["ndcg@10"],
                    "recall@10": ev["means"]["recall@10"],
                    "mrr@10": ev["means"]["mrr@10"],
                    "recall@5": ev["means"]["recall@5"],
                    "ndcg@5": ev["means"]["ndcg@5"],
                }
            )
    # deterministic best: maximise NDCG@10, tie-break Recall@10, MRR@10, then weight order
    best = sorted(
        results,
        key=lambda r: (
            -round(r["ndcg@10"], 10),
            -round(r["recall@10"], 10),
            -round(r["mrr@10"], 10),
            r["weights"]["w_vec"],
            r["weights"]["w_skill"],
        ),
    )[0]
    return {"n_combinations": len(results), "best": best}


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _fmt_ci(entry: Dict[str, Any]) -> str:
    return f"{entry['mean']:.4f} [{entry['ci95_lo']:.4f}, {entry['ci95_hi']:.4f}]"


def render_summary_md(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Exp3 混合召回权重寻优与系统对比\n\n")
    cfg = result["config"]
    lines.append(
        f"- dataset: `{result['dataset']}`; val jobs: {result['n_val_jobs']}; test jobs: {result['n_test_jobs']}; candidates: {result['n_candidates']}\n"
        f"- embedding backend: `{cfg['embed_backend']}` -> `{cfg['embedder_name']}` (fallback={cfg['embedding_fallback']})\n"
        f"- grid: step={cfg['grid_step']}, combinations={result['val']['grid_size']}, "
        f"best weights (w_vec, w_skill, w_tfidf) = ({result['val']['best_weights']['w_vec']:.2f}, "
        f"{result['val']['best_weights']['w_skill']:.2f}, {result['val']['best_weights']['w_tfidf']:.2f})\n"
        f"- bootstrap: {cfg['n_boot']} resamples over jobs, seed={cfg['bootstrap_seed']}\n"
        f"- 融合前每个信号按岗位候选集做 min-max 归一化；相关性: Recall/MRR 以 grade>=1 为相关，NDCG 增益 = 2^grade - 1。\n\n"
    )
    lines.append("## 1. Val 网格搜索最优权重与 Val 指标\n\n")
    headers = ["system", "Recall@5", "Recall@10", "MRR@10", "NDCG@5", "NDCG@10"]
    rows = []
    for name, block in result["val"]["systems"].items():
        m = block["means"]
        rows.append([name, *[f"{m[k]:.4f}" for k in METRIC_NAMES]])
    lines.append(md_table(headers, rows))
    lines.append("\n")

    lines.append("## 2. Test 集五系统对比 (mean [95% bootstrap CI])\n\n")
    headers = ["system", *METRIC_NAMES]
    rows = []
    for name, block in result["test"]["systems"].items():
        ci = block["bootstrap_ci"]
        rows.append([name, *[_fmt_ci(ci[k]) for k in METRIC_NAMES]])
    lines.append(md_table(headers, rows))
    lines.append("\n## 3. Test 集 Paired Bootstrap 显著性 (delta = A - B)\n\n")
    headers = ["A", "B", "metric", "delta [95% CI]", "p-value", "sig (p<0.05)"]
    rows = []
    for p in result["test"]["paired_bootstrap"]:
        for metric in METRIC_NAMES:
            t = p[metric]
            rows.append(
                [
                    p["pair"][0],
                    p["pair"][1],
                    metric,
                    f"{t['delta']:+.4f} [{t['ci95_lo']:+.4f}, {t['ci95_hi']:+.4f}]",
                    f"{t['p_value']:.4f}",
                    "yes" if t["significant_0.05"] else "no",
                ]
            )
    lines.append(md_table(headers, rows))
    return "".join(lines)


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------


def run_experiment(
    data_dir: Path,
    out_dir: Path,
    embed_backend: str = "auto",
    embed_model: str = BGE_MODEL,
    n_boot: int = 1000,
    seed: int = 20261117,
    smoke: bool = False,
) -> Dict[str, Any]:
    jobs, cands = load_dataset(data_dir)
    cand_ids = [c["id"] for c in cands]
    val_jobs = [j for j in jobs if j["split"] == "val"]
    test_jobs = [j for j in jobs if j["split"] == "test"]
    if not val_jobs or not test_jobs:
        raise SystemExit("val/test split missing in recall_bench_v2")

    embedder = make_embedder(embed_backend, embed_model, smoke=smoke)

    # base signals on the full pool; split-specific views afterwards
    tfidf_mat = tfidf_score_matrix(jobs, cands)
    skill_mat = skill_score_matrix(jobs, cands)
    bge_mat = embedding_score_matrix(jobs, cands, embedder)
    raw = {"tfidf": tfidf_mat, "skill": skill_mat, "bge": bge_mat}
    norm = normalize_matrices(raw)

    # ---- val: grid search ----
    grid = grid_search_weights(val_jobs, cand_ids, norm)
    best_w = grid["best"]["weights"]
    val_systems = {
        "tfidf_only": evaluate_rankings(val_jobs, cand_ids, norm["tfidf"]),
        "skill_only": evaluate_rankings(val_jobs, cand_ids, norm["skill"]),
        "bge_only": evaluate_rankings(val_jobs, cand_ids, norm["bge"]),
        "equal_weight_fusion": evaluate_rankings(
            val_jobs, cand_ids, fused_score_matrix(norm, [j["id"] for j in val_jobs], (1 / 3, 1 / 3, 1 / 3))
        ),
        "val_optimized_fusion": evaluate_rankings(
            val_jobs,
            cand_ids,
            fused_score_matrix(
                norm,
                [j["id"] for j in val_jobs],
                (best_w["w_vec"], best_w["w_skill"], best_w["w_tfidf"]),
            ),
        ),
    }

    # ---- test: 5 systems ----
    test_ids = [j["id"] for j in test_jobs]
    test_score_mats = {
        "tfidf_only": norm["tfidf"],
        "skill_only": norm["skill"],
        "bge_only": norm["bge"],
        "equal_weight_fusion": fused_score_matrix(norm, test_ids, (1 / 3, 1 / 3, 1 / 3)),
        "val_optimized_fusion": fused_score_matrix(
            norm, test_ids, (best_w["w_vec"], best_w["w_skill"], best_w["w_tfidf"])
        ),
    }
    test_evals = {name: evaluate_rankings(test_jobs, cand_ids, mat) for name, mat in test_score_mats.items()}
    n = len(test_jobs)
    test_systems: Dict[str, Any] = {}
    for i, (name, ev) in enumerate(test_evals.items()):
        test_systems[name] = {
            "means": ev["means"],
            "bootstrap_ci": bootstrap_system_metrics(ev["per_job"], n_boot=n_boot, seed=seed + i * 31),
            "per_job": ev["per_job"],
        }

    names = list(test_systems.keys())
    paired: List[Dict[str, Any]] = []
    pair_idx = 0
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            stats = paired_bootstrap_systems(
                test_systems[a]["per_job"],
                test_systems[b]["per_job"],
                n_boot=n_boot,
                seed=seed + 1009 + pair_idx * 17,
            )
            paired.append({"pair": [a, b], **stats})
            pair_idx += 1

    result = {
        "experiment": "exp3_hybrid_recall_faiss",
        "dataset": "recall_bench_v2",
        "dataset_sha256": {
            "jobs": sha256_file(data_dir / "recall_bench_v2_jobs.jsonl"),
            "candidates": sha256_file(data_dir / "recall_bench_v2_candidates.jsonl"),
        },
        "n_val_jobs": len(val_jobs),
        "n_test_jobs": len(test_jobs),
        "n_candidates": len(cands),
        "config": {
            "embed_backend": embed_backend,
            "embed_model": embed_model,
            "embedder_name": embedder.name,
            "embedding_fallback": bool(getattr(embedder, "is_fallback", False)),
            "n_boot": n_boot,
            "bootstrap_seed": seed,
            "grid_step": GRID_STEP,
            "fusion_normalization": "per-job min-max",
            "smoke": bool(smoke),
        },
        "val": {
            "grid_size": grid["n_combinations"],
            "best_weights": best_w,
            "best_val_metrics": {k: grid["best"][k] for k in METRIC_NAMES},
            "systems": {
                name: {"means": ev["means"], "per_job": ev["per_job"]}
                for name, ev in val_systems.items()
            },
        },
        "test": {"systems": test_systems, "paired_bootstrap": paired},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "exp3_results.json", result)
    (out_dir / "exp3_summary.md").write_text(render_summary_md(result), encoding="utf-8", newline="\n")
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Exp3 hybrid recall benchmark")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--embed-backend", choices=["auto", "hf", "hash"], default="auto")
    parser.add_argument("--embed-model", default=BGE_MODEL)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261117)
    parser.add_argument("--smoke", action="store_true", help="CPU smoke (hash embedding fallback)")
    args = parser.parse_args(argv)
    result = run_experiment(
        Path(args.data_dir),
        Path(args.out_dir),
        embed_backend=args.embed_backend,
        embed_model=args.embed_model,
        n_boot=args.n_boot,
        seed=args.seed,
        smoke=args.smoke,
    )
    print(
        json.dumps(
            {
                "out_dir": args.out_dir,
                "embedder": result["config"]["embedder_name"],
                "embedding_fallback": result["config"]["embedding_fallback"],
                "best_weights": result["val"]["best_weights"],
                "test_systems": {
                    name: {k: round(v, 4) for k, v in block["means"].items()}
                    for name, block in result["test"]["systems"].items()
                },
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
