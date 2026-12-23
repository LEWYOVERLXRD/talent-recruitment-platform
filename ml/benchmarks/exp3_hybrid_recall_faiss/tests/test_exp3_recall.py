"""Exp3 tests: dataset determinism/split isolation, ranking metrics, weight grid
search, 5-system pipeline smoke, and FAISS/numpy scaling benchmark."""
from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ml.benchmarks.common import load_json, load_jsonl, sha256_file
from ml.benchmarks.exp3_hybrid_recall_faiss import bench_faiss_scaling as faiss_bench
from ml.benchmarks.exp3_hybrid_recall_faiss import gen_dataset as gen3
from ml.benchmarks.exp3_hybrid_recall_faiss import run_exp3_recall as exp3

EXP3_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = EXP3_DIR / "data"


@pytest.fixture(scope="module")
def frozen_jobs():
    return load_jsonl(DATA_DIR / "recall_bench_v2_jobs.jsonl")


@pytest.fixture(scope="module")
def frozen_cands():
    return load_jsonl(DATA_DIR / "recall_bench_v2_candidates.jsonl")


def test_frozen_dataset_and_manifest(frozen_jobs, frozen_cands):
    manifest = load_json(DATA_DIR / "MANIFEST.json")
    assert manifest["dataset"] == "recall_bench_v2"
    for name, meta in manifest["files"].items():
        p = DATA_DIR / name
        assert p.exists()
        assert sha256_file(p) == meta["sha256"]
        assert p.stat().st_size == meta["bytes"]
    for fname in ["recall_bench_v2_jobs.jsonl", "recall_bench_v2_candidates.jsonl"]:
        raw_lines = (DATA_DIR / fname).read_text(encoding="utf-8").splitlines()
        entries = manifest["line_sha256"][fname]
        assert len(entries) == len(raw_lines)
        from ml.benchmarks.common import sha256_text

        for i, e in enumerate(entries):
            assert e["line"] == i + 1
            assert e["sha256"] == sha256_text(raw_lines[i])


def test_deterministic_regeneration(tmp_path):
    m1 = gen3.generate(tmp_path / "a")
    m2 = gen3.generate(tmp_path / "b")
    assert m1 == m2
    for name in ["recall_bench_v2_jobs.jsonl", "recall_bench_v2_candidates.jsonl"]:
        assert sha256_file(tmp_path / "a" / name) == sha256_file(DATA_DIR / name)
        assert sha256_file(tmp_path / "a" / name) == sha256_file(tmp_path / "b" / name)
    assert sha256_file(tmp_path / "a" / "MANIFEST.json") == sha256_file(DATA_DIR / "MANIFEST.json")


def test_split_and_scale_invariants(frozen_jobs, frozen_cands):
    gen3.validate_splits(frozen_jobs, frozen_cands)
    val = [j for j in frozen_jobs if j["split"] == "val"]
    test = [j for j in frozen_jobs if j["split"] == "test"]
    assert len(val) == 16 and len(test) == 24
    assert {j["id"] for j in val}.isdisjoint({j["id"] for j in test})
    # all 6 domains represented in both splits
    assert len({j["domain"] for j in val}) == 6
    assert len({j["domain"] for j in test}) == 6
    # grade balance per job
    for j in test:
        grades = list(j["qrels"].values())
        assert grades.count(2) >= 2
        assert grades.count(1) >= 3
    # dataset coverage: hard negatives, negated skills, synonyms, seniority
    variants = {c["variant"] for c in frozen_cands}
    assert {"strong", "partial_missing_core", "partial_seniority", "hard_neg", "general"} <= variants
    assert sum(1 for c in frozen_cands if c["negated_skills"]) >= 30
    assert sum(1 for c in frozen_cands if c["seniority"] == "senior") >= 50
    assert sum(1 for c in frozen_cands if c["seniority"] == "junior") >= 50
    # synonym aliases appear in text (K8s / PG / JS / torch etc.)
    all_text = "\n".join(j["text"] for j in frozen_jobs) + "\n".join(c["text"] for c in frozen_cands)
    assert any(tok in all_text for tok in ["K8s", "PG", "JS", "TS", "torch", "Vite", "Vue3", "NodeJS"])
    assert "仅了解" in all_text  # negated-experience hard negatives
    assert len({j["family"] for j in test}) >= 3


