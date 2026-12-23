# -*- coding: utf-8 -*-
"""评测指标（评测组；PROTOCOL §8 唯一实现，所有实验共用）。

匹配语义（多重集合）：
- 边界：预测与金标 (doc_id, start, end) 完全相等为 TP；每个金标至多匹配一次，
  多余预测计 FP；
- 端到端：(doc_id, start, end, label) 完全相等为 TP；
- 金标片段单列：对每个金标 span 取预测在同 span 的 label（无预测计 None）。

无 label 的金标提及（public 来源）只进边界指标，不进语境指标。
"""
from __future__ import annotations

from collections import Counter, defaultdict

from ml.evaluation.normalize import normalize

LABELS = ["explicit_use", "explicit_negation", "future_plan", "other", "insufficient_evidence"]
NEGPLAN = {"explicit_negation", "future_plan"}


# ---------------------------------------------------------------- 数据完整性（§3）

def validate_dataset(records: list[dict]) -> list[str]:
    """PROTOCOL §3 硬校验；返回错误列表（空列表 = 通过）。"""
    errors: list[str] = []
    seen_ids = set()
    for s in records:
        sid = s.get("id")
        if not isinstance(sid, str) or not sid:
            errors.append(f"样本缺 id：{s}")
            continue
        if sid in seen_ids:
            errors.append(f"样本 id 重复：{sid}")
        seen_ids.add(sid)
        text = s.get("text")
        if not isinstance(text, str) or not text:
            errors.append(f"{sid}: text 非法")
            continue
        if s.get("label_provenance") not in (None, "template_auto", "human_reviewed"):
            errors.append(f"{sid}: label_provenance 非法")
        spans = []
        for m in s.get("mentions") or []:
            start, end = m.get("start"), m.get("end")
            if not (isinstance(start, int) and isinstance(end, int) and 0 <= start < end <= len(text)):
                errors.append(f"{sid}: 区间非法 {start},{end}")
                continue
            if not text[start:end].strip():
                errors.append(f"{sid}: 区间切片为空")
            label = m.get("label")
            if label is not None and label not in LABELS:
                errors.append(f"{sid}: label 非法 {label!r}")
            if s.get("source") == "synthetic" and label is None:
                errors.append(f"{sid}: synthetic 样本缺 label")
            ev = m.get("evidence_sentence")
            if ev is None:
                continue  # public 无标签样本可缺证据
            if not isinstance(ev, str) or ev not in text:
                errors.append(f"{sid}: evidence_sentence 非原文子串")
                continue
            ei = text.find(ev)
            if not (ei <= start and end <= ei + len(ev)):
                errors.append(f"{sid}: 区间不在 evidence_sentence 内")
            spans.append((start, end))
        spans.sort()
        for a, b in zip(spans, spans[1:]):
            if a[1] > b[0]:
                errors.append(f"{sid}: mention 区间重叠 {a} {b}")
    return errors


def cross_partition_leak(split_to_records: dict[str, list[dict]]) -> list[dict]:
    """normalize(text) 相同样本跨分区即泄漏；返回泄漏条目。"""
    loc: dict[str, list[str]] = defaultdict(list)
    for split, records in split_to_records.items():
        for s in records:
            loc[normalize(s["text"])].append(split)
    return [
        {"text_norm": k, "splits": sorted(set(v)), "count": len(v)}
        for k, v in loc.items()
        if len(set(v)) > 1
    ]


# ---------------------------------------------------------------- 匹配核心

def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f1}


def _flat(gold_records: list[dict]) -> list[tuple]:
    """金标展平为 (doc_id, start, end, label|None)。"""
    out = []
    for s in gold_records:
        for m in s.get("mentions") or []:
            out.append((str(s["id"]), m["start"], m["end"], m.get("label")))
    return out


def _pred_flat(pred_records: list[dict]) -> list[tuple]:
    out = []
    for r in pred_records:
        if r.get("label") is None:
            continue  # 无标签预测不参与 e2e/语境（边界另计）
        out.append((str(r["doc_id"]), r["start"], r["end"], r["label"]))
    return out


def _pred_flat_boundary(pred_records: list[dict]) -> list[tuple]:
    return [(str(r["doc_id"]), r["start"], r["end"]) for r in pred_records]


def boundary_prf(gold_records: list[dict], pred_records: list[dict]) -> dict:
    gold = Counter((d, s, e) for d, s, e, _l in _flat(gold_records))
    pred = Counter(_pred_flat_boundary(pred_records))
    tp = sum((gold & pred).values())
    return _prf(tp, sum(pred.values()) - tp, sum(gold.values()) - tp)


def e2e_prf(gold_records: list[dict], pred_records: list[dict]) -> dict:
    gold = Counter((d, s, e, l) for d, s, e, l in _flat(gold_records) if l is not None)
    pred = Counter(_pred_flat(pred_records))
    tp = sum((gold & pred).values())
    out = _prf(tp, sum(pred.values()) - tp, sum(gold.values()) - tp)
    # 每类 P/R/F1 与金标每类样本量
    gold_c = Counter(k[3] for k in gold.elements())
    pred_c = Counter(k[3] for k in pred.elements())
    inter_c = Counter(k[3] for k in (gold & pred).elements())
    per_label = {}
    for label in LABELS:
        g, p, t = gold_c[label], pred_c[label], inter_c[label]
        per_label[label] = {**_prf(t, p - t, g - t), "gold_count": g}
    out["per_label"] = per_label
    return out


