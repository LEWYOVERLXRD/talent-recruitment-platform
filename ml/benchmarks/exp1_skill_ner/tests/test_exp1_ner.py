"""Exp1 tests: dataset determinism, thresholds, family isolation, leak checks,
gold consistency, metrics and smoke run/aggregation."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from ml.benchmarks.common import load_json, load_jsonl, sha256_file, sha256_text
from ml.benchmarks.exp1_skill_ner import gen_dataset, run_exp1
from ml.benchmarks.exp1_skill_ner import aggregate_exp1
from ml.benchmarks.exp1_skill_ner.skill_vocab import SKILL_ALIASES, find_alias_spans

EXP1_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = EXP1_DIR / "data"
LABELS = ["explicit_use", "team_other", "negation", "learning_plan", "no_skill"]


@pytest.fixture(scope="module")
def frozen_docs() -> List[Dict[str, Any]]:
    return load_jsonl(DATA_DIR / "resume_skill_v2.jsonl")


@pytest.fixture(scope="module")
def frozen_manifest() -> Dict[str, Any]:
    return load_json(DATA_DIR / "MANIFEST.json")


def test_frozen_dataset_exists_and_manifest_hashes(frozen_docs, frozen_manifest):
    manifest_path = DATA_DIR / "MANIFEST.json"
    assert manifest_path.exists()
    assert frozen_manifest["dataset"] == "resume_skill_v2"
    for name, meta in frozen_manifest["files"].items():
        p = DATA_DIR / name
        assert p.exists(), name
        assert sha256_file(p) == meta["sha256"]
        assert p.stat().st_size == meta["bytes"]
    raw_lines = (DATA_DIR / "resume_skill_v2.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(raw_lines) == len(frozen_docs)
    assert len(frozen_manifest["line_sha256"]) == len(frozen_docs)
    for i, entry in enumerate(frozen_manifest["line_sha256"]):
        assert entry["line"] == i + 1
        assert entry["sha256"] == sha256_text(raw_lines[i])
        assert entry["id"] == frozen_docs[i]["id"]
        assert entry["split"] == frozen_docs[i]["split"]
        assert entry["family"] == frozen_docs[i]["family"]


def test_deterministic_regeneration_matches_frozen(tmp_path):
    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    m1 = gen_dataset.generate(out1)
    m2 = gen_dataset.generate(out2)
    assert m1 == m2
    for name in ["resume_skill_v2.jsonl", "human_audit_sample.md"]:
        assert sha256_file(out1 / name) == sha256_file(DATA_DIR / name), name
    assert sha256_file(out1 / "MANIFEST.json") == sha256_file(DATA_DIR / "MANIFEST.json")


def test_scale_and_context_coverage(frozen_docs, frozen_manifest):
    stats = frozen_manifest["stats"]
    assert stats["totals"]["docs"] >= 240
    assert stats["totals"]["mentions"] >= 600
    test_rows = [d for d in frozen_docs if d["split"] == "test"]
    assert len(test_rows) >= 60
    test_mentions = sum(len(d["mentions"]) for d in test_rows)
    assert test_mentions >= 150
    # all 5 context labels covered in total and in test
    assert set(test_rows[0].keys()) >= {"context_label", "style", "family", "semantic_theme"}
    for split in ["train", "dev", "test"]:
        rows = [d for d in frozen_docs if d["split"] == split]
        label_set = {d["context_label"] for d in rows}
        assert label_set == set(LABELS), (split, label_set)
        for label in LABELS:
            assert sum(1 for d in rows if d["context_label"] == label) >= 1
    styles = {d["style"] for d in frozen_docs}
    assert {
        "long_paragraph",
        "mixed_alias",
        "compound_negation",
        "learning_plan",
        "team_scope",
        "no_skill_distractor",
    } <= styles
    # coverage of hard phenomena
    all_text = "\n".join(d["text"] for d in frozen_docs)
    assert ("未在生产使用" in all_text) or ("未在生产" in all_text)
    assert "仅了解" in all_text
    assert "团队同事" in all_text
    assert "计划" in all_text
    # mixed-language aliases / abbreviations present
    test_text = "\n".join(d["text"] for d in test_rows)
    alias_surface = {
        m["text"] for d in frozen_docs for m in d["mentions"]
    }
    short_aliases = {"K8s", "JS", "TS", "PG", "torch", "Vue3", "NodeJS", "SpringBoot", "Go语言"}
    assert len(alias_surface & short_aliases) >= 3, alias_surface & short_aliases
    assert len(test_text) > 500
    # multi-sentence requirement
    assert all(d["num_sentences"] >= 2 for d in frozen_docs)


def test_family_and_theme_isolation(frozen_docs):
    gen_dataset.validate_splits(frozen_docs)
    splits = ["train", "dev", "test"]
    fam = {s: {d["family"] for d in frozen_docs if d["split"] == s} for s in splits}
    theme = {s: {d["semantic_theme"] for d in frozen_docs if d["split"] == s} for s in splits}
    for i in range(len(splits)):
        for j in range(i + 1, len(splits)):
            assert fam[splits[i]].isdisjoint(fam[splits[j]])
            assert theme[splits[i]].isdisjoint(theme[splits[j]])
    # each family belongs to exactly one split
    mapping: Dict[str, str] = {}
    for d in frozen_docs:
        assert mapping.setdefault(d["family"], d["split"]) == d["split"]
    # no duplicate text / id anywhere
    assert len({d["id"] for d in frozen_docs}) == len(frozen_docs)
    assert len({d["text"] for d in frozen_docs}) == len(frozen_docs)


def test_gold_mentions_match_scanner_and_labels(frozen_docs):
    for doc in frozen_docs:
        text = doc["text"]
        scanner = find_alias_spans(text)
        gold = doc["mentions"]
        assert [(m["start"], m["end"], m["skill"]) for m in gold] == [
            (s["start"], s["end"], s["skill"]) for s in scanner
        ], doc["id"]
        assert doc["context_label"] in LABELS
        if doc["context_label"] == "no_skill":
            assert gold == []
        else:
            assert len(gold) >= 1
        for m in gold:
            assert text[m["start"] : m["end"]] == m["text"]
            assert m["skill"] in SKILL_ALIASES
            assert m["label"] in LABELS and m["label"] != "no_skill"
            assert m["used_explicitly"] == (m["label"] == "explicit_use")
        if doc["context_label"] == "explicit_use":
            assert all(m["label"] == "explicit_use" for m in gold)
        if doc["context_label"] == "team_other":
            labels = {m["label"] for m in gold}
            assert "team_other" in labels and "explicit_use" in labels
        if doc["context_label"] in ("negation", "learning_plan"):
            assert all(m["label"] == doc["context_label"] for m in gold)


def test_human_audit_sample_exists():
    p = DATA_DIR / "human_audit_sample.md"
    assert p.exists()
    text = p.read_text(encoding="utf-8")
    assert "human_audit_sample" in text
    assert "explicit_use" in text and "team_other" in text and "no_skill" in text
    assert "复核结论" in text


def test_run_exp1_smoke_and_aggregate(tmp_path):
    runs_dir = tmp_path / "runs"
    rc = run_exp1.main(
        [
            "--smoke",
            "--models",
            "hfl/rbt3",
            "--strategies",
            "full",
            "lora",
            "--lora-r",
            "4",
            "--lora-targets",
            "qv",
            "--seeds",
            "42,43",
            "--out-dir",
            str(runs_dir),
        ]
    )
    assert rc == 0
    files = sorted(runs_dir.glob("run_*.json"))
    assert len(files) == 4
    required_top = {
        "run_id",
        "backend",
        "model",
        "strategy",
        "lora_r",
        "lora_targets",
        "seed",
        "train",
        "metrics",
        "latency",
        "per_doc",
    }
    required_metrics = {
        "boundary_precision",
        "boundary_recall",
        "boundary_f1",
        "e2e_micro_f1",
        "e2e_macro_f1",
        "context_accuracy",
        "negation_fp_rate",
        "plan_fp_rate",
        "neg_plan_fp_rate",
        "explicit_usage_recall",
    }
    for f in files:
        run = json.loads(f.read_text(encoding="utf-8"))
        assert required_top <= set(run.keys())
        assert required_metrics <= set(run["metrics"].keys())
        assert run["backend"] == "toy_heuristic"
        m = run["metrics"]
        assert 0.0 <= m["boundary_f1"] <= 1.0
        assert m["e2e_micro_f1"] == pytest.approx(1.0)
        assert m["context_accuracy"] == pytest.approx(1.0)
        assert m["neg_plan_fp_rate"] == pytest.approx(0.0)
        assert m["explicit_usage_recall"] == pytest.approx(1.0)
        tr = run["train"]
        assert tr["trainable_params"] > 0
        assert 0 < tr["trainable_ratio"] <= 1.0
        assert tr["checkpoint_bytes"] > 0
        assert tr["train_time_s"] >= 0
        assert run["latency"]["cpu"]["n"] == 68
        assert run["latency"]["cpu"]["p95_ms"] >= run["latency"]["cpu"]["p50_ms"] > 0
        assert len(run["per_doc"]) == 68
    lora_runs = [json.loads(f.read_text(encoding="utf-8")) for f in files if "_lora_" in f.name]
    full_runs = [json.loads(f.read_text(encoding="utf-8")) for f in files if "_full_" in f.name]
    assert all(r["lora_r"] == 4 and r["lora_targets"] == "qv" for r in lora_runs)
    assert all(r["lora_r"] is None for r in full_runs)
    assert lora_runs[0]["train"]["trainable_params"] < full_runs[0]["train"]["trainable_params"]

    agg_dir = tmp_path / "agg"
    rc2 = aggregate_exp1.main(
        ["--runs-dir", str(runs_dir), "--out-dir", str(agg_dir), "--n-boot", "100"]
    )
    assert rc2 == 0
    agg = json.loads((agg_dir / "exp1_aggregate.json").read_text(encoding="utf-8"))
    assert agg["n_runs"] == 4
    assert agg["n_configs"] == 2
    for cfg in agg["configs"]:
        assert cfg["n_seeds"] == 2
        ms = cfg["metrics"]["e2e_micro_f1"]
        assert ms["mean"] == pytest.approx(1.0)
        assert ms["std"] == pytest.approx(0.0)
        boot = cfg["bootstrap_ci"]["e2e_micro_f1"]
        assert boot["lo"] <= boot["estimate"] <= boot["hi"]
        assert boot["n_boot"] == 100
    md = (agg_dir / "exp1_summary.md").read_text(encoding="utf-8")
    assert "Paired Bootstrap" in md
    assert "Bootstrap 95% CI" in md
    assert "hfl/rbt3 / full" in md


def _synthetic_run(model: str, strategy: str, seed: int, tp: int, fp: int, fn: int) -> Dict[str, Any]:
    per_doc = []
    # deterministic per-doc distribution
    for i in range(10):
        d_tp = tp if i < tp else 0
        per_doc.append(
            {
                "id": f"d{i}",
                "btp": 2,
                "bfp": 0,
                "bfn": 0,
                "neg_total": 1,
                "neg_fired": 0 if i >= 2 else 1,
                "plan_total": 1,
                "plan_fired": 0 if i >= 2 else 1,
                "team_total": 1,
                "team_fired": 0,
                "expl_total": 2,
                "expl_matched": 2 if i < tp else 1,
                "pos_gold": 2,
                "pos_pred": 2 if i < tp + fp else 0,
                "pos_tp": 2 if i < tp else 1,
            }
        )
    return {
        "run_id": f"{model}_{strategy}_{seed}",
        "experiment": "exp1_skill_ner",
        "model": model,
        "strategy": strategy,
        "lora_r": 8 if strategy == "lora" else None,
        "lora_targets": "qv" if strategy == "lora" else None,
        "seed": seed,
        "backend": "synthetic_test",
        "metrics": {
            "boundary_precision": 1.0,
            "boundary_recall": 1.0,
            "boundary_f1": 1.0,
            "e2e_micro_f1": 0.85,
            "e2e_macro_f1": 0.75,
            "context_accuracy": 0.9,
            "negation_fp_rate": 0.2,
            "plan_fp_rate": 0.2,
            "team_fp_rate": 0.0,
            "neg_plan_fp_rate": 0.2,
            "explicit_usage_recall": 0.8,
        },
        "train": {
            "trainable_params": 1000 if strategy == "lora" else 100000,
            "total_params": 100000,
            "trainable_ratio": 0.01 if strategy == "lora" else 1.0,
            "checkpoint_bytes": 4000,
            "train_time_s": 1.0,
            "peak_gpu_mem_mb": 10.0,
        },
        "latency": {"cpu": {"p50_ms": 1.0, "p95_ms": 2.0}, "gpu": None},
        "per_doc": per_doc,
    }


def test_aggregate_with_synthetic_runs(tmp_path):
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    for seed in [42, 43, 44]:
        for model, strategy, tp in [("hfl/rbt3", "full", 5), ("hfl/rbt3", "lora", 6)]:
            run = _synthetic_run(model, strategy, seed, tp=tp, fp=1, fn=1)
            (runs_dir / f"run_{model.replace('/', '_')}_{strategy}_{seed}.json").write_text(
                json.dumps(run), encoding="utf-8"
            )
    agg = aggregate_exp1.aggregate_runs(
        [json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs_dir.glob("run_*.json"))],
        n_boot=150,
        seed=123,
    )
    assert agg["n_configs"] == 2
    assert len(agg["paired_bootstrap"]) == 2  # 1 pair x 2 metrics
    for cfg in agg["configs"]:
        assert cfg["n_seeds"] == 3
        assert cfg["metrics"]["e2e_micro_f1"]["std"] == pytest.approx(0.0)
        ci = cfg["bootstrap_ci"]["e2e_micro_f1"]
        assert 0.0 <= ci["lo"] <= ci["estimate"] <= ci["hi"] <= 1.0
    for p in agg["paired_bootstrap"]:
        assert 0.0 <= p["p_value"] <= 1.0
        assert p["metric"] in ("e2e_micro_f1", "boundary_f1")
        assert p["n_docs"] == 10
    md = aggregate_exp1.render_markdown(agg)
    assert "hfl/rbt3 / lora (r=8, qv)" in md
    # deterministic bootstrap
    agg2 = aggregate_exp1.aggregate_runs(
        [json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs_dir.glob("run_*.json"))],
        n_boot=150,
        seed=123,
    )
    assert agg == agg2