def test_ranking_metrics_hand_calculation():
    # 5 candidates with known grades; ranking by score desc = c1,c2,c3,c4,c5
    cand_ids = ["c1", "c2", "c3", "c4", "c5"]
    qrels = {"c1": 2, "c2": 0, "c3": 1, "c4": 0, "c5": 1}
    scores = np.array([5.0, 4.0, 3.0, 2.0, 1.0])
    m = exp3.ranking_metrics_for_scores(scores, cand_ids, qrels)
    # relevant = c1,c3,c5 (3 total); top5 has all 3
    assert m["recall@5"] == pytest.approx(1.0)
    assert m["recall@10"] == pytest.approx(1.0)
    # first relevant at rank 1
    assert m["mrr@10"] == pytest.approx(1.0)
    # NDCG@5: gains 3,0,1,0,1; ideal grades [2,1,1,0,0] -> gains 3,1,1,0,0
    dcg = 3.0 / math.log2(2) + 0.0 / math.log2(3) + 1.0 / math.log2(4) + 0.0 + 1.0 / math.log2(6)
    idcg = 3.0 / math.log2(2) + 1.0 / math.log2(3) + 1.0 / math.log2(4)
    assert m["ndcg@5"] == pytest.approx(dcg / idcg)
    assert m["ndcg@10"] == pytest.approx(dcg / idcg)  # same with 5 candidates

    # reverse order: c5,c4,c3,c2,c1 -> first relevant at rank 1 too (c5)
    rev = exp3.ranking_metrics_for_scores(np.array([1.0, 2.0, 3.0, 4.0, 5.0]), cand_ids, qrels)
    # scores ascending -> ranked c5 (score5,grade1), c4(score4,0), c3(score3,1), c2, c1
    assert rev["mrr@10"] == pytest.approx(1.0)
    rev_dcg = 1.0 / math.log2(2) + 0.0 + 1.0 / math.log2(4) + 0.0 + 3.0 / math.log2(6)
    assert rev["ndcg@5"] == pytest.approx(rev_dcg / idcg)
    # tie-breaking by candidate id order: equal scores keep c1,c2,c3,c4,c5 order
    tied = exp3.ranking_metrics_for_scores(np.zeros(5), cand_ids, qrels)
    assert tied["mrr@10"] == pytest.approx(1.0)
    assert tied["ndcg@5"] == pytest.approx(m["ndcg@5"])

    # scores favor irrelevant c2, c4; zeros tie in candidate order c1, c3, c5
    bad = exp3.ranking_metrics_for_scores(np.array([0.0, 9.0, 0.0, 8.0, 0.0]), cand_ids, qrels)
    assert bad["recall@5"] == pytest.approx(1.0)  # only 5 candidates, all within top-5
    assert bad["mrr@10"] == pytest.approx(1 / 3)  # c2, c4, then c1 at rank 3
    assert bad["ndcg@5"] < m["ndcg@5"]
    # beyond top-5: replicate candidates to verify recall@5 can miss
    big_ids = [f"c{i}" for i in range(10)]
    big_qrels = {"c0": 0, "c1": 0, "c2": 0, "c3": 0, "c4": 0, "c5": 0, "c6": 0, "c7": 1, "c8": 1, "c9": 2}
    big_scores = np.array([9, 8, 7, 6, 5, 0, 0, 0, 0, 0], dtype=float)
    big_m = exp3.ranking_metrics_for_scores(big_scores, big_ids, big_qrels)
    assert big_m["recall@5"] == pytest.approx(0.0)
    assert big_m["recall@10"] == pytest.approx(1.0)
    assert big_m["mrr@10"] == pytest.approx(1 / 8)  # c7 is first relevant at rank 8


