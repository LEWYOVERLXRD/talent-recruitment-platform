"""Deterministic generator for ``recall_bench_v2`` (graded relevance 0/1/2).

- 40 jobs x 240 candidates across 6 domains (backend / ai / frontend / data /
  infra / fullstack), covering senior/junior, skill synonyms, partial matches,
  same-direction hard negatives (missing core skills) and negated-experience
  distractors.
- Split strictly by job: 16 val jobs / 24 test jobs; candidate pool shared.
- Frozen dataset files + sha256 MANIFEST.json (per-line sha256 included).

Usage::

    python ml/benchmarks/exp3_hybrid_recall_faiss/gen_dataset.py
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

DATASET_NAME = "recall_bench_v2"
DATASET_VERSION = "2.0.0"
SEED = 20261116
DEFAULT_OUT_DIR = Path(__file__).resolve().parent / "data"

DOMAIN_ORDER = ["backend", "ai", "frontend", "data", "infra", "fullstack"]
DOMAIN_CN = {
    "backend": "后端",
    "ai": "AI算法",
    "frontend": "前端",
    "data": "数据",
    "infra": "基础设施",
    "fullstack": "全栈",
}
DOMAIN_JOBS = {"backend": 7, "ai": 7, "frontend": 7, "data": 7, "infra": 6, "fullstack": 6}
DOMAIN_VAL = {"backend": 3, "ai": 3, "frontend": 3, "data": 3, "infra": 2, "fullstack": 2}
DOMAIN_EXTRA = {"backend": 7, "ai": 7, "frontend": 7, "data": 7, "infra": 6, "fullstack": 6}
DOMAIN_PROJECT = {
    "backend": "订单中心",
    "ai": "智能问答系统",
    "frontend": "运营管理后台",
    "data": "实时数仓平台",
    "infra": "容器调度平台",
    "fullstack": "在线协作平台",
}
DOMAIN_TITLES = {
    "backend": {"senior": "高级后端开发工程师", "junior": "后端开发工程师（初级）"},
    "ai": {"senior": "高级算法工程师（NLP方向）", "junior": "算法工程师（校招）"},
    "frontend": {"senior": "高级前端开发工程师", "junior": "前端开发工程师（初级）"},
    "data": {"senior": "高级数据开发工程师", "junior": "数据开发工程师（校招）"},
    "infra": {"senior": "高级运维开发工程师", "junior": "运维开发工程师（初级）"},
    "fullstack": {"senior": "高级全栈开发工程师", "junior": "全栈开发工程师（校招）"},
}

DOMAIN_SKILLS: Dict[str, List[str]] = {
    "backend": [
        "python", "java", "golang", "fastapi", "springboot", "mysql", "postgresql",
        "redis", "kafka", "rabbitmq", "docker", "kubernetes", "microservices",
        "distributed", "grpc", "graphql",
    ],
    "ai": [
        "python", "pytorch", "tensorflow", "transformers", "lora", "bert", "yolo",
        "opencv", "numpy", "pandas", "spark", "flink", "kubernetes", "docker",
        "ml", "llm", "recsys", "vector_search",
    ],
    "frontend": [
        "javascript", "typescript", "vue", "react", "webpack", "nodejs", "html_css",
        "miniprogram", "visualization", "engineering", "git",
    ],
    "data": [
        "sql", "mysql", "postgresql", "hive", "spark", "flink", "kafka", "python",
        "pandas", "numpy", "data_warehouse", "data_governance", "etl", "metrics",
    ],
    "infra": [
        "linux", "docker", "kubernetes", "nginx", "cicd", "git", "shell",
        "prometheus", "grafana", "network", "storage", "ha", "monitoring",
    ],
    "fullstack": [
        "javascript", "typescript", "vue", "react", "nodejs", "python", "fastapi",
        "mysql", "redis", "docker", "nginx", "html_css", "git",
    ],
}

# canonical skill -> surface aliases (synonyms / abbreviations)
SKILL_ALIASES: Dict[str, List[str]] = {
    "python": ["Python", "python"],
    "java": ["Java"],
    "golang": ["Golang", "Go语言"],
    "fastapi": ["FastAPI"],
    "springboot": ["Spring Boot", "SpringBoot"],
    "mysql": ["MySQL"],
    "postgresql": ["PostgreSQL", "Postgres", "PG"],
    "redis": ["Redis"],
    "kafka": ["Kafka"],
    "rabbitmq": ["RabbitMQ"],
    "docker": ["Docker"],
    "kubernetes": ["Kubernetes", "K8s"],
    "microservices": ["微服务", "Microservice"],
    "distributed": ["分布式", "分布式系统"],
    "grpc": ["gRPC"],
    "graphql": ["GraphQL"],
    "pytorch": ["PyTorch", "torch"],
    "tensorflow": ["TensorFlow"],
    "transformers": ["Transformers", "Transformer"],
    "lora": ["LoRA"],
    "bert": ["BERT", "RoBERTa"],
    "yolo": ["YOLO"],
    "opencv": ["OpenCV"],
    "numpy": ["NumPy", "numpy"],
    "pandas": ["Pandas"],
    "spark": ["Spark", "PySpark"],
    "flink": ["Flink"],
    "ml": ["机器学习", "ML"],
    "llm": ["大模型", "LLM"],
    "recsys": ["推荐系统", "推荐算法"],
    "vector_search": ["向量检索", "向量数据库", "Faiss"],
    "javascript": ["JavaScript", "JS"],
    "typescript": ["TypeScript", "TS"],
    "vue": ["Vue", "Vue.js", "Vue3"],
    "react": ["React", "React.js"],
    "webpack": ["Webpack", "Vite"],
    "nodejs": ["Node.js", "NodeJS"],
    "html_css": ["HTML/CSS", "HTML", "CSS"],
    "miniprogram": ["小程序", "微信小程序"],
    "visualization": ["数据可视化", "可视化"],
    "engineering": ["前端工程化", "工程化"],
    "git": ["Git"],
    "sql": ["SQL"],
    "hive": ["Hive"],
    "data_warehouse": ["数据仓库", "数仓"],
    "data_governance": ["数据治理"],
    "etl": ["ETL", "数据同步"],
    "metrics": ["指标体系", "指标分析"],
    "linux": ["Linux"],
    "nginx": ["Nginx"],
    "cicd": ["CI/CD", "持续集成"],
    "shell": ["Shell", "Shell脚本"],
    "prometheus": ["Prometheus"],
    "grafana": ["Grafana"],
    "network": ["网络", "TCP/IP"],
    "storage": ["存储", "对象存储"],
    "ha": ["高可用", "HA"],
    "monitoring": ["监控", "告警"],
}

ALIAS_TO_SKILL: Dict[str, str] = {
    alias: skill for skill, aliases in SKILL_ALIASES.items() for alias in aliases
}


def canon_skill(name: str) -> str:
    name = str(name).strip()
    if name in SKILL_ALIASES:
        return name
    if name in ALIAS_TO_SKILL:
        return ALIAS_TO_SKILL[name]
    low = name.lower()
    for alias, skill in ALIAS_TO_SKILL.items():
        if alias.lower() == low:
            return skill
    return low


def _alias(rng: random.Random, skill: str) -> str:
    return rng.choice(SKILL_ALIASES[skill])


def _join_aliases(rng: random.Random, skills: List[str]) -> str:
    words = [_alias(rng, s) for s in skills]
    if len(words) <= 1:
        return "".join(words)
    return "、".join(words[:-1]) + " 和 " + words[-1]


def _make_job_text(job: Dict[str, Any], rng: random.Random) -> str:
    domain_cn = DOMAIN_CN[job["domain"]]
    seniority_cn = "资深" if job["seniority"] == "senior" else "初级"
    core = _join_aliases(rng, job["core_skills"])
    bonus = _join_aliases(rng, job["bonus_skills"])
    return (
        f"岗位名称：{job['title']}（{seniority_cn}，要求 {job['min_years']} 年及以上相关经验）。"
        f"岗位职责：负责{domain_cn}方向核心系统的设计、研发与性能优化，参与技术方案评审。"
        f"任职要求：熟练掌握 {core}；加分项：熟悉 {bonus}。"
        f"我们希望你具备良好的工程素养与团队协作能力。"
    )


def _make_candidate_text(
    cand: Dict[str, Any], negated_alias: str | None, rng: random.Random
) -> str:
    domain_cn = DOMAIN_CN[cand["domain"]]
    seniority_cn = "资深" if cand["seniority"] == "senior" else "初级"
    project = DOMAIN_PROJECT[cand["domain"]]
    skills_txt = _join_aliases(rng, cand["skills"])
    variant = cand["variant"]
    years = cand["years"]
    if variant == "strong":
        return (
            f"{years} 年{domain_cn}开发经验，{seniority_cn}。"
            f"熟悉 {skills_txt}，曾在{project}项目中负责核心模块研发与上线，"
            f"具备良好的问题定位与性能调优能力。"
        )
    if variant == "partial_missing_core":
        return (
            f"{years} 年{domain_cn}开发经验，{seniority_cn}。"
            f"掌握 {skills_txt}，参与过{project}的功能开发与联调，"
            f"对部分核心组件仅有初步了解。"
        )
    if variant == "partial_seniority":
        return (
            f"{years} 年{domain_cn}相关经验，{seniority_cn}。"
            f"熟悉 {skills_txt}，在{project}中负责模块设计、编码与测试。"
        )
    if variant == "hard_neg":
        extra = f"本人仅了解 {negated_alias} 的概念，未在生产环境使用过。" if negated_alias else ""
        return (
            f"{years} 年{domain_cn}方向经验，{seniority_cn}。"
            f"熟悉 {skills_txt}，参与过{project}的日常需求开发。{extra}"
        )
    # general
    practice = rng.choice(["业务系统迭代", "数据流程搭建", "性能优化实践", "跨团队协作交付"])
    return (
        f"{years} 年工作经验，{seniority_cn}，主要方向为{domain_cn}。"
        f"熟悉 {skills_txt}，有{practice}经验，期望在相关岗位长期发展。"
    )


def relevance_grade(job: Dict[str, Any], cand: Dict[str, Any]) -> int:
    """Deterministic graded relevance in {0, 1, 2}."""
    core = set(job["core_skills"])
    bonus = set(job["bonus_skills"])
    cskills = set(cand["skills"])
    core_hit = len(core & cskills)
    bonus_hit = len(bonus & cskills)
    same_domain = cand["domain"] == job["domain"]
    senior_ok = cand["seniority"] == job["seniority"]
    years_ok = cand["years"] >= job["min_years"]
    if same_domain:
        if core_hit == len(core) and senior_ok and years_ok:
            return 2
        if core_hit >= max(1, len(core) - 1):
            return 1
        if core_hit >= 1 and bonus_hit >= 1:
            return 1
        return 0
    # cross-domain partial match
    if core_hit >= max(2, len(core) - 1) and senior_ok and years_ok:
        return 1
    if core_hit >= 2 and bonus_hit >= 1:
        return 1
    return 0


def generate_data(seed: int = SEED) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    rng = random.Random(seed)
    jobs: List[Dict[str, Any]] = []
    job_seq = 0
    domain_job_counts: Dict[str, List[str]] = {d: [] for d in DOMAIN_ORDER}
    for domain in DOMAIN_ORDER:
        pool = list(DOMAIN_SKILLS[domain])
        n_jobs = DOMAIN_JOBS[domain]
        for idx in range(n_jobs):
            job_seq += 1
            shuffled = pool[:]
            rng.shuffle(shuffled)
            core = shuffled[:3]
            bonus = [s for s in shuffled[3:] if s not in core][:3]
            seniority = "senior" if (idx + DOMAIN_ORDER.index(domain)) % 2 == 0 else "junior"
            min_years = (4 + rng.randint(0, 2)) if seniority == "senior" else (1 + rng.randint(0, 1))
            job = {
                "id": f"rc_j{job_seq:04d}",
                "family": f"rf_{domain}_job_v{idx % 3}",
                "domain": domain,
                "seniority": seniority,
                "min_years": min_years,
                "title": DOMAIN_TITLES[domain][seniority],
                "core_skills": core,
                "bonus_skills": bonus,
                "source_domain_index": idx,
            }
            domain_job_counts[domain].append(job["id"])
            jobs.append(job)

    # deterministic val/test split strictly by job within each domain
    split_by_job: Dict[str, str] = {}
    for domain in DOMAIN_ORDER:
        ids = domain_job_counts[domain]
        n_val = DOMAIN_VAL[domain]
        for i, jid in enumerate(ids):
            split_by_job[jid] = "val" if i < n_val else "test"
    for job in jobs:
        job["split"] = split_by_job[job["id"]]
        job["text"] = _make_job_text(job, rng)

    # candidates: 5 dedicated per job (200) + 40 general (240 total)
    candidates: List[Dict[str, Any]] = []
    cand_seq = 0

    def add_candidate(
        domain: str,
        seniority: str,
        years: int,
        skills: List[str],
        variant: str,
        negated_skills: List[str] | None = None,
        negated_alias: str | None = None,
    ) -> Dict[str, Any]:
        nonlocal cand_seq
        cand_seq += 1
        uniq_skills: List[str] = []
        for s in skills:
            if s not in uniq_skills:
                uniq_skills.append(s)
        cand = {
            "id": f"rc_c{cand_seq:04d}",
            "family": f"rf_{domain}_cand_{variant}",
            "domain": domain,
            "seniority": seniority,
            "years": int(years),
            "skills": uniq_skills,
            "negated_skills": negated_skills or [],
            "variant": variant,
        }
        cand["text"] = _make_candidate_text(cand, negated_alias, rng)
        return cand

    for job in jobs:
        domain = job["domain"]
        pool = [s for s in DOMAIN_SKILLS[domain]]
        core = list(job["core_skills"])
        bonus = list(job["bonus_skills"])
        other = [s for s in pool if s not in core and s not in bonus]
        sen = job["seniority"]
        opp_sen = "junior" if sen == "senior" else "senior"
        base_years = job["min_years"] + 1

        # 2 strong (grade 2)
        for k in range(2):
            extra = rng.sample(other, k=2) if len(other) >= 2 else other
            skills = core + bonus[: 1 + k] + extra
            years = max(job["min_years"], base_years + k + rng.randint(0, 1))
            candidates.append(add_candidate(domain, sen, years, skills, "strong"))

        # 1 partial: missing one core skill (grade 1)
        missing = core[rng.randrange(len(core))]
        kept = [s for s in core if s != missing]
        skills_pm = kept + bonus[:2] + ([rng.choice(other)] if other else [])
        candidates.append(add_candidate(domain, sen, base_years, skills_pm, "partial_missing_core"))

        # 1 partial: seniority mismatch (grade 1)
        skills_ps = core + bonus[:1]
        years_ps = max(1, job["min_years"] + (2 if opp_sen == "senior" else -1))
        candidates.append(add_candidate(domain, opp_sen, years_ps, skills_ps, "partial_seniority"))

        # 1 hard negative: same direction, missing core skills, negated experience in text
        neg_skill = core[rng.randrange(len(core))]
        neg_alias = _alias(rng, neg_skill)
        non_core = [s for s in (bonus + other) if s not in core]
        skills_hn = bonus[:2] + rng.sample(non_core, k=min(2, len(non_core)))
        candidates.append(
            add_candidate(
                domain,
                sen,
                base_years,
                skills_hn,
                "hard_neg",
                negated_skills=[neg_skill],
                negated_alias=neg_alias,
            )
        )

    # 40 general candidates (same-domain random + cross-domain partial)
    domains_cycle: List[str] = []
    for d in DOMAIN_ORDER:
        domains_cycle.extend([d] * DOMAIN_EXTRA[d])
    rng.shuffle(domains_cycle)
    for i, domain in enumerate(domains_cycle):
        pool = DOMAIN_SKILLS[domain]
        seniority = "senior" if i % 2 == 0 else "junior"
        years = rng.randint(4, 8) if seniority == "senior" else rng.randint(1, 2)
        if i % 3 == 0:
            # cross-domain mix
            other_domain = DOMAIN_ORDER[(DOMAIN_ORDER.index(domain) + 1) % len(DOMAIN_ORDER)]
            skills = rng.sample(pool, k=3) + rng.sample(DOMAIN_SKILLS[other_domain], k=2)
        else:
            skills = rng.sample(pool, k=min(6, len(pool)))
        candidates.append(add_candidate(domain, seniority, years, skills, "general"))

    assert len(jobs) == 40, len(jobs)
    assert len(candidates) == 240, len(candidates)

    # compute qrels (full 240 grades per job)
    for job in jobs:
        qrels = {c["id"]: relevance_grade(job, c) for c in candidates}
        job["qrels"] = qrels
        job.pop("source_domain_index", None)

    return jobs, candidates


def compute_stats(jobs: List[Dict[str, Any]], candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    def _dist(rows: List[Dict[str, Any]]) -> Dict[str, int]:
        dist = {"0": 0, "1": 0, "2": 0}
        for j in rows:
            for g in j["qrels"].values():
                dist[str(g)] += 1
        return dist

    splits: Dict[str, Any] = {}
    for split in ["val", "test"]:
        rows = [j for j in jobs if j["split"] == split]
        splits[split] = {
            "jobs": len(rows),
            "job_ids": [j["id"] for j in rows],
            "families": sorted({j["family"] for j in rows}),
            "domain_counts": {
                d: sum(1 for j in rows if j["domain"] == d) for d in DOMAIN_ORDER
            },
            "grade_distribution": _dist(rows),
            "avg_grade2_per_job": round(
                sum(v for j in rows for v in j["qrels"].values() if v == 2) / max(1, len(rows)), 3
            ),
            "avg_grade1_per_job": round(
                sum(v for j in rows for v in j["qrels"].values() if v == 1) / max(1, len(rows)), 3
            ),
            "min_grade2_per_job": min(
                (sum(1 for v in j["qrels"].values() if v == 2) for j in rows), default=0
            ),
        }
    cand_variants: Dict[str, int] = {}
    cand_domains: Dict[str, int] = {}
    for c in candidates:
        cand_variants[c["variant"]] = cand_variants.get(c["variant"], 0) + 1
        cand_domains[c["domain"]] = cand_domains.get(c["domain"], 0) + 1
    return {
        "jobs": len(jobs),
        "candidates": len(candidates),
        "splits": splits,
        "candidate_domains": dict(sorted(cand_domains.items())),
        "candidate_variants": dict(sorted(cand_variants.items())),
        "grade_distribution_all": _dist(jobs),
        "negated_skill_candidates": sum(1 for c in candidates if c["negated_skills"]),
    }


def generate(out_dir: Path | str | None = None) -> Dict[str, Any]:
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs, candidates = generate_data(SEED)

    jobs_path = out_dir / "recall_bench_v2_jobs.jsonl"
    cand_path = out_dir / "recall_bench_v2_candidates.jsonl"
    write_jsonl(jobs_path, jobs)
    write_jsonl(cand_path, candidates)

    line_sha: Dict[str, List[Dict[str, Any]]] = {}
    for name, path, rows in [
        ("recall_bench_v2_jobs.jsonl", jobs_path, jobs),
        ("recall_bench_v2_candidates.jsonl", cand_path, candidates),
    ]:
        raw_lines = path.read_text(encoding="utf-8").splitlines()
        entries = []
        for i, line in enumerate(raw_lines, 1):
            row = rows[i - 1]
            entries.append(
                {
                    "line": i,
                    "id": row["id"],
                    "sha256": sha256_text(line),
                }
            )
        line_sha[name] = entries

    manifest = {
        "dataset": DATASET_NAME,
        "version": DATASET_VERSION,
        "seed": SEED,
        "generator": "ml/benchmarks/exp3_hybrid_recall_faiss/gen_dataset.py",
        "format": "jsonl (jobs with inline qrels 0/1/2 + candidates)",
        "line_sha256_scope": "sha256 of the exact JSONL line bytes without trailing newline",
        "split_rule": "strictly by job within each domain: 16 val jobs, 24 test jobs; shared 240-candidate pool",
        "grade_definitions": {
            "2": "same domain + same seniority + years>=min_years + all core skills",
            "1": "partial match: missing one core skill, seniority/years mismatch, or cross-domain partial skill overlap",
            "0": "hard negative (same direction missing core skills) or irrelevant",
        },
        "stats": compute_stats(jobs, candidates),
        "files": {
            "recall_bench_v2_jobs.jsonl": {
                "sha256": sha256_bytes(jobs_path.read_bytes()),
                "bytes": jobs_path.stat().st_size,
                "lines": len(jobs),
            },
            "recall_bench_v2_candidates.jsonl": {
                "sha256": sha256_bytes(cand_path.read_bytes()),
                "bytes": cand_path.stat().st_size,
                "lines": len(candidates),
            },
        },
        "line_sha256": line_sha,
    }
    write_json(out_dir / "MANIFEST.json", manifest)
    return manifest


def validate_splits(jobs: List[Dict[str, Any]], candidates: List[Dict[str, Any]]) -> None:
    """Assert strict job-level split isolation and pool size invariants."""
    val_ids = {j["id"] for j in jobs if j["split"] == "val"}
    test_ids = {j["id"] for j in jobs if j["split"] == "test"}
    assert len(jobs) == 40
    assert len(val_ids) == 16, len(val_ids)
    assert len(test_ids) == 24, len(test_ids)
    assert not (val_ids & test_ids)
    assert len(candidates) == 240
    cand_ids = {c["id"] for c in candidates}
    assert len(cand_ids) == 240
    for j in jobs:
        assert set(j["qrels"].keys()) == cand_ids, f"qrels incomplete for {j['id']}"
        assert all(v in (0, 1, 2) for v in j["qrels"].values())


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate recall_bench_v2 dataset deterministically")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    args = parser.parse_args(argv)
    manifest = generate(args.out_dir)
    print(
        canonical_json(
            {
                "dataset": manifest["dataset"],
                "stats": {
                    "jobs": manifest["stats"]["jobs"],
                    "candidates": manifest["stats"]["candidates"],
                    "val": {
                        "jobs": manifest["stats"]["splits"]["val"]["jobs"],
                        "grades": manifest["stats"]["splits"]["val"]["grade_distribution"],
                        "min_grade2": manifest["stats"]["splits"]["val"]["min_grade2_per_job"],
                    },
                    "test": {
                        "jobs": manifest["stats"]["splits"]["test"]["jobs"],
                        "grades": manifest["stats"]["splits"]["test"]["grade_distribution"],
                        "min_grade2": manifest["stats"]["splits"]["test"]["min_grade2_per_job"],
                    },
                },
                "files": {k: v["sha256"] for k, v in manifest["files"].items()},
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
