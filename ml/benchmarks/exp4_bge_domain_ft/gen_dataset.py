"""Deterministic generator for Exp4 BGE domain contrastive training triplets.

Produces >= 1000 ``(jd_text, pos_resume, hard_neg_resume)`` triplets with hard
negatives of two kinds:
- ``missing_core_skill``: same direction but missing core skills;
- ``negated_experience``: missing a core skill and explicitly stating only
  conceptual knowledge / no production use.

Zero-overlap guarantee with the frozen Exp3 test set: all IDs use the ``bt_``
namespace, all template families use ``bt_``, texts use distinct templates and
prefixes; ``generate()`` validates zero overlap against the frozen Exp3 files
(job ids of the test split, all candidate ids, template families and exact
texts) and raises if any intersection is non-empty.

Usage::

    python ml/benchmarks/exp4_bge_domain_ft/gen_dataset.py
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ml.benchmarks.common import (  # noqa: E402
    canonical_json,
    load_jsonl,
    sha256_bytes,
    sha256_text,
    write_json,
    write_jsonl,
)
from ml.benchmarks.exp3_hybrid_recall_faiss.gen_dataset import (  # noqa: E402
    DOMAIN_CN,
    DOMAIN_ORDER,
    DOMAIN_SKILLS,
    SKILL_ALIASES,
)

DATASET_NAME = "bge_train_triplets"
DATASET_VERSION = "1.0.0"
SEED = 20261119
N_TRIPLETS = 1080
DEFAULT_OUT_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_EXP3_DATA_DIR = (
    Path(__file__).resolve().parents[1] / "exp3_hybrid_recall_faiss" / "data"
)

# Distinct from Exp3 project/theme naming to avoid any text-level overlap.
BT_PROJECTS = {
    "backend": ["会员权益系统", "供应链协同平台", "门店收银后台"],
    "ai": ["简历解析助手", "客服对话机器人", "图像质检模型"],
    "frontend": ["数据看板门户", "移动端商城页面", "低代码配置平台"],
    "data": ["用户画像数仓", "经营分析数据集市", "埋点采集链路"],
    "infra": ["灰度发布系统", "日志聚合平台", "多机房容灾体系"],
    "fullstack": ["供应商协作门户", "内部审批工作台", "知识库管理站点"],
}
BT_TITLES = {
    "backend": {"senior": "资深服务端研发工程师", "junior": "服务端研发工程师（应届）"},
    "ai": {"senior": "资深算法工程师", "junior": "算法工程师（应届）"},
    "frontend": {"senior": "资深前端工程师", "junior": "前端工程师（应届）"},
    "data": {"senior": "资深数据研发工程师", "junior": "数据研发工程师（应届）"},
    "infra": {"senior": "资深平台工程师", "junior": "平台工程师（应届）"},
    "fullstack": {"senior": "资深全栈工程师", "junior": "全栈工程师（应届）"},
}
BT_JOB_TEMPLATES = [
    "【招聘需求】{title}（{seniority_cn}，{min_years} 年以上经验）：负责{project}的研发工作，"
    "要求熟练掌握 {core}，具备 {bonus} 相关经验者优先。",
    "【岗位说明】我们正在招聘{title}，方向为{domain_cn}，工作内容围绕{project}展开。"
    "硬性要求：熟悉 {core}；加分项：了解 {bonus}。经验要求 {min_years} 年以上。",
    "【职位描述】{title}（{domain_cn}方向）。你将参与{project}建设，"
    "需精通 {core}，并熟悉 {bonus} 中的至少两项，{min_years} 年以上相关经验。",
]
BT_POS_TEMPLATES = [
    "【候选人履历】{years} 年{domain_cn}从业经历，{seniority_cn}。"
    "在{project}中主导研发，熟练运用 {skills}，交付质量稳定。",
    "【候选人履历】{seniority_cn}，累计 {years} 年{domain_cn}经验。"
    "曾负责{project}核心模块，技术栈包括 {skills}，能够独立完成方案设计。",
    "【候选人履历】从事{domain_cn}工作 {years} 年，{seniority_cn}，"
    "在{project}中实际使用 {skills} 完成多个迭代，熟悉线上问题排查。",
]
BT_NEG_TEMPLATES = {
    "missing_core_skill": [
        "【候选人履历】{years} 年{domain_cn}经历，{seniority_cn}。"
        "参与过{project}的辅助模块，主要使用 {skills}，核心技能栈与岗位要求存在差距。",
        "【候选人履历】{seniority_cn}，{years} 年{domain_cn}经验。"
        "在{project}中负责外围功能，接触过 {skills}，很少涉及岗位核心组件。",
    ],
    "negated_experience": [
        "【候选人履历】{years} 年{domain_cn}经历，{seniority_cn}。"
        "在{project}中实际使用 {skills}。本人仅了解 {negated} 的概念，未在生产环境使用过。",
        "【候选人履历】{seniority_cn}，{years} 年{domain_cn}经验。"
        "负责过{project}的部分工作，实际使用 {skills}；对 {negated} 只阅读过文档，没有实际项目经验。",
    ],
}


def _alias(rng: random.Random, skill: str) -> str:
    return rng.choice(SKILL_ALIASES[skill])


def _join_aliases(rng: random.Random, skills: List[str]) -> str:
    words = [_alias(rng, s) for s in skills]
    if not words:
        return ""
    if len(words) == 1:
        return words[0]
    return "、".join(words[:-1]) + " 以及 " + words[-1]


def generate_triplets(seed: int = SEED, n_triplets: int = N_TRIPLETS) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    triplets: List[Dict[str, Any]] = []
    for idx in range(n_triplets):
        domain = DOMAIN_ORDER[idx % len(DOMAIN_ORDER)]
        pool = list(DOMAIN_SKILLS[domain])
        shuffled = pool[:]
        rng.shuffle(shuffled)
        core = shuffled[:3]
        bonus = [s for s in shuffled[3:] if s not in core][:3]
        other = [s for s in pool if s not in core and s not in bonus]
        seniority = "senior" if idx % 2 == 0 else "junior"
        seniority_cn = "资深" if seniority == "senior" else "初级"
        min_years = (4 + rng.randint(0, 2)) if seniority == "senior" else (1 + rng.randint(0, 1))
        pos_years = min_years + rng.randint(0, 2)
        project = rng.choice(BT_PROJECTS[domain])
        title = BT_TITLES[domain][seniority]
        hard_neg_type = "negated_experience" if idx % 2 == 0 else "missing_core_skill"

        job_family = f"bt_{domain}_job_v{idx % len(BT_JOB_TEMPLATES)}"
        pos_family = f"bt_{domain}_pos_v{idx % len(BT_POS_TEMPLATES)}"
        neg_family = f"bt_{domain}_neg_{hard_neg_type}_v{idx % 2}"
        pair_family = f"bt_{domain}_pair_{hard_neg_type}_v{idx % 2}"

        jd_text = BT_JOB_TEMPLATES[idx % len(BT_JOB_TEMPLATES)].format(
            title=title,
            seniority_cn=seniority_cn,
            min_years=min_years,
            project=project,
            domain_cn=DOMAIN_CN[domain],
            core=_join_aliases(rng, core),
            bonus=_join_aliases(rng, bonus),
        )

        # positive resume: all core skills + bonus + extra
        pos_skills = core + bonus[:2] + rng.sample(other, k=min(2, len(other)))
        pos_text = BT_POS_TEMPLATES[idx % len(BT_POS_TEMPLATES)].format(
            years=pos_years,
            seniority_cn=seniority_cn,
            domain_cn=DOMAIN_CN[domain],
            project=project,
            skills=_join_aliases(rng, pos_skills),
        )

        # hard negative: same direction
        neg_years = pos_years if idx % 3 else max(1, pos_years - 1)
        neg_seniority_cn = seniority_cn
        if hard_neg_type == "missing_core_skill":
            neg_skills = bonus[:2] + rng.sample(other, k=min(3, len(other)))
            neg_text = BT_NEG_TEMPLATES["missing_core_skill"][idx % 2].format(
                years=neg_years,
                seniority_cn=neg_seniority_cn,
                domain_cn=DOMAIN_CN[domain],
                project=project,
                skills=_join_aliases(rng, neg_skills),
            )
            negated = None
        else:
            missing_core = core[rng.randrange(len(core))]
            kept_core = [s for s in core if s != missing_core]
            neg_skills = kept_core + bonus[:2]
            negated = _alias(rng, missing_core)
            neg_text = BT_NEG_TEMPLATES["negated_experience"][idx % 2].format(
                years=neg_years,
                seniority_cn=neg_seniority_cn,
                domain_cn=DOMAIN_CN[domain],
                project=project,
                skills=_join_aliases(rng, neg_skills),
                negated=negated,
            )

        triplets.append(
            {
                "id": f"bt_t{idx + 1:04d}",
                "family": pair_family,
                "template_families": {
                    "job": job_family,
                    "pos": pos_family,
                    "neg": neg_family,
                },
                "job_id": f"bt_j{idx + 1:04d}",
                "pos_candidate_id": f"bt_p{idx + 1:04d}",
                "neg_candidate_id": f"bt_n{idx + 1:04d}",
                "domain": domain,
                "seniority": seniority,
                "min_years": min_years,
                "hard_neg_type": hard_neg_type,
                "negated_skill": negated,
                "job_family": job_family,
                "pos_family": pos_family,
                "neg_family": neg_family,
                "jd_text": jd_text,
                "pos_resume": pos_text,
                "hard_neg_resume": neg_text,
            }
        )
    return triplets


def check_overlap_with_exp3(
    triplets: List[Dict[str, Any]], exp3_data_dir: Path
) -> Dict[str, int]:
    """Validate zero overlap with the frozen Exp3 test benchmark.

    Raises ``AssertionError`` on any overlap; returns counts (all zero).
    """
    jobs_path = exp3_data_dir / "recall_bench_v2_jobs.jsonl"
    cand_path = exp3_data_dir / "recall_bench_v2_candidates.jsonl"
    if not jobs_path.exists() or not cand_path.exists():
        raise FileNotFoundError(f"Exp3 frozen dataset not found in {exp3_data_dir}")
    jobs = load_jsonl(jobs_path)
    cands = load_jsonl(cand_path)
    test_jobs = [j for j in jobs if j["split"] == "test"]
    exp3_test_job_ids = {j["id"] for j in test_jobs}
    exp3_all_job_ids = {j["id"] for j in jobs}
    exp3_cand_ids = {c["id"] for c in cands}
    exp3_families: Set[str] = set()
    for j in test_jobs:
        exp3_families.add(j.get("family", ""))
    for c in cands:
        exp3_families.add(c.get("family", ""))
    exp3_families.discard("")

    bt_job_ids = {t["job_id"] for t in triplets}
    bt_cand_ids = {t["pos_candidate_id"] for t in triplets} | {t["neg_candidate_id"] for t in triplets}
    bt_families: Set[str] = set()
    for t in triplets:
        bt_families.add(t["family"])
        bt_families.update(t["template_families"].values())
        bt_families.update([t["job_family"], t["pos_family"], t["neg_family"]])

    exp3_texts: Set[str] = {j["text"] for j in test_jobs} | {c["text"] for c in cands}
    bt_texts: Set[str] = set()
    for t in triplets:
        bt_texts.update([t["jd_text"], t["pos_resume"], t["hard_neg_resume"]])

    overlap = {
        "exp3_test_job_ids": len(bt_job_ids & exp3_test_job_ids),
        "exp3_all_job_ids": len(bt_job_ids & exp3_all_job_ids),
        "exp3_candidate_ids": len(bt_cand_ids & exp3_cand_ids),
        "exp3_families": len(bt_families & exp3_families),
        "exp3_texts": len(bt_texts & exp3_texts),
    }
    if any(v != 0 for v in overlap.values()):
        raise AssertionError(f"Exp4/Exp3 overlap detected: {overlap}")
    return overlap


def generate(out_dir: Path | str | None = None, exp3_data_dir: Path | str | None = None) -> Dict[str, Any]:
    out_dir = Path(out_dir) if out_dir is not None else DEFAULT_OUT_DIR
    exp3_dir = Path(exp3_data_dir) if exp3_data_dir is not None else DEFAULT_EXP3_DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    triplets = generate_triplets(SEED, N_TRIPLETS)
    overlap = check_overlap_with_exp3(triplets, exp3_dir)

    path = out_dir / "bge_train_triplets.jsonl"
    write_jsonl(path, triplets)
    raw_lines = path.read_text(encoding="utf-8").splitlines()
    line_sha = [
        {"line": i, "id": triplets[i - 1]["id"], "sha256": sha256_text(line)}
        for i, line in enumerate(raw_lines, 1)
    ]

    domains: Dict[str, int] = {}
    types: Dict[str, int] = {}
    families: Set[str] = set()
    for t in triplets:
        domains[t["domain"]] = domains.get(t["domain"], 0) + 1
        types[t["hard_neg_type"]] = types.get(t["hard_neg_type"], 0) + 1
        families.add(t["family"])
    manifest = {
        "dataset": DATASET_NAME,
        "version": DATASET_VERSION,
        "seed": SEED,
        "generator": "ml/benchmarks/exp4_bge_domain_ft/gen_dataset.py",
        "format": "jsonl: (jd_text, pos_resume, hard_neg_resume) triplets",
        "line_sha256_scope": "sha256 of the exact JSONL line bytes without trailing newline",
        "stats": {
            "triplets": len(triplets),
            "domains": dict(sorted(domains.items())),
            "hard_neg_types": dict(sorted(types.items())),
            "unique_job_ids": len({t["job_id"] for t in triplets}),
            "unique_pos_candidate_ids": len({t["pos_candidate_id"] for t in triplets}),
            "unique_neg_candidate_ids": len({t["neg_candidate_id"] for t in triplets}),
            "families": sorted(families),
        },
        "exp3_test_overlap": overlap,
        "files": {
            "bge_train_triplets.jsonl": {
                "sha256": sha256_bytes(path.read_bytes()),
                "bytes": path.stat().st_size,
                "lines": len(triplets),
            }
        },
        "line_sha256": line_sha,
    }
    write_json(out_dir / "MANIFEST.json", manifest)
    return manifest


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Exp4 BGE triplet dataset deterministically")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--exp3-data-dir", default=str(DEFAULT_EXP3_DATA_DIR))
    args = parser.parse_args(argv)
    manifest = generate(args.out_dir, args.exp3_data_dir)
    print(
        canonical_json(
            {
                "dataset": manifest["dataset"],
                "stats": manifest["stats"],
                "overlap": manifest["exp3_test_overlap"],
                "file": manifest["files"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
