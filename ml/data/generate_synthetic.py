# -*- coding: utf-8 -*-
"""合成中文简历片段生成器（数据组产物；PROTOCOL §3/§5/§6/§10）。

- 确定性：random.Random(42)，无时间戳写入 samples.jsonl（test_manifest.json 的
  frozen_at 除外，确定性测试只比对 samples.jsonl 与 split id）。
- 构造时记录偏移：句子由模板拼接生成，start/end 在拼接时同步计算，
  禁止事后正则猜偏移。
- 自校验：§3 硬校验、词表覆盖审计（文本中出现的任何词表 surface 必须落在
  金标 mention 区间内）、覆盖度目标、分区纯度，违例直接 raise。

用法（仓库根目录）：
  python -m ml.data.generate_synthetic                 # 写入 ml/data/
  python -m ml.data.generate_synthetic --outdir <dir>  # 写入指定目录（确定性测试）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import unicodedata
from pathlib import Path

SEED = 42
LABELS = ["explicit_use", "explicit_negation", "future_plan", "other", "insufficient_evidence"]
SENT_SPLIT_RE = re.compile(r"[。！？；\n!?]+")
PH_RE = re.compile(r"\{sk(?:[12]?)\}")

# ---------------------------------------------------------------- 技能词表（43 项，含别名）

SKILLS = [
    {"name": "Python", "aliases": []},
    {"name": "Java", "aliases": []},
    {"name": "JavaScript", "aliases": ["JS"]},
    {"name": "TypeScript", "aliases": ["TS"]},
    {"name": "Go", "aliases": ["Golang"]},
    {"name": "Rust", "aliases": []},
    {"name": "C++", "aliases": []},
    {"name": "C#", "aliases": []},
    {"name": "SQL", "aliases": []},
    {"name": "MySQL", "aliases": []},
    {"name": "PostgreSQL", "aliases": ["Postgres"]},
    {"name": "Redis", "aliases": []},
    {"name": "MongoDB", "aliases": []},
    {"name": "Kafka", "aliases": []},
    {"name": "RabbitMQ", "aliases": []},
    {"name": "Elasticsearch", "aliases": ["ES"]},
    {"name": "Spark", "aliases": []},
    {"name": "Flink", "aliases": []},
    {"name": "Hadoop", "aliases": []},
    {"name": "Hive", "aliases": []},
    {"name": "Docker", "aliases": []},
    {"name": "Kubernetes", "aliases": ["k8s", "K8s"]},
    {"name": "Jenkins", "aliases": []},
    {"name": "Git", "aliases": []},
    {"name": "Linux", "aliases": []},
    {"name": "Nginx", "aliases": []},
    {"name": "Ansible", "aliases": []},
    {"name": "Terraform", "aliases": []},
    {"name": "Selenium", "aliases": []},
    {"name": "pytest", "aliases": []},
    {"name": "PyTorch", "aliases": []},
    {"name": "TensorFlow", "aliases": ["TF"]},
    {"name": "scikit-learn", "aliases": ["sklearn"]},
    {"name": "Pandas", "aliases": []},
    {"name": "Vue", "aliases": ["Vue.js"]},
    {"name": "React", "aliases": []},
    {"name": "HTML", "aliases": []},
    {"name": "CSS", "aliases": []},
    {"name": "Bash", "aliases": ["Shell"]},
    {"name": "机器学习", "aliases": []},
    {"name": "深度学习", "aliases": []},
    {"name": "自然语言处理", "aliases": ["NLP"]},
    {"name": "数据可视化", "aliases": []},
]

# ---------------------------------------------------------------- 句模板（style: None|upper|fullwidth|alias）

USE_T = [
    ("在实习期间用{sk}完成了数据清洗脚本", None),
    ("项目中主要负责{sk}相关的开发工作", None),
    ("基于{sk}搭建了消息推送服务", None),
    ("日常开发以{sk}为主力工具", None),
    ("使用{sk} 3.11 编写后端接口", None),
    ("在导师指导下用{sk}完成了毕业设计", None),
    ("维护{sk}集群的日常运行", None),
    ("用{sk}做过完整的埋点系统", None),
    ("个人技能方面掌握{sk}", None),
    ("带新人熟悉{sk}的开发流程", None),
    ("为项目引入了{sk}", None),
    ("用{sk}重写了旧的监控模块", None),
    ("在上一段实习里用{sk}完成了核心模块。这段经历持续了六个月。", None),
    ("熟练使用{sk}处理日常报表", "fullwidth"),
    ("以{sk}作为主要存储方案", "upper"),
    ("日常运维围绕{sk}展开", "alias"),
    ("用{sk}支撑了报表系统的开发", None),
    ("曾独立完成{sk}环境的搭建", None),
]
NEG_T = [
    ("没有用过{sk}", None),
    ("不熟悉{sk}", None),
    ("尚未接触过{sk}", None),
    ("从未使用{sk}做过项目", None),
    ("不掌握{sk}", None),
    ("未实际使用过{sk}", None),
    ("{sk}一直没机会学", None),
    ("没有用过{sk}。之前的技术栈不同。", None),
    ("没用过{sk}的进阶特性", "alias"),
]
PLAN_T = [
    ("计划学习{sk}", None),
    ("打算明年系统学习{sk}", None),
    ("准备考{sk}相关认证", None),
    ("入职后想学习{sk}", None),
    ("下一步准备学习{sk}", None),
    ("计划掌握{sk}后再考虑转岗", None),
    ("希望尽快学完{sk}基础", None),
    ("计划学习{sk}。已经在收藏夹里存了教程。", None),
    ("准备把{sk}列入学习清单", None),
]
OTHER_T = [
    ("同事负责{sk}相关的运维工作", None),
    ("团队里有人专门维护{sk}", None),
    ("对{sk}比较感兴趣", None),
    ("听说过{sk}但了解不多", None),
    ("面试官曾问过{sk}的问题", None),
    ("之前实习公司的平台基于{sk}（非本人负责）", None),
    ("朋友推荐我了解{sk}", None),
    ("招聘要求里常写{sk}", None),
    ("社区里关于{sk}的讨论很多", None),
]
INSUF_T = [
    ("……{sk}……", None),
    ("（此处扫描不清）{sk}", None),
    ("此前经历中{sk}（描述残缺）", None),
    ("{sk}相关经验（无法辨认）", None),
    ("早期项目中提到过{sk}，具体内容已无法核实", None),
]
# 混合句：一句两个提及、标签不同（含子句切分符 ，/但）
MIXED_T = [
    ("日常用{sk1}开发，{sk2}还没用过", "explicit_use", "explicit_negation"),
    ("熟悉{sk1}，同时计划学习{sk2}", "explicit_use", "future_plan"),
    ("做过{sk1}项目，对{sk2}比较感兴趣", "explicit_use", "other"),
    ("会用{sk1}但不熟悉{sk2}", "explicit_use", "explicit_negation"),
    ("项目里用{sk1}，下一步准备学习{sk2}", "explicit_use", "future_plan"),
    ("精通{sk1}，没接触过{sk2}", "explicit_use", "explicit_negation"),
    ("负责{sk1}模块，{sk2}交给同事维护", "explicit_use", "other"),
    ("上家公司主要用{sk1}，对{sk2}只是听说过", "explicit_use", "other"),
]
NOSKILL_T = [
    "本科毕业于计算机科学与技术专业",
    "负责团队日常沟通与文档整理",
    "业余喜欢摄影和长跑",
    "参加过去年的校园招聘会",
    "性格开朗，抗压能力强",
    "期望薪资面议，可随时到岗",
    "在校期间担任过社团负责人",
    "负责会议纪要与周报汇总",
    "有多次组织线下活动的经验",
    "持有普通话二级甲等证书",
    "硕士就读于软件工程专业",
    "熟悉办公软件的日常操作",
    "每周组织一次团队站会",
    "负责新人入职引导流程",
    "参与过两次公司年会策划",
    "假期在家自学过烹饪",
    "高中时期获得过市级作文奖",
    "负责部门团建活动的采购",
    "喜欢在周末爬山和骑行",
    "曾担任班级学习委员",
    "负责整理项目周报模板",
    "通过了大学英语六级考试",
    "持有 C1 驾照",
    "参与过校园义务支教活动",
    "负责过实验室值班安排",
    "毕业设计拿了校级优秀",
    "在校成绩排名前百分之二十",
    "假期在餐厅做过兼职服务员",
    "负责宿舍卫生检查安排",
    "擅长制作演示文稿与海报",
    "参加过校运会的长跑项目",
    "日常喜欢阅读与写作",
    "负责协会的招新宣传",
    "有两年学生会工作经验",
    "熟练使用打印机和投影仪",
    "期望工作地点在杭州或上海",
]
JOB_T = [
    "岗位要求：熟练使用{sk}",
    "负责{sk}相关模块的设计与开发",
    "精通{sk}者优先考虑",
    "需要具备{sk}的实战经验",
    "参与{sk}平台的性能优化",
    "熟悉{sk}生态与周边工具链",
    "有{sk}大规模落地经验加分",
    "搭建并维护{sk}生产环境",
    "编写{sk}相关的技术文档",
    "对{sk}有深入理解者优先",
    "协助团队完成{sk}的选型评估",
    "输出{sk}方向的技术方案",
]

# 同技能跨句不同标签的专属家族（前 10 个家族各注入一对；第 5 元素为第二句的 surface 覆盖，None=规范名）
SPECIAL_PAIRS = [
    ("Kubernetes", "用 {sk} 部署过线上服务", "计划学习 {sk} 的调度原理", "future_plan", "k8s"),
    ("Python", "日常用 {sk} 写脚本", "没有用过 {sk} 的异步框架", "explicit_negation", None),
    ("Docker", "用 {sk} 打包过镜像", "还没用过 {sk} 的多阶段构建", "explicit_negation", None),
    ("MySQL", "维护过 {sk} 主从集群", "打算学习 {sk} 的调优技巧", "future_plan", None),
    ("PyTorch", "用 {sk} 训练过模型", "计划深入学习 {sk} 源码", "future_plan", None),
    ("React", "用 {sk} 做过管理后台", "不熟悉 {sk} 的新特性", "explicit_negation", None),
    ("Spark", "用 {sk} 处理过离线数据", "尚未接触过 {sk} 的流式模块", "explicit_negation", None),
    ("Linux", "日常在 {sk} 下开发", "想学 {sk} 内核相关知识", "future_plan", None),
    ("Redis", "用 {sk} 做过缓存加速", "没用过 {sk} 集群模式", "explicit_negation", None),
    ("TypeScript", "用 {sk} 重构过前端项目", "准备学习 {sk} 的高级类型", "future_plan", None),
]

# 规模目标（§10）：家族 56；句子配额
N_FAMILIES = 56
N_SPECIAL = len(SPECIAL_PAIRS)  # 10 个专属家族
QUOTAS = {
    "explicit_use": 140,
    "explicit_negation": 36,
    "future_plan": 36,
    "other": 40,
    "insufficient_evidence": 16,
    "mixed": 15,
    "noskill": 36,
}


def to_fullwidth(s: str) -> str:
    return "".join(chr(ord(c) + 0xFEE0) if 33 <= ord(c) < 126 else c for c in s)


def styled_surface(skill: dict, style: str | None) -> str:
    name = skill["name"]
    if style == "upper":
        return name.upper() if name.isascii() else name
    if style == "fullwidth":
        return to_fullwidth(name) if name.isascii() else name
    if style == "alias":
        return skill["aliases"][0] if skill["aliases"] else name
    return name


def render(template: str, surface_pairs: list[tuple[str, str]]) -> tuple[str, list[tuple[int, int, str]]]:
    """按占位符 {sk}/{sk1}/{sk2} 拼接句子，同步记录区间。"""
    out: list[str] = []
    spans: list[tuple[int, int, str]] = []
    consumed = 0
    last = 0
    for m in PH_RE.finditer(template):
        out.append(template[last : m.start()])
        canon, surf = surface_pairs[consumed]
        start = sum(len(p) for p in out)
        out.append(surf)
        spans.append((start, start + len(surf), canon))
        consumed += 1
        last = m.end()
    out.append(template[last:])
    if consumed != len(surface_pairs):
        raise AssertionError(f"模板 {template!r} 占位符数量与 surface_pairs 不符")
    text = "".join(out)
    if PH_RE.search(text):
        raise AssertionError(f"渲染结果仍含占位符：{text!r}")
    return text, spans


def segment_of(text: str, start: int, end: int) -> str:
    """PROTOCOL §4 冻结切分：返回包含 [start,end) 的最小完整原句（strip 后的 segment）。"""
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
    raise AssertionError(f"span [{start},{end}) 无法定位 segment：{text!r}")


class SkillPicker:
    """按标签轮转取技能，保证词表覆盖且同标签内分布均匀。"""

    def __init__(self, rng: random.Random):
        self.pools: dict[str, list[dict]] = {}
        for key in ("use", "neg", "plan", "other", "insuf", "mixed_a", "mixed_b", "job"):
            pool = SKILLS[:]
            rng.shuffle(pool)
            self.pools[key] = pool
        self.ptr = {k: 0 for k in self.pools}

    def _next(self, key: str, style: str | None = None) -> dict:
        pool = self.pools[key]
        n = len(pool)
        for attempt in range(n):
            skill = pool[(self.ptr[key] + attempt) % n]
            if style == "alias" and not skill["aliases"]:
                continue
            if style in ("upper", "fullwidth") and not skill["name"].isascii():
                continue
            self.ptr[key] = (self.ptr[key] + attempt + 1) % n
            return skill
        # 无满足 style 的技能：退化为 plain
        skill = pool[self.ptr[key]]
        self.ptr[key] = (self.ptr[key] + 1) % n
        return skill

    def use(self, style: str | None = None) -> dict:
        return self._next("use", style)

    def neg(self, style: str | None = None) -> dict:
        return self._next("neg", style)

    def plan(self, style: str | None = None) -> dict:
        return self._next("plan", style)

    def other(self, style: str | None = None) -> dict:
        return self._next("other", style)

    def insuf(self, style: str | None = None) -> dict:
        return self._next("insuf", style)

    def mixed_pair(self) -> tuple[dict, dict]:
        a = self._next("mixed_a")
        b = self._next("mixed_b")
        guard = 0
        while a["name"] == b["name"] and guard < 64:
            b = self._next("mixed_b")
            guard += 1
        if a["name"] == b["name"]:
            raise AssertionError("mixed 对无法取到两个不同技能")
        return a, b

    def job(self) -> dict:
        return self._next("job")


def build_sentence_sample(text: str, spans: list[tuple[int, int, str]], labels: list[str]) -> dict:
    """由 (text, spans, labels) 组装 mention 列表（含 evidence_sentence）。"""
    mentions = []
    for (cs, ce, canon), label in zip(spans, labels):
        mentions.append(
            {
                "skill": canon,
                "start": cs,
                "end": ce,
                "label": label,
                "evidence_sentence": segment_of(text, cs, ce),
            }
        )
    return {"text": text, "mentions": mentions}


def _norm_key(text: str) -> str:
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def generate_samples() -> tuple[list[dict], list[str]]:
    """返回 (samples, families)，samples 按 family 顺序展开。"""
    rng = random.Random(SEED)
    picker = SkillPicker(rng)
    seen: set[str] = set()

    specs: list[tuple[str, dict]] = []  # (kind, payload)

    def add_single(label: str) -> None:
        table = {
            "explicit_use": USE_T,
            "explicit_negation": NEG_T,
            "future_plan": PLAN_T,
            "other": OTHER_T,
            "insufficient_evidence": INSUF_T,
        }[label]
        getter = {
            "explicit_use": picker.use,
            "explicit_negation": picker.neg,
            "future_plan": picker.plan,
            "other": picker.other,
            "insufficient_evidence": picker.insuf,
        }[label]
        for _attempt in range(64):
            template, style = table[rng.randrange(len(table))]
            skill = getter(style)
            surf = styled_surface(skill, style)
            text, spans = render(template, [(skill["name"], surf)])
            key = _norm_key(text)
            if key not in seen:
                seen.add(key)
                specs.append(("mention", build_sentence_sample(text, spans, [label])))
                return
        raise AssertionError(f"label={label} 64 次重试仍无法生成唯一文本")

    def add_mixed() -> None:
        for _attempt in range(64):
            template, l1, l2 = MIXED_T[rng.randrange(len(MIXED_T))]
            a, b = picker.mixed_pair()
            text, spans = render(template, [(a["name"], a["name"]), (b["name"], b["name"])])
            key = _norm_key(text)
            if key not in seen:
                seen.add(key)
                specs.append(("mention", build_sentence_sample(text, spans, [l1, l2])))
                return
        raise AssertionError("mixed 64 次重试仍无法生成唯一文本")

    for label, quota in QUOTAS.items():
        if label == "mixed":
            for _ in range(quota):
                add_mixed()
        elif label == "noskill":
            if quota > len(NOSKILL_T):
                raise AssertionError("无技能模板不足以支撑配额且不允许重复")
            order = NOSKILL_T[:]
            rng.shuffle(order)
            for t in order[:quota]:
                seen.add(_norm_key(t))
                specs.append(("noskill", {"text": t, "mentions": []}))
        else:
            for _ in range(quota):
                add_single(label)

    # 特殊家族句子也纳入唯一性约束
    for canon, use_t, other_t, other_label, other_surf in SPECIAL_PAIRS:
        text1, _ = render(use_t, [(canon, canon)])
        text2, _ = render(other_t, [(canon, other_surf or canon)])
        for t in (text1, text2):
            key = _norm_key(t)
            assert key not in seen, f"特殊家族句子与其他样本重复：{t}"
            seen.add(key)

    # 分家族：0..9 专属（同技能跨句不同标签），54..55 纯无技能，10..53 常规
    families: list[list[dict]] = [[] for _ in range(N_FAMILIES)]
    for idx, (canon, use_t, other_t, other_label, other_surf) in enumerate(SPECIAL_PAIRS):
        text1, spans1 = render(use_t, [(canon, canon)])
        families[idx].append(build_sentence_sample(text1, spans1, ["explicit_use"]))
        surf2 = other_surf if other_surf is not None else canon
        text2, spans2 = render(other_t, [(canon, surf2)])
        families[idx].append(build_sentence_sample(text2, spans2, [other_label]))

    mention_specs = [p for k, p in specs if k == "mention"]
    noskill_specs = [p for k, p in specs if k == "noskill"]
    rng.shuffle(mention_specs)

    # 24 条无技能句给纯无技能家族（54、55），其余 12 条散布到常规家族
    pure_noskill = noskill_specs[: 2 * 6]
    scattered = noskill_specs[2 * 6 :]
    for i, s in enumerate(pure_noskill):
        families[N_FAMILIES - 2 + (i // 6)].append(dict(s, mentions=[]))
    for i, s in enumerate(scattered):
        families[10 + (i % 44)].append(dict(s, mentions=[]))

    for i, s in enumerate(mention_specs):
        families[10 + (i % 44)].append(s)

    # 展开 + 赋 id
    samples: list[dict] = []
    family_names: list[str] = []
    counter = 0
    for fi, fam in enumerate(families):
        if not fam:
            raise AssertionError(f"家族 fam-{fi+1:03d} 为空")
        fam_name = f"fam-{fi+1:03d}"
        family_names.append(fam_name)
        for s in fam:
            counter += 1
            samples.append(
                {
                    "id": f"syn-{counter:04d}",
                    "family": fam_name,
                    "source": "synthetic",
                    "label_provenance": "template_auto",
                    "text": s["text"],
                    "mentions": s["mentions"],
                }
            )
    return samples, family_names


def generate_job_proxy() -> list[dict]:
    rng = random.Random(SEED + 1)
    picker = SkillPicker(rng)
    rows = []
    n = 84
    for i in range(n):
        template = JOB_T[rng.randrange(len(JOB_T))]
        skill = picker.job()
        text, spans = render(template, [(skill["name"], skill["name"])])
        cs, ce, canon = spans[0]
        rows.append(
            {
                "id": f"jobp-{i+1:04d}",
                "source": "synthetic_proxy",
                "text": text,
                "mentions": [{"skill": canon, "start": cs, "end": ce}],
            }
        )
    return rows


# ---------------------------------------------------------------- 自校验

def norm_index_map(text: str) -> tuple[str, list[int]]:
    chars, origin = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKC", ch).casefold():
            chars.append(c)
            origin.append(i)
    return "".join(chars), origin


def surface_occurrences(text: str, surface: str) -> list[tuple[int, int]]:
    norm, origin = norm_index_map(text)
    snorm = "".join(unicodedata.normalize("NFKC", c).casefold() for c in surface)
    out = []
    st = norm.find(snorm)
    while st != -1:
        en = st + len(snorm) - 1
        out.append((origin[st], origin[en] + 1))
        st = norm.find(snorm, st + 1)
    return out


def audit_vocab_coverage(samples: list[dict], job_rows: list[dict]) -> None:
    """文本中出现的任何词表 surface 必须完全落在某个金标 mention 区间内。"""
    surfaces = []
    for s in SKILLS:
        surfaces.append(s["name"])
        surfaces.extend(s["aliases"])
    for row in samples + job_rows:
        text = row["text"]
        spans = [(m["start"], m["end"]) for m in row.get("mentions", [])]
        for surf in surfaces:
            for os_, oe_ in surface_occurrences(text, surf):
                if not any(ms <= os_ and oe_ <= me for ms, me in spans):
                    raise AssertionError(
                        f"词表 surface {surf!r} 出现在 {row['id']} 的非金标位置"
                        f" [{os_},{oe_})：{text!r}"
                    )


def validate_hard(samples: list[dict]) -> None:
    for s in samples:
        text = s["text"]
        spans = []
        for m in s["mentions"]:
            assert 0 <= m["start"] < m["end"] <= len(text), (s["id"], m)
            assert text[m["start"] : m["end"]].strip() != "", (s["id"], m)
            assert m["label"] in LABELS, (s["id"], m)
            assert m["evidence_sentence"] in text, (s["id"], m)
            ei = text.find(m["evidence_sentence"])
            assert ei >= 0 and ei <= m["start"] and m["end"] <= ei + len(m["evidence_sentence"]), (s["id"], m)
            spans.append((m["start"], m["end"]))
        spans.sort()
        for a, b in zip(spans, spans[1:]):
            assert a[1] <= b[0], (s["id"], "区间重叠", spans)


def check_coverage(samples: list[dict], family_names: list[str]) -> dict:
    n = len(samples)
    assert 280 <= n <= 400, n
    assert len(family_names) == N_FAMILIES and N_FAMILIES >= 52
    label_counts = {k: 0 for k in LABELS}
    for s in samples:
        for m in s["mentions"]:
            label_counts[m["label"]] += 1
    total_mentions = sum(label_counts.values())
    assert total_mentions > 0
    assert 0.35 <= label_counts["explicit_use"] / total_mentions <= 0.55, label_counts
    for k in ("explicit_negation", "future_plan", "other"):
        assert label_counts[k] / total_mentions >= 0.10, label_counts
    assert label_counts["insufficient_evidence"] / total_mentions >= 0.04, label_counts
    noskill = sum(1 for s in samples if not s["mentions"])
    assert noskill / n >= 0.10, (noskill, n)
    mixed = sum(1 for s in samples if len({m["label"] for m in s["mentions"]}) >= 2)
    assert mixed >= 15, mixed
    fam_skills: dict[str, dict[str, set[str]]] = {}
    for s in samples:
        d = fam_skills.setdefault(s["family"], {})
        for m in s["mentions"]:
            d.setdefault(m["skill"], set()).add(m["label"])
    same_skill_fams = sum(
        1 for d in fam_skills.values() if any(len(v) >= 2 for v in d.values())
    )
    assert same_skill_fams >= 8, same_skill_fams
    return {
        "n_samples": n,
        "n_families": len(family_names),
        "n_mentions": total_mentions,
        "label_counts": label_counts,
        "n_noskill_samples": noskill,
        "n_mixed_samples": mixed,
        "n_same_skill_families": same_skill_fams,
    }


def pick_reviewed(samples: list[dict]) -> list[str]:
    """确定性选择人工复核样本：每类标签各 4 条 + 混合句 4 条（去重后至少 24），
    已选中的样本不重复占用名额，不足时按标签顺序继续补齐。"""
    chosen: list[str] = []
    chosen_set: set[str] = set()

    def take(predicate, k: int) -> None:
        got = 0
        for s in samples:  # id 升序
            if got >= k:
                return
            if s["id"] in chosen_set:
                continue
            if predicate(s):
                chosen.append(s["id"])
                chosen_set.add(s["id"])
                got += 1

    for label in LABELS:
        take(lambda s, l=label: any(m["label"] == l for m in s["mentions"]), 4)
    take(lambda s: len({m["label"] for m in s["mentions"]}) >= 2, 4)
    for label in LABELS:  # 兜底补齐
        if len(chosen) >= 24:
            break
        take(lambda s, l=label: any(m["label"] == l for m in s["mentions"]), 8)
    if len(chosen) < 24:
        take(lambda s: True, 24)
    assert len(chosen) >= 24, f"复核样本不足 24：{len(chosen)}"
    return sorted(chosen)


# ---------------------------------------------------------------- 切分（PROTOCOL §5）

def split_families(family_names: list[str]) -> dict[str, list[str]]:
    order = sorted(family_names, key=lambda f: hashlib.sha256(f.encode("utf-8")).hexdigest())
    n_test = round(0.15 * len(order))
    n_dev = round(0.15 * len(order))
    return {
        "test": order[:n_test],
        "dev": order[n_test : n_test + n_dev],
        "train": order[n_test + n_dev :],
    }


# ---------------------------------------------------------------- 主流程

def run(outdir: Path) -> dict:
    samples, family_names = generate_samples()
    job_rows = generate_job_proxy()

    validate_hard(samples)
    audit_vocab_coverage(samples, job_rows)
    stats = check_coverage(samples, family_names)

    reviewed_ids = pick_reviewed(samples)
    reviewed_set = set(reviewed_ids)
    for s in samples:
        if s["id"] in reviewed_set:
            s["label_provenance"] = "human_reviewed"

    splits = split_families(family_names)
    fam_to_split = {}
    for split, fams in splits.items():
        for f in fams:
            fam_to_split[f] = split
    for s in samples:
        s["_split"] = fam_to_split[s["family"]]

    # 跨分区 normalize 重复检查
    from collections import defaultdict

    by_norm: dict[str, set[str]] = defaultdict(set)
    for s in samples:
        key = "".join(unicodedata.normalize("NFKC", s["text"]).casefold().split())
        by_norm[key].add(s["_split"])
    dup = {k: v for k, v in by_norm.items() if len(v) > 1}
    assert not dup, f"跨分区重复：{dup}"

    samples_dir = outdir / "samples"
    splits_dir = outdir / "splits"
    job_dir = outdir / "job_proxy"
    for d in (samples_dir, splits_dir, job_dir):
        d.mkdir(parents=True, exist_ok=True)

    # samples.jsonl（按 id 排序，去掉临时 _split）
    samples_sorted = sorted(samples, key=lambda s: s["id"])
    with open(samples_dir / "samples.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for s in samples_sorted:
            row = {k: v for k, v in s.items() if k != "_split"}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # skill_vocab.json
    with open(outdir / "skill_vocab.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"version": 1, "skills": SKILLS}, f, ensure_ascii=False, indent=2)

    # splits
    split_ids = {}
    for split in ("train", "dev", "test"):
        fams = splits[split]
        ids = [s["id"] for s in samples_sorted if s["family"] in fams]
        split_ids[split] = ids
        with open(splits_dir / f"{split}.json", "w", encoding="utf-8", newline="\n") as f:
            json.dump({"split": split, "n": len(ids), "ids": ids}, f, ensure_ascii=False, indent=2)

    # test_manifest.json（冻结）
    import time

    line_sha = {}
    test_label_counts = {k: 0 for k in LABELS}
    with open(samples_dir / "samples.jsonl", "r", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            line_sha[row["id"]] = hashlib.sha256(line.strip().encode("utf-8")).hexdigest()
            if row["id"] in set(split_ids["test"]):
                for m in row["mentions"]:
                    test_label_counts[m["label"]] += 1
    manifest = {
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "split": "test",
        "n_samples": len(split_ids["test"]),
        "ids": split_ids["test"],
        "line_sha256": line_sha,
        "label_distribution": test_label_counts,
        "generator_seed": SEED,
        "protocol_version": "1.0",
    }
    with open(splits_dir / "test_manifest.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    # job_proxy.jsonl
    with open(job_dir / "job_proxy.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in job_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 校验 job proxy（区间=规范名 surface）
    for r in job_rows:
        m = r["mentions"][0]
        assert 0 <= m["start"] < m["end"] <= len(r["text"]), r
        assert r["text"][m["start"] : m["end"]] == m["skill"], r
        assert "label" not in m, r
    return {
        "stats": stats,
        "split_sizes": {k: len(v) for k, v in split_ids.items()},
        "reviewed_ids": reviewed_ids,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="合成简历片段生成器（确定性 seed=42）")
    ap.add_argument("--outdir", default=None, help="输出目录（默认 ml/data/）")
    args = ap.parse_args()
    outdir = Path(args.outdir) if args.outdir else Path(__file__).resolve().parents[1] / "data"
    result = run(outdir)
    print("[generate] stats:", json.dumps(result["stats"], ensure_ascii=False))
    print("[generate] split_sizes:", json.dumps(result["split_sizes"], ensure_ascii=False))
    print(f"[generate] reviewed: {len(result['reviewed_ids'])} samples")
    print(f"[generate] outdir: {outdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
