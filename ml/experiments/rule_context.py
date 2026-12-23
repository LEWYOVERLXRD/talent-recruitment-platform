# -*- coding: utf-8 -*-
"""规则语境分类器（基线组；PROTOCOL §2 五类口径）。

被两类调用方共用：
- ml/experiments/dict_baseline.py（A 词典基线的语境分类）
- ml/experiments/predict.py（B 岗位微调预测时的语境标签，惰性导入，
  预期模块级签名 classify_context(text, start, end) -> label）

方法（显式规则基线，局限见模块尾部说明）：
1. 先按 PROTOCOL §4 冻结正则切出包含提及的最小完整原句（segment）；
2. 再把 segment 按子句切分（，,、;；但），取包含提及的子句（clause）；
3. 在 clause 上按优先级命中关键词：否定 > 计划 > 其他；
4. 未命中时检查 segment 级破碎标记（……/扫描不清/无法核实等）→ 证据不足；
5. 仍未命中 → 默认 explicit_use（作者自述使用，清单/陈述式简历的常见默认）。
"""
from __future__ import annotations

import re

# PROTOCOL §2 五类
LABELS = (
    "explicit_use",
    "explicit_negation",
    "future_plan",
    "other",
    "insufficient_evidence",
)

SENT_SPLIT_RE = re.compile(r"[。！？；\n!?]+")
CLAUSE_SPLIT_RE = re.compile(r"[，,、;；但]")

# 否定类关键词（clause 级）
NEGATION_MARKERS = (
    "没有使用过",
    "没有用过",
    "未实际使用过",
    "还没用过",
    "没用过",
    "没接触过",
    "没机会学",
    "从未",
    "未曾",
    "尚未",
    "不熟悉",
    "不掌握",
    "不会",
)
# 计划类关键词（clause 级）
PLAN_MARKERS = (
    "计划",
    "打算",
    "准备学习",
    "准备考",
    "准备把",
    "想要学习",
    "想学",
    "希望尽快学完",
    "下一步准备",
    "入职后想",
)
# 其他类关键词（clause 级：他人经验/纯兴趣/职业泛述）
OTHER_MARKERS = (
    "同事",
    "团队里有人",
    "有人专门",
    "感兴趣",
    "听说",
    "面试官",
    "非本人负责",
    "朋友推荐",
    "招聘要求",
    "社区里",
)
# 破碎/证据不足标记（segment 级：残句、OCR、无法核实）
INSUFFICIENT_MARKERS = (
    "……",
    "扫描不清",
    "描述残缺",
    "无法辨认",
    "无法核实",
)


def segment_of(text: str, start: int, end: int) -> str:
    """PROTOCOL §4 冻结切分：包含 [start,end) 的最小完整原句（strip 后）。"""
    if not (0 <= start < end <= len(text)):
        raise ValueError(f"非法区间 [{start},{end})（len={len(text)}）")
    pos = 0
    for m in SENT_SPLIT_RE.finditer(text):
        if pos <= start and end <= m.start():
            seg = text[pos : m.start()].strip()
            if seg:
                return seg
        pos = m.end()
    seg = text[pos:].strip()
    if seg:
        return seg
    raise ValueError(f"区间 [{start},{end}) 落在切分符/空白内，无法定位原句：{text!r}")


def _find_clause(text: str, segment: str, start: int, end: int) -> str:
    """在 segment 内定位包含提及的子句。

    segment 是 text 的逐字子串；先把提及区间平移到 segment 坐标系，
    按 CLAUSE_SPLIT_RE 扫描，返回提及所在的子句；定位失败退化为整个 segment。
    """
    seg_start = text.find(segment)
    if seg_start < 0:
        return segment
    rel_s, rel_e = start - seg_start, end - seg_start
    if not (0 <= rel_s < rel_e <= len(segment)):
        return segment
    if segment[rel_s:rel_e] != text[start:end]:  # 定位偏差保护
        return segment
    pos = 0
    for m in CLAUSE_SPLIT_RE.finditer(segment):
        if pos <= rel_s and rel_e <= m.start():
            return segment[pos : m.start()]
        pos = m.end()
    return segment[pos:]


def classify_context(text: str, start: int, end: int) -> str:
    """规则语境分类（模块级入口，predict.py 惰性导入此签名）。

    :param text: 完整样本文本
    :param start: 提及区间起点（字符下标）
    :param end: 提及区间终点（开区间）
    :return: 五类标签之一（越界值由调用方兜底；本函数不返回未知值）
    """
    segment = segment_of(text, start, end)
    clause = _find_clause(text, segment, start, end)
    for marker in NEGATION_MARKERS:
        if marker in clause:
            return "explicit_negation"
    for marker in PLAN_MARKERS:
        if marker in clause:
            return "future_plan"
    for marker in OTHER_MARKERS:
        if marker in clause:
            return "other"
    for marker in INSUFFICIENT_MARKERS:
        if marker in segment:
            return "insufficient_evidence"
    return "explicit_use"


# 别名（训练组 predict.py 的候选入口名；scripts/local_inference.py 亦可命中）
rule_label = classify_context
label_for_mention = classify_context


# ---------------------------------------------------------------- 局限说明（务必随结果一并报告）
#
# 1. 本分类器是「显式规则基线」，关键词表针对本项目合成语料的模板分布设计；
#    真实简历的表述远比模板多样（否定词后置、多重从句、指代消歧等），
#    预期在真实数据上误报率显著升高——这正是 A/B/C 对比要量化的对象。
# 2. 子句级窗口假设：语境线索与提及位于同一子句（，/、/；/但 分隔）。
#    跨子句修饰（如「虽然没用过 X，但是团队在用」中的第二子句）会被忽略。
# 3. 默认 explicit_use 偏保守于召回：无法命中任何规则的提及一律计为
#    明确使用，可能抬高「否定/计划误报率」，评测单独量化该口径。