def compute_e2e_f1(gold_flat: list[dict], pred_flat: list[dict]) -> dict:
    """扁平入口（训练组 train.py 的 resumeft 模型选择用）。

    gold/pred 为 [{"doc_id","start","end","label"}] 列表；label 为 None 的金标跳过。
    返回 dict 必含键 "e2e_f1"（micro F1）。
    """
    gold = Counter(
        (str(m["doc_id"]), m["start"], m["end"], m["label"])
        for m in gold_flat
        if m.get("label") is not None
    )
    pred = Counter(
        (str(m["doc_id"]), m["start"], m["end"], m["label"])
        for m in pred_flat
        if m.get("label") is not None
    )
    tp = sum((gold & pred).values())
    res = _prf(tp, sum(pred.values()) - tp, sum(gold.values()) - tp)
    return {"e2e_f1": res["f1"], "precision": res["precision"], "recall": res["recall"],
            "tp": res["tp"], "fp": res["fp"], "fn": res["fn"]}


def gold_span_context_report(gold_records: list[dict], pred_records: list[dict]) -> dict:
    """金标片段单列：给定金标 span，预测语境分类的 accuracy 与每类 F1。"""
    pred_by_span: dict[tuple, list[str]] = defaultdict(list)
    for r in pred_records:
        if r.get("label") is None:
            continue
        pred_by_span[(str(r["doc_id"]), r["start"], r["end"])].append(r["label"])
    n = correct = missing = 0
    per_label_stat = {label: {"tp": 0, "fp": 0, "fn": 0} for label in LABELS}
    for s in gold_records:
        for m in s.get("mentions") or []:
            if m.get("label") is None:
                continue  # 无语境金标不参与
            n += 1
            got = pred_by_span.get((str(s["id"]), m["start"], m["end"]))
            if not got:
                missing += 1
                per_label_stat[m["label"]]["fn"] += 1
                continue
            pred_label = got.pop(0)  # 多重集合：每个金标至多消耗一个预测
            if pred_label == m["label"]:
                correct += 1
                per_label_stat[m["label"]]["tp"] += 1
            else:
                per_label_stat[m["label"]]["fn"] += 1
                per_label_stat[pred_label]["fp"] += 1
    per_label = {k: _prf(v["tp"], v["fp"], v["fn"]) for k, v in per_label_stat.items()}
    return {
        "n_gold_labeled_mentions": n,
        "missing_preds": missing,
        "accuracy": (correct / n) if n else 0.0,
        "per_label": per_label,
    }


def negplan_to_use_fp_rate(gold_records: list[dict], pred_records: list[dict]) -> dict:
    """否定/计划误报率：金标 neg/plan 提及中被预测为 explicit_use 的比例。"""
    pred_by_span = _consume_map(pred_records)
    den = num = 0
    for s in gold_records:
        for m in s.get("mentions") or []:
            if m.get("label") in NEGPLAN:
                den += 1
                got = pred_by_span.get((str(s["id"]), m["start"], m["end"]))
                if got and got[0] == "explicit_use":
                    num += 1
    return {"denominator": den, "numerator": num, "rate": (num / den) if den else 0.0}


def explicit_use_recall(gold_records: list[dict], pred_records: list[dict]) -> dict:
    pred_by_span = _consume_map(pred_records)
    den = num = 0
    for s in gold_records:
        for m in s.get("mentions") or []:
            if m.get("label") == "explicit_use":
                den += 1
                got = pred_by_span.get((str(s["id"]), m["start"], m["end"]))
                if got and got[0] == "explicit_use":
                    num += 1
    return {"denominator": den, "numerator": num, "rate": (num / den) if den else 0.0}


def _consume_map(pred_records: list[dict]) -> dict[tuple, list[str]]:
    out: dict[tuple, list[str]] = defaultdict(list)
    for r in pred_records:
        if r.get("label") is None:
            continue
        out[(str(r["doc_id"]), r["start"], r["end"])].append(r["label"])
    return out


def gold_label_counts(gold_records: list[dict]) -> dict[str, int]:
    counts = Counter(m.get("label") for s in gold_records for m in s.get("mentions") or [])
    return {label: counts.get(label, 0) for label in LABELS}


def summarize(gold_records: list[dict], pred_records: list[dict]) -> dict:
    """一次产出完整报告（run_eval 与 RESULTS 汇总用）。"""
    errors = validate_dataset(gold_records)
    return {
        "n_gold_documents": len(gold_records),
        "n_predictions": len(pred_records),
        "dataset_integrity": {"valid": not errors, "n_errors": len(errors), "errors": errors[:20]},
        "gold_label_counts": gold_label_counts(gold_records),
        "boundary": boundary_prf(gold_records, pred_records),
        "e2e": e2e_prf(gold_records, pred_records),
        "gold_span_context": gold_span_context_report(gold_records, pred_records),
        "negplan_to_use_fp_rate": negplan_to_use_fp_rate(gold_records, pred_records),
        "explicit_use_recall": explicit_use_recall(gold_records, pred_records),
    }
