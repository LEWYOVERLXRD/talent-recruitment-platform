"""Aggregate Exp1 run JSONs: multi-seed mean±std, bootstrap 95% CI, paired
bootstrap p-values and Markdown summary tables.

Usage::

    python ml/benchmarks/exp1_skill_ner/aggregate_exp1.py \
        --runs-dir results/exp1 --out-dir results/exp1

Also works with synthetic run JSON files (used by unit tests).
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    bootstrap_ci,
    load_json,
    md_table,
    mean_std,
    paired_bootstrap_pvalue,
    write_json,
)
from ml.benchmarks.metrics import summarize_metric_from_per_doc  # noqa: E402

PER_DOC_NUMERIC_KEYS = [
    "btp",
    "bfp",
    "bfn",
    "neg_total",
    "neg_fired",
    "plan_total",
    "plan_fired",
    "team_total",
    "team_fired",
    "expl_total",
    "expl_matched",
    "pos_gold",
    "pos_pred",
    "pos_tp",
]

# metrics stored flat in run["metrics"] or computed from per-doc via bootstrap
MEAN_STD_METRICS = [
    "boundary_precision",
    "boundary_recall",
    "boundary_f1",
    "e2e_micro_f1",
    "e2e_macro_f1",
    "context_accuracy",
    "negation_fp_rate",
    "plan_fp_rate",
    "team_fp_rate",
    "neg_plan_fp_rate",
    "explicit_usage_recall",
]

BOOTSTRAP_METRICS = [
    "e2e_micro_f1",
    "boundary_f1",
    "neg_plan_fp_rate",
    "explicit_usage_recall",
]

TRAIN_FIELDS = [
    "trainable_params",
    "total_params",
    "trainable_ratio",
    "checkpoint_bytes",
    "train_time_s",
    "peak_gpu_mem_mb",
]


def config_key(run: Dict[str, Any]) -> Tuple[Any, ...]:
    return (
        run.get("model", "unknown"),
        run.get("strategy", "full"),
        run.get("lora_r") if run.get("strategy") == "lora" else None,
        run.get("lora_targets") if run.get("strategy") == "lora" else None,
    )


def config_id(key: Tuple[Any, ...]) -> str:
    model, strategy, lora_r, targets = key
    if strategy == "lora":
        return f"{model}|lora_r{lora_r}_{targets}"
    return f"{model}|{strategy}"


def config_label(key: Tuple[Any, ...]) -> str:
    model, strategy, lora_r, targets = key
    if strategy == "lora":
        return f"{model} / lora (r={lora_r}, {targets})"
    return f"{model} / {strategy}"


def aggregate_per_doc(runs: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Average per-doc counts across seeds, aligned on sorted doc ids."""
    per_run: List[Dict[str, Dict[str, Any]]] = []
    all_ids: set = set()
    for r in runs:
        rows = r.get("per_doc") or []
        if not rows:
            continue
        m = {row["id"]: row for row in rows}
        per_run.append(m)
        all_ids.update(m.keys())
    if not per_run:
        return []
    ids = sorted(all_ids)
    out: List[Dict[str, Any]] = []
    for doc_id in ids:
        present = [m[doc_id] for m in per_run if doc_id in m]
        row: Dict[str, Any] = {"id": doc_id, "n_seeds": len(present)}
        for key in PER_DOC_NUMERIC_KEYS:
            row[key] = sum(float(p.get(key, 0.0)) for p in present) / len(present)
        out.append(row)
    return out


def bootstrap_group(per_doc: List[Dict[str, Any]], n_boot: int, seed: int) -> Dict[str, Any]:
    if not per_doc or n_boot <= 0:
        return {}
    n = len(per_doc)
    res: Dict[str, Any] = {}
    for i, metric in enumerate(BOOTSTRAP_METRICS):
        stat_fn = lambda idx, _m=metric: summarize_metric_from_per_doc(per_doc, idx, _m)
        res[metric] = bootstrap_ci(stat_fn, n, n_boot=n_boot, seed=seed + i * 101)
    return res


