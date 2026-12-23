# -*- coding: utf-8 -*-
"""rule_context + dict_baseline 单元测试（罐头样例，不依赖 ml/data 真实文件）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from ml.experiments import rule_context
from ml.experiments.dict_baseline import DictMatcher, predict

# ---------------------------------------------------------------- 规则语境分类器


def span_of(text: str, needle: str) -> tuple[int, int]:
    i = text.find(needle)
    assert i >= 0, needle
    return i, i + len(needle)


class TestRuleContext:
    def test_negation(self):
        text = "没有用过 Docker 的多阶段构建"
        assert rule_context.classify_context(text, *span_of(text, "Docker")) == "explicit_negation"

    def test_negation_suffix(self):
        text = "Docker 一直没机会学"
        assert rule_context.classify_context(text, *span_of(text, "Docker")) == "explicit_negation"

    def test_plan(self):
        text = "计划学习 Kubernetes 的调度原理"
        assert rule_context.classify_context(text, *span_of(text, "Kubernetes")) == "future_plan"

    def test_plan_want(self):
        text = "想学 Linux 内核相关知识"
        assert rule_context.classify_context(text, *span_of(text, "Linux")) == "future_plan"

    def test_other_colleague(self):
        text = "同事负责Kubernetes相关的运维工作"
        assert rule_context.classify_context(text, *span_of(text, "Kubernetes")) == "other"

    def test_other_interest(self):
        text = "对Java比较感兴趣"
        assert rule_context.classify_context(text, *span_of(text, "Java")) == "other"

    def test_insufficient_fragment(self):
        text = "……Selenium……"
        assert rule_context.classify_context(text, *span_of(text, "Selenium")) == "insufficient_evidence"

    def test_insufficient_unverifiable_second_clause(self):
        text = "早期项目中提到过Docker，具体内容已无法核实"
        assert rule_context.classify_context(text, *span_of(text, "Docker")) == "insufficient_evidence"

    def test_default_use(self):
        text = "在实习期间用 pytest 完成了数据清洗脚本"
        assert rule_context.classify_context(text, *span_of(text, "pytest")) == "explicit_use"

    def test_clause_split_comma(self):
        text = "日常用Rust开发，Jenkins还没用过"
        assert rule_context.classify_context(text, *span_of(text, "Rust")) == "explicit_use"
        assert rule_context.classify_context(text, *span_of(text, "Jenkins")) == "explicit_negation"

    def test_clause_split_dan(self):
        text = "会用Terraform但不熟悉Spark"
        assert rule_context.classify_context(text, *span_of(text, "Terraform")) == "explicit_use"
        assert rule_context.classify_context(text, *span_of(text, "Spark")) == "explicit_negation"

    def test_clause_split_plan(self):
        text = "熟悉Python，同时计划学习HTML"
        assert rule_context.classify_context(text, *span_of(text, "Python")) == "explicit_use"
        assert rule_context.classify_context(text, *span_of(text, "HTML")) == "future_plan"

    def test_priority_negation_over_plan_across_clauses(self):
        text = "没有用过 Docker，但计划学习 Kubernetes"
        assert rule_context.classify_context(text, *span_of(text, "Docker")) == "explicit_negation"
        assert rule_context.classify_context(text, *span_of(text, "Kubernetes")) == "future_plan"

    def test_invalid_span_raises(self):
        with pytest.raises(ValueError):
            rule_context.classify_context("用 Docker 打包", 99, 100)

    def test_aliases_exported(self):
        # 训练组 predict.py 的候选入口名必须可命中同一函数
        assert rule_context.rule_label is rule_context.classify_context
        assert rule_context.label_for_mention is rule_context.classify_context

    def test_evidence_segment(self):
        text = "在上一段实习里用 Docker 完成了核心模块。这段经历持续了六个月。"
        seg = rule_context.segment_of(text, *span_of(text, "Docker"))
        assert seg == "在上一段实习里用 Docker 完成了核心模块"
        assert seg in text


# ---------------------------------------------------------------- 词典匹配

VOCAB = {
    "version": 1,
    "skills": [
        {"name": "Kubernetes", "aliases": ["k8s", "K8s"]},
        {"name": "Python", "aliases": []},
        {"name": "Java", "aliases": []},
        {"name": "JavaScript", "aliases": ["JS"]},
        {"name": "MySQL", "aliases": []},
        {"name": "SQL", "aliases": []},
        {"name": "Docker", "aliases": []},
        {"name": "pytest", "aliases": []},
        {"name": "Linux", "aliases": []},
        {"name": "Terraform", "aliases": []},
        {"name": "Spark", "aliases": []},
        {"name": "Rust", "aliases": []},
        {"name": "Jenkins", "aliases": []},
        {"name": "HTML", "aliases": []},
        {"name": "Selenium", "aliases": []},
    ],
}


@pytest.fixture()
def matcher():
    return DictMatcher(VOCAB["skills"])


class TestDictMatcher:
    def test_plain_span(self, matcher):
        assert matcher.match("用 Kubernetes 部署过线上服务") == [(2, 12, "Kubernetes")]

    def test_alias(self, matcher):
        assert matcher.match("日常运维围绕 k8s 展开") == [(7, 10, "Kubernetes")]

    def test_uppercase(self, matcher):
        assert matcher.match("以 MYSQL 作为主要存储方案") == [(2, 7, "MySQL")]

    def test_fullwidth(self, matcher):
        text = "熟练使用Ｐｙｔｈｏｎ处理日常报表"
        assert matcher.match(text) == [(4, 10, "Python")]

    def test_longest_match_javascript(self, matcher):
        out = matcher.match("用 JavaScript 和 Java 都写过")
        assert out == [(2, 12, "JavaScript"), (15, 19, "Java")]

    def test_longest_match_mysql_over_sql(self, matcher):
        out = matcher.match("以 MYSQL 作为主要存储方案")
        assert out == [(2, 7, "MySQL")]  # 不再重复报 SQL

    def test_version_excluded(self, matcher):
        out = matcher.match("使用 Python 3.11 编写后端接口")
        assert out == [(3, 9, "Python")]

    def test_adjacent_skills(self, matcher):
        out = matcher.match("熟悉Python，同时计划学习HTML")
        assert [(s, e, c) for s, e, c in out] == [(2, 8, "Python"), (15, 19, "HTML")]

    def test_no_skill(self, matcher):
        assert matcher.match("本科毕业于计算机科学与技术专业") == []
        assert matcher.match("") == []

    def test_space_inside_span_excluded(self, matcher):
        # 区间精确覆盖 surface，不含前后空格
        out = matcher.match("用 Kubernetes 部署过线上服务")
        assert out[0][:2] == (2, 12) and "Kubernetes" == "用 Kubernetes 部署过线上服务"[2:12]


class TestPredict:
    def test_predict_full_record(self, tmp_path):
        vocab_path = tmp_path / "skill_vocab.json"
        vocab_path.write_text(json.dumps(VOCAB, ensure_ascii=False), encoding="utf-8")
        text = "日常用Rust开发，Jenkins还没用过"
        rows = predict(text, vocab_path=str(vocab_path))
        by_skill = {r["skill"]: r for r in rows}
        assert set(by_skill) == {"Rust", "Jenkins"}
        assert by_skill["Rust"]["label"] == "explicit_use"
        assert by_skill["Jenkins"]["label"] == "explicit_negation"
        for r in rows:
            assert set(r) == {"skill", "start", "end", "label", "evidence_sentence"}
            assert text[r["start"] : r["end"]]  # 非空
            assert r["evidence_sentence"] in text

    def test_predict_requires_vocab(self):
        with pytest.raises(ValueError):
            predict("用 Docker 打包")

    def test_predict_evidence_multisegment(self, tmp_path):
        vocab_path = tmp_path / "skill_vocab.json"
        vocab_path.write_text(json.dumps(VOCAB, ensure_ascii=False), encoding="utf-8")
        text = "在上一段实习里用 Docker 完成了核心模块。这段经历持续了六个月。"
        rows = predict(text, vocab_path=str(vocab_path))
        assert len(rows) == 1
        assert rows[0]["evidence_sentence"] == "在上一段实习里用 Docker 完成了核心模块"
