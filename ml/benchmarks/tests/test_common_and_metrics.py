"""Tests for shared metrics, statistics helpers and CLI entry points."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from ml.benchmarks.common import (
    bootstrap_ci,
    hash_embed_one,
    hash_embeddings,
    latency_stats,
    mean_std,
    paired_bootstrap_pvalue,
    percentile,
    prf,
)
from ml.benchmarks.metrics import evaluate_docs, summarize_metric_from_per_doc

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_prf_basic():
    out = prf(2, 1, 1)
    assert out["precision"] == pytest.approx(2 / 3)
    assert out["recall"] == pytest.approx(2 / 3)
    assert out["f1"] == pytest.approx(2 / 3)
    empty = prf(0, 0, 0)
    assert empty["f1"] == 0.0


def test_mean_std_and_latency_stats():
    ms = mean_std([1.0, 3.0])
    assert ms["mean"] == pytest.approx(2.0)
    assert ms["std"] == pytest.approx(1.0)
    lat = latency_stats([1.0, 2.0, 3.0, 4.0, 100.0])
    assert lat["n"] == 5
    assert lat["p50_ms"] == pytest.approx(3.0)
    assert lat["p95_ms"] > lat["p50_ms"]
    assert percentile([10.0, 20.0, 30.0, 40.0], 50) == pytest.approx(25.0)


def test_hash_embedding_deterministic_and_normalized():
    a = hash_embed_one("本人熟悉 FastAPI 与 K8s", dim=128)
    b = hash_embed_one("本人熟悉 FastAPI 与 K8s", dim=128)
    c = hash_embed_one("团队同事负责 Kubernetes 运维", dim=128)
    assert np.array_equal(a, b)
    assert np.linalg.norm(a) == pytest.approx(1.0, abs=1e-5)
    assert float(a @ c) < 0.99
    mat = hash_embeddings(["Python 后端", "Vue 前端"], dim=64)
    assert mat.shape == (2, 64)


def test_bootstrap_deterministic_and_paired():
    values = np.arange(20, dtype=np.float64)

    def stat(idx):
        return float(values[idx].mean())

    ci1 = bootstrap_ci(stat, 20, n_boot=200, seed=7)
    ci2 = bootstrap_ci(stat, 20, n_boot=200, seed=7)
    assert ci1 == ci2
    assert ci1["lo"] <= ci1["estimate"] <= ci1["hi"]
    assert ci1["estimate"] == pytest.approx(9.5)

    def stat_a(idx):
        return float((values[idx] + 5).mean())

    p = paired_bootstrap_pvalue(stat_a, stat, 20, n_boot=200, seed=7)
    assert p["delta"] == pytest.approx(5.0)
    assert p["p_value"] < 0.05
    assert 0.0 <= p["p_value"] <= 1.0


def _gold_doc():
    return {
        "id": "doc1",
        "mentions": [
            {"start": 0, "end": 6, "skill": "python", "label": "explicit_use"},
            {"start": 7, "end": 10, "skill": "kafka", "label": "negation"},
        ],
    }


def test_evaluate_docs_metric_correctness():
    docs = [_gold_doc()]
    # perfect prediction
    preds = {
        "doc1": [
            {"start": 0, "end": 6, "skill": "python", "context": "explicit_use"},
            {"start": 7, "end": 10, "skill": "kafka", "context": "negation"},
        ]
    }
    m = evaluate_docs(docs, preds)
    assert m["boundary_precision"] == 1.0
    assert m["boundary_recall"] == 1.0
    assert m["boundary_f1"] == 1.0
    assert m["context_accuracy"] == 1.0
    assert m["e2e_micro_f1"] == 1.0
    assert m["negation_fp_rate"] == 0.0
    assert m["explicit_usage_recall"] == 1.0

    # falsely predict kafka as explicit -> neg FP, extra FP
    preds_bad = {
        "doc1": [
            {"start": 0, "end": 6, "skill": "python", "context": "explicit_use"},
            {"start": 7, "end": 10, "skill": "kafka", "context": "explicit_use"},
        ]
    }
    m2 = evaluate_docs(docs, preds_bad)
    assert m2["negation_fp_rate"] == 1.0
    assert m2["neg_plan_fp_rate"] == 1.0
    assert m2["context_accuracy"] == pytest.approx(0.5)
    assert m2["e2e_micro_precision"] == pytest.approx(0.5)
    assert m2["e2e_micro_recall"] == pytest.approx(1.0)
    assert m2["e2e_micro_f1"] == pytest.approx(2 * 0.5 * 1.0 / 1.5)

    # missed entity
    m3 = evaluate_docs(docs, {"doc1": []})
    assert m3["boundary_recall"] == 0.0
    assert m3["explicit_usage_recall"] == 0.0
    assert m3["negation_fp_rate"] == 0.0

    # summarize_metric_from_per_doc consistency
    for metric in ["e2e_micro_f1", "boundary_f1", "neg_plan_fp_rate", "explicit_usage_recall"]:
        v = summarize_metric_from_per_doc(m["per_doc"], np.arange(len(m["per_doc"])), metric)
        assert 0.0 <= v <= 1.0


@pytest.mark.parametrize(
    "rel_script",
    [
        "ml/benchmarks/exp1_skill_ner/gen_dataset.py",
        "ml/benchmarks/exp1_skill_ner/run_exp1.py",
        "ml/benchmarks/exp1_skill_ner/aggregate_exp1.py",
        "ml/benchmarks/exp2_hybrid_cascade/run_exp2.py",
        "ml/benchmarks/exp3_hybrid_recall_faiss/gen_dataset.py",
        "ml/benchmarks/exp3_hybrid_recall_faiss/run_exp3_recall.py",
        "ml/benchmarks/exp3_hybrid_recall_faiss/bench_faiss_scaling.py",
        "ml/benchmarks/exp4_bge_domain_ft/gen_dataset.py",
        "ml/benchmarks/exp4_bge_domain_ft/train_bge_lora.py",
        "ml/benchmarks/exp4_bge_domain_ft/eval_bge_comparison.py",
        "ml/benchmarks/pack_gpu_suite.py",
    ],
)
def test_cli_help(rel_script):
    script = REPO_ROOT / rel_script
    assert script.exists(), script
    proc = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "usage" in proc.stdout.lower()


def test_run_gpu_suite_bash_syntax():
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash not available in this environment")
    script = REPO_ROOT / "ml" / "benchmarks" / "run_gpu_suite.sh"
    script_rel = "ml/benchmarks/run_gpu_suite.sh"
    # Feed the script through stdin so WSL/bash on Windows is never given a
    # backslash absolute path (which it cannot resolve).
    proc = subprocess.run(
        [bash, "-n"],
        input=script.read_bytes().replace(b"\r\n", b"\n"),
        capture_output=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    # dry-run must plan jobs without executing anything (relative path for WSL)
    proc2 = subprocess.run(
        [bash, script_rel, "--dry-run", "--gpus", "0,1", "--out-dir", ".tmp/_dry_run_test"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc2.returncode == 0, proc2.stderr
    assert "[dry-run]" in proc2.stdout
    assert "exp2_llm_0shot" in proc2.stdout
    assert "exp4_bge_train_eval" in proc2.stdout
