# -*- coding: utf-8 -*-
"""挑战集生成器（lora_compare；PROTOCOL_LORA.md §2 预注册模板的确定性实现）。

- 确定性：random.Random(4242)；模板即标签，构造期记录区间（不做事后正则）。
- 复用只读资产：ml/data/skill_vocab.json（技能边界）、ml.experiments.common（切句/证据）。
- 输出：challenge/challenge_all.jsonl、challenge/splits/{train,dev,test}.json、
  challenge/CHALLENGE_MANIFEST.json（逐行 sha256 + 类别/标签分布 + 冻结时间）。

用法（仓库根目录）：
  python -m ml.lora_compare.make_challenge_set            # 写入 ml/lora_compare/challenge/
  python -m ml.lora_compare.make_challenge_set --outdir X # 供确定性测试
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parents[1]  # ml/
ROOT = ML_ROOT.parent  # 仓库根目录
sys.path.insert(0, str(ROOT))

from ml.data.generate_synthetic import render  # 只读复用父生成器的占位符渲染（构造期记录区间）
from ml.experiments.common import evidence_for_span  # 父 §4 冻结切句，只读复用

SEED = 4242
PH_RE = re.compile(r"\{sk(?:[12]?)\}")
LABELS = ["explicit_use", "explicit_negation", "future_plan", "other", "insufficient_evidence"]

# ---------------------------------------------------------------- 家族定义（预注册模板）

# kind 说明：
#   rotate       —— 单占位符 {sk}，家族内轮换 5 个技能，1 提及
#   rotate_same  —— {sk1}{sk2} 指向同一技能（规范名 surface），2 提及
#   rotate_alias —— {sk1}=规范名 {sk2}=别名（同一技能），2 提及（仅限有别名的技能）
#   fixed_pair   —— 4 个措辞变体，固定技能对（近重复变体留同家族=同分区）
#   noskill      —— 4 个固定文本，无提及
FAMILIES = [
    # C1 团队使用非本人 → other
    dict(id="f-c1-01", cat="C1_team_other", kind="rotate", n=5,
         template="我们后端组用{sk}做服务编排，我负责客户端这块。", labels=["other"]),
    dict(id="f-c1-02", cat="C1_team_other", kind="rotate", n=5,
         template="团队用{sk}搭了日志平台。维护权在另一位同事手里。", labels=["other"]),
    dict(id="f-c1-03", cat="C1_team_other", kind="rotate", n=5,
         template="隔壁小组在做{sk}相关的性能优化，我们没有参与。", labels=["other"]),
    dict(id="f-c1-04", cat="C1_team_other", kind="rotate", n=5,
         template="公司的选型会上定了{sk}，落地不是我负责。", labels=["other"]),
    # C2 带条件的否定
    dict(id="f-c2-01", cat="C2_conditional_negation", kind="rotate", n=5,
         template="生产环境没上过{sk}。但本地跑过它的完整 demo。", labels=["explicit_use"]),
    dict(id="f-c2-02", cat="C2_conditional_negation", kind="rotate", n=5,
         template="除了{sk}，主流方案我都有落过地。", labels=["explicit_negation"]),
    dict(id="f-c2-03", cat="C2_conditional_negation", kind="rotate", n=5,
         template="不是不想用{sk}，是场景不允许。", labels=["explicit_negation"]),
    dict(id="f-c2-04", cat="C2_conditional_negation", kind="rotate", n=5,
         template="{sk}我基本不碰，除非线上出问题要排查。", labels=["explicit_negation"]),
    # C3 学习计划
    dict(id="f-c3-01", cat="C3_plan", kind="rotate", n=5,
         template="争取明年把{sk}认证拿下。", labels=["future_plan"]),
    dict(id="f-c3-02", cat="C3_plan", kind="rotate", n=5,
         template="打算把{sk}正式提上学习日程。", labels=["future_plan"]),
    dict(id="f-c3-03", cat="C3_plan", kind="rotate", n=5,
         template="下个季度的目标是啃完{sk}的官方文档。", labels=["future_plan"]),
    # C4 同一技能多次出现（同技能双提及，双标签）
    dict(id="f-c4-01", cat="C4_same_skill_multi", kind="rotate_same", n=5,
         template="前两年重度使用{sk1}。最近一年基本没碰过{sk2}。",
         labels=["explicit_use", "explicit_negation"]),
    dict(id="f-c4-02", cat="C4_same_skill_multi", kind="rotate_same", n=5,
         template="平时拿{sk1}跑批处理作业。接下来准备深入{sk2}的调优。",
         labels=["explicit_use", "future_plan"]),
    dict(id="f-c4-03", cat="C4_same_skill_multi", kind="rotate_same", n=5,
         template="早年维护过{sk1}集群。现在连{sk2}的命令行都忘光了。",
         labels=["explicit_use", "explicit_negation"]),
    # C5 易混词
    dict(id="f-c5-01", cat="C5_confusable", kind="fixed_pair", n=4,
         pair=("JavaScript", "Java"), pair_labels=["explicit_use", "explicit_use"], variants=[
             "前端用{sk1}，后端服务是{sk2}写的，两边我都有参与。",
             "{sk1}和{sk2}在我们项目里各管一层，我都写过。",
             "技术栈里{sk1}和{sk2}并存，我两头都改过问题。",
             "既维护{sk1}前端，也维护{sk2}接口。",
         ]),
    dict(id="f-c5-02", cat="C5_confusable", kind="fixed_pair", n=4,
         pair=("C#", "C++"), pair_labels=["explicit_use", "explicit_use"], variants=[
             "{sk1}写工具用得多，{sk2}只在大学课上学过一学期。",
             "日常脚本用{sk1}，{sk2}仅停留在课程作业水平。",
             "工具链以{sk1}为主，{sk2}是当年课程里摸过的。",
             "写过几年{sk1}，{sk2}也跟着课程做过小项目。",
         ]),
    dict(id="f-c5-03", cat="C5_confusable", kind="rotate_alias", n=5,
         template="平台早就跑在{sk1}上了。我计划这期把{sk2}的运维接过来。",
         labels=["other", "future_plan"]),
    dict(id="f-c5-04", cat="C5_confusable", kind="fixed_pair", n=4,
         pair=("JavaScript", "TypeScript"), pair_labels=["explicit_use", "explicit_use"], variants=[
             "从{sk1}迁到{sk2}的项目我全程跟过。",
             "老模块是{sk1}，新模块用{sk2}重写，两块我都碰。",
             "参与过{sk1}到{sk2}的整体迁移。",
             "新功能都写{sk2}，历史包袱还在{sk1}，我两边都维护。",
         ]),
    # C6 真正使用
    dict(id="f-c6-01", cat="C6_genuine_use", kind="rotate", n=5,
         template="日常和{sk}打交道。排查过不少线上问题。", labels=["explicit_use"]),
    dict(id="f-c6-02", cat="C6_genuine_use", kind="rotate", n=5,
         template="吃透了{sk}的配置项，还给它提过 PR。", labels=["explicit_use"]),
    dict(id="f-c6-03", cat="C6_genuine_use", kind="rotate", n=5,
         template="拿{sk}撑起了公司内部的数据看板。", labels=["explicit_use"]),
    # C7 无证据
    dict(id="f-c7-01", cat="C7_insufficient", kind="rotate", n=5,
         template="……{sk}……（这一行扫描不完整）", labels=["insufficient_evidence"]),
    dict(id="f-c7-02", cat="C7_insufficient", kind="rotate", n=5,
         template="曾在某项目负责{sk}相关（职责描述缺失）", labels=["insufficient_evidence"]),
    # NS 无技能负例
    dict(id="f-ns-01", cat="NS_noskill", kind="noskill", n=4, variants=[
        "本季度 OKR 是完成三次跨部门分享。",
        "季度目标是做完三次内部分享。",
        "这季度的重点是三场跨部门宣讲。",
        "本季 OKR：完成三场部门间交流。",
    ]),
    dict(id="f-ns-02", cat="NS_noskill", kind="noskill", n=4, variants=[
        "住得离公司近，通勤一刻钟。",
        "公司在步行范围内，租房很省心。",
        "从家到公司骑车十分钟。",
        "通勤时间短，把省下的时间用来背单词。",
    ]),
    dict(id="f-ns-03", cat="NS_noskill", kind="noskill", n=4, variants=[
        "爱好是收集旧键盘。",
        "周末喜欢逛旧货市场淘键盘。",
        "收藏了几十把机械键盘。",
        "业余在键盘社群里当版主。",
    ]),
    dict(id="f-ns-04", cat="NS_noskill", kind="noskill", n=4, variants=[
        "这段空窗期在准备行业面试。",
        "离职后的几个月在系统刷题。",
        "空窗期主要在补算法基础。",
        "间隔期在准备英语面试题。",
    ]),
]

CATEGORIES = ["C1_team_other", "C2_conditional_negation", "C3_plan", "C4_same_skill_multi",
              "C5_confusable", "C6_genuine_use", "C7_insufficient", "NS_noskill"]


def _norm(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def build_docs() -> list[dict]:
    """按预注册模板生成全部文档（family 顺序、家族内轮换顺序均确定）。"""
    rng = random.Random(SEED)
    vocab = json.loads((ML_ROOT / "data" / "skill_vocab.json").read_text(encoding="utf-8"))
    skills = [s["name"] for s in vocab["skills"]]
    alias_skills = [s for s in vocab["skills"] if s["aliases"]]

    def rotated_skills(pool: list, k: int, exclude: set | None = None) -> list:
        exclude = exclude or set()
        pool_local = [x for x in pool if x not in exclude]
        order = pool_local[:]
        rng.shuffle(order)
        return order[:k]

    docs: list[dict] = []
    used_norm: set[str] = set()

    # 实际实现：收集 (text, spans) —— render 构造期即返回区间
    built: list[dict] = []

    def push(family: str, cat: str, text: str, spans: list[tuple[int, int, str]], labels: list[str]) -> None:
        key = _norm(text)
        if key in used_norm:
            raise AssertionError(f"文本重复：{family} {text!r}")
        used_norm.add(key)
        mentions = []
        for (cs, ce, canon), label in zip(spans, labels):
            mentions.append({
                "skill": canon, "start": cs, "end": ce, "label": label,
                "evidence_sentence": evidence_for_span(text, cs, ce),
            })
        built.append({"family": family, "cat": cat, "text": text, "mentions": mentions})

    used_skills_global: set[str] = set()

    for fam in FAMILIES:
        kind = fam["kind"]
        if kind == "rotate":
            picks = rotated_skills(skills, fam["n"])
            used_skills_global.update(picks)
            for sk in picks:
                text, spans = render(fam["template"], [(sk, sk)])
                push(fam["id"], fam["cat"], text, spans, fam["labels"])
        elif kind == "rotate_same":
            for sk in rotated_skills(skills, fam["n"]):
                text, spans = render(fam["template"], [(sk, sk), (sk, sk)])
                push(fam["id"], fam["cat"], text, spans, fam["labels"])
        elif kind == "rotate_alias":
            picks = rotated_skills([s["name"] for s in alias_skills], fam["n"])
            used_skills_global.update(picks)
            by_name = {s["name"]: s for s in alias_skills}
            for sk in picks:
                alias = by_name[sk]["aliases"][0]
                text, spans = render(fam["template"], [(sk, sk), (sk, alias)])
                push(fam["id"], fam["cat"], text, spans, fam["labels"])
        elif kind == "fixed_pair":
            a, b = fam["pair"]
            for template in fam["variants"]:
                text, spans = render(template, [(a, a), (b, b)])
                push(fam["id"], fam["cat"], text, spans, fam["pair_labels"])
        elif kind == "noskill":
            for t in fam["variants"]:
                push(fam["id"], fam["cat"], t, [], [])
        else:
            raise AssertionError(f"未知 kind: {kind}")

    return built


# ---------------------------------------------------------------- 词表覆盖审计（父口径）

def surface_occurrences(text: str, surface: str) -> list[tuple[int, int]]:
    chars, origin = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKC", ch).casefold():
            chars.append(c)
            origin.append(i)
    snorm = "".join(unicodedata.normalize("NFKC", c).casefold() for c in surface)
    out = []
    st = "".join(chars).find(snorm)
    norm = "".join(chars)
    while st != -1:
        out.append((origin[st], origin[st + len(snorm) - 1] + 1))
        st = norm.find(snorm, st + 1)
    return out


def audit_vocab_coverage(docs: list[dict]) -> None:
    vocab = json.loads((ML_ROOT / "data" / "skill_vocab.json").read_text(encoding="utf-8"))
    surfaces = []
    for s in vocab["skills"]:
        surfaces.append(s["name"])
        surfaces.extend(s["aliases"])
    for d in docs:
        spans = [(m["start"], m["end"]) for m in d["mentions"]]
        for surf in surfaces:
            for os_, oe_ in surface_occurrences(d["text"], surf):
                if not any(ms <= os_ and oe_ <= me for ms, me in spans):
                    raise AssertionError(
                        f"词表 surface {surf!r} 出现在 {d['family']} 非金标位置：{d['text']!r}"
                    )


# ---------------------------------------------------------------- 切分（预注册 §2.2）

def split_families(docs: list[dict]) -> dict[str, list[str]]:
    fam_cat: dict[str, str] = {}
    fam_mentions: dict[str, list[str]] = {}
    for d in docs:
        fam_cat[d["family"]] = d["cat"]
        fam_mentions.setdefault(d["family"], []).extend(m["label"] for m in d["mentions"])

    by_cat: dict[str, list[str]] = {c: [] for c in CATEGORIES}
    for fam, cat in fam_cat.items():
        by_cat[cat].append(fam)

    assignment: dict[str, str] = {}
    for cat in CATEGORIES:
        fams = sorted(by_cat[cat], key=lambda f: hashlib.sha256(f.encode("utf-8")).hexdigest())
        n = len(fams)
        n_test = max(1, round(0.25 * n))
        n_dev = 1 if n >= 3 else 0
        for f in fams[:n_test]:
            assignment[f] = "test"
        for f in fams[n_test : n_test + n_dev]:
            assignment[f] = "dev"
        for f in fams[n_test + n_dev :]:
            assignment[f] = "train"

    # 生成期覆盖约束（预注册 §2.2）：测试集任一标签 < 3 条提及时，替换 C2/C4 测试家族
    def test_label_counts() -> dict[str, int]:
        counts = {k: 0 for k in LABELS}
        for fam, sp in assignment.items():
            if sp == "test":
                for lab in fam_mentions[fam]:
                    counts[lab] += 1
        return counts

    counts = test_label_counts()
    if any(counts[k] < 3 for k in LABELS):
        for cat in ("C2_conditional_negation", "C4_same_skill_multi"):
            fams = sorted(by_cat[cat], key=lambda f: hashlib.sha256(f.encode("utf-8")).hexdigest())
            for f in fams:
                if "explicit_negation" in fam_mentions[f]:
                    for g in [g for g, sp in assignment.items() if sp == "test" and fam_cat[g] == cat]:
                        assignment[g] = "train"
                    assignment[f] = "test"
                    break
        counts = test_label_counts()
        if any(counts[k] < 3 for k in LABELS):
            raise AssertionError(f"覆盖约束仍不满足：{counts}")
    return assignment


# ---------------------------------------------------------------- 主流程

def run(outdir: Path) -> dict:
    docs = build_docs()
    audit_vocab_coverage(docs)
    assignment = split_families(docs)

    # 校验：同家族同分区；文本唯一
    for d in docs:
        d["split"] = assignment[d["family"]]
    fam_splits: dict[str, set[str]] = {}
    for d in docs:
        fam_splits.setdefault(d["family"], set()).add(d["split"])
    assert all(len(v) == 1 for v in fam_splits.values())

    # 赋 id（家族顺序 + 家族内顺序）
    docs.sort(key=lambda d: (d["family"],))
    for i, d in enumerate(docs):
        d["id"] = f"ch-{i+1:04d}"

    out = outdir / "challenge"
    (out / "splits").mkdir(parents=True, exist_ok=True)
    rows = []
    for d in sorted(docs, key=lambda x: x["id"]):
        rows.append({
            "id": d["id"], "family": d["family"], "category": d["cat"],
            "split": d["split"], "source": "synthetic_challenge",
            "label_provenance": "template_auto",
            "text": d["text"], "mentions": d["mentions"],
        })
    with open(out / "challenge_all.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    for split in ("train", "dev", "test"):
        ids = [r["id"] for r in rows if r["split"] == split]
        with open(out / "splits" / f"{split}.json", "w", encoding="utf-8", newline="\n") as f:
            json.dump({"split": split, "n": len(ids), "ids": ids}, f, ensure_ascii=False, indent=2)

    line_sha = {}
    with open(out / "challenge_all.jsonl", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            line_sha[r["id"]] = hashlib.sha256(line.strip().encode("utf-8")).hexdigest()

    def dist(split):
        sub = [r for r in rows if r["split"] == split]
        cats, labs = {}, {k: 0 for k in LABELS}
        for r in sub:
            cats[r["category"]] = cats.get(r["category"], 0) + 1
            for m in r["mentions"]:
                labs[m["label"]] += 1
        return {"n_docs": len(sub), "categories": cats, "labels": labs}

    manifest = {
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "generator_seed": SEED,
        "protocol": "ml/lora_compare/PROTOCOL_LORA.md v1.0",
        "n_docs": len(rows),
        "line_sha256": line_sha,
        "distribution": {s: dist(s) for s in ("train", "dev", "test")},
    }
    with open(out / "CHALLENGE_MANIFEST.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    return {
        "n_docs": len(rows),
        "n_mentions": sum(len(r["mentions"]) for r in rows),
        "splits": {s: dist(s)["n_docs"] for s in ("train", "dev", "test")},
        "test_labels": dist("test")["labels"],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=None)
    args = ap.parse_args()
    outdir = Path(args.outdir) if args.outdir else Path(__file__).resolve().parent
    result = run(outdir)
    print("[challenge]", json.dumps(result, ensure_ascii=False))
    print("[challenge] outdir:", outdir / "challenge")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
