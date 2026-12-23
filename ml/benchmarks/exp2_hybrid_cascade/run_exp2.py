"""Exp2: four-way hybrid cascade comparison on the frozen Exp1 test set.

Systems::

    sys1_dict        rule dictionary baseline (all dictionary hits -> explicit_use)
    sys2_small_lora  small LoRA model with per-span confidence (torch) or
                     deterministic simulator (smoke / CPU)
    sys3_llm         LLM extraction (hf_local Qwen2.5-7B-Instruct / openai_compat / mock)
    sys4_cascade     confidence routing: doc goes to LLM iff small_conf < tau;
                     scans tau in [0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.95]

Smoke::

    python ml/benchmarks/exp2_hybrid_cascade/run_exp2.py --smoke --out-dir /tmp/exp2_smoke

GPU::

    python ml/benchmarks/exp2_hybrid_cascade/run_exp2.py \
        --small-backend torch --adapter-path results/exp1/checkpoints/<adapter_dir> \
        --llm-backend hf_local --model Qwen/Qwen2.5-7B-Instruct --shot 3 \
        --out-dir results/exp2
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    configure_torch_threads,  # noqa: E402
    latency_stats,
    load_jsonl,
    md_table,
    percentile,
    sha256_file,
    write_json,
)
from ml.benchmarks.exp1_skill_ner.heuristics import (  # noqa: E402
    doc_confidence,
    predict_small_model_sim,
)
from ml.benchmarks.exp1_skill_ner.skill_vocab import (  # noqa: E402
    SKILL_ALIASES,
    find_alias_spans,
)
from ml.benchmarks.exp2_hybrid_cascade.llm_backend import make_llm_backend  # noqa: E402
from ml.benchmarks.exp2_hybrid_cascade.llm_utils import (  # noqa: E402
    ALLOWED_CONTEXTS,
    LLMResponseError,
    parse_llm_json,
    trace_spans,
)
from ml.benchmarks.metrics import evaluate_docs  # noqa: E402

DEFAULT_DATA_DIR = _REPO_ROOT / "ml" / "benchmarks" / "exp1_skill_ner" / "data"
DEFAULT_OUT_DIR = _REPO_ROOT / ".tmp" / "exp2_runs"
DEFAULT_TAUS = [0.50, 0.60, 0.70, 0.80, 0.85, 0.90, 0.95]


# ---------------------------------------------------------------------------
# System 1: rule dictionary baseline
# ---------------------------------------------------------------------------


def predict_dict_baseline(text: str) -> List[Dict[str, Any]]:
    """Naive dictionary baseline: every alias hit is reported as explicit use."""
    return [
        {
            "start": int(sp["start"]),
            "end": int(sp["end"]),
            "skill": sp["skill"],
            "context": "explicit_use",
            "confidence": 1.0,
            "text": sp["text"],
        }
        for sp in find_alias_spans(text)
    ]


# ---------------------------------------------------------------------------
# System 2: small model (toy simulator or torch LoRA adapter)
# ---------------------------------------------------------------------------


def _load_small_torch(base_model: str, adapter_path: Optional[str], device_arg: str) -> Tuple[Any, Any, str]:
    try:
        import torch  # type: ignore
        import transformers  # type: ignore
    except Exception as exc:  # pragma: no cover - optional heavy deps
        raise SystemExit(
            "Exp2 small torch backend requires torch and transformers. "
            "Use --small-backend toy / --smoke or install dependencies. "
            f"Import error: {exc}"
        ) from exc
    from ml.benchmarks.exp1_skill_ner.run_exp1 import (  # local import to keep module light
        BIOLABELS,
        ID2LABEL,
        LABEL2ID,
    )

    configure_torch_threads()
    device = ("cuda" if torch.cuda.is_available() else "cpu") if device_arg == "auto" else device_arg
    tokenizer = transformers.AutoTokenizer.from_pretrained(base_model)
    _model_kwargs = dict(num_labels=len(BIOLABELS), id2label=ID2LABEL, label2id=LABEL2ID)
    try:
        model = transformers.AutoModelForTokenClassification.from_pretrained(
            base_model, use_kernels=False, **_model_kwargs
        )
    except TypeError:  # older transformers without use_kernels kwarg
        model = transformers.AutoModelForTokenClassification.from_pretrained(
            base_model, **_model_kwargs
        )
    if adapter_path:
        try:
            import peft  # type: ignore
        except Exception as exc:  # pragma: no cover
            raise SystemExit(f"Exp2 --adapter-path requires peft: {exc}") from exc
        model = peft.PeftModel.from_pretrained(model, adapter_path)
    model.to(device)
    model.eval()
    return tokenizer, model, device


def _predict_one_small_torch(tokenizer: Any, model: Any, device: str, text: str) -> List[Dict[str, Any]]:
    import torch  # type: ignore
    from ml.benchmarks.exp1_skill_ner.run_exp1 import _decode_predictions

    enc = tokenizer(
        text,
        return_offsets_mapping=True,
        truncation=True,
        max_length=256,
        add_special_tokens=True,
    )
    offsets = [(int(s), int(e)) for s, e in enc["offset_mapping"]]
    input_ids = torch.tensor([enc["input_ids"]], dtype=torch.long, device=device)
    attn = torch.tensor([enc["attention_mask"]], dtype=torch.long, device=device)
    with torch.no_grad():
        logits = model(input_ids=input_ids, attention_mask=attn).logits[0]
        probs = torch.softmax(logits, dim=-1)
        max_probs, label_ids = probs.max(dim=-1)
        label_list = label_ids.tolist()
        conf_list = max_probs.tolist()
    preds = _decode_predictions(text, offsets, label_list)
    for p in preds:
        span_confs = [
            float(conf_list[i])
            for i, (s, e) in enumerate(offsets)
            if s < e and p["start"] <= s and e <= p["end"]
        ]
        p["confidence"] = round(sum(span_confs) / len(span_confs), 6) if span_confs else 0.0
    return preds


def run_small_model(
    test_docs: List[Dict[str, Any]], args: argparse.Namespace
) -> Tuple[Dict[str, List[Dict[str, Any]]], List[float], Dict[str, float]]:
    texts = [d["text"] for d in test_docs]
    pred_list: List[List[Dict[str, Any]]] = []
    latencies: List[float] = []
    if args.small_backend == "toy":
        for text in texts:
            t0 = time.perf_counter()
            preds = predict_small_model_sim(text)
            latencies.append(max(1e-6, (time.perf_counter() - t0) * 1000.0))
            pred_list.append(preds)
    else:
        tokenizer, model, device = _load_small_torch(args.base_model, args.adapter_path, args.small_device)
        for text in texts:
            t0 = time.perf_counter()
            preds = _predict_one_small_torch(tokenizer, model, device, text)
            if device == "cuda":  # pragma: no cover - GPU only
                import torch  # type: ignore

                torch.cuda.synchronize()
            latencies.append(max(1e-6, (time.perf_counter() - t0) * 1000.0))
            pred_list.append(preds)
    pred_docs: Dict[str, List[Dict[str, Any]]] = {}
    confs: Dict[str, float] = {}
    for doc, preds in zip(test_docs, pred_list):
        pred_docs[doc["id"]] = preds
        confs[doc["id"]] = doc_confidence(preds)
    return pred_docs, latencies, confs


# ---------------------------------------------------------------------------
# System 3: LLM
# ---------------------------------------------------------------------------


def _sample_latency_indices(n: int, k: int) -> List[int]:
    """Deterministic evenly spaced sample indices for single-request latency measurement."""
    if k <= 0 or n <= 0:
        return []
    if n <= k:
        return list(range(n))
    if k == 1:
        return [0]
    return sorted({int(round(i * (n - 1) / (k - 1))) for i in range(k)})


def run_llm_system(
    test_docs: List[Dict[str, Any]], args: argparse.Namespace
) -> Dict[str, Any]:
    backend = make_llm_backend(args.llm_backend, args)
    pred_docs: Dict[str, List[Dict[str, Any]]] = {}
    latencies: List[float] = []
    token_usage: Dict[str, Dict[str, int]] = {}
    agg_stats = {
        "raw_items": 0,
        "valid_spans": 0,
        "trace_failures": 0,
        "invalid_context": 0,
        "duplicates": 0,
        "parse_errors": 0,
        "docs": len(test_docs),
    }
    batch_size = max(1, int(getattr(args, "llm_batch_size", 1) or 1))
    batch_elapsed_ms: List[float] = []
    batch_rows: List[Dict[str, Any]] = []
    total_batch_wall_s = 0.0

    for start in range(0, len(test_docs), batch_size):
        batch_docs = test_docs[start : start + batch_size]
        t0 = time.perf_counter()
        if batch_size > 1:
            results = backend.extract_batch([d["text"] for d in batch_docs], shot=args.shot)
        else:
            results = [backend.extract(d["text"], shot=args.shot) for d in batch_docs]
        elapsed_ms = max(1e-6, (time.perf_counter() - t0) * 1000.0)
        total_batch_wall_s += elapsed_ms / 1000.0
        batch_elapsed_ms.append(elapsed_ms)
        amortized = elapsed_ms / max(1, len(batch_docs))
        batch_rows.append(
            {
                "batch_index": len(batch_rows),
                "batch_size": len(batch_docs),
                "elapsed_ms": round(elapsed_ms, 3),
                "amortized_ms_per_doc": round(amortized, 3),
            }
        )
        for doc, res in zip(batch_docs, results):
            latencies.append(amortized)
            raw = res.get("raw", "")
            usage = {
                "prompt_tokens": int(res.get("prompt_tokens", 0)),
                "completion_tokens": int(res.get("completion_tokens", 0)),
            }
            token_usage[doc["id"]] = usage
            try:
                items = parse_llm_json(raw)
            except LLMResponseError:
                agg_stats["parse_errors"] += 1
                pred_docs[doc["id"]] = []
                continue
            preds, stats = trace_spans(doc["text"], items)
            for k in ("raw_items", "valid_spans", "trace_failures", "invalid_context", "duplicates"):
                agg_stats[k] += stats[k]
            pred_docs[doc["id"]] = preds

    throughput = (len(test_docs) / total_batch_wall_s) if total_batch_wall_s > 0 else 0.0
    batch_inference = {
        "batch_size": batch_size,
        "n_batches": len(batch_rows),
        "total_wall_s": round(total_batch_wall_s, 4),
        "throughput_docs_per_s": round(throughput, 4),
        "batch_latency": latency_stats(batch_elapsed_ms),
        "amortized_per_doc_latency": latency_stats(latencies),
        "batches": batch_rows,
    }

    # Separate batch_size=1 single-request latency on deterministic sampled docs (same backend instance).
    k_single = int(getattr(args, "single_latency_docs", 15) or 0)
    single_idx = _sample_latency_indices(len(test_docs), k_single)
    single_lat_ms: List[float] = []
    single_doc_ids: List[str] = []
    for idx in single_idx:
        doc = test_docs[idx]
        t0 = time.perf_counter()
        backend.extract(doc["text"], shot=args.shot)
        single_lat_ms.append(max(1e-6, (time.perf_counter() - t0) * 1000.0))
        single_doc_ids.append(doc["id"])
    single_request_latency = {
        "batch_size": 1,
        "n_docs": len(single_lat_ms),
        "doc_ids": single_doc_ids,
        "latency": latency_stats(single_lat_ms) if single_lat_ms else None,
    }

    metrics = evaluate_docs(test_docs, pred_docs, skills=list(SKILL_ALIASES.keys()))
    total_in = sum(u["prompt_tokens"] for u in token_usage.values())
    total_out = sum(u["completion_tokens"] for u in token_usage.values())
    n = max(1, len(test_docs))
    price_in = float(args.llm_input_price_per_1m)
    price_out = float(args.llm_output_price_per_1m)
    cost_per_1k = ((total_in / 1e6) * price_in + (total_out / 1e6) * price_out) / n * 1000.0
    return {
        "backend": args.llm_backend,
        "model": args.model,
        "shot": args.shot,
        "pred_docs": pred_docs,
        "latencies": latencies,
        "token_usage": token_usage,
        "tokens": {
            "prompt_tokens_total": total_in,
            "completion_tokens_total": total_out,
            "avg_prompt_tokens_per_doc": total_in / n,
            "avg_completion_tokens_per_doc": total_out / n,
        },
        "validation": agg_stats,
        "metrics": {k: v for k, v in metrics.items() if k != "per_doc"},
        "latency": latency_stats(latencies),
        "batch_inference": batch_inference,
        "single_request_latency": single_request_latency,
        "cost_per_1k_resumes": cost_per_1k,
        "currency": args.cost_currency,
    }


# ---------------------------------------------------------------------------
# System 4: cascade
# ---------------------------------------------------------------------------


def cascade_route(
    small_preds: List[Dict[str, Any]],
    small_conf: float,
    llm_preds: List[Dict[str, Any]],
    tau: float,
) -> Tuple[List[Dict[str, Any]], bool]:
    """Confidence routing rule: high confidence (>= tau) keeps small output."""
    if small_conf < tau:
        return llm_preds, True
    return small_preds, False


def evaluate_cascade(
    test_docs: List[Dict[str, Any]],
    small_preds: Dict[str, List[Dict[str, Any]]],
    small_confs: Dict[str, float],
    small_lat: List[float],
    small_metrics: Dict[str, Any],
    llm_out: Dict[str, Any],
    taus: Sequence[float],
    price_in: float,
    price_out: float,
    currency: str,
) -> List[Dict[str, Any]]:
    llm_preds = llm_out["pred_docs"]
    llm_lat = llm_out["latencies"]
    token_usage = llm_out["token_usage"]
    n = len(test_docs)
    rows: List[Dict[str, Any]] = []
    for tau in taus:
        composed: Dict[str, List[Dict[str, Any]]] = {}
        routed_ids: List[str] = []
        lat_list: List[float] = []
        for i, doc in enumerate(test_docs):
            did = doc["id"]
            conf = small_confs.get(did, 0.99)
            preds, routed = cascade_route(small_preds.get(did, []), conf, llm_preds.get(did, []), tau)
            composed[did] = preds
            lat = small_lat[i] + (llm_lat[i] if routed else 0.0)
            lat_list.append(lat)
            if routed:
                routed_ids.append(did)
        metrics = evaluate_docs(test_docs, composed, skills=list(SKILL_ALIASES.keys()))
        tokens_in = sum(token_usage[d]["prompt_tokens"] for d in routed_ids)
        tokens_out = sum(token_usage[d]["completion_tokens"] for d in routed_ids)
        cost_per_1k = (
            ((tokens_in / 1e6) * price_in + (tokens_out / 1e6) * price_out) / max(1, n) * 1000.0
        )
        rows.append(
            {
                "tau": float(tau),
                "llm_routing_rate": len(routed_ids) / n if n else 0.0,
                "llm_routed_docs": len(routed_ids),
                "n_docs": n,
                "avg_latency_ms": statistics.fmean(lat_list) if lat_list else 0.0,
                "p95_latency_ms": percentile(lat_list, 95),
                "cost_per_1k_resumes": cost_per_1k,
                "currency": currency,
                "routed_prompt_tokens": tokens_in,
                "routed_completion_tokens": tokens_out,
                "e2e_micro_f1": metrics["e2e_micro_f1"],
                "e2e_micro_precision": metrics["e2e_micro_precision"],
                "e2e_micro_recall": metrics["e2e_micro_recall"],
                "e2e_macro_f1": metrics["e2e_macro_f1"],
                "boundary_f1": metrics["boundary_f1"],
                "boundary_precision": metrics["boundary_precision"],
                "boundary_recall": metrics["boundary_recall"],
                "context_accuracy": metrics["context_accuracy"],
                "negation_fp_rate": metrics["negation_fp_rate"],
                "plan_fp_rate": metrics["plan_fp_rate"],
                "team_fp_rate": metrics["team_fp_rate"],
                "neg_plan_fp_rate": metrics["neg_plan_fp_rate"],
                "explicit_usage_recall": metrics["explicit_usage_recall"],
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _system_block(metrics: Dict[str, Any], latency: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "metrics": {k: v for k, v in metrics.items() if k != "per_doc"},
        "latency": latency,
        **extra,
    }


def render_summary_md(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Exp2 大小模型协同级联实验结果\n\n")
    cfg = result["config"]
    lines.append(
        f"- dataset: `{result['dataset']}` (sha256 `{result['dataset_sha256'][:16]}...`), test docs: {result['n_test_docs']}\n"
        f"- small model: backend=`{cfg['small_backend']}`, base=`{cfg['base_model']}`, adapter=`{cfg['adapter_path'] or '-'}`\n"
        f"- LLM: backend=`{cfg['llm_backend']}`, model=`{cfg['model']}`, shot={cfg['shot']}\n"
        f"- 定价假设（每百万 tokens，{cfg['cost_currency']}，可由参数覆盖）: input={cfg['llm_input_price_per_1m']}, output={cfg['llm_output_price_per_1m']}\n\n"
    )
    lines.append("## 1. 四路系统总体对比\n\n")
    headers = [
        "system",
        "e2e micro F1",
        "boundary F1",
        "context acc",
        "neg+plan FP",
        "explicit recall",
        "P50/P95 latency (ms)",
        "cost / 1k resumes",
    ]
    rows = []
    for name in ["sys1_dict", "sys2_small_lora", "sys3_llm"]:
        s = result["systems"][name]
        m = s["metrics"]
        lat = s["latency"]
        rows.append(
            [
                name,
                f"{m['e2e_micro_f1']:.4f}",
                f"{m['boundary_f1']:.4f}",
                f"{m['context_accuracy']:.4f}",
                f"{m['neg_plan_fp_rate']:.4f}",
                f"{m['explicit_usage_recall']:.4f}",
                f"{lat['p50_ms']:.3f} / {lat['p95_ms']:.3f}",
                f"{s.get('cost_per_1k_resumes', 0.0):.4f}",
            ]
        )
    lines.append(md_table(headers, rows))
    llm_val = result["systems"]["sys3_llm"].get("validation", {})
    lines.append(
        "\n- LLM 输出校验统计: "
        + json.dumps(llm_val, ensure_ascii=False)
        + "\n"
        + "- LLM token 统计: "
        + json.dumps(result["systems"]["sys3_llm"].get("tokens", {}), ensure_ascii=False)
        + "\n\n"
    )

    lines.append("## 2. Cascade Pareto 曲线 (置信度阈值扫描)\n\n")
    headers = [
        "tau",
        "LLM 路由占比 %",
        "e2e micro F1",
        "boundary F1",
        "neg+plan FP",
        "team FP",
        "explicit recall",
        "avg latency (ms)",
        "P95 latency (ms)",
        "cost / 1k resumes",
    ]
    rows = []
    for row in result["cascade"]["pareto"]:
        rows.append(
            [
                f"{row['tau']:.2f}",
                f"{row['llm_routing_rate'] * 100:.1f}% ({row['llm_routed_docs']}/{row['n_docs']})",
                f"{row['e2e_micro_f1']:.4f}",
                f"{row['boundary_f1']:.4f}",
                f"{row['neg_plan_fp_rate']:.4f}",
                f"{row['team_fp_rate']:.4f}",
                f"{row['explicit_usage_recall']:.4f}",
                f"{row['avg_latency_ms']:.3f}",
                f"{row['p95_latency_ms']:.3f}",
                f"{row['cost_per_1k_resumes']:.4f}",
            ]
        )
    lines.append(md_table(headers, rows))
    sys3 = result["systems"]["sys3_llm"]
    bi = sys3.get("batch_inference", {})
    sr = sys3.get("single_request_latency", {})
    if bi:
        lines.append(
            f"\n- 批推理配置: batch_size={bi.get('batch_size')}, batches={bi.get('n_batches')}, "
            f"throughput={bi.get('throughput_docs_per_s', 0.0):.3f} docs/s, "
            f"amortized per-doc P50/P95={bi.get('amortized_per_doc_latency', {}).get('p50_ms', 0.0):.1f}/"
            f"{bi.get('amortized_per_doc_latency', {}).get('p95_ms', 0.0):.1f} ms\n"
        )
    if sr and sr.get("latency"):
        so = sr["latency"]
        lines.append(
            f"- 单请求延迟 (batch_size=1, 抽样 {sr.get('n_docs')} 条实测): "
            f"P50/P95={so.get('p50_ms', 0.0):.1f}/{so.get('p95_ms', 0.0):.1f} ms\n"
        )
    lines.append(
        "\n说明：路由规则为文档级 `small_conf < tau` 时路由给 LLM，其中 "
        "`small_conf` 取小模型所有预测 span 置信度的最小值（无预测时为 0.99）。"
        "四路对比表中 sys3_llm 的延迟为批推理均摊延迟（batch_size 见上），单请求延迟另列；"
        "级联延迟 = 小模型实测耗时 + 被路由时 LLM 均摊耗时；成本按实测 token 数与配置单价估算。\n"
    )
    return "".join(lines)


def render_pareto_md(result: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Exp2 Cascade Pareto Table\n\n")
    cfg = result["config"]
    lines.append(
        f"- LLM: `{cfg['llm_backend']}` / `{cfg['model']}` / shot={cfg['shot']}; "
        f"price per 1M tokens ({cfg['cost_currency']}): in={cfg['llm_input_price_per_1m']}, out={cfg['llm_output_price_per_1m']}\n\n"
    )
    headers = [
        "tau",
        "F1 (e2e micro)",
        "neg+plan FP rate",
        "LLM routing %",
        "avg latency ms",
        "P95 latency ms",
        "cost / 1k resumes",
    ]
    rows = [
        [
            f"{r['tau']:.2f}",
            f"{r['e2e_micro_f1']:.4f}",
            f"{r['neg_plan_fp_rate']:.4f}",
            f"{r['llm_routing_rate'] * 100:.1f}",
            f"{r['avg_latency_ms']:.3f}",
            f"{r['p95_latency_ms']:.3f}",
            f"{r['cost_per_1k_resumes']:.4f}",
        ]
        for r in result["cascade"]["pareto"]
    ]
    lines.append(md_table(headers, rows))
    return "".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Exp2 hybrid cascade comparison")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--small-backend", choices=["toy", "torch"], default=None)
    parser.add_argument("--base-model", default="hfl/rbt3")
    parser.add_argument("--adapter-path", default=None, help="LoRA adapter directory from Exp1")
    parser.add_argument("--small-device", default="auto")
    parser.add_argument("--llm-backend", choices=["mock", "hf_local", "openai_compat"], default=None)
    parser.add_argument("--model", default="Qwen/Qwen2.5-7B-Instruct")
    parser.add_argument("--shot", type=int, choices=[0, 3], default=0)
    parser.add_argument("--max-new-tokens", type=int, default=384)
    parser.add_argument("--llm-batch-size", type=int, default=8, help="hf_local batched inference batch size (1 = sequential)")
    parser.add_argument("--single-latency-docs", type=int, default=15, help="number of sampled docs for batch_size=1 latency")
    parser.add_argument("--api-base", default=None, help="OpenAI-compatible base URL (or env OPENAI_BASE_URL)")
    parser.add_argument("--api-key-env", default="OPENAI_API_KEY")
    parser.add_argument("--taus", default="0.50,0.60,0.70,0.80,0.85,0.90,0.95")
    parser.add_argument("--llm-input-price-per-1m", type=float, default=0.50)
    parser.add_argument("--llm-output-price-per-1m", type=float, default=1.50)
    parser.add_argument("--cost-currency", default="USD")
    parser.add_argument("--smoke", action="store_true", help="CPU deterministic smoke: toy small model + mock LLM")
    parser.add_argument("--limit-docs", type=int, default=0, help="optional cap on test docs (0 = all)")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.small_backend is None:
        args.small_backend = "toy" if args.smoke else "torch"
    if args.llm_backend is None:
        args.llm_backend = "mock" if args.smoke else "hf_local"
    taus = [float(x) for x in str(args.taus).split(",") if x.strip()]
    data_dir = Path(args.data_dir)
    jsonl_path = data_dir / "resume_skill_v2.jsonl"
    if not jsonl_path.exists():
        raise SystemExit(f"Dataset not found: {jsonl_path}. Run exp1 gen_dataset.py first.")
    docs = load_jsonl(jsonl_path)
    test_docs = [d for d in docs if d["split"] == "test"]
    if args.limit_docs and args.limit_docs > 0:
        test_docs = test_docs[: args.limit_docs]
    dataset_sha = sha256_file(jsonl_path)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # sys1 dict baseline
    dict_preds: Dict[str, List[Dict[str, Any]]] = {}
    dict_lat: List[float] = []
    for doc in test_docs:
        t0 = time.perf_counter()
        preds = predict_dict_baseline(doc["text"])
        dict_lat.append(max(1e-6, (time.perf_counter() - t0) * 1000.0))
        dict_preds[doc["id"]] = preds
    dict_metrics = evaluate_docs(test_docs, dict_preds, skills=list(SKILL_ALIASES.keys()))

    # sys2 small model
    small_preds, small_lat, small_confs = run_small_model(test_docs, args)
    small_metrics = evaluate_docs(test_docs, small_preds, skills=list(SKILL_ALIASES.keys()))

    # sys3 LLM
    llm_out = run_llm_system(test_docs, args)

    # sys4 cascade
    pareto = evaluate_cascade(
        test_docs,
        small_preds,
        small_confs,
        small_lat,
        small_metrics,
        llm_out,
        taus,
        float(args.llm_input_price_per_1m),
        float(args.llm_output_price_per_1m),
        args.cost_currency,
    )

    result = {
        "experiment": "exp2_hybrid_cascade",
        "dataset": "resume_skill_v2",
        "dataset_sha256": dataset_sha,
        "n_test_docs": len(test_docs),
        "config": {
            "small_backend": args.small_backend,
            "base_model": args.base_model,
            "adapter_path": args.adapter_path,
            "llm_backend": args.llm_backend,
            "model": args.model,
            "shot": args.shot,
            "taus": taus,
            "llm_input_price_per_1m": float(args.llm_input_price_per_1m),
            "llm_output_price_per_1m": float(args.llm_output_price_per_1m),
            "cost_currency": args.cost_currency,
            "smoke": bool(args.smoke),
            "llm_batch_size": int(args.llm_batch_size),
            "single_latency_docs": int(args.single_latency_docs),
        },
        "systems": {
            "sys1_dict": _system_block(
                dict_metrics,
                latency_stats(dict_lat),
                {"name": "dict_rule_baseline", "llm_calls": 0, "cost_per_1k_resumes": 0.0},
            ),
            "sys2_small_lora": _system_block(
                small_metrics,
                latency_stats(small_lat),
                {
                    "name": "small_lora" if args.small_backend == "torch" else "small_lora_smoke_simulator",
                    "doc_confidences": small_confs,
                    "llm_calls": 0,
                    "cost_per_1k_resumes": 0.0,
                },
            ),
            "sys3_llm": _system_block(
                llm_out["metrics"],
                llm_out["latency"],
                {
                    "name": "llm_only",
                    "backend": llm_out["backend"],
                    "model": llm_out["model"],
                    "shot": llm_out["shot"],
                    "tokens": llm_out["tokens"],
                    "validation": llm_out["validation"],
                    "llm_calls": len(test_docs),
                    "batch_inference": llm_out["batch_inference"],
                    "single_request_latency": llm_out["single_request_latency"],
                    "cost_per_1k_resumes": llm_out["cost_per_1k_resumes"],
                },
            ),
        },
        "cascade": {"routing_rule": "doc routed to LLM iff small_conf < tau", "taus": taus, "pareto": pareto},
    }

    write_json(out_dir / "exp2_results.json", result)
    summary_md = render_summary_md(result)
    pareto_md = render_pareto_md(result)
    (out_dir / "exp2_summary.md").write_text(summary_md, encoding="utf-8", newline="\n")
    (out_dir / "exp2_pareto.md").write_text(pareto_md, encoding="utf-8", newline="\n")

    print(
        json.dumps(
            {
                "out_dir": str(out_dir),
                "systems": {
                    k: round(v["metrics"]["e2e_micro_f1"], 4) for k, v in result["systems"].items()
                },
                "pareto": [
                    {
                        "tau": r["tau"],
                        "f1": round(r["e2e_micro_f1"], 4),
                        "route": round(r["llm_routing_rate"], 3),
                        "neg_plan_fp": round(r["neg_plan_fp_rate"], 4),
                    }
                    for r in pareto
                ],
                "files": ["exp2_results.json", "exp2_summary.md", "exp2_pareto.md"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
