"""Exp2 tests: strict LLM JSON parsing, span tracing validation, cascade
routing logic, Pareto scanning and CPU smoke end-to-end."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from ml.benchmarks.exp2_hybrid_cascade import llm_utils, run_exp2
from ml.benchmarks.exp2_hybrid_cascade.llm_backend import MockLLMBackend

EXP2_DIR = Path(__file__).resolve().parents[1]


def test_parse_llm_json_accepts_valid_and_fenced():
    raw = '{"skills":[{"name":"FastAPI","evidence":"本人使用 FastAPI 开发","context":"explicit_use"}]}'
    items = llm_utils.parse_llm_json(raw)
    assert len(items) == 1 and items[0]["name"] == "FastAPI"
    fenced = "```json\n" + raw + "\n```"
    assert llm_utils.parse_llm_json(fenced) == items
    empty = '{"skills":[]}'
    assert llm_utils.parse_llm_json(empty) == []
    with_prose = "答案如下：\n" + raw + "\n以上。"
    assert llm_utils.parse_llm_json(with_prose) == items


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not json at all",
        '{"skills": "oops"}',
        '{"items": []}',
        '{"skills":[{"name":"FastAPI","evidence":"e"}]}',
        '{"skills":[{"name":"","evidence":"e","context":"explicit_use"}]}',
        '{"skills":[{"name":"FastAPI","evidence":"e","context":123}]}',
        '{"skills":[{"name":"FastAPI","evidence":"e","context":"explicit_use"',
    ],
)
def test_parse_llm_json_rejects_malformed(bad):
    with pytest.raises(llm_utils.LLMResponseError):
        llm_utils.parse_llm_json(bad)


def test_trace_spans_validates_evidence_and_offsets():
    text = "团队同事负责 K8s 集群运维，本人负责 FastAPI 接口开发。"
    items = [
        {"name": "K8s", "evidence": "团队同事负责 K8s 集群运维", "context": "team_other"},
        {"name": "FastAPI", "evidence": "本人负责 FastAPI 接口开发", "context": "explicit_use"},
    ]
    preds, stats = llm_utils.trace_spans(text, items)
    assert stats["raw_items"] == 2
    assert stats["valid_spans"] == 2
    assert stats["trace_failures"] == 0
    assert stats["invalid_context"] == 0
    for p in preds:
        assert text[p["start"] : p["end"]] == p["text"]
    assert preds[0]["skill"] == "kubernetes" and preds[0]["context"] == "team_other"
    assert preds[1]["skill"] == "fastapi" and preds[1]["context"] == "explicit_use"


def test_trace_spans_rejects_hallucinated_or_invalid_items():
    text = "本人仅了解 JavaScript 的基本概念，未在生产环境使用过。"
    items = [
        # evidence not verbatim in text -> trace failure
        {"name": "JavaScript", "evidence": "本人使用 JavaScript 开发项目", "context": "explicit_use"},
        # Java must NOT match inside JavaScript
        {"name": "Java", "evidence": "本人仅了解 JavaScript 的基本概念", "context": "negation"},
        # invalid context label
        {"name": "JavaScript", "evidence": "本人仅了解 JavaScript 的基本概念", "context": "positive"},
        # valid one
        {"name": "JavaScript", "evidence": "本人仅了解 JavaScript 的基本概念，未在生产环境使用过", "context": "negation"},
    ]
    preds, stats = llm_utils.trace_spans(text, items)
    assert stats["raw_items"] == 4
    assert stats["valid_spans"] == 1
    assert stats["trace_failures"] == 2
    assert stats["invalid_context"] == 1
    assert preds[0]["skill"] == "javascript"
    assert text[preds[0]["start"] : preds[0]["end"]] == "JavaScript"


def test_trace_spans_canonical_name_alias_fallback_and_duplicates():
    text = "本人负责 K8s 集群的日常维护，并参与容器平台建设。"
    items = [
        {"name": "kubernetes", "evidence": "本人负责 K8s 集群的日常维护", "context": "explicit_use"},
        {"name": "K8s", "evidence": "本人负责 K8s 集群的日常维护", "context": "explicit_use"},
    ]
    preds, stats = llm_utils.trace_spans(text, items)
    assert stats["valid_spans"] == 1
    assert stats["duplicates"] == 1
    assert preds[0]["skill"] == "kubernetes"
    assert text[preds[0]["start"] : preds[0]["end"]] == "K8s"


@pytest.mark.parametrize(
    "small_conf,tau,expect_llm",
    [
        (0.95, 0.80, False),
        (0.80, 0.80, False),  # conf >= tau stays on small model
        (0.79, 0.80, True),
        (0.50, 0.50, False),
        (0.49, 0.50, True),
        (0.96, 0.95, False),
        (0.10, 0.95, True),
    ],
)
def test_cascade_route_threshold_logic(small_conf, tau, expect_llm):
    small = [{"start": 0, "end": 1, "skill": "python", "context": "explicit_use"}]
    llm = [{"start": 0, "end": 1, "skill": "python", "context": "negation"}]
    preds, routed = run_exp2.cascade_route(small, small_conf, llm, tau)
    assert routed is expect_llm
    assert preds is (llm if expect_llm else small)


def test_mock_llm_backend_is_deterministic_and_valid():
    backend = MockLLMBackend()
    text = "团队同事负责 K8s 运维，本人负责 FastAPI 接口开发。\n下一步计划系统学习 Vue3。"
    r1 = backend.extract(text, shot=0)
    r2 = backend.extract(text, shot=3)
    assert r1["raw"] == r2["raw"]
    items = llm_utils.parse_llm_json(r1["raw"])
    preds, stats = llm_utils.trace_spans(text, items)
    assert stats["trace_failures"] == 0
    labels = {(p["skill"], p["context"]) for p in preds}
    assert ("kubernetes", "team_other") in labels
    assert ("fastapi", "explicit_use") in labels
    assert ("vue", "learning_plan") in labels
    assert r2["prompt_tokens"] > r1["prompt_tokens"]  # 3-shot prompt is longer


def test_run_exp2_smoke_end_to_end(tmp_path):
    out_dir = tmp_path / "exp2"
    rc = run_exp2.main(["--smoke", "--out-dir", str(out_dir)])
    assert rc == 0
    for name in ["exp2_results.json", "exp2_summary.md", "exp2_pareto.md"]:
        assert (out_dir / name).exists(), name
    res = json.loads((out_dir / "exp2_results.json").read_text(encoding="utf-8"))
    assert res["experiment"] == "exp2_hybrid_cascade"
    assert res["n_test_docs"] == 68
    assert set(res["systems"].keys()) == {"sys1_dict", "sys2_small_lora", "sys3_llm"}

    d = res["systems"]["sys1_dict"]["metrics"]
    s = res["systems"]["sys2_small_lora"]["metrics"]
    l = res["systems"]["sys3_llm"]["metrics"]
    # rule dictionary baseline has high negation/plan false positive rate
    assert d["neg_plan_fp_rate"] == pytest.approx(1.0)
    # small model beats dictionary; mock LLM is perfect on this synthetic set
    assert s["e2e_micro_f1"] > d["e2e_micro_f1"]
    assert l["e2e_micro_f1"] == pytest.approx(1.0)
    assert l["neg_plan_fp_rate"] == pytest.approx(0.0)
    assert res["systems"]["sys3_llm"]["validation"]["trace_failures"] == 0
    assert res["systems"]["sys3_llm"]["validation"]["parse_errors"] == 0
    assert res["systems"]["sys3_llm"]["tokens"]["prompt_tokens_total"] > 0
    assert res["systems"]["sys3_llm"]["cost_per_1k_resumes"] > 0
    assert res["systems"]["sys1_dict"]["latency"]["n"] == 68
    assert res["systems"]["sys2_small_lora"]["latency"]["n"] == 68
    assert res["systems"]["sys3_llm"]["latency"]["n"] == 68
    assert res["systems"]["sys2_small_lora"]["latency"]["p50_ms"] > 0

    pareto = res["cascade"]["pareto"]
    assert [r["tau"] for r in pareto] == [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]
    for r in pareto:
        assert 0.0 <= r["e2e_micro_f1"] <= 1.0
        assert 0.0 <= r["neg_plan_fp_rate"] <= 1.0
        assert 0.0 <= r["llm_routing_rate"] <= 1.0
        assert r["avg_latency_ms"] > 0
        assert r["p95_latency_ms"] >= r["avg_latency_ms"]
        assert r["cost_per_1k_resumes"] >= 0
        if r["llm_routed_docs"] == 0:
            assert r["cost_per_1k_resumes"] == 0.0
    # routing rate is monotonic non-decreasing in tau
    rates = [r["llm_routing_rate"] for r in pareto]
    assert all(b >= a for a, b in zip(rates, rates[1:]))
    # cascade at tau=0.7 fixes small-model errors at a fraction of LLM cost
    row_07 = next(r for r in pareto if r["tau"] == 0.7)
    assert 0.0 < row_07["llm_routing_rate"] < 1.0
    assert row_07["e2e_micro_f1"] > s["e2e_micro_f1"]
    assert row_07["cost_per_1k_resumes"] < res["systems"]["sys3_llm"]["cost_per_1k_resumes"]

    md = (out_dir / "exp2_pareto.md").read_text(encoding="utf-8")
    assert "tau" in md and "0.95" in md and "LLM routing" in md
    summary = (out_dir / "exp2_summary.md").read_text(encoding="utf-8")
    assert "sys1_dict" in summary and "sys2_small_lora" in summary and "sys3_llm" in summary

    # determinism: rerun into second dir -> identical metrics / routing
    out2 = tmp_path / "exp2_b"
    assert run_exp2.main(["--smoke", "--out-dir", str(out2)]) == 0
    res2 = json.loads((out2 / "exp2_results.json").read_text(encoding="utf-8"))
    assert [r["e2e_micro_f1"] for r in res2["cascade"]["pareto"]] == [
        r["e2e_micro_f1"] for r in pareto
    ]
    assert [r["llm_routing_rate"] for r in res2["cascade"]["pareto"]] == [r["llm_routing_rate"] for r in pareto]


def test_custom_taus_and_pricing_args(tmp_path):
    out_dir = tmp_path / "exp2_custom"
    rc = run_exp2.main(
        [
            "--smoke",
            "--taus",
            "0.60,0.90",
            "--llm-input-price-per-1m",
            "10",
            "--llm-output-price-per-1m",
            "20",
            "--shot",
            "3",
            "--out-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    res = json.loads((out_dir / "exp2_results.json").read_text(encoding="utf-8"))
    assert [r["tau"] for r in res["cascade"]["pareto"]] == [0.6, 0.9]
    assert res["config"]["shot"] == 3
    assert res["config"]["llm_input_price_per_1m"] == 10.0
    # higher price -> proportionally higher cost
    row = res["cascade"]["pareto"][0]
    tokens_in = row["routed_prompt_tokens"]
    tokens_out = row["routed_completion_tokens"]
    expected = ((tokens_in / 1e6) * 10.0 + (tokens_out / 1e6) * 20.0) / row["n_docs"] * 1000.0
    assert row["cost_per_1k_resumes"] == pytest.approx(expected)