def test_grid_search_properties():
    jobs, cands = exp3.load_dataset(DATA_DIR)
    val_jobs = [j for j in jobs if j["split"] == "val"]
    cand_ids = [c["id"] for c in cands]
    rng = np.random.default_rng(0)
    fake_norm = {
        sig: {j["id"]: rng.random(len(cands)) for j in val_jobs}
        for sig in ["tfidf", "skill", "bge"]
    }
    grid = exp3.grid_search_weights(val_jobs, cand_ids, fake_norm)
    assert grid["n_combinations"] == 231  # (20+1)(20+2)/2
    best = grid["best"]
    w = best["weights"]
    assert set(w.keys()) == {"w_vec", "w_skill", "w_tfidf"}
    assert sum(w.values()) == pytest.approx(1.0)
    for v in w.values():
        assert v >= 0.0
        assert abs(round(v / 0.05) * 0.05 - v) < 1e-9
    assert 0.0 <= best["ndcg@10"] <= 1.0


def test_run_exp3_smoke_end_to_end(tmp_path):
    out_dir = tmp_path / "exp3"
    rc = exp3.main(["--smoke", "--out-dir", str(out_dir), "--n-boot", "100"])
    assert rc == 0
    assert (out_dir / "exp3_results.json").exists()
    assert (out_dir / "exp3_summary.md").exists()
    res = json.loads((out_dir / "exp3_results.json").read_text(encoding="utf-8"))
    assert res["n_val_jobs"] == 16 and res["n_test_jobs"] == 24 and res["n_candidates"] == 240
    assert res["config"]["embedding_fallback"] is True
    assert "hash" in res["config"]["embedder_name"]
    bw = res["val"]["best_weights"]
    assert sum(bw.values()) == pytest.approx(1.0)
    assert res["val"]["grid_size"] == 231
    systems = res["test"]["systems"]
    assert set(systems.keys()) == {
        "tfidf_only",
        "skill_only",
        "bge_only",
        "equal_weight_fusion",
        "val_optimized_fusion",
    }
    for name, block in systems.items():
        for metric in exp3.METRIC_NAMES:
            mean = block["means"][metric]
            assert 0.0 <= mean <= 1.0, (name, metric, mean)
            ci = block["bootstrap_ci"][metric]
            assert ci["ci95_lo"] <= ci["mean"] <= ci["ci95_hi"]
            assert ci["mean"] == pytest.approx(mean)
            assert ci["n_boot"] == 100
    # val-optimized fusion should be >= every single signal on val NDCG@10 (by construction)
    val_sys = res["val"]["systems"]
    best_val_ndcg = val_sys["val_optimized_fusion"]["means"]["ndcg@10"]
    for name in ["tfidf_only", "skill_only", "bge_only"]:
        assert best_val_ndcg >= val_sys[name]["means"]["ndcg@10"] - 1e-9
    paired = res["test"]["paired_bootstrap"]
    assert len(paired) == 10  # C(5,2)
    for p in paired:
        for metric in exp3.METRIC_NAMES:
            t = p[metric]
            assert -1.0 <= t["delta"] <= 1.0
            assert 0.0 <= t["p_value"] <= 1.0
            assert t["ci95_lo"] <= t["delta"] <= t["ci95_hi"]
            assert t["significant_0.05"] == (t["p_value"] < 0.05)
    md = (out_dir / "exp3_summary.md").read_text(encoding="utf-8")
    assert "Paired Bootstrap" in md and "val_optimized_fusion" in md

    # determinism of metrics across reruns
    out2 = tmp_path / "exp3_b"
    assert exp3.main(["--smoke", "--out-dir", str(out2), "--n-boot", "100"]) == 0
    res2 = json.loads((out2 / "exp3_results.json").read_text(encoding="utf-8"))
    assert res2["val"]["best_weights"] == bw
    for name in systems:
        assert res2["test"]["systems"][name]["means"] == systems[name]["means"]