def _metric_from_perdoc(per_doc: List[Dict[str, Any]], metric: str):
    return lambda idx: summarize_metric_from_per_doc(per_doc, idx, metric)


def aggregate_runs(
    runs: List[Dict[str, Any]],
    n_boot: int = 1000,
    seed: int = 20261115,
) -> Dict[str, Any]:
    groups: Dict[Tuple[Any, ...], List[Dict[str, Any]]] = {}
    for r in runs:
        groups.setdefault(config_key(r), []).append(r)

    configs: List[Dict[str, Any]] = []
    per_doc_by_config: Dict[str, List[Dict[str, Any]]] = {}
    for g_idx, key in enumerate(sorted(groups.keys(), key=lambda k: config_id(k))):
        gruns = sorted(groups[key], key=lambda r: int(r.get("seed", 0)))
        cid = config_id(key)
        metric_vals: Dict[str, List[Optional[float]]] = {m: [] for m in MEAN_STD_METRICS}
        for r in gruns:
            m = r.get("metrics", {})
            for name in MEAN_STD_METRICS:
                v = m.get(name)
                if v is not None:
                    metric_vals[name].append(float(v))
        ms = {}
        for name in MEAN_STD_METRICS:
            vals = [v for v in metric_vals[name] if v is not None]
            ms[name] = mean_std(vals) if vals else {"mean": 0.0, "std": 0.0, "n": 0}

        per_doc = aggregate_per_doc(gruns)
        per_doc_by_config[cid] = per_doc
        boot = bootstrap_group(per_doc, n_boot, seed + 10007 * g_idx)

        train_fields: Dict[str, Any] = {}
        for field in TRAIN_FIELDS:
            vals = [float(r["train"][field]) for r in gruns if field in r.get("train", {})]
            train_fields[field] = mean_std(vals) if vals else {"mean": 0.0, "std": 0.0, "n": 0}

        lat_fields: Dict[str, Any] = {}
        for dev in ["cpu", "gpu"]:
            for stat in ["p50_ms", "p95_ms"]:
                vals = []
                for r in gruns:
                    dv = (r.get("latency") or {}).get(dev)
                    if dv and stat in dv:
                        vals.append(float(dv[stat]))
                if vals:
                    lat_fields[f"{dev}_{stat}"] = mean_std(vals)

        configs.append(
            {
                "config_id": cid,
                "config_label": config_label(key),
                "model": key[0],
                "strategy": key[1],
                "lora_r": key[2],
                "lora_targets": key[3],
                "n_seeds": len(gruns),
                "seeds": [r.get("seed") for r in gruns],
                "backend": sorted({r.get("backend", "unknown") for r in gruns}),
                "metrics": ms,
                "bootstrap_ci": boot,
                "train": train_fields,
                "latency": lat_fields,
            }
        )

    # Paired bootstrap between all config pairs on key metrics
    paired: List[Dict[str, Any]] = []
    cids = [c["config_id"] for c in configs]
    for i in range(len(cids)):
        for j in range(i + 1, len(cids)):
            a_id, b_id = cids[i], cids[j]
            a_rows = per_doc_by_config.get(a_id) or []
            b_rows = per_doc_by_config.get(b_id) or []
            if not a_rows or not b_rows:
                continue
            a_map = {r["id"]: r for r in a_rows}
            b_map = {r["id"]: r for r in b_rows}
            common = sorted(set(a_map) & set(b_map))
            if not common:
                continue
            aligned_a = [a_map[k] for k in common]
            aligned_b = [b_map[k] for k in common]
            for m_idx, metric in enumerate(["e2e_micro_f1", "boundary_f1"]):
                stat_a = _metric_from_perdoc(aligned_a, metric)
                stat_b = _metric_from_perdoc(aligned_b, metric)
                test = paired_bootstrap_pvalue(
                    stat_a,
                    stat_b,
                    len(common),
                    n_boot=n_boot,
                    seed=seed + 7919 + i * 1000 + j * 100 + m_idx,
                )
                test["significant_0.05"] = bool(test["p_value"] < 0.05)
                paired.append(
                    {
                        "pair": [a_id, b_id],
                        "label_a": config_label(next(k for k in groups if config_id(k) == a_id)),
                        "label_b": config_label(next(k for k in groups if config_id(k) == b_id)),
                        "metric": metric,
                        "n_docs": len(common),
                        **test,
                    }
                )

    return {
        "experiment": "exp1_skill_ner",
        "n_runs": len(runs),
        "n_configs": len(configs),
        "n_boot": n_boot,
        "bootstrap_seed": seed,
        "configs": configs,
        "paired_bootstrap": paired,
    }


