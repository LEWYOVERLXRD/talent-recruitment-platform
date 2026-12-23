"""Span / context / end-to-end metrics shared by Exp1 and Exp2.

Matching rules (documented for reproducibility):
- A predicted span matches a gold mention when start, end and canonical skill
  are all equal ("boundary match").
- ``context_accuracy`` is computed over boundary-matched spans.
- A prediction is "positive" when its context label is ``explicit_use``.
- End-to-end micro F1 uses sets of ``(doc_id, skill)`` positive pairs.
- End-to-end macro F1 averages per-skill F1 over the union of skills seen in
  gold or predicted positives.
- ``negation_fp_rate`` / ``plan_fp_rate`` / ``neg_plan_fp_rate``: share of gold
  negative-context mentions (negation / learning_plan) that are predicted as
  positive (overlapping predicted positive span with the same skill).
- ``explicit_usage_recall``: share of gold ``explicit_use`` mentions that are
  boundary-matched by a predicted positive span.
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

from ml.benchmarks.common import prf

CONTEXT_LABELS = ["explicit_use", "team_other", "negation", "learning_plan", "no_skill"]
NEGATIVE_LABELS = ["team_other", "negation", "learning_plan"]


def _overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


def evaluate_docs(
    gold_docs: Sequence[Dict[str, Any]],
    pred_docs: Dict[str, List[Dict[str, Any]]],
    skills: Sequence[str] = (),
) -> Dict[str, Any]:
    """Compute the complete Exp1/Exp2 metric suite.

    ``gold_docs`` rows use ``{"id", "mentions": [{"start","end","skill","label"}], ...}``.
    ``pred_docs`` maps doc id -> list of ``{"start","end","skill","context"}``.
    """
    boundary_tp = boundary_fp = boundary_fn = 0
    context_correct = context_total = 0
    e2e_tp = e2e_fp = e2e_fn = 0
    gold_pos_pairs: set = set()
    pred_pos_pairs: set = set()
    gold_skills_pos: Dict[str, int] = {}
    pred_skills_pos: Dict[str, int] = {}
    tp_skills_pos: Dict[str, int] = {}

    neg_total = neg_fired = 0
    plan_total = plan_fired = 0
    team_total = team_fired = 0
    expl_total = expl_matched = 0

    per_doc: List[Dict[str, Any]] = []

    for doc in gold_docs:
        doc_id = doc["id"]
        gold = doc.get("mentions", [])
        preds = pred_docs.get(doc_id, [])
        d_btp = d_bfp = d_bfn = 0
        d_neg = d_neg_fire = 0
        d_plan = d_plan_fire = 0
        d_team = d_team_fire = 0
        d_expl = d_expl_hit = 0
        d_pos_gold = 0
        d_pos_pred = 0
        d_pos_tp = 0

        gold_keys = {(m["start"], m["end"], m["skill"]): m for m in gold}
        pred_keys = {(p["start"], p["end"], p["skill"]): p for p in preds}

        # Boundary P/R/F1
        for key, m in gold_keys.items():
            if key in pred_keys:
                boundary_tp += 1
                d_btp += 1
                context_total += 1
                if pred_keys[key].get("context") == m.get("label"):
                    context_correct += 1
            else:
                boundary_fn += 1
                d_bfn += 1
        for key in pred_keys:
            if key not in gold_keys:
                boundary_fp += 1
                d_bfp += 1

        # Context-sensitive metrics
        for m in gold:
            label = m.get("label")
            matched_pos = any(
                p.get("context") == "explicit_use"
                and p["skill"] == m["skill"]
                and _overlap(p["start"], p["end"], m["start"], m["end"])
                for p in preds
            )
            if label == "negation":
                neg_total += 1
                d_neg += 1
                if matched_pos:
                    neg_fired += 1
                    d_neg_fire += 1
            elif label == "learning_plan":
                plan_total += 1
                d_plan += 1
                if matched_pos:
                    plan_fired += 1
                    d_plan_fire += 1
            elif label == "team_other":
                team_total += 1
                d_team += 1
                if matched_pos:
                    team_fired += 1
                    d_team_fire += 1
            elif label == "explicit_use":
                expl_total += 1
                d_expl += 1
                key = (m["start"], m["end"], m["skill"])
                if key in pred_keys and pred_keys[key].get("context") == "explicit_use":
                    expl_matched += 1
                    d_expl_hit += 1

        # End-to-end positive pairs
        gpos = {m["skill"] for m in gold if m.get("label") == "explicit_use"}
        ppos = {p["skill"] for p in preds if p.get("context") == "explicit_use"}
        gold_pos_pairs.update((doc_id, s) for s in gpos)
        pred_pos_pairs.update((doc_id, s) for s in ppos)
        d_pos_gold = len(gpos)
        d_pos_pred = len(ppos)
        d_pos_tp = len(gpos & ppos)
        e2e_tp += len(gpos & ppos)
        e2e_fp += len(ppos - gpos)
        e2e_fn += len(gpos - ppos)
        for s in gpos:
            gold_skills_pos[s] = gold_skills_pos.get(s, 0) + 1
        for s in ppos:
            pred_skills_pos[s] = pred_skills_pos.get(s, 0) + 1
        for s in gpos & ppos:
            tp_skills_pos[s] = tp_skills_pos.get(s, 0) + 1

        per_doc.append(
            {
                "id": doc_id,
                "context_label": doc.get("context_label", ""),
                "btp": d_btp,
                "bfp": d_bfp,
                "bfn": d_bfn,
                "neg_total": d_neg,
                "neg_fired": d_neg_fire,
                "plan_total": d_plan,
                "plan_fired": d_plan_fire,
                "team_total": d_team,
                "team_fired": d_team_fire,
                "expl_total": d_expl,
                "expl_matched": d_expl_hit,
                "pos_gold": d_pos_gold,
                "pos_pred": d_pos_pred,
                "pos_tp": d_pos_tp,
            }
        )

    boundary = prf(boundary_tp, boundary_fp, boundary_fn)
    e2e_micro = prf(e2e_tp, e2e_fp, e2e_fn)

    skill_union = sorted(set(gold_skills_pos) | set(pred_skills_pos) | set(skills))
    macro_f1s: Dict[str, float] = {}
    for s in skill_union:
        tp_s = tp_skills_pos.get(s, 0)
        fp_s = pred_skills_pos.get(s, 0) - tp_s
        fn_s = gold_skills_pos.get(s, 0) - tp_s
        if tp_s + fp_s + fn_s == 0:
            continue
        macro_f1s[s] = prf(tp_s, fp_s, fn_s)["f1"]
    e2e_macro_f1 = sum(macro_f1s.values()) / len(macro_f1s) if macro_f1s else 0.0

    neg_fp = neg_fired / neg_total if neg_total else 0.0
    plan_fp = plan_fired / plan_total if plan_total else 0.0
    team_fp = team_fired / team_total if team_total else 0.0
    neg_plan_total = neg_total + plan_total
    neg_plan_fp = (neg_fired + plan_fired) / neg_plan_total if neg_plan_total else 0.0
    expl_recall = expl_matched / expl_total if expl_total else 0.0
    ctx_acc = context_correct / context_total if context_total else 0.0

    return {
        "boundary_precision": boundary["precision"],
        "boundary_recall": boundary["recall"],
        "boundary_f1": boundary["f1"],
        "boundary_tp": boundary_tp,
        "boundary_fp": boundary_fp,
        "boundary_fn": boundary_fn,
        "e2e_micro_precision": e2e_micro["precision"],
        "e2e_micro_recall": e2e_micro["recall"],
        "e2e_micro_f1": e2e_micro["f1"],
        "e2e_macro_f1": e2e_macro_f1,
        "e2e_tp": e2e_tp,
        "e2e_fp": e2e_fp,
        "e2e_fn": e2e_fn,
        "context_accuracy": ctx_acc,
        "context_matched": context_total,
        "negation_fp_rate": neg_fp,
        "plan_fp_rate": plan_fp,
        "team_fp_rate": team_fp,
        "neg_plan_fp_rate": neg_plan_fp,
        "explicit_usage_recall": expl_recall,
        "counts": {
            "neg_total": neg_total,
            "plan_total": plan_total,
            "team_total": team_total,
            "explicit_total": expl_total,
        },
        "per_doc": per_doc,
    }


def summarize_metric_from_per_doc(per_doc: Sequence[Dict[str, Any]], idx, metric: str) -> float:
    """Recompute a micro metric from resampled per-doc records (used by bootstrap)."""
    sel = [per_doc[i] for i in idx]
    if metric == "e2e_micro_f1":
        tp = sum(d["pos_tp"] for d in sel)
        fp = sum(d["pos_pred"] - d["pos_tp"] for d in sel)
        fn = sum(d["pos_gold"] - d["pos_tp"] for d in sel)
        return prf(tp, fp, fn)["f1"]
    if metric == "boundary_f1":
        tp = sum(d["btp"] for d in sel)
        fp = sum(d["bfp"] for d in sel)
        fn = sum(d["bfn"] for d in sel)
        return prf(tp, fp, fn)["f1"]
    if metric == "neg_plan_fp_rate":
        tot = sum(d["neg_total"] + d["plan_total"] for d in sel)
        fired = sum(d["neg_fired"] + d["plan_fired"] for d in sel)
        return fired / tot if tot else 0.0
    if metric == "explicit_usage_recall":
        tot = sum(d["expl_total"] for d in sel)
        hit = sum(d["expl_matched"] for d in sel)
        return hit / tot if tot else 0.0
    raise ValueError(f"unsupported bootstrap metric: {metric}")