def test_topk_numpy_matches_bruteforce():
    rng = np.random.default_rng(42)
    base = rng.standard_normal((200, 32)).astype(np.float32)
    base /= np.linalg.norm(base, axis=1, keepdims=True)
    q = rng.standard_normal(32).astype(np.float32)
    q /= np.linalg.norm(q)
    got = faiss_bench.topk_numpy(base, q, 10)
    expected = np.argsort(-(base @ q), kind="stable")[:10]
    assert got.tolist() == expected.tolist()


def test_recall_at_k():
    assert faiss_bench._recall_at_k([[1, 2, 3]], [[1, 2, 3]], 3) == pytest.approx(1.0)
    assert faiss_bench._recall_at_k([[1, 2, 9]], [[1, 2, 3]], 3) == pytest.approx(2 / 3)
    assert faiss_bench._recall_at_k([[4, 5, 6]], [[1, 2, 3]], 3) == pytest.approx(0.0)


def test_faiss_benchmark_smoke_numpy_and_graceful_absence(tmp_path):
    out_dir = tmp_path / "faiss"
    rc = faiss_bench.main(["--smoke", "--out-dir", str(out_dir)])
    assert rc == 0
    res = json.loads((out_dir / "faiss_scaling_results.json").read_text(encoding="utf-8"))
    sizes = [r["n_vectors"] for r in res["results"]]
    assert sizes == [200, 1000]
    faiss_available = res["config"]["faiss_available"]
    if not faiss_available:
        assert res["warnings"] and "faiss" in res["warnings"][0].lower()
    for row in res["results"]:
        expected_backends = (
            {"numpy_linear", "faiss_flat_ip", "faiss_hnsw"}
            if faiss_available
            else {"numpy_linear"}
        )
        assert set(row["backends"].keys()) == expected_backends
        if not faiss_available:
            assert set(row["skipped_backends"]) == {"faiss_flat_ip", "faiss_hnsw"}
        b = row["backends"]["numpy_linear"]
        assert b["build_time_s"] >= 0
        assert b["memory_mb"] > 0
        assert b["latency"]["p50_ms"] > 0
        assert b["latency"]["p99_ms"] >= b["latency"]["p50_ms"]
        assert b["qps"] > 0
        assert b["top10_recall_vs_exact"] == pytest.approx(1.0)
        if faiss_available:
            assert 0.0 < row["backends"]["faiss_hnsw"]["top10_recall_vs_exact"] <= 1.0
    md = (out_dir / "faiss_scaling_summary.md").read_text(encoding="utf-8")
    assert "numpy_linear" in md
    assert f"faiss available: {faiss_available}" in md


class _StubFlatIP:
    def __init__(self, d):
        self.d = d
        self.vecs = None

    def add(self, x):
        self.vecs = np.asarray(x, dtype=np.float32)

    def search(self, q, k):
        scores = self.vecs @ q[0]
        idx = np.argsort(-scores, kind="stable")[:k]
        return scores[idx].reshape(1, -1), idx.reshape(1, -1)


class _StubHNSWFlat(_StubFlatIP):
    def __init__(self, d, m, metric=0):
        super().__init__(d)
        self.hnsw = SimpleNamespace(efConstruction=0, efSearch=0)


class _StubFaiss:
    METRIC_INNER_PRODUCT = 0
    IndexFlatIP = _StubFlatIP
    IndexHNSWFlat = _StubHNSWFlat


def test_faiss_benchmark_with_stub_backend_covers_hnsw_path():
    res = faiss_bench.bench_size(
        n=150,
        dim=32,
        n_queries=5,
        seed=7,
        k=10,
        faiss_mod=_StubFaiss,
        faiss_available=True,
        hnsw_m=8,
        hnsw_ef_construction=50,
        hnsw_ef_search=16,
    )
    assert set(res["backends"].keys()) == {"numpy_linear", "faiss_flat_ip", "faiss_hnsw"}
    assert res["skipped_backends"] == []
    for name in ["numpy_linear", "faiss_flat_ip", "faiss_hnsw"]:
        assert res["backends"][name]["top10_recall_vs_exact"] == pytest.approx(1.0)
        assert res["backends"][name]["latency"]["p50_ms"] > 0
    assert "top10_agreement_vs_flat_ip" in res["backends"]["faiss_hnsw"]
