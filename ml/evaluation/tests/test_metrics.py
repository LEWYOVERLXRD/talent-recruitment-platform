# -*- coding: utf-8 -*-
"""评测指标测试：手算样例逐值断言 + 边界情况 + 归一化一致性。

手算过程全部写在注释中，断言精确值（非近似）。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ml.evaluation import metrics
from ml.evaluation.normalize import normalize


def close(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)


# ---------------------------------------------------------------- 手算样例数据
#
# 金标（5 个提及）：
#   d1: m1=(0,5,use)  m2=(10,15,neg)
#   d2: m3=(3,7,plan) m4=(20,24,other)
#   d3: m5=(1,4,use)
# 预测（7 条）：
#   p1=(d1,0,5,use)     边界 TP + e2e TP
#   p2=(d1,11,16,neg)   差一位：边界 FP；金标 m2 两个口径都 FN
#   p3=(d2,3,7,use)     边界 TP；标签错：e2e FP（use）且金标 m3(plan) e2e FN
#   p4=(d2,20,24,other) 边界 TP + e2e TP
#   p5=(d3,1,5,use)     差一位：边界 FP；金标 m5 两个口径都 FN
#   p6=(d1,0,5,use)     与 p1 重复：多重集合语义下 p1 为 TP，p6 为 FP
#   p7=(d4,0,3,use)     未知文档：边界 FP + e2e FP
#
# 手算：
#   边界：TP=3 (p1,p3,p4)  FP=4 (p2,p5,p6,p7)  FN=2 (m2,m5)
#         P=3/7  R=3/5  F1=2*3/(2*3+4+2)=6/12=0.5
#   端到端：TP=2 (p1,p4)  FP=5 (p2,p3,p5,p6,p7)  FN=3 (m2,m3,m5)
#         P=2/7  R=2/5  F1=4/12=1/3
#   每类 e2e：
#     use:   gold=2 pred=5 TP=1 → P=1/5 R=1/2 F1=2/(2+4+1)=2/7
#     neg:   gold=1 pred=1 TP=0 → 全 0
#     plan:  gold=1 pred=0 TP=0 → 全 0
#     other: gold=1 pred=1 TP=1 → 全 1
#   金标片段语境：n=5，漏检 m2/m5=2，正确 m1/m4=2，m3 被 p3 判成 use（错）
#     accuracy=2/5=0.4
#     use: TP=1 FP=1(m3 处预测 use) FN=1(m5) → F1=0.5
#     neg/plan: FN=1 → 0；other: TP=1 → 1
#   否定/计划误报率：den=2 (m2,m3)，num=1 (m3 被 p3 判 use) → 0.5
#   明确使用召回：den=2 (m1,m5)，num=1 (m1) → 0.5

GOLD = [
    {"id": "d1", "text": "x" * 20, "source": "synthetic", "mentions": [
        {"skill": "A", "start": 0, "end": 5, "label": "explicit_use", "evidence_sentence": "x" * 20},
        {"skill": "B", "start": 10, "end": 15, "label": "explicit_negation", "evidence_sentence": "x" * 20},
    ]},
    {"id": "d2", "text": "y" * 30, "source": "synthetic", "mentions": [
        {"skill": "C", "start": 3, "end": 7, "label": "future_plan", "evidence_sentence": "y" * 30},
        {"skill": "D", "start": 20, "end": 24, "label": "other", "evidence_sentence": "y" * 30},
    ]},
    {"id": "d3", "text": "z" * 10, "source": "synthetic", "mentions": [
        {"skill": "E", "start": 1, "end": 4, "label": "explicit_use", "evidence_sentence": "z" * 10},
    ]},
]

PREDS = [
    {"doc_id": "d1", "skill": "A", "start": 0, "end": 5, "label": "explicit_use", "evidence_sentence": "e1", "system": "T"},
    {"doc_id": "d1", "skill": "B", "start": 11, "end": 16, "label": "explicit_negation", "evidence_sentence": "e2", "system": "T"},
    {"doc_id": "d2", "skill": "C", "start": 3, "end": 7, "label": "explicit_use", "evidence_sentence": "e3", "system": "T"},
    {"doc_id": "d2", "skill": "D", "start": 20, "end": 24, "label": "other", "evidence_sentence": "e4", "system": "T"},
    {"doc_id": "d3", "skill": "E", "start": 1, "end": 5, "label": "explicit_use", "evidence_sentence": "e5", "system": "T"},
    {"doc_id": "d1", "skill": "A", "start": 0, "end": 5, "label": "explicit_use", "evidence_sentence": "e6", "system": "T"},
    {"doc_id": "d4", "skill": "F", "start": 0, "end": 3, "label": "explicit_use", "evidence_sentence": "e7", "system": "T"},
]


class TestHandComputed:
    def test_boundary(self):
        b = metrics.boundary_prf(GOLD, PREDS)
        assert (b["tp"], b["fp"], b["fn"]) == (3, 4, 2)
        assert close(b["precision"], 3 / 7)
        assert close(b["recall"], 3 / 5)
        assert close(b["f1"], 0.5)

    def test_e2e(self):
        e = metrics.e2e_prf(GOLD, PREDS)
        assert (e["tp"], e["fp"], e["fn"]) == (2, 5, 3)
        assert close(e["precision"], 2 / 7)
        assert close(e["recall"], 2 / 5)
        assert close(e["f1"], 1 / 3)

    def test_e2e_per_label(self):
        e = metrics.e2e_prf(GOLD, PREDS)["per_label"]
        assert e["explicit_use"]["gold_count"] == 2
        assert close(e["explicit_use"]["precision"], 0.2)
        assert close(e["explicit_use"]["recall"], 0.5)
        assert close(e["explicit_use"]["f1"], 2 / 7)
        assert e["explicit_negation"]["gold_count"] == 1
        assert e["explicit_negation"]["f1"] == 0.0
        assert e["future_plan"]["gold_count"] == 1
        assert e["future_plan"]["f1"] == 0.0
        assert e["other"]["gold_count"] == 1
        assert close(e["other"]["f1"], 1.0)

    def test_gold_span_context(self):
        g = metrics.gold_span_context_report(GOLD, PREDS)
        assert g["n_gold_labeled_mentions"] == 5
        assert g["missing_preds"] == 2
        assert close(g["accuracy"], 0.4)
        assert close(g["per_label"]["explicit_use"]["f1"], 0.5)
        assert close(g["per_label"]["other"]["f1"], 1.0)
        assert g["per_label"]["future_plan"]["f1"] == 0.0

    def test_negplan_fp_rate(self):
        r = metrics.negplan_to_use_fp_rate(GOLD, PREDS)
        assert (r["denominator"], r["numerator"]) == (2, 1)
        assert close(r["rate"], 0.5)

    def test_explicit_use_recall(self):
        r = metrics.explicit_use_recall(GOLD, PREDS)
        assert (r["denominator"], r["numerator"]) == (2, 1)
        assert close(r["rate"], 0.5)

    def test_compute_e2e_f1_flat(self):
        gold_flat = [
            {"doc_id": s["id"], "start": m["start"], "end": m["end"], "label": m["label"]}
            for s in GOLD for m in s["mentions"]
        ]
        pred_flat = [
            {"doc_id": r["doc_id"], "start": r["start"], "end": r["end"], "label": r["label"]}
            for r in PREDS
        ]
        out = metrics.compute_e2e_f1(gold_flat, pred_flat)
        assert close(out["e2e_f1"], 1 / 3)
        assert (out["tp"], out["fp"], out["fn"]) == (2, 5, 3)

    def test_summarize_structure(self):
        rep = metrics.summarize(GOLD, PREDS)
        assert rep["dataset_integrity"]["valid"] is True
        for key in ("boundary", "e2e", "gold_span_context", "negplan_to_use_fp_rate", "explicit_use_recall"):
            assert key in rep


# ---------------------------------------------------------------- 边界情况

class TestEdgeCases:
    def test_empty_predictions(self):
        b = metrics.boundary_prf(GOLD, [])
        assert (b["tp"], b["fp"], b["fn"]) == (0, 0, 5)
        assert b["precision"] == 0.0 and b["recall"] == 0.0 and b["f1"] == 0.0
        e = metrics.e2e_prf(GOLD, [])
        assert e["f1"] == 0.0

    def test_perfect_predictions(self):
        preds = [
            {"doc_id": s["id"], "start": m["start"], "end": m["end"], "label": m["label"]}
            for s in GOLD for m in s["mentions"]
        ]
        assert metrics.boundary_prf(GOLD, preds)["f1"] == 1.0
        assert metrics.e2e_prf(GOLD, preds)["f1"] == 1.0
        assert metrics.gold_span_context_report(GOLD, preds)["accuracy"] == 1.0
        assert metrics.explicit_use_recall(GOLD, preds)["rate"] == 1.0
        assert metrics.negplan_to_use_fp_rate(GOLD, preds)["rate"] == 0.0

    def test_unlabeled_gold_mentions_boundary_only(self):
        """public 来源无语境标签：只进边界，不进语境指标。"""
        gold = [
            {"id": "u1", "text": "a" * 10, "source": "public", "mentions": [
                {"skill": "A", "start": 0, "end": 3},  # 无 label
            ]}
        ]
        preds = [
            {"doc_id": "u1", "start": 0, "end": 3, "label": "explicit_use"},
        ]
        b = metrics.boundary_prf(gold, preds)
        assert (b["tp"], b["fp"], b["fn"]) == (1, 0, 0)
        g = metrics.gold_span_context_report(gold, preds)
        assert g["n_gold_labeled_mentions"] == 0
        e = metrics.e2e_prf(gold, preds)
        assert e["tp"] == 0  # 无标签金标不参与 e2e


class TestValidation:
    def test_bad_span(self):
        bad = [{"id": "x1", "text": "abc", "source": "synthetic", "mentions": [
            {"skill": "A", "start": 0, "end": 10, "label": "explicit_use", "evidence_sentence": "abc"}
        ]}]
        errs = metrics.validate_dataset(bad)
        assert any("区间非法" in e for e in errs)

    def test_evidence_not_substring(self):
        bad = [{"id": "x2", "text": "abc", "source": "synthetic", "mentions": [
            {"skill": "A", "start": 0, "end": 2, "label": "explicit_use", "evidence_sentence": "zzz"}
        ]}]
        errs = metrics.validate_dataset(bad)
        assert any("evidence_sentence" in e for e in errs)

    def test_overlap(self):
        bad = [{"id": "x3", "text": "abcdef", "source": "synthetic", "mentions": [
            {"skill": "A", "start": 0, "end": 3, "label": "explicit_use", "evidence_sentence": "abcdef"},
            {"skill": "B", "start": 2, "end": 5, "label": "future_plan", "evidence_sentence": "abcdef"},
        ]}]
        errs = metrics.validate_dataset(bad)
        assert any("重叠" in e for e in errs)

    def test_synthetic_missing_label(self):
        bad = [{"id": "x4", "text": "abc", "source": "synthetic", "mentions": [
            {"skill": "A", "start": 0, "end": 3, "evidence_sentence": "abc"}
        ]}]
        errs = metrics.validate_dataset(bad)
        assert any("缺 label" in e for e in errs)

    def test_invalid_label(self):
        bad = [{"id": "x5", "text": "abc", "source": "synthetic", "mentions": [
            {"skill": "A", "start": 0, "end": 3, "label": "yolo", "evidence_sentence": "abc"}
        ]}]
        errs = metrics.validate_dataset(bad)
        assert any("label 非法" in e for e in errs)

    def test_duplicate_id(self):
        bad = [
            {"id": "x6", "text": "abc", "source": "synthetic", "mentions": []},
            {"id": "x6", "text": "def", "source": "synthetic", "mentions": []},
        ]
        errs = metrics.validate_dataset(bad)
        assert any("重复" in e for e in errs)

    def test_cross_partition_leak_detected(self):
        a = [{"id": "p1", "text": "一样的文本", "mentions": []}]
        b = [{"id": "q1", "text": "一样的文本", "mentions": []}]
        leak = metrics.cross_partition_leak({"train": a, "test": b})
        assert len(leak) == 1 and set(leak[0]["splits"]) == {"train", "test"}

    def test_no_leak_when_same_partition(self):
        a = [{"id": "p1", "text": "一样的文本", "mentions": []}]
        b = [{"id": "q1", "text": "不一样的文本", "mentions": []}]
        assert metrics.cross_partition_leak({"train": a, "test": b}) == []


class TestNormalize:
    def test_fullwidth_and_digit(self):
        assert normalize("Ｐｙｔｈｏｎ ３") == "python3"

    def test_whitespace_removed(self):
        assert normalize("Py thon\n\tJS") == "pythonjs"

    def test_c_plus_plus_ne_c_sharp(self):
        assert normalize("C++") == "c++" and normalize("C#") == "c#"
        assert normalize("C++") != normalize("C#")

    def test_ligature_nfk(self):
        assert normalize("ﬃ") == "ffi"

    def test_casefold(self):
        assert normalize("ＭｙＳＱＬ") == "mysql"
