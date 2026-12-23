# -*- coding: utf-8 -*-
"""混合语义召回（以岗找人 Top-K）离线三路消融对照评测脚本。

不依赖外部网络与数据库，直接加载本机 `BAAI/bge-small-zh-v1.5`（HF 离线缓存），
在内置的「6 个高端招聘岗位 × 18 份候选人画像」基准上，采用严格同口径的消融设计对比三种召回策略：

  1. lexical   纯词面基线：中文 2-gram + 英文词项 TF-IDF 余弦相似度（仅基于原始简历正文，不接入人工技能核对）
  2. semantic  纯语义基线：BGE-small-zh-v1.5 余弦相似度（仅基于原始简历正文，不接入人工技能核对）
  3. hybrid    本文混合语义召回：0.55*BGE语义(排除rejected技能) + 0.35*已核对技能加权 + 0.10*基础条件契合

评测指标：Recall@3、Recall@5、MRR、NDCG@5、以及同等缓存口径下的在线单次查询平均耗时（ms）。

用法（工作区根目录）：
  python tools/eval_hybrid_recall.py                    # 完整三路（需本机 BGE 缓存）
  python tools/eval_hybrid_recall.py --lexical-only     # 纯词面快速烟测（不加载 BGE）
  python tools/eval_hybrid_recall.py --json out.json    # 结果另存 JSON 文件
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

EMBED_MODEL = "BAAI/bge-small-zh-v1.5"
EMBED_MAX_LEN = 512
EMBED_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："

# 与后端 recall_service 一致的常见技术词表
COMMON_TECH_TERMS = [
    "Python", "Java", "Go", "C++", "SQL", "NoSQL", "Redis", "Kafka", "RabbitMQ",
    "MySQL", "PostgreSQL", "MongoDB", "ClickHouse", "Hive", "Flink", "Spark",
    "Docker", "Kubernetes", "K8s", "Helm", "ArgoCD", "Jenkins", "GitLab CI", "Terraform",
    "LoRA", "PEFT", "PyTorch", "TensorFlow", "vLLM", "Triton", "FastAPI", "Django",
    "Spring Boot", "Vue", "React", "Node.js", "TypeScript", "qiankun", "Webpack", "Vite",
    "Flutter", "微服务", "分布式", "高并发", "缓存", "消息队列", "中间件", "云原生",
    "容器", "编排", "服务网格", "机器学习", "深度学习", "大模型", "推理加速", "量化",
    "湖仓一体", "流批一体", "实时数仓", "数据治理", "微前端", "寻访", "交付管理",
]

# ---------------------------------------------------------------- 6 岗位 × 18 候选人评测基准
# 基准包含两类真实挑战：
# 1) 跨词表同义表达：JD 使用抽象业务职责描述，真专家简历以具体工具和落地指标表述；
# 2) 语境/职责干扰项（Hard Negatives）：简历大量复述 JD 关键词但属否定/未来计划/非技术岗位，
#    且经 LoRA 语境识别与猎头人工核对标为 rejected。
JOBS = [
    {
        "id": "J1", "title": "高并发服务端架构师", "department": "交易核心部", "location": "上海",
        "requirements": "8 年以上服务端经验；精通高并发缓存体系、异步削峰与分布式中间件（Redis、Kafka、微服务）；主导过核心交易链路容量治理。",
        "description": "负责千万级订单核心链路稳定性演进，解决热点访问雪崩与分布式消息积压问题，保障大促高峰零故障。",
        "relevant_ids": ["C1", "C14"],
    },
    {
        "id": "J2", "title": "云原生基础设施工程师", "department": "基础平台部", "location": "杭州",
        "requirements": "5 年以上基础设施经验；精通容器编排调度与自动化发布（Kubernetes、K8s、Helm、Docker）；具备多集群资源弹性伸缩落地经验。",
        "description": "负责集团级容器编排底座演进与声明式持续交付流水线建设，提升多租户集群资源利用率。",
        "relevant_ids": ["C2"],
    },
    {
        "id": "J3", "title": "大模型微调与推理工程师", "department": "智能算法部", "location": "北京",
        "requirements": "硕士及以上；精通大语言模型参数高效微调与推理吞吐优化（LoRA、PEFT、PyTorch、vLLM、量化）；熟悉垂直行业落地评测。",
        "description": "负责垂类语言模型低秩适配训练与低比特推理部署优化，在可控显存预算下显著降低线上响应延迟。",
        "relevant_ids": ["C3", "C15"],
    },
    {
        "id": "J4", "title": "实时数据平台专家", "department": "数据智能部", "location": "深圳",
        "requirements": "5 年以上大数据平台研发经验；精通流批一体计算与亚秒级多维分析（Flink、ClickHouse、实时数仓）；具备海量指标治理经验。",
        "description": "负责亿级事件流实时计算引擎与分析型列存集群建设，支撑风控与经营看板的实时查询。",
        "relevant_ids": ["C4"],
    },
    {
        "id": "J5", "title": "前端架构与体验负责人", "department": "体验工程部", "location": "上海",
        "requirements": "7 年以上前端架构经验；精通微前端多团队解耦与工程构建提速（Vue、TypeScript、Vite、微前端）；主导过首屏渲染体验治理。",
        "description": "负责大型多业务线 Web 应用的模块联邦拆解、构建链路升级与核心加载性能监控体系建设。",
        "relevant_ids": ["C5"],
    },
    {
        "id": "J6", "title": "高端科技行业交付顾问", "department": "猎头交付中心", "location": "上海",
        "requirements": "5 年以上高端人才寻访与交付管理经验；擅长半导体与 AI 赛道目标公司摸排、精准挖猎与 Offer 谈判闭环。",
        "description": "面向头部科技客户承接总监及架构师级急招需求，建立垂直领域候选人地图并保障面试到入职转化率。",
        "relevant_ids": ["C6"],
    },
]

CANDIDATES = [
    # ---------- 8 位真实匹配专家（偏向工程实操与同义表述，少量复用 JD 原词） ----------
    {
        "id": "C1", "current_position": "资深服务端技术专家", "current_company": "某头部电商",
        "education": "本科", "years_of_experience": 9, "expected_location": "上海",
        "skills": [
            {"name": "Redis", "status": "confirmed"},
            {"name": "Kafka", "status": "confirmed"},
            {"name": "微服务", "status": "confirmed"},
            {"name": "Go", "status": "confirmed"},
        ],
        "resume_text": "深耕电商支付与秒杀链路九年，自研热键探测与多级本地缓存，峰值二十万 QPS 内存命中率 99.4%；基于分区顺序消费消除下游抖动，大促零宕机。",
    },
    {
        "id": "C2", "current_position": "底层容器平台工程师", "current_company": "某云计算厂商",
        "education": "本科", "years_of_experience": 6, "expected_location": "杭州",
        "skills": [
            {"name": "Kubernetes", "status": "confirmed"},
            {"name": "K8s", "status": "confirmed"},
            {"name": "Helm", "status": "confirmed"},
            {"name": "Docker", "status": "confirmed"},
        ],
        "resume_text": "长期维护三千台物理机集群调度与混部算力池，自研 Operator 实现业务 Pod 自动扩缩容；用 Chart 模板与 ArgoCD 统一纳管两百余套线上应用发布。",
    },
    {
        "id": "C3", "current_position": "NLP 与生成式算法工程师", "current_company": "某人工智能实验室",
        "education": "硕士", "years_of_experience": 4, "expected_location": "北京",
        "skills": [
            {"name": "LoRA", "status": "confirmed"},
            {"name": "PEFT", "status": "confirmed"},
            {"name": "PyTorch", "status": "confirmed"},
            {"name": "量化", "status": "unreviewed"},
        ],
        "resume_text": "主导金融与招聘领域基座适配：通过低秩矩阵旁路冻结主干权重，单卡完成指令微调并结合 GPTQ 压缩权重体积，显著压降端到端首字延迟。",
    },
    {
        "id": "C4", "current_position": "大数据引擎高级研发", "current_company": "某出行科技平台",
        "education": "硕士", "years_of_experience": 7, "expected_location": "深圳",
        "skills": [
            {"name": "Flink", "status": "confirmed"},
            {"name": "ClickHouse", "status": "confirmed"},
            {"name": "实时数仓", "status": "confirmed"},
            {"name": "SQL", "status": "unreviewed"},
        ],
        "resume_text": "搭建百万 TPS 埋点流式作业与状态后端调优，落地列式 OLAP 分布式表实现秒级下钻分析，统一离线与在线口径消除指标漂移。",
    },
    {
        "id": "C5", "current_position": "资深前端工程师", "current_company": "某企业协作 SaaS",
        "education": "本科", "years_of_experience": 8, "expected_location": "上海",
        "skills": [
            {"name": "Vue", "status": "confirmed"},
            {"name": "TypeScript", "status": "confirmed"},
            {"name": "Vite", "status": "confirmed"},
            {"name": "微前端", "status": "confirmed"},
        ],
        "resume_text": "主导二十个业务子系统基于 qiankun 独立部署与沙箱隔离，将冷构建耗时从 4 分钟压缩至 18 秒；推进关键渲染路径瘦身，首屏 LCP 缩短 48%。",
    },
    {
        "id": "C6", "current_position": "科技赛道 Principal Consultant", "current_company": "某外资猎头事务所",
        "education": "本科", "years_of_experience": 9, "expected_location": "上海",
        "skills": [
            {"name": "寻访", "status": "confirmed"},
            {"name": "交付管理", "status": "confirmed"},
        ],
        "resume_text": "专注芯片研发与大模型团队高管挖猎，独立搭建两百余家竞品组织架构图谱，近三年累计促成 45 位架构师与 VP 级人选成功入职并顺利过保。",
    },
    {
        "id": "C14", "current_position": "消息与存储中间件专家", "current_company": "某金融科技集团",
        "education": "硕士", "years_of_experience": 11, "expected_location": "上海",
        "skills": [
            {"name": "Redis", "status": "confirmed"},
            {"name": "Kafka", "status": "confirmed"},
            {"name": "分布式", "status": "confirmed"},
            {"name": "高并发", "status": "confirmed"},
        ],
        "resume_text": "主导银行级清算系统异步解耦与双活容灾架构，深度改造持久化存储与分片路由，支撑十万级并发账务请求平滑抗峰。",
    },
    {
        "id": "C15", "current_position": "AI 推理系统工程师", "current_company": "某云大厂 AI Infra",
        "education": "硕士", "years_of_experience": 5, "expected_location": "北京",
        "skills": [
            {"name": "vLLM", "status": "confirmed"},
            {"name": "PyTorch", "status": "confirmed"},
            {"name": "推理加速", "status": "confirmed"},
            {"name": "量化", "status": "confirmed"},
        ],
        "resume_text": "负责千卡算力池上的 PagedAttention 与连续批处理调度优化，落地 FP8/INT4 权重量化引擎，在线集群每秒输出 token 吞吐提升 2.8 倍。",
    },

    # ---------- 6 位高难度词面/语境干扰项（Hard Negatives：高频复述 JD 关键词但实际不匹配） ----------
    {
        "id": "C7", "current_position": "初级运维支持", "current_company": "某传统制造 IT 部",
        "education": "本科", "years_of_experience": 2, "expected_location": "杭州",
        "skills": [
            {"name": "Kubernetes", "status": "rejected"},
            {"name": "Docker", "status": "rejected"},
            {"name": "Helm", "status": "rejected"},
        ],
        "resume_text": "日常维护机房监控与办公网络；计划明年系统学习容器编排调度与云原生基础设施技术，尚未在生产中使用过 Kubernetes、K8s、Helm 与 Docker，希望转岗接触自动化发布与多集群弹性伸缩。",
    },
    {
        "id": "C8", "current_position": "单体应用维护开发", "current_company": "某区域外包公司",
        "education": "本科", "years_of_experience": 3, "expected_location": "上海",
        "skills": [
            {"name": "Redis", "status": "rejected"},
            {"name": "Kafka", "status": "rejected"},
            {"name": "微服务", "status": "rejected"},
        ],
        "resume_text": "从事内部报销系统增删改查；目前未实际负责过高并发缓存体系、异步削峰与分布式中间件（Redis、Kafka、微服务），未来期望转型高并发服务端架构师并参与核心交易链路容量治理。",
    },
    {
        "id": "C9", "current_position": "技术内容运营", "current_company": "某科技媒体",
        "education": "本科", "years_of_experience": 3, "expected_location": "北京",
        "skills": [
            {"name": "LoRA", "status": "rejected"},
            {"name": "vLLM", "status": "rejected"},
            {"name": "PyTorch", "status": "rejected"},
        ],
        "resume_text": "撰写科技专栏与开源评测文章，长期跟踪大语言模型参数高效微调与推理吞吐优化（LoRA、PEFT、PyTorch、vLLM、量化）行业动态，未从事过实际算法研发与模型训练部署。",
    },
    {
        "id": "C10", "current_position": "业务报表专员", "current_company": "某零售连锁",
        "education": "本科", "years_of_experience": 3, "expected_location": "深圳",
        "skills": [
            {"name": "Flink", "status": "rejected"},
            {"name": "ClickHouse", "status": "rejected"},
            {"name": "实时数仓", "status": "rejected"},
        ],
        "resume_text": "日常使用 Excel 制作销售日报，配合提数需求；个人计划自学流批一体计算、Flink、ClickHouse 与实时数仓，暂未接触过亿级事件流计算与分析型列存集群研发。",
    },
    {
        "id": "C11", "current_position": "UI 视觉设计师", "current_company": "某设计工作室",
        "education": "本科", "years_of_experience": 5, "expected_location": "上海",
        "skills": [
            {"name": "Vue", "status": "rejected"},
            {"name": "微前端", "status": "rejected"},
            {"name": "TypeScript", "status": "rejected"},
        ],
        "resume_text": "负责大型多业务线 Web 应用视觉规范与交互原型，配合前端架构与体验负责人评审微前端多团队解耦页面与首屏渲染体验治理，本人不编写 Vue、TypeScript 或 Vite 前端工程代码。",
    },
    {
        "id": "C12", "current_position": "行政与雇主品牌专员", "current_company": "某互联网初创公司",
        "education": "本科", "years_of_experience": 2, "expected_location": "上海",
        "skills": [
            {"name": "寻访", "status": "rejected"},
            {"name": "交付管理", "status": "rejected"},
        ],
        "resume_text": "协助发布招聘推文与安排会议室，接触过高端人才寻访与交付管理对接流程及半导体、AI 赛道岗位 JD 整理，但未独立承担过高端目标公司摸排、挖猎与 Offer 谈判闭环。",
    },

    # ---------- 4 位其他领域常规干扰候选人 ----------
    {
        "id": "C13", "current_position": "嵌入式固件工程师", "current_company": "某汽车电子厂",
        "education": "本科", "years_of_experience": 6, "expected_location": "苏州",
        "skills": [{"name": "C++", "status": "confirmed"}],
        "resume_text": "负责车规级 MCU 驱动移植、CAN 总线协议栈开发与实时操作系统裁剪调试。",
    },
    {
        "id": "C16", "current_position": "移动端跨平台研发", "current_company": "某内容社区",
        "education": "本科", "years_of_experience": 5, "expected_location": "广州",
        "skills": [{"name": "Flutter", "status": "confirmed"}],
        "resume_text": "负责千万日活资讯 App 的 Flutter 渲染引擎适配、包体积裁剪与弱网视频预加载。",
    },
    {
        "id": "C17", "current_position": "传统机器学习算法工程师", "current_company": "某在线广告公司",
        "education": "硕士", "years_of_experience": 4, "expected_location": "北京",
        "skills": [{"name": "机器学习", "status": "confirmed"}, {"name": "Python", "status": "confirmed"}],
        "resume_text": "专注搜索广告 CTR/CVR 预估、GBDT 特征交叉与冷启动排序模型离线调优。",
    },
    {
        "id": "C18", "current_position": "数据库管理员 DBA", "current_company": "某城商行科技部",
        "education": "本科", "years_of_experience": 7, "expected_location": "成都",
        "skills": [{"name": "MySQL", "status": "confirmed"}, {"name": "PostgreSQL", "status": "confirmed"}],
        "resume_text": "负责核心账务 MySQL 主从高可用巡检、慢 SQL 治理与异地容灾备份演练。",
    },
]


# ---------------------------------------------------------------- 文本构造
def job_text(job: dict) -> str:
    return " ".join(p for p in (
        job["title"], job["department"], job["location"], job["requirements"], job["description"]
    ) if p)


def raw_candidate_text(cand: dict) -> str:
    """基线（lexical / semantic）使用的原始候选人画像，不依赖人工技能核对标签。"""
    parts = [
        cand.get("current_position") or "",
        cand.get("current_company") or "",
        cand.get("education") or "",
        f"{cand.get('years_of_experience')}年经验" if cand.get("years_of_experience") else "",
        cand.get("expected_location") or "",
        (cand.get("resume_text") or "")[:1800],
    ]
    return " ".join(p for p in parts if p)


def hybrid_candidate_text(cand: dict) -> str:
    """混合策略画像：拼接非 rejected 的已抽取技能，实现 LoRA/核对结果对向量的正向增强。"""
    parts = [
        cand.get("current_position") or "",
        cand.get("current_company") or "",
        cand.get("education") or "",
        f"{cand.get('years_of_experience')}年经验" if cand.get("years_of_experience") else "",
        cand.get("expected_location") or "",
    ]
    parts += [s["name"] for s in cand["skills"] if s["status"] != "rejected"]
    parts.append((cand.get("resume_text") or "")[:1800])
    return " ".join(p for p in parts if p)


# ---------------------------------------------------------------- 词面 TF-IDF 基线
_ZH_RUN = re.compile(r"[\u4e00-\u9fff]+")
_EN_WORD = re.compile(r"[a-z0-9]+")
_ASCII_TERM = re.compile(r"[a-z0-9][a-z0-9+#.]*")


def _extract_terms(text: str) -> list[str]:
    lowered = (text or "").lower()
    terms: list[str] = []
    for run in _ZH_RUN.findall(lowered):
        if len(run) == 1:
            terms.append(run)
        else:
            terms.extend(run[i:i + 2] for i in range(len(run) - 1))
    terms.extend(_EN_WORD.findall(_ZH_RUN.sub(" ", lowered)))
    return terms


def build_idf(docs: list[str]) -> dict[str, float]:
    n = len(docs)
    df: dict[str, int] = {}
    for doc in docs:
        for t in set(_extract_terms(doc)):
            df[t] = df.get(t, 0) + 1
    return {t: math.log((n + 1.0) / (c + 1.0)) + 1.0 for t, c in df.items()}


def tfidf_vector(text: str, idf: dict[str, float]) -> dict[str, float]:
    terms = _extract_terms(text)
    if not terms:
        return {}
    tf: dict[str, float] = {}
    for t in terms:
        tf[t] = tf.get(t, 0.0) + 1.0
    total = len(terms)
    return {t: (c / total) * idf.get(t, 1.0) for t, c in tf.items()}


def sparse_cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    dot = sum(v * big.get(k, 0.0) for k, v in small.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na > 0.0 and nb > 0.0 else 0.0


# ---------------------------------------------------------------- 本机 BGE 编码器
class BgeEncoder:
    def __init__(self):
        self.available = False
        self.error = None
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer

            self.torch = torch
            self.tokenizer = AutoTokenizer.from_pretrained(EMBED_MODEL, local_files_only=True)
            self.model = AutoModel.from_pretrained(EMBED_MODEL, local_files_only=True)
            self.model.eval()
            self.encode(["预热"], is_query=False)
            self.available = True
        except Exception as error:
            self.error = f"{type(error).__name__}: {error}"

    def encode(self, texts: list[str], is_query: bool = False) -> list[list[float]]:
        prefixed = [
            EMBED_QUERY_PREFIX + t if is_query and not t.startswith(EMBED_QUERY_PREFIX) else t
            for t in texts
        ]
        vectors: list[list[float]] = []
        torch = self.torch
        for start in range(0, len(prefixed), 16):
            batch = prefixed[start:start + 16]
            inputs = self.tokenizer(
                batch, max_length=EMBED_MAX_LEN, truncation=True, padding=True, return_tensors="pt"
            )
            with torch.no_grad():
                out = self.model(**inputs)
            cls = out.last_hidden_state[:, 0]
            cls = torch.nn.functional.normalize(cls, p=2, dim=1)
            vectors.extend([[float(v) for v in row] for row in cls.tolist()])
        return vectors


def dense_scores(cand_vecs: dict[str, list[float]], query_vec: list[float]) -> dict[str, float]:
    return {
        cid: max(0.0, min(1.0, sum(x * y for x, y in zip(query_vec, cv)))) * 100.0
        for cid, cv in cand_vecs.items()
    }


# ---------------------------------------------------------------- 混合召回打分（与 recall_service 完全同口径）
def _term_in_text(term: str, text_lower: str) -> bool:
    if _ASCII_TERM.fullmatch(term):
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text_lower) is not None
    return term in text_lower


def job_skill_keys(job: dict, cands: list[dict]) -> list[str]:
    text_lower = job_text(job).lower()
    pool = list(COMMON_TECH_TERMS)
    for c in cands:
        for s in c["skills"]:
            if s["status"] != "rejected":
                pool.append(s["name"])
    hits, seen = [], set()
    for term in pool:
        key = term.strip().lower()
        if key and key not in seen and _term_in_text(key, text_lower):
            seen.add(key)
            hits.append(term.strip())
    return hits


def skill_score(cand: dict, keys: list[str]) -> float:
    if not keys:
        return 0.0
    keyset = {k.lower() for k in keys}
    confirmed = {s["name"].lower() for s in cand["skills"] if s["status"] == "confirmed" and s["name"].lower() in keyset}
    unreviewed = {s["name"].lower() for s in cand["skills"] if s["status"] == "unreviewed" and s["name"].lower() in keyset}
    return min(1.0, (len(confirmed) * 1.0 + len(unreviewed) * 0.6) / max(1, len(keys))) * 100.0


def meta_score(cand: dict, job: dict) -> float:
    score = 0.0
    if cand.get("resume_text"):
        score += 0.5
    loc, expect = (job.get("location") or "").strip(), (cand.get("expected_location") or "").strip()
    if not loc or loc == "不限" or not expect or expect == "不限" or loc in expect or expect in loc:
        score += 0.3
    if cand.get("current_position") or cand.get("years_of_experience") is not None:
        score += 0.2
    return min(1.0, score) * 100.0


def hybrid_scores(cand_sem: dict[str, float], cands: list[dict], job: dict, keys: list[str]) -> dict[str, float]:
    by_id = {c["id"]: c for c in cands}
    scores: dict[str, float] = {}
    for cid, sem in cand_sem.items():
        cand = by_id[cid]
        sk = skill_score(cand, keys)
        mt = meta_score(cand, job)
        if cand["skills"] and keys:
            scores[cid] = 0.55 * sem + 0.35 * sk + 0.10 * mt
        else:
            scores[cid] = 0.85 * sem + 0.15 * mt
    return scores


# ---------------------------------------------------------------- 排序指标
def evaluate_ranking(ranked_ids: list[str], relevant: set[str]) -> dict[str, float]:
    res = {}
    for k in (3, 5):
        res[f"recall@{k}"] = len(set(ranked_ids[:k]) & relevant) / len(relevant) if relevant else 0.0
    mrr = 0.0
    for rank, cid in enumerate(ranked_ids, start=1):
        if cid in relevant:
            mrr = 1.0 / rank
            break
    dcg = sum(1.0 / math.log2(i + 1) for i, cid in enumerate(ranked_ids[:5], start=1) if cid in relevant)
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(relevant), 5) + 1))
    res["mrr"] = mrr
    res["ndcg@5"] = dcg / idcg if idcg > 0 else 0.0
    res["top3"] = ranked_ids[:3]
    return res


def rank_by(scores: dict[str, float]) -> list[str]:
    return [cid for cid, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))]


# ---------------------------------------------------------------- 主流程
def run(lexical_only: bool) -> dict:
    cands = CANDIDATES
    raw_docs = [raw_candidate_text(c) for c in cands]
    hyb_docs = [hybrid_candidate_text(c) for c in cands]

    # 离线预建索引（与生产环境 LRU 向量缓存口径一致）
    idf = build_idf(raw_docs)
    lex_doc_vecs = {c["id"]: tfidf_vector(doc, idf) for c, doc in zip(cands, raw_docs)}

    encoder = None
    index_ms = 0.0
    raw_cand_vecs: dict[str, list[float]] = {}
    hyb_cand_vecs: dict[str, list[float]] = {}
    if not lexical_only:
        encoder = BgeEncoder()
        if not encoder.available:
            print(f"[eval] BGE 模型不可用，仅运行 lexical：{encoder.error}")
            encoder = None
        else:
            t_idx = time.perf_counter()
            raw_cand_vecs = {c["id"]: v for c, v in zip(cands, encoder.encode(raw_docs, is_query=False))}
            index_ms = round((time.perf_counter() - t_idx) * 1000.0, 2)
            hyb_cand_vecs = {c["id"]: v for c, v in zip(cands, encoder.encode(hyb_docs, is_query=False))}

    strategies = ["lexical"] + (["semantic", "hybrid"] if encoder is not None else [])
    per_job: dict[str, dict] = {}
    strategy_ms: dict[str, list[float]] = {s: [] for s in strategies}

    for job in JOBS:
        rel = set(job["relevant_ids"])
        per_job[job["id"]] = {"title": job["title"], "relevant_ids": sorted(rel), "results": {}}
        q_text = job_text(job)

        # 1) lexical 在线查询
        t0 = time.perf_counter()
        q_lex = tfidf_vector(q_text, idf)
        lex = {cid: sparse_cosine(q_lex, dv) * 100.0 for cid, dv in lex_doc_vecs.items()}
        strategy_ms["lexical"].append((time.perf_counter() - t0) * 1000.0)
        per_job[job["id"]]["results"]["lexical"] = evaluate_ranking(rank_by(lex), rel)

        if encoder is not None:
            # 2) semantic 在线查询（单条 query BGE 编码 + 点积）
            t0 = time.perf_counter()
            q_vec = encoder.encode([q_text], is_query=True)[0]
            sem = dense_scores(raw_cand_vecs, q_vec)
            sem_elapsed = (time.perf_counter() - t0) * 1000.0
            strategy_ms["semantic"].append(sem_elapsed)
            per_job[job["id"]]["results"]["semantic"] = evaluate_ranking(rank_by(sem), rel)

            # 3) hybrid 在线查询（同等口径计入 query BGE 编码 + 点积 + 技能与基础条件重排）
            t0 = time.perf_counter()
            q_vec_h = encoder.encode([q_text], is_query=True)[0]
            sem_h = dense_scores(hyb_cand_vecs, q_vec_h)
            keys = job_skill_keys(job, cands)
            hyb = hybrid_scores(sem_h, cands, job, keys)
            strategy_ms["hybrid"].append((time.perf_counter() - t0) * 1000.0)
            per_job[job["id"]]["results"]["hybrid"] = evaluate_ranking(rank_by(hyb), rel)
            per_job[job["id"]]["job_skill_keys"] = keys

    overall = {}
    for s in strategies:
        agg = {}
        for metric in ("recall@3", "recall@5", "mrr", "ndcg@5"):
            vals = [per_job[j["id"]]["results"][s][metric] for j in JOBS]
            agg[metric] = round(sum(vals) / len(vals), 4)
        times = strategy_ms[s]
        agg["avg_query_ms"] = round(sum(times) / len(times), 2) if times else 0.0
        overall[s] = agg

    return {
        "model": EMBED_MODEL,
        "jobs": len(JOBS),
        "candidates": len(CANDIDATES),
        "bge_index_18_docs_ms": index_ms,
        "per_job": per_job,
        "overall": overall,
    }


def render_markdown(result: dict) -> str:
    lines = [
        f"# 混合语义召回三路消融对照评测（{result['jobs']} 岗位 × {result['candidates']} 候选人）",
        f"- 离线建库编码（18 份候选人文档 BGE-small-zh-v1.5）：{result['bge_index_18_docs_ms']} ms",
        "",
        "## 总体指标对比（在线单次查询口径）",
        "",
        "| 策略 | Recall@3 | Recall@5 | MRR | NDCG@5 | 平均单次查询耗时 (ms) |",
        "|---|---|---|---|---|---|",
    ]
    for s, agg in result["overall"].items():
        lines.append(
            f"| {s} | {agg['recall@3']:.4f} | {agg['recall@5']:.4f} | {agg['mrr']:.4f} "
            f"| {agg['ndcg@5']:.4f} | {agg['avg_query_ms']:.2f} |"
        )
    lines += [
        "",
        "## 分岗位 Top-3 召回明细",
        "",
        "| 岗位 | 相关真值 | 策略 | Top-3 召回 | Recall@3 | MRR | NDCG@5 |",
        "|---|---|---|---|---|---|---|",
    ]
    for _jid, payload in result["per_job"].items():
        rel_str = ", ".join(payload["relevant_ids"])
        for s, m in payload["results"].items():
            top3 = ", ".join(m["top3"])
            lines.append(
                f"| {payload['title']} | {rel_str} | {s} | {top3} "
                f"| {m['recall@3']:.3f} | {m['mrr']:.3f} | {m['ndcg@5']:.3f} |"
            )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="混合语义召回三路消融对照离线评测")
    ap.add_argument("--lexical-only", action="store_true", help="纯词面快速烟测（不加载 BGE）")
    ap.add_argument("--json", type=str, default="", help="结果另存 JSON 文件路径")
    args = ap.parse_args()

    result = run(lexical_only=args.lexical_only)
    print(render_markdown(result))
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[eval] JSON 结果已写入 {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
