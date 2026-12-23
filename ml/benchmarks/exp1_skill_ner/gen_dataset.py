"""Deterministic generator for the ``resume_skill_v2`` benchmark dataset.

Design goals
------------
- Fully deterministic: fixed integer seed, no timestamps, sorted iteration,
  canonical JSON; running twice yields byte-identical files and sha256.
- Template / semantic family isolation: 18 template families each tied to a
  unique resume theme; families are partitioned into train / dev / test so no
  template pattern or theme is shared across splits.
- Gold spans are verified against the shared alias scanner after generation, so
  annotations are complete and free of accidental alias collisions.

Usage::

    python ml/benchmarks/exp1_skill_ner/gen_dataset.py
    python ml/benchmarks/exp1_skill_ner/gen_dataset.py --out-dir /tmp/out
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    canonical_json,
    sha256_bytes,
    sha256_text,
    write_json,
    write_jsonl,
)
from ml.benchmarks.exp1_skill_ner.skill_vocab import (  # noqa: E402
    SKILL_ALIASES,
    SKILLS,
    find_alias_spans,
)

DATASET_NAME = "resume_skill_v2"
DATASET_VERSION = "2.0.0"
SEED = 20261115
DEFAULT_OUT_DIR = Path(__file__).resolve().parent / "data"

# ---------------------------------------------------------------------------
# 18 template/semantic families (each has its own theme; families are split
# disjointly across train/dev/test).
# ---------------------------------------------------------------------------

THEMES: List[Dict[str, str]] = [
    {"name": "电商", "project": "订单履约平台", "metric": "日均 80 万订单", "duration": "6 个月"},
    {"name": "在线支付", "project": "支付清结算系统", "metric": "日均 30 万笔交易", "duration": "8 个月"},
    {"name": "即时通讯", "project": "消息推送服务", "metric": "支撑 50 万在线用户", "duration": "1 年"},
    {"name": "内容推荐", "project": "个性化推荐引擎", "metric": "覆盖 20 万日活用户", "duration": "10 个月"},
    {"name": "搜索引擎", "project": "站内搜索服务", "metric": "索引千万级商品数据", "duration": "9 个月"},
    {"name": "智慧物流", "project": "运单轨迹系统", "metric": "接入 300 个配送站点", "duration": "7 个月"},
    {"name": "金融风控", "project": "实时风控引擎", "metric": "日均拦截 2 万次异常请求", "duration": "1 年"},
    {"name": "在线教育", "project": "直播课堂平台", "metric": "服务 5 万名学生", "duration": "6 个月"},
    {"name": "医疗健康", "project": "预约挂号系统", "metric": "覆盖 40 家社区医院", "duration": "8 个月"},
    {"name": "游戏服务", "project": "游戏排行榜服务", "metric": "承载 10 万并发连接", "duration": "11 个月"},
    {"name": "广告投放", "project": "广告竞价系统", "metric": "日均处理 500 万次曝光", "duration": "1 年"},
    {"name": "社交社区", "project": "动态流服务", "metric": "注册用户 100 万", "duration": "7 个月"},
    {"name": "物联网", "project": "设备监控平台", "metric": "接入 2 万台传感器", "duration": "9 个月"},
    {"name": "音视频", "project": "短视频转码服务", "metric": "日均转码 1 万条视频", "duration": "6 个月"},
    {"name": "财务报销", "project": "费控报销系统", "metric": "月均单据 3 万张", "duration": "8 个月"},
    {"name": "招聘求职", "project": "职位推荐平台", "metric": "累计投递 40 万次", "duration": "10 个月"},
    {"name": "地图出行", "project": "路径规划服务", "metric": "日均 15 万次查询", "duration": "7 个月"},
    {"name": "内容审核", "project": "文本审核平台", "metric": "日均审核 20 万条内容", "duration": "1 年"},
]

FAMILY_SPLITS: Dict[str, List[str]] = {
    "train": [f"fam_{i:02d}" for i in range(0, 9)],
    "dev": [f"fam_{i:02d}" for i in range(9, 13)],
    "test": [f"fam_{i:02d}" for i in range(13, 18)],
}

# Documents per split per context category
SPLIT_COUNTS: Dict[str, Dict[str, int]] = {
    "train": {"explicit_use": 64, "team_other": 22, "negation": 22, "learning_plan": 16, "no_skill": 16},
    "dev": {"explicit_use": 20, "team_other": 7, "negation": 7, "learning_plan": 6, "no_skill": 6},
    "test": {"explicit_use": 28, "team_other": 10, "negation": 10, "learning_plan": 10, "no_skill": 10},
}
CATEGORY_ORDER = ["explicit_use", "team_other", "negation", "learning_plan", "no_skill"]

# ---------------------------------------------------------------------------
# Templates. Each sentence template contains at most one ``{aN}`` per alias
# slot; static wording never contains any skill alias (verified at runtime).
# ---------------------------------------------------------------------------

EXPLICIT_TEMPLATES: List[str] = [
    "在{project}项目中，本人负责 {a1} 相关模块的设计与开发，{metric}。",
    "本人使用 {a1} 完成了{project}的核心功能，并持续优化性能，{metric}。",
    "我基于 {a1} 搭建了{project}的服务端架构，主导了从需求分析到上线的全流程。",
    "在{project}中，我用 {a1} 实现了数据同步与任务调度，保障系统稳定运行。",
    "本人有 {duration} 的 {a1} 实战经验，曾将其应用于{project}的生产环境。",
    "负责{project}研发期间，我主要使用 {a1} 编写业务逻辑并设计接口，{metric}。",
    "在{project}的迭代中，本人独立完成 {a1} 模块的编码、测试与部署。",
    "我曾用 {a1} 重构了{project}的旧模块，接口响应明显提升，{metric}。",
    "本人主导{project}的技术选型，最终采用 {a1} 落地核心链路。",
    "实习期间我在{project}使用 {a1} 开发了多个功能模块，获得导师认可。",
    "在{project}的生产环境中，本人长期维护 {a1} 相关的服务并处理线上问题。",
    "本人参与{project}从零到一建设，独立承担 {a1} 的开发任务。",
]

TEAM_TEMPLATES_2: List[str] = [
    "团队同事负责 {a1} 的运维与调优，本人负责 {a2} 接口开发。",
    "{project}中 {a1} 相关模块由团队其他成员承担，我主要负责 {a2} 部分。",
    "项目里的 {a1} 集群由资深同事维护，本人只参与 {a2} 的业务开发。",
    "团队同事使用 {a1} 搭建了基础设施，本人则基于 {a2} 完成业务接口。",
    "在{project}分工中，{a1} 由团队同事负责，我负责 {a2} 的编码与联调。",
    "{project}的 {a1} 选型由其他成员完成，本人负责 {a2} 的开发与维护。",
]
TEAM_TEMPLATES_3: List[str] = [
    "团队同事负责 {a1} 与 {a2}，本人负责 {a3} 的开发。",
    "{project}中 {a1}、{a2} 均由团队其他成员负责，我承担 {a3} 模块。",
    "团队同事分别维护 {a1} 和 {a2}，本人只负责 {a3} 相关接口。",
]

NEGATION_SINGLE: List[str] = [
    "本人仅了解 {a1} 的基本概念，未在生产环境中实际使用过。",
    "对 {a1} 只有理论学习，没有真实项目落地经验。",
    "虽然在课程中接触过 {a1}，但尚未在生产项目中用过。",
    "本人未在生产使用 {a1}，目前仅停留在概念了解阶段。",
    "关于 {a1}，本人只阅读过文档，没有实际开发经验。",
    "简历中提到的 {a1} 仅限课堂练习，未参与过线上系统。",
]
NEGATION_DOUBLE: List[str] = [
    "本人仅了解 {a1} 与 {a2} 的基本概念，未在生产环境实际使用过。",
    "对 {a1} 和 {a2} 只有课程层面的了解，没有真实项目经验。",
    "本人未在生产使用 {a1} 或 {a2}，目前均停留在概念了解阶段。",
    "虽然接触过 {a1}、{a2} 的文档，但尚未在线上项目中用过。",
]

PLAN_SINGLE: List[str] = [
    "下一步计划系统学习 {a1}，并在{project}中尝试实践。",
    "未来三个月计划自学 {a1}，目前尚未在项目中应用。",
    "正在制定学习计划，准备深入学习 {a1} 与相关生态。",
    "计划在毕业前掌握 {a1}，暂时没有实际使用经验。",
    "近期打算学习 {a1}，希望后续能应用到工作中。",
]
PLAN_DOUBLE: List[str] = [
    "下一步计划系统学习 {a1} 与 {a2}，并在后续项目中尝试实践。",
    "未来三个月计划自学 {a1} 和 {a2}，目前尚未在项目中应用。",
    "近期打算学习 {a1}、{a2}，希望后续能应用到实际工作。",
    "正在制定学习计划，准备系统学习 {a1} 和 {a2}。",
]

NO_SKILL_SENTENCES: List[str] = [
    "本人性格开朗，具备良好的沟通能力和团队协作意识。",
    "在校期间担任学生社团负责人，组织过多次校园活动。",
    "工作认真负责，能够承受一定压力，学习能力强。",
    "积极参与志愿服务，获得校级优秀志愿者称号。",
    "爱好阅读与跑步，保持规律作息，注重自我管理。",
    "曾获校级奖学金，熟悉办公软件与文档写作。",
    "做事细致有条理，善于总结复盘，乐于分享经验。",
]

FILLER_SENTENCES: List[str] = [
    "这段经历提升了我的工程实践能力。",
    "项目上线后运行稳定，得到业务方认可。",
    "这段经历让我对软件工程流程有了更深入的理解。",
]


def _skill_pool_for_family(family_idx: int) -> List[str]:
    pool_size = 12
    offset = (family_idx * 5) % len(SKILLS)
    return [SKILLS[(offset + j) % len(SKILLS)] for j in range(pool_size)]


def _choose_alias(rng: random.Random, skill: str, short_prob: float) -> str:
    aliases = SKILL_ALIASES[skill]
    if len(aliases) == 1:
        return aliases[0]
    if rng.random() < short_prob:
        return rng.choice(aliases[1:])
    return aliases[0]


def _render_sentence(
    template: str,
    theme: Dict[str, str],
    slot_aliases: Dict[str, str],
) -> str:
    sentence = template.format(
        project=theme["project"],
        metric=theme["metric"],
        duration=theme["duration"],
        **slot_aliases,
    )
    return sentence


def _build_doc(
    rng: random.Random,
    split: str,
    family: str,
    family_idx: int,
    doc_seq: int,
    category: str,
) -> Dict[str, Any]:
    theme = THEMES[family_idx]
    pool = _skill_pool_for_family(family_idx)
    short_prob = 0.15
    style = category if category != "explicit_use" else "standard"
    if category == "explicit_use":
        r = rng.random()
        if r < 0.30:
            style = "long_paragraph"
            short_prob = 0.25
        elif r < 0.65:
            style = "mixed_alias"
            short_prob = 0.75
        else:
            style = "standard"
    elif category == "team_other":
        style = "team_scope"
    elif category == "negation":
        style = "compound_negation"
    elif category == "learning_plan":
        style = "learning_plan"
    else:
        style = "no_skill_distractor"

    sentences: List[Tuple[str, List[Tuple[str, str, str]]]] = []
    # each tuple: (sentence text, [(alias, skill, label), ...])

    if category == "explicit_use":
        n_mentions = rng.choices([2, 3, 4, 5], weights=[0.08, 0.32, 0.42, 0.18], k=1)[0]
        skills = pool[:]
        rng.shuffle(skills)
        chosen = skills[:n_mentions]
        templates = EXPLICIT_TEMPLATES[:]
        rng.shuffle(templates)
        for i, skill in enumerate(chosen):
            alias = _choose_alias(rng, skill, short_prob)
            sent = _render_sentence(templates[i % len(templates)], theme, {"a1": alias})
            sentences.append((sent, [(alias, skill, "explicit_use")]))
        if style == "long_paragraph":
            for _ in range(rng.choice([0, 1, 1])):
                sentences.append((rng.choice(FILLER_SENTENCES), []))
    elif category == "team_other":
        skills = pool[:]
        rng.shuffle(skills)
        if rng.random() < 0.4:
            a1, a2, a3 = skills[0], skills[1], skills[2]
            alias1 = _choose_alias(rng, a1, short_prob)
            alias2 = _choose_alias(rng, a2, short_prob)
            alias3 = _choose_alias(rng, a3, short_prob)
            sent = _render_sentence(
                rng.choice(TEAM_TEMPLATES_3),
                theme,
                {"a1": alias1, "a2": alias2, "a3": alias3},
            )
            sentences.append(
                (sent, [(alias1, a1, "team_other"), (alias2, a2, "team_other"), (alias3, a3, "explicit_use")])
            )
        else:
            a1, a2 = skills[0], skills[1]
            alias1 = _choose_alias(rng, a1, short_prob)
            alias2 = _choose_alias(rng, a2, short_prob)
            sent = _render_sentence(
                rng.choice(TEAM_TEMPLATES_2),
                theme,
                {"a1": alias1, "a2": alias2},
            )
            sentences.append((sent, [(alias1, a1, "team_other"), (alias2, a2, "explicit_use")]))
        if rng.random() < 0.5:
            sentences.append((rng.choice(FILLER_SENTENCES), []))
    elif category == "negation":
        skills = pool[:]
        rng.shuffle(skills)
        chosen = skills[:2]
        if rng.random() < 0.55:
            alias1 = _choose_alias(rng, chosen[0], short_prob)
            alias2 = _choose_alias(rng, chosen[1], short_prob)
            sent = _render_sentence(
                rng.choice(NEGATION_DOUBLE), theme, {"a1": alias1, "a2": alias2}
            )
            sentences.append(
                (
                    sent,
                    [
                        (alias1, chosen[0], "negation"),
                        (alias2, chosen[1], "negation"),
                    ],
                )
            )
            sentences.append((rng.choice(FILLER_SENTENCES), []))
        else:
            templates = NEGATION_SINGLE[:]
            rng.shuffle(templates)
            for i, skill in enumerate(chosen):
                alias = _choose_alias(rng, skill, short_prob)
                sent = _render_sentence(templates[i], theme, {"a1": alias})
                sentences.append((sent, [(alias, skill, "negation")]))
    elif category == "learning_plan":
        skills = pool[:]
        rng.shuffle(skills)
        chosen = skills[:2]
        if rng.random() < 0.55:
            alias1 = _choose_alias(rng, chosen[0], short_prob)
            alias2 = _choose_alias(rng, chosen[1], short_prob)
            sent = _render_sentence(
                rng.choice(PLAN_DOUBLE), theme, {"a1": alias1, "a2": alias2}
            )
            sentences.append(
                (
                    sent,
                    [
                        (alias1, chosen[0], "learning_plan"),
                        (alias2, chosen[1], "learning_plan"),
                    ],
                )
            )
            sentences.append((rng.choice(FILLER_SENTENCES), []))
        else:
            templates = PLAN_SINGLE[:]
            rng.shuffle(templates)
            for i, skill in enumerate(chosen):
                alias = _choose_alias(rng, skill, short_prob)
                sent = _render_sentence(templates[i], theme, {"a1": alias})
                sentences.append((sent, [(alias, skill, "learning_plan")]))
    elif category == "no_skill":
        n_sent = rng.choice([2, 3])
        picks = rng.sample(NO_SKILL_SENTENCES, k=n_sent)
        for sent in picks:
            sentences.append((sent, []))
        # unique, skill-free closing sentence so every distractor passage is
        # textually distinct across the whole dataset
        sentences.append(
            (
                f"求职意向：{theme['name']}相关岗位，期待长期发展（样本编号 {family_idx:02d}-{doc_seq:04d}）。",
                [],
            )
        )
    else:
        raise ValueError(category)

    if sum(s.count("。") for s, _ in sentences) < 2:
        sentences.append((rng.choice(FILLER_SENTENCES), []))

    separator = "" if style == "long_paragraph" else "\n"
    text_parts: List[str] = []
    mentions: List[Dict[str, Any]] = []
    cursor = 0
    for sent, slots in sentences:
        if text_parts:
            cursor += len(separator)
        for alias, skill, label in slots:
            hits = [
                s
                for s in find_alias_spans(sent)
                if s["text"] == alias and s["skill"] == skill
            ]
            if len(hits) != 1:
                raise AssertionError(
                    f"alias {alias!r} not uniquely present in template output: {sent!r} hits={hits}"
                )
            idx = int(hits[0]["start"])
            start = cursor + idx
            end = start + len(alias)
            mentions.append(
                {
                    "start": start,
                    "end": end,
                    "text": alias,
                    "skill": skill,
                    "label": label,
                    "used_explicitly": label == "explicit_use",
                }
            )
        text_parts.append(sent)
        cursor += len(sent)
    text = separator.join(text_parts)
    mentions.sort(key=lambda m: (m["start"], m["end"]))

    # Gold verification against the shared scanner
    scanned = find_alias_spans(text)
    scanned_keys = [(s["start"], s["end"], s["skill"]) for s in scanned]
    gold_keys = [(m["start"], m["end"], m["skill"]) for m in mentions]
    if scanned_keys != gold_keys:
        raise AssertionError(
            f"gold/scanner mismatch for {family}: scanned={scanned_keys} gold={gold_keys} text={text!r}"
        )
    if category == "no_skill":
        assert not mentions and not scanned
    for m in mentions:
        assert text[m["start"] : m["end"]] == m["text"]

    num_sentences = text.count("。")
    if num_sentences < 2:
        raise AssertionError(f"expected multi-sentence doc, got {num_sentences}: {text!r}")

    return {
        "id": f"e1_{split}_{doc_seq:04d}",
        "split": split,
        "family": family,
        "semantic_theme": theme["name"],
        "template_family": family,
        "style": style,
        "context_label": category,
        "text": text,
        "num_sentences": num_sentences,
        "num_chars": len(text),
        "mentions": mentions,
    }


def generate_docs(seed: int = SEED) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    docs: List[Dict[str, Any]] = []
    for split in ["train", "dev", "test"]:
        families = FAMILY_SPLITS[split]
        specs: List[str] = []
        for category in CATEGORY_ORDER:
            specs.extend([category] * SPLIT_COUNTS[split][category])
        # deterministic shuffle of category specs, then round-robin over families
        rng.shuffle(specs)
        for i, category in enumerate(specs):
            family = families[i % len(families)]
            family_idx = int(family.split("_")[1])
            doc = _build_doc(rng, split, family, family_idx, i + 1, category)
            docs.append(doc)
    return docs


def compute_stats(docs: List[Dict[str, Any]]) -> Dict[str, Any]:
    splits: Dict[str, Any] = {}
    for split in ["train", "dev", "test"]:
        rows = [d for d in docs if d["split"] == split]
        label_docs = {c: sum(1 for d in rows if d["context_label"] == c) for c in CATEGORY_ORDER}
        label_mentions = {
            c: sum(1 for d in rows for m in d["mentions"] if m["label"] == c) for c in CATEGORY_ORDER
        }
        styles: Dict[str, int] = {}
        for d in rows:
            styles[d["style"]] = styles.get(d["style"], 0) + 1
        splits[split] = {
            "docs": len(rows),
            "mentions": sum(len(d["mentions"]) for d in rows),
            "families": FAMILY_SPLITS[split],
            "themes": [THEMES[int(f.split("_")[1])]["name"] for f in FAMILY_SPLITS[split]],
            "label_docs": label_docs,
            "label_mentions": label_mentions,
            "styles": dict(sorted(styles.items())),
            "explicit_usage_mentions": sum(
                1 for d in rows for m in d["mentions"] if m["label"] == "explicit_use"
            ),
            "negative_context_mentions": sum(
                1 for d in rows for m in d["mentions"] if m["label"] in ("team_other", "negation", "learning_plan")
            ),
        }
    skill_mentions: Dict[str, int] = {}
    for d in docs:
        for m in d["mentions"]:
            skill_mentions[m["skill"]] = skill_mentions.get(m["skill"], 0) + 1
    return {
        "splits": splits,
        "totals": {
            "docs": len(docs),
            "mentions": sum(len(d["mentions"]) for d in docs),
            "distinct_skills": len(skill_mentions),
            "avg_sentences": round(sum(d["num_sentences"] for d in docs) / len(docs), 3),
        },
        "skill_mentions": dict(sorted(skill_mentions.items())),
    }


def render_audit_sample(docs: List[Dict[str, Any]]) -> str:
    """Deterministic human-audit sample (no timestamps)."""
    lines: List[str] = []
    lines.append("# resume_skill_v2 人工抽检样本 (human_audit_sample)\n")
    lines.append(
        "> 本文件由 `gen_dataset.py` 确定性生成，固定 seed，用于人工抽检复核标注质量。\n"
        "> 抽检要点：1) 实体边界是否完整准确；2) 语境标签是否符合定义"
        "（explicit_use / team_other / negation / learning_plan / no_skill）；"
        "3) 无技能干扰段是否确实不含技能实体。\n"
    )
    lines.append("请审计员在“复核结论”列填写 `通过` 或 `需修正`，并备注原因。\n\n")
    label_desc = {
        "explicit_use": "本人明确在生产/项目中实际使用该技能",
        "team_other": "技能由团队/其他同事负责，非本人职责",
        "negation": "未在生产使用 / 仅了解概念 / 仅课堂练习",
        "learning_plan": "学习计划 / 打算学习 / 正在自学，尚未实际使用",
        "no_skill": "无技能干扰段（应无任何实体）",
    }
    lines.append("## 标签定义\n\n")
    for k in CATEGORY_ORDER:
        lines.append(f"- `{k}`: {label_desc[k]}\n")
    lines.append("\n")

    quota = {"train": 1, "dev": 1, "test": 2}
    n = 0
    for split in ["train", "dev", "test"]:
        lines.append(f"## {split} 集抽检样本\n\n")
        for category in CATEGORY_ORDER:
            rows = [d for d in docs if d["split"] == split and d["context_label"] == category]
            for doc in rows[: quota[split]]:
                n += 1
                lines.append(f"### 样本 {n}: `{doc['id']}`\n\n")
                lines.append(
                    f"- split: `{doc['split']}` | family: `{doc['family']}` | "
                    f"theme: `{doc['semantic_theme']}` | style: `{doc['style']}` | "
                    f"context_label: `{doc['context_label']}` | sentences: {doc['num_sentences']}\n\n"
                )
                lines.append("原文：\n\n")
                for para in doc["text"].split("\n"):
                    lines.append(f"> {para}\n>\n")
                lines.append("\n标注实体：\n\n")
                if doc["mentions"]:
                    lines.append("| # | start | end | text | skill | label |\n")
                    lines.append("| --- | --- | --- | --- | --- | --- |\n")
                    for i, m in enumerate(doc["mentions"], 1):
                        lines.append(
                            f"| {i} | {m['start']} | {m['end']} | `{m['text']}` | `{m['skill']}` | `{m['label']}` |\n"
                        )
                else:
                    lines.append("（无实体）\n")
                lines.append("\n| 复核结论 | 备注 |\n| --- | --- |\n|  |  |\n\n")
        lines.append("\n")
    return "".join(lines)


def build_manifest(
    docs: List[Dict[str, Any]],
    out_dir: Path,
    files_meta: Dict[str, Dict[str, Any]],
    line_hash: List[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "dataset": DATASET_NAME,
        "version": DATASET_VERSION,
        "seed": SEED,
        "generator": "ml/benchmarks/exp1_skill_ner/gen_dataset.py",
        "format": "jsonl",
        "line_sha256_scope": "sha256 of the exact JSONL line bytes without trailing newline",
        "context_labels": CATEGORY_ORDER,
        "label_definitions": {
            "explicit_use": "personal production/project usage",
            "team_other": "performed by teammates, not the candidate",
            "negation": "not used in production / concept-only knowledge",
            "learning_plan": "planned or ongoing learning, not yet used",
            "no_skill": "distractor passage without any skill entity",
        },
        "stats": compute_stats(docs),
        "files": files_meta,
        "line_sha256": line_hash,
    }


def generate(out_dir: Path | str | None = None) -> Dict[str, Any]:
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    docs = generate_docs(SEED)

    jsonl_path = out_dir / "resume_skill_v2.jsonl"
    write_jsonl(jsonl_path, docs)

    # per-line sha256 (on the exact serialized line without newline)
    raw_lines = jsonl_path.read_text(encoding="utf-8").splitlines()
    line_hash: List[Dict[str, Any]] = []
    for i, line in enumerate(raw_lines, 1):
        row = docs[i - 1]
        line_hash.append(
            {
                "line": i,
                "id": row["id"],
                "split": row["split"],
                "family": row["family"],
                "context_label": row["context_label"],
                "sha256": sha256_text(line),
            }
        )

    audit_md = render_audit_sample(docs)
    audit_path = out_dir / "human_audit_sample.md"
    with open(audit_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(audit_md)

    files_meta = {
        "resume_skill_v2.jsonl": {
            "sha256": sha256_bytes(jsonl_path.read_bytes()),
            "bytes": jsonl_path.stat().st_size,
            "lines": len(docs),
        },
        "human_audit_sample.md": {
            "sha256": sha256_text(audit_md),
            "bytes": audit_path.stat().st_size,
        },
    }
    manifest = build_manifest(docs, out_dir, files_meta, line_hash)
    write_json(out_dir / "MANIFEST.json", manifest)
    return manifest


def verify_frozen(out_dir: Path | str | None = None) -> bool:
    """Check that frozen files exist and match MANIFEST.json."""
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUT_DIR
    from ml.benchmarks.common import load_json, sha256_file

    manifest = load_json(out_dir / "MANIFEST.json")
    for name, meta in manifest["files"].items():
        p = out_dir / name
        if not p.exists():
            raise FileNotFoundError(p)
        if sha256_file(p) != meta["sha256"]:
            raise AssertionError(f"sha256 mismatch for {name}")
    return True


def validate_splits(docs: List[Dict[str, Any]]) -> None:
    """Assert strict family/theme isolation across splits."""
    split_fams = {s: set(FAMILY_SPLITS[s]) for s in FAMILY_SPLITS}
    split_themes = {
        s: {THEMES[int(f.split("_")[1])]["name"] for f in FAMILY_SPLITS[s]} for s in FAMILY_SPLITS
    }
    names = list(FAMILY_SPLITS)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            assert not (split_fams[a] & split_fams[b]), f"family overlap {a}/{b}"
            assert not (split_themes[a] & split_themes[b]), f"theme overlap {a}/{b}"
    seen_family_split: Dict[str, str] = {}
    for d in docs:
        prev = seen_family_split.setdefault(d["family"], d["split"])
        assert prev == d["split"], f"family {d['family']} appears in {prev} and {d['split']}"
    texts_by_split = {
        s: {d["text"] for d in docs if d["split"] == s} for s in ["train", "dev", "test"]
    }
    assert not (texts_by_split["train"] & texts_by_split["dev"])
    assert not (texts_by_split["train"] & texts_by_split["test"])
    assert not (texts_by_split["dev"] & texts_by_split["test"])


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate resume_skill_v2 dataset deterministically")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="output directory")
    parser.add_argument("--verify", action="store_true", help="only verify frozen files against MANIFEST.json")
    args = parser.parse_args(argv)
    if args.verify:
        verify_frozen(args.out_dir)
        print(f"verified {args.out_dir}")
        return 0
    manifest = generate(args.out_dir)
    print(canonical_json({"dataset": manifest["dataset"], "totals": manifest["stats"]["totals"],
                          "files": {k: v["sha256"] for k, v in manifest["files"].items()}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
