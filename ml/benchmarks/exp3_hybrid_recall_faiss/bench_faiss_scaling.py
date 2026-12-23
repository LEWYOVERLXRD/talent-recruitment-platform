"""FAISS / numpy retrieval scaling benchmark (1k / 10k / 50k / 100k x 512-dim).

Backends
--------
- ``numpy_linear``: exact inner-product search with a float32 numpy matrix.
- ``faiss_flat_ip``: FAISS IndexFlatIP (exact, optional).
- ``faiss_hnsw``: FAISS IndexHNSWFlat (approximate, optional).

When ``faiss`` is not installed the script degrades gracefully: it records the
skipped backends and only benchmarks ``numpy_linear`` (exit code 0).

Smoke::

    python ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py --smoke --out-dir /tmp/faiss_smoke

Full GPU-machine run::

    python ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py \
        --sizes 1000,10000,50000,100000 --queries 100 --out-dir results/exp3_faiss
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    latency_stats,
    l2_normalize,
    md_table,
    write_json,
)

DEFAULT_OUT_DIR = _REPO_ROOT / ".tmp" / "exp3_faiss"
DEFAULT_SIZES = [1000, 10000, 50000, 100000]
SMOKE_SIZES = [200, 1000]


def topk_numpy(vectors: np.ndarray, query: np.ndarray, k: int) -> np.ndarray:
    scores = vectors @ query
    k = min(k, scores.shape[0])
    part = np.argpartition(-scores, k - 1)[:k]
    order = part[np.argsort(-scores[part], kind="stable")]
    return order


def _make_vectors(n: int, dim: int, queries: int, seed: int) -> tuple:
    rng = np.random.default_rng(seed)
    base = l2_normalize(rng.standard_normal((n, dim)).astype(np.float32))
    q = l2_normalize(rng.standard_normal((queries, dim)).astype(np.float32))
    return np.ascontiguousarray(base, dtype=np.float32), np.ascontiguousarray(q, dtype=np.float32)


def _recall_at_k(pred: Sequence[Sequence[int]], ref: Sequence[Sequence[int]], k: int) -> float:
    vals = []
    for p, r in zip(pred, ref):
        vals.append(len(set(int(x) for x in p[:k]) & set(int(x) for x in r[:k])) / float(k))
    return float(np.mean(vals)) if vals else 0.0


def bench_backend(
    name: str,
    base: np.ndarray,
    queries: np.ndarray,
    exact_topk: List[np.ndarray],
    k: int,
    faiss_mod: Any,
    hnsw_m: int,
    hnsw_ef_construction: int,
    hnsw_ef_search: int,
) -> Dict[str, Any]:
    n, dim = base.shape
    nq = queries.shape[0]
    build_t0 = time.perf_counter()
    index = None
    if name == "numpy_linear":
        vectors = np.ascontiguousarray(base, dtype=np.float32)
        memory_mb = vectors.nbytes / (1024.0 * 1024.0)
    elif name == "faiss_flat_ip":
        index = faiss_mod.IndexFlatIP(dim)
        index.add(base)
        vectors = None
        memory_mb = (n * dim * 4) / (1024.0 * 1024.0)
    elif name == "faiss_hnsw":
        index = faiss_mod.IndexHNSWFlat(dim, hnsw_m, faiss_mod.METRIC_INNER_PRODUCT)
        index.hnsw.efConstruction = hnsw_ef_construction
        index.hnsw.efSearch = hnsw_ef_search
        index.add(base)
        vectors = None
        # vectors (float32) + HNSW graph links (approximate)
        memory_mb = (n * dim * 4 + n * hnsw_m * 2 * 4 * 1.3) / (1024.0 * 1024.0)
    else:
        raise ValueError(name)
    build_time_s = time.perf_counter() - build_t0

    latencies: List[float] = []
    preds: List[np.ndarray] = []
    loop_t0 = time.perf_counter()
    for i in range(nq):
        q = queries[i]
        t0 = time.perf_counter()
        if name == "numpy_linear":
            idx = topk_numpy(vectors, q, k)
        else:
            _d, idx_row = index.search(q.reshape(1, -1), k)
            idx = idx_row[0]
        latencies.append((time.perf_counter() - t0) * 1000.0)
        preds.append(np.asarray(idx, dtype=np.int64))
    loop_elapsed = time.perf_counter() - loop_t0
    qps = nq / loop_elapsed if loop_elapsed > 0 else 0.0

    lat = latency_stats(latencies)
    recall_vs_exact = _recall_at_k(preds, exact_topk, k)
    return {
        "backend": name,
        "build_time_s": build_time_s,
        "memory_mb": memory_mb,
        "memory_is_estimate": name != "numpy_linear",
        "latency": lat,
        "qps": qps,
        "top10_recall_vs_exact": recall_vs_exact,
        "n_queries": nq,
    }


def bench_size(
    n: int,
    dim: int,
    n_queries: int,
    seed: int,
    k: int,
    faiss_mod: Any,
    faiss_available: bool,
    hnsw_m: int,
    hnsw_ef_construction: int,
    hnsw_ef_search: int,
) -> Dict[str, Any]:
    base, queries = _make_vectors(n, dim, n_queries, seed=seed + n)
    # exact reference computed with numpy
    exact_topk = [topk_numpy(base, queries[i], k) for i in range(n_queries)]
    backends: Dict[str, Any] = {}
    skipped: List[str] = []
    candidates = ["numpy_linear"]
    if faiss_available:
        candidates.extend(["faiss_flat_ip", "faiss_hnsw"])
    else:
        skipped.extend(["faiss_flat_ip", "faiss_hnsw"])
    for name in candidates:
        backends[name] = bench_backend(
            name,
            base,
            queries,
            exact_topk,
            k,
            faiss_mod,
            hnsw_m,
            hnsw_ef_construction,
            hnsw_ef_search,
        )
    if "faiss_flat_ip" in backends:
        # agreement between faiss flat and numpy exact
        backends["faiss_flat_ip"]["top10_agreement_vs_numpy"] = backends["faiss_flat_ip"][
            "top10_recall_vs_exact"
        ]
    if "faiss_hnsw" in backends and "faiss_flat_ip" in backends:
        backends["faiss_hnsw"]["top10_agreement_vs_flat_ip"] = backends["faiss_hnsw"][
            "top10_recall_vs_exact"
        ]
    return {
        "n_vectors": n,
        "dim": dim,
        "n_queries": n_queries,
        "backends": backends,
        "skipped_backends": skipped,
        "exact_reference": "numpy_linear",
    }


def summarize_md(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    cfg = result["config"]
    lines.append("# Exp3 FAISS / numpy 检索扩容压测结果\n\n")
    lines.append(
        f"- dim: {cfg['dim']}, top_k: {cfg['top_k']}, queries/size: {cfg['queries']}, seed: {cfg['seed']}\n"
        f"- faiss available: {cfg['faiss_available']} (version: {cfg.get('faiss_version') or '-'})\n"
    )
    if result.get("warnings"):
        lines.append(f"- warnings: {json.dumps(result['warnings'], ensure_ascii=False)}\n")
    lines.append(
        f"- HNSW params: M={cfg['hnsw_m']}, efConstruction={cfg['hnsw_ef_construction']}, efSearch={cfg['hnsw_ef_search']}\n\n"
    )
    headers = [
        "n_vectors",
        "backend",
        "build (s)",
        "memory (MB)",
        "P50 (ms)",
        "P95 (ms)",
        "P99 (ms)",
        "QPS",
        "Top-10 Recall@10 (vs exact)",
    ]
    rows = []
    for row in result["results"]:
        for bname, b in row["backends"].items():
            lat = b["latency"]
            rows.append(
                [
                    row["n_vectors"],
                    bname,
                    f"{b['build_time_s']:.4f}",
                    f"{b['memory_mb']:.2f}",
                    f"{lat['p50_ms']:.4f}",
                    f"{lat['p95_ms']:.4f}",
                    f"{lat['p99_ms']:.4f}",
                    f"{b['qps']:.1f}",
                    f"{b['top10_recall_vs_exact']:.4f}",
                ]
            )
    lines.append(md_table(headers, rows))
    lines.append(
        "\n说明：延迟为单次查询实测（逐条循环）；numpy 内存为向量矩阵实际字节数，"
        "FAISS 内存为基于向量与图结构的估算值（`memory_is_estimate=true`）；"
        "Top-10 Recall@10 以 numpy 精确内积检索为参考，HNSW 近似结果与 FlatIP 一致性由该指标反映。\n"
    )
    return "".join(lines)


def run_benchmark(
    sizes: Sequence[int],
    dim: int = 512,
    queries: int = 100,
    k: int = 10,
    seed: int = 20261118,
    hnsw_m: int = 32,
    hnsw_ef_construction: int = 200,
    hnsw_ef_search: int = 256,
) -> Dict[str, Any]:
    try:
        import faiss  # type: ignore

        faiss_available = True
        faiss_version = getattr(faiss, "__version__", "unknown")
        faiss_mod = faiss
    except Exception:
        faiss_available = False
        faiss_version = None
        faiss_mod = None
    warnings: List[str] = []
    if not faiss_available:
        warnings.append(
            "faiss is not installed; skipped faiss_flat_ip / faiss_hnsw and ran numpy_linear baseline only"
        )
    results = []
    for n in sizes:
        results.append(
            bench_size(
                int(n),
                int(dim),
                int(queries),
                int(seed),
                int(k),
                faiss_mod,
                faiss_available,
                hnsw_m,
                hnsw_ef_construction,
                hnsw_ef_search,
            )
        )
    return {
        "experiment": "exp3_faiss_scaling",
        "config": {
            "sizes": [int(s) for s in sizes],
            "dim": int(dim),
            "queries": int(queries),
            "top_k": int(k),
            "seed": int(seed),
            "hnsw_m": int(hnsw_m),
            "hnsw_ef_construction": int(hnsw_ef_construction),
            "hnsw_ef_search": int(hnsw_ef_search),
            "faiss_available": faiss_available,
            "faiss_version": faiss_version,
        },
        "warnings": warnings,
        "results": results,
    }


def parse_sizes(value: str) -> List[int]:
    return [int(x.strip()) for x in str(value).split(",") if x.strip()]


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="FAISS / numpy scaling benchmark")
    parser.add_argument("--sizes", default=None, help="comma separated vector counts")
    parser.add_argument("--dim", type=int, default=512)
    parser.add_argument("--queries", type=int, default=100)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261118)
    parser.add_argument("--hnsw-m", type=int, default=32)
    parser.add_argument("--hnsw-ef-construction", type=int, default=200)
    parser.add_argument("--hnsw-ef-search", type=int, default=256)
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--smoke", action="store_true", help="small-scale smoke benchmark")
    args = parser.parse_args(argv)

    if args.smoke:
        sizes = parse_sizes(args.sizes) if args.sizes else list(SMOKE_SIZES)
        queries = min(args.queries, 20) if args.queries != 100 else 20
    else:
        sizes = parse_sizes(args.sizes) if args.sizes else list(DEFAULT_SIZES)
        queries = args.queries

    result = run_benchmark(
        sizes,
        dim=args.dim,
        queries=queries,
        k=args.top_k,
        seed=args.seed,
        hnsw_m=args.hnsw_m,
        hnsw_ef_construction=args.hnsw_ef_construction,
        hnsw_ef_search=args.hnsw_ef_search,
    )
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "faiss_scaling_results.json", result)
    (out_dir / "faiss_scaling_summary.md").write_text(summarize_md(result), encoding="utf-8", newline="\n")
    print(
        json.dumps(
            {
                "out_dir": str(out_dir),
                "faiss_available": result["config"]["faiss_available"],
                "warnings": result["warnings"],
                "sizes": [
                    {
                        "n": r["n_vectors"],
                        "backends": list(r["backends"].keys()),
                        "numpy_p50_ms": round(r["backends"]["numpy_linear"]["latency"]["p50_ms"], 4),
                        "numpy_recall@10": r["backends"]["numpy_linear"]["top10_recall_vs_exact"],
                    }
                    for r in result["results"]
                ],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