def _fmt_mean_std(ms: Dict[str, Any], digits: int = 4) -> str:
    fmt = f"{{:.{digits}f}}"
    return f"{fmt.format(ms.get('mean', 0.0))} ± {fmt.format(ms.get('std', 0.0))}"


def _fmt_ci(ci: Dict[str, Any], digits: int = 4) -> str:
    fmt = f"{{:.{digits}f}}"
    return f"{fmt.format(ci.get('estimate', 0.0))} [{fmt.format(ci.get('lo', 0.0))}, {fmt.format(ci.get('hi', 0.0))}]"


def render_markdown(agg: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Exp1 技能抽取聚合结果 (multi-seed)\n\n")
    lines.append(
        f"- runs: {agg['n_runs']} | configs: {agg['n_configs']} | "
        f"bootstrap resamples: {agg['n_boot']} | seed: {agg['bootstrap_seed']}\n"
    )
    lines.append(
        "- 说明: mean ± std 在 seed 维度计算；Bootstrap 95% CI 在 test 文档维度重采样"
        f"（{agg['n_boot']} 次，per-doc counts 在 seed 间平均）；Paired Bootstrap 对同一批 test 文档配对重采样。\n\n"
    )
    lines.append("## 1. 多 Seed 指标 (mean ± std)\n\n")
    headers = [
        "config",
        "seeds",
        "boundary P",
        "boundary R",
        "boundary F1",
        "e2e micro F1",
        "e2e macro F1",
        "context acc",
        "neg FP",
        "plan FP",
        "neg+plan FP",
        "explicit recall",
    ]
    rows = []
    for c in agg["configs"]:
        m = c["metrics"]
        rows.append(
            [
                c["config_label"],
                c["n_seeds"],
                _fmt_mean_std(m["boundary_precision"]),
                _fmt_mean_std(m["boundary_recall"]),
                _fmt_mean_std(m["boundary_f1"]),
                _fmt_mean_std(m["e2e_micro_f1"]),
                _fmt_mean_std(m["e2e_macro_f1"]),
                _fmt_mean_std(m["context_accuracy"]),
                _fmt_mean_std(m["negation_fp_rate"]),
                _fmt_mean_std(m["plan_fp_rate"]),
                _fmt_mean_std(m["neg_plan_fp_rate"]),
                _fmt_mean_std(m["explicit_usage_recall"]),
            ]
        )
    lines.append(md_table(headers, rows))
    lines.append("\n")

    lines.append("## 2. 成本与效率 (mean ± std)\n\n")
    headers = [
        "config",
        "trainable params",
        "trainable ratio",
        "ckpt bytes",
        "train time (s)",
        "peak GPU mem (MB)",
        "CPU P50/P95 (ms)",
        "GPU P50/P95 (ms)",
    ]
    rows = []
    for c in agg["configs"]:
        t = c["train"]
        lat = c["latency"]
        cpu = (
            f"{lat['cpu_p50_ms']['mean']:.2f} / {lat['cpu_p95_ms']['mean']:.2f}"
            if "cpu_p50_ms" in lat
            else "-"
        )
        gpu = (
            f"{lat['gpu_p50_ms']['mean']:.2f} / {lat['gpu_p95_ms']['mean']:.2f}"
            if "gpu_p50_ms" in lat
            else "-"
        )
        rows.append(
            [
                c["config_label"],
                f"{t['trainable_params']['mean']:.0f} ± {t['trainable_params']['std']:.0f}",
                f"{t['trainable_ratio']['mean']:.5f}",
                f"{t['checkpoint_bytes']['mean']:.0f}",
                f"{t['train_time_s']['mean']:.2f} ± {t['train_time_s']['std']:.2f}",
                f"{t['peak_gpu_mem_mb']['mean']:.1f}",
                cpu,
                gpu,
            ]
        )
    lines.append(md_table(headers, rows))
    lines.append("\n")

    lines.append(f"## 3. Bootstrap 95% CI ({agg['n_boot']} resamples, test docs)\n\n")
    headers = ["config", "e2e micro F1", "boundary F1", "neg+plan FP rate", "explicit usage recall"]
    rows = []
    for c in agg["configs"]:
        b = c.get("bootstrap_ci") or {}
        rows.append(
            [
                c["config_label"],
                _fmt_ci(b.get("e2e_micro_f1", {})),
                _fmt_ci(b.get("boundary_f1", {})),
                _fmt_ci(b.get("neg_plan_fp_rate", {})),
                _fmt_ci(b.get("explicit_usage_recall", {})),
            ]
        )
    lines.append(md_table(headers, rows))
    lines.append("\n")

    lines.append("## 4. Paired Bootstrap 显著性检验 (delta = A - B)\n\n")
    headers = ["metric", "A", "B", "delta (95% CI)", "p-value", "significant (p<0.05)"]
    rows = []
    for p in agg["paired_bootstrap"]:
        rows.append(
            [
                p["metric"],
                p["label_a"],
                p["label_b"],
                f"{p['delta']:+.4f} [{p['ci95_lo']:+.4f}, {p['ci95_hi']:+.4f}]",
                f"{p['p_value']:.4f}",
                "yes" if p["significant_0.05"] else "no",
            ]
        )
    if rows:
        lines.append(md_table(headers, rows))
    else:
        lines.append("(no paired comparisons available)\n")
    return "".join(lines)


def collect_run_files(runs_dir: Optional[str], explicit: Sequence[str]) -> List[Path]:
    files: List[Path] = [Path(p) for p in explicit]
    if runs_dir:
        files.extend(Path(p) for p in sorted(glob.glob(str(Path(runs_dir) / "run_*.json"))))
        files.extend(Path(p) for p in sorted(glob.glob(str(Path(runs_dir) / "*.json"))))
        if not files:
            files.extend(Path(p) for p in sorted(Path(runs_dir).glob("*.json")))
    # de-duplicate while preserving order
    seen = set()
    out: List[Path] = []
    for f in files:
        rf = f.resolve()
        if rf in seen:
            continue
        seen.add(rf)
        out.append(f)
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Aggregate Exp1 runs")
    parser.add_argument("runs", nargs="*", help="explicit run JSON paths")
    parser.add_argument("--runs-dir", default=None, help="directory containing run_*.json")
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--n-boot", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261115)
    args = parser.parse_args(argv)

    files = collect_run_files(args.runs_dir, args.runs)
    run_files: List[Path] = []
    for f in files:
        try:
            obj = load_json(f)
        except Exception:
            continue
        if isinstance(obj, dict) and obj.get("experiment") == "exp1_skill_ner":
            run_files.append(f)
    if not run_files:
        raise SystemExit("No Exp1 run JSON files found")
    runs = [load_json(f) for f in run_files]
    if args.out_dir is None:
        args.out_dir = str(run_files[0].parent if len(run_files) == 1 or args.runs else Path(args.runs_dir or "."))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    agg = aggregate_runs(runs, n_boot=args.n_boot, seed=args.seed)
    write_json(out_dir / "exp1_aggregate.json", agg)
    md = render_markdown(agg)
    (out_dir / "exp1_summary.md").write_text(md, encoding="utf-8", newline="\n")
    print(json.dumps({"configs": agg["n_configs"], "runs": agg["n_runs"],
                      "out_dir": str(out_dir), "files": ["exp1_aggregate.json", "exp1_summary.md"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
