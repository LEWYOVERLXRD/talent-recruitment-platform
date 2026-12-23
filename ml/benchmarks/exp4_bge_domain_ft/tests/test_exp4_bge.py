"""Exp4 tests: triplet determinism, zero-overlap with Exp3 test set, hard
negatives, toy InfoNCE training and BGE comparison eval smoke."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from ml.benchmarks.common import load_json, load_jsonl, sha256_file
from ml.benchmarks.exp4_bge_domain_ft import eval_bge_comparison as exp4_eval
from ml.benchmarks.exp4_bge_domain_ft import gen_dataset as gen4
from ml.benchmarks.exp4_bge_domain_ft import train_bge_lora as train4

EXP4_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = EXP4_DIR / "data"
EXP3_DATA_DIR = EXP4_DIR.parent / "exp3_hybrid_recall_faiss" / "data"


@pytest.fixture(scope="module")
def frozen_triplets():
    return load_jsonl(DATA_DIR / "bge_train_triplets.jsonl")


def test_frozen_triplets_and_manifest(frozen_triplets):
    manifest = load_json(DATA_DIR / "MANIFEST.json")
    assert manifest["dataset"] == "bge_train_triplets"
    meta = manifest["files"]["bge_train_triplets.jsonl"]
    p = DATA_DIR / "bge_train_triplets.jsonl"
    assert sha256_file(p) == meta["sha256"]
    assert p.stat().st_size == meta["bytes"]
    assert p.stat().st_size < 2 * 1024 * 1024  # keep repo light
    assert len(frozen_triplets) == meta["lines"] == 1080
    assert len(frozen_triplets) >= 1000
    from ml.benchmarks.common import sha256_text

    raw_lines = p.read_text(encoding="utf-8").splitlines()
    assert len(manifest["line_sha256"]) == len(raw_lines)
    for i, e in enumerate(manifest["line_sha256"]):
        assert e["sha256"] == sha256_text(raw_lines[i])
        assert e["id"] == frozen_triplets[i]["id"]


def test_triplet_determinism(tmp_path):
    m1 = gen4.generate(tmp_path / "a", EXP3_DATA_DIR)
    m2 = gen4.generate(tmp_path / "b", EXP3_DATA_DIR)
    assert m1 == m2
    assert sha256_file(tmp_path / "a" / "bge_train_triplets.jsonl") == sha256_file(
        DATA_DIR / "bge_train_triplets.jsonl"
    )
    assert sha256_file(tmp_path / "a" / "MANIFEST.json") == sha256_file(DATA_DIR / "MANIFEST.json")


def test_zero_overlap_with_exp3_test_set(frozen_triplets):
    overlap = gen4.check_overlap_with_exp3(frozen_triplets, EXP3_DATA_DIR)
    assert all(v == 0 for v in overlap.values()), overlap
    jobs = load_jsonl(EXP3_DATA_DIR / "recall_bench_v2_jobs.jsonl")
    cands = load_jsonl(EXP3_DATA_DIR / "recall_bench_v2_candidates.jsonl")
    exp3_test_jobs = [j for j in jobs if j["split"] == "test"]
    exp3_job_ids = {j["id"] for j in jobs}
    exp3_test_job_ids = {j["id"] for j in exp3_test_jobs}
    exp3_cand_ids = {c["id"] for c in cands}
    exp3_families = {j["family"] for j in exp3_test_jobs} | {c["family"] for c in cands}
    exp3_texts = {j["text"] for j in exp3_test_jobs} | {c["text"] for c in cands}

    bt_job_ids = {t["job_id"] for t in frozen_triplets}
    bt_cand_ids = {t["pos_candidate_id"] for t in frozen_triplets} | {
        t["neg_candidate_id"] for t in frozen_triplets
    }
    bt_families = set()
    for t in frozen_triplets:
        bt_families.add(t["family"])
        bt_families.update(t["template_families"].values())
        bt_families.update([t["job_family"], t["pos_family"], t["neg_family"]])
    bt_texts = set()
    for t in frozen_triplets:
        bt_texts.update([t["jd_text"], t["pos_resume"], t["hard_neg_resume"]])

    assert bt_job_ids.isdisjoint(exp3_test_job_ids)
    assert bt_job_ids.isdisjoint(exp3_job_ids)
    assert bt_cand_ids.isdisjoint(exp3_cand_ids)
    assert bt_families.isdisjoint(exp3_families)
    assert bt_texts.isdisjoint(exp3_texts)
    # namespaces used by Exp4 must not use Exp3 prefixes
    assert all(i.startswith("bt_") for i in bt_job_ids | bt_cand_ids)
    assert all(f.startswith("bt_") for f in bt_families)


def test_triplet_content_and_hard_negatives(frozen_triplets):
    types = {"missing_core_skill": 0, "negated_experience": 0}
    domains = set()
    for t in frozen_triplets:
        assert t["jd_text"].strip() and t["pos_resume"].strip() and t["hard_neg_resume"].strip()
        assert t["pos_resume"] != t["hard_neg_resume"]
        assert t["jd_text"] != t["pos_resume"] != t["hard_neg_resume"]
        assert t["hard_neg_type"] in types
        types[t["hard_neg_type"]] += 1
        domains.add(t["domain"])
        if t["hard_neg_type"] == "negated_experience":
            assert t["negated_skill"]
            assert t["negated_skill"] in t["hard_neg_resume"]
            assert ("仅了解" in t["hard_neg_resume"]) or ("只阅读过" in t["hard_neg_resume"])
        else:
            assert t["negated_skill"] is None
        for fam in t["template_families"].values():
            assert fam.startswith("bt_")
    assert types["missing_core_skill"] >= 450
    assert types["negated_experience"] >= 450
    assert domains == {"backend", "ai", "frontend", "data", "infra", "fullstack"}


def test_toy_adapter_training_is_deterministic_and_learns(frozen_triplets):
    subset = frozen_triplets[:64]
    W1, info1 = train4.train_toy_adapter(subset, dim=32, epochs=2, batch_size=16, lr=0.05, seed=42)
    W2, info2 = train4.train_toy_adapter(subset, dim=32, epochs=2, batch_size=16, lr=0.05, seed=42)
    assert W1.shape == (32, 32)
    assert np.isfinite(W1).all()
    assert np.array_equal(W1, W2)
    assert info1 == info2
    assert info1["trainable_params"] == 32 * 32
    assert info1["steps"] > 0
    assert np.isfinite(info1["final_full_loss"])
    assert info1["final_pos_cos"] > info1["final_hard_neg_cos"]


def test_train_smoke_cli_and_adapter_embedder(tmp_path):
    out_dir = tmp_path / "train"
    rc = train4.main(["--smoke", "--out-dir", str(out_dir)])
    assert rc == 0
    assert (out_dir / "toy_adapter.npz").exists()
    summary = json.loads((out_dir / "train_summary.json").read_text(encoding="utf-8"))
    assert summary["experiment"] == "exp4_bge_domain_ft"
    assert summary["info"]["backend"] == "toy_numpy"
    assert summary["adapter_bytes"] > 0
    assert summary["adapter_sha256"] == sha256_file(out_dir / "toy_adapter.npz")
    W = train4.load_toy_adapter(out_dir / "toy_adapter.npz")
    embedder = train4.ToyAdapterEmbedder(W)
    v = embedder.encode(["本人使用 FastAPI 开发订单系统", "团队同事负责 K8s 运维"])
    assert v.shape == (2, W.shape[0])
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-4)


def test_eval_bge_comparison_smoke(tmp_path):
    adapter_dir = tmp_path / "train"
    assert train4.main(["--smoke", "--out-dir", str(adapter_dir)]) == 0
    out_dir = tmp_path / "eval"
    rc = exp4_eval.main(
        [
            "--smoke",
            "--ft-adapter",
            str(adapter_dir / "toy_adapter.npz"),
            "--out-dir",
            str(out_dir),
            "--n-boot",
            "100",
        ]
    )
    assert rc == 0
    res = json.loads((out_dir / "exp4_eval_results.json").read_text(encoding="utf-8"))
    assert res["experiment"] == "exp4_bge_domain_ft_eval"
    assert res["n_test_jobs"] == 24 and res["n_candidates"] == 240
    assert res["config"]["orig_fallback"] is True
    assert res["config"]["ft_fallback"] is True
    assert "toy" in res["config"]["ft_embedder_name"]
    systems = res["systems"]
    assert set(systems.keys()) == {
        "orig_bge_only",
        "ft_bge_only",
        "orig_bge_fusion",
        "ft_bge_fusion",
    }
    for name, block in systems.items():
        for metric in ["recall@5", "recall@10", "mrr@10", "ndcg@5", "ndcg@10"]:
            ci = block["bootstrap_ci"][metric]
            assert 0.0 <= ci["mean"] <= 1.0
            assert ci["ci95_lo"] <= ci["mean"] <= ci["ci95_hi"]
            assert ci["n_boot"] == 100
    pairs = res["paired_bootstrap"]
    assert len(pairs) == 4
    for p in pairs:
        assert {"recall@5", "mrr@10", "ndcg@10"} <= set(p.keys())
        for metric in ["recall@5", "recall@10", "mrr@10", "ndcg@5", "ndcg@10"]:
            t = p[metric]
            assert 0.0 <= t["p_value"] <= 1.0
            assert t["ci95_lo"] <= t["delta"] <= t["ci95_hi"]
            assert t["significant_0.05"] == (t["p_value"] < 0.05)
    # delta of first comparison equals mean difference on test systems
    first = pairs[0]
    a = systems[first["pair"][0]]["means"]["ndcg@10"]
    b = systems[first["pair"][1]]["means"]["ndcg@10"]
    assert first["ndcg@10"]["delta"] == pytest.approx(a - b)
    md = (out_dir / "exp4_eval_summary.md").read_text(encoding="utf-8")
    assert "FT single vs orig single" in md and "FT fusion vs orig fusion" in md

    # determinism of metric means across reruns
    out2 = tmp_path / "eval2"
    assert (
        exp4_eval.main(
            [
                "--smoke",
                "--ft-adapter",
                str(adapter_dir / "toy_adapter.npz"),
                "--out-dir",
                str(out2),
                "--n-boot",
                "100",
            ]
        )
        == 0
    )
    res_b = json.loads((out2 / "exp4_eval_results.json").read_text(encoding="utf-8"))
    assert res_b["systems"]["ft_bge_only"]["means"] == systems["ft_bge_only"]["means"]


def test_eval_smoke_auto_toy_adapter_without_path(tmp_path):
    out_dir = tmp_path / "eval_auto"
    rc = exp4_eval.main(["--smoke", "--out-dir", str(out_dir), "--n-boot", "50"])
    assert rc == 0
    res = json.loads((out_dir / "exp4_eval_results.json").read_text(encoding="utf-8"))
    assert "toy" in res["config"]["ft_embedder_name"]
    assert res["systems"]["ft_bge_fusion"]["means"]["mrr@10"] >= 0.0
