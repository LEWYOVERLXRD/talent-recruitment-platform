"""混合语义召回（以岗找人 Top-K）：本机 BGE 向量 + 已核对技能 + 基础条件的可解释打分。

安全红线：
- 先做权限 SQL 过滤（岗位有效承接 + candidate_visibility 双约束）再进入打分；
- 外部向量服务调用前先 db.rollback() 释放数据库事务；
- 送入 /embed 的文本一律先经 _sanitize_text 脱敏，日志不打印正文。
"""
import hashlib
import json
import logging
import math
import re
import threading
import time
from collections import OrderedDict

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.observability import record_embed_cache
from app.core.redis_client import get_redis
from app.models import (
    Candidate,
    Job,
    JobAssignment,
    ParseStatus,
    Resume,
    ResumeSkill,
    Skill,
    ServiceProvider,
    User,
    UserRole,
)
from app.schemas.recall import (
    CandidateRecallRequest,
    CandidateRecallResponse,
    RecallCandidateItem,
)
from app.services.candidate_access import candidate_visibility
from app.utils.text_sanitize import sanitize_text as _sanitize_text
from app.services.job_access import provider_scope, task_visibility

logger = logging.getLogger(__name__)

_RECALL_ROLES = (UserRole.headhunter, UserRole.admin)

_RESUME_TEXT_CHARS = 1800

# 内置常见技术词表：岗位关键词兜底抽取（大小写不敏感匹配，供 skill 分与前端透明展示）
_COMMON_TECH_TERMS = [
    "Python", "Java", "Go", "C++", "SQL", "Redis", "Kafka", "MySQL", "PostgreSQL",
    "MongoDB", "Docker", "Kubernetes", "K8s", "LoRA", "PEFT", "PyTorch", "TensorFlow",
    "FastAPI", "Django", "Flask", "Spring", "Vue", "React", "TypeScript", "Linux",
    "微服务", "分布式", "高并发", "缓存", "云原生", "容器", "编排", "中间件", "消息队列",
    "机器学习", "深度学习", "大模型", "自然语言处理", "推荐系统", "数据仓库",
]

_LEXICAL_FALLBACK_MODEL = "tfidf-char-ngram-fallback"
_DEFAULT_EMBED_MODEL = "BAAI/bge-small-zh-v1.5"

# 进程内线程安全向量 LRU：命中缓存的文本不再外发 worker
_EMBED_CACHE_MAX = 2048
_EMBED_CACHE: "OrderedDict[str, list]" = OrderedDict()
_EMBED_CACHE_LOCK = threading.Lock()
_LAST_EMBED_MODEL = _DEFAULT_EMBED_MODEL

_ZH_RUN = re.compile(r"[\u4e00-\u9fff]+")
_EN_WORD = re.compile(r"[a-z0-9]+")
_ASCII_TERM = re.compile(r"[a-z0-9][a-z0-9+#.]*")


# ---------------------------------------------------------------- 权限与数据预取


def _require_recall_access(current_user: User) -> None:
    if not current_user.enabled or current_user.role not in _RECALL_ROLES:
        raise HTTPException(403, "仅平台猎头或管理员可使用混合语义召回")


def _load_candidate_pool(db: Session, *, current_user: User, job: Job) -> list[Candidate]:
    """权限前置过滤候选人池：admin 只取猎头人才库；猎头取有效承接主体 ∋ 可见候选人。"""
    if current_user.role == UserRole.admin:
        return db.query(Candidate).filter(
            candidate_visibility(current_user), Candidate.provider_id.is_not(None)
        ).order_by(Candidate.id).all()
    rows = db.query(JobAssignment.provider_id).join(
        ServiceProvider, ServiceProvider.id == JobAssignment.provider_id
    ).filter(
        JobAssignment.job_id == job.id,
        JobAssignment.status == "active",
        JobAssignment.job_version == job.version,
        provider_scope(current_user, owner=JobAssignment.owner_user_id),
    ).all()
    allowed = {row[0] for row in rows if row[0] is not None}
    return db.query(Candidate).filter(
        candidate_visibility(current_user),
        Candidate.provider_id.in_(allowed if allowed else [-1]),
    ).order_by(Candidate.id).all()


def _materialize_candidates(db: Session, candidates: list[Candidate]) -> list[dict]:
    """批量预取（in_，避免 N+1）主简历与技能，全部读入普通 dict 后即可释放事务。"""
    cand_ids = [c.id for c in candidates]
    primary_resumes: dict[int, Resume] = {}
    if cand_ids:
        rows = db.query(Resume).filter(
            Resume.candidate_id.in_(cand_ids), Resume.is_primary.is_(True)
        ).order_by(Resume.version.desc()).all()
        for row in rows:
            primary_resumes.setdefault(row.candidate_id, row)
    resume_ids = [row.id for row in primary_resumes.values()]
    skills_by_resume: dict[int, list[tuple[str, str]]] = {}
    if resume_ids:
        rows = db.query(ResumeSkill.resume_id, Skill.name, ResumeSkill.review_status).join(
            Skill, Skill.id == ResumeSkill.skill_id
        ).filter(ResumeSkill.resume_id.in_(resume_ids)).all()
        for resume_id, name, status in rows:
            skills_by_resume.setdefault(resume_id, []).append((name, status))
    profiles: list[dict] = []
    for c in candidates:
        resume = primary_resumes.get(c.id)
        profiles.append({
            "id": c.id,
            "name": c.name or "",
            "current_position": c.current_position,
            "current_company": c.current_company,
            "years_of_experience": c.years_of_experience,
            "education": c.education,
            "expected_location": c.expected_location,
            "resume_id": resume.id if resume else None,
            "parsed": bool(resume and resume.parse_status == ParseStatus.success),
            "parsed_text": (resume.parsed_text or "") if resume else "",
            "skills": skills_by_resume.get(resume.id, []) if resume else [],
        })
    return profiles


def _job_query_text(job_data: dict) -> str:
    parts = [job_data.get(key) for key in ("title", "department", "location", "requirements", "description")]
    return _sanitize_text(" ".join(str(part) for part in parts if part))


def _candidate_profile_text(profile: dict) -> str:
    parts = [profile["current_position"], profile["current_company"], profile["education"]]
    if profile["years_of_experience"] is not None:
        parts.append(f"{profile['years_of_experience']}年经验")
    parts.append(profile["expected_location"])
    seen: set[str] = set()
    for name, status in profile["skills"]:
        if status == "rejected" or not name or name in seen:
            continue
        seen.add(name)
        parts.append(name)
    parts.append(profile["parsed_text"][:_RESUME_TEXT_CHARS])
    cleaned = _sanitize_text(" ".join(str(part) for part in parts if part))
    return cleaned or (profile["name"].strip() if profile.get("name") else "") or "未完善简历候选人"


# ---------------------------------------------------------------- 向量编码（含 LRU 与降级）


def _embed_cache_get(key: str):
    with _EMBED_CACHE_LOCK:
        if key in _EMBED_CACHE:
            _EMBED_CACHE.move_to_end(key)
            return _EMBED_CACHE[key]
        return None


def _embed_cache_put(key: str, vector: list) -> None:
    with _EMBED_CACHE_LOCK:
        _EMBED_CACHE[key] = vector
        _EMBED_CACHE.move_to_end(key)
        while len(_EMBED_CACHE) > _EMBED_CACHE_MAX:
            _EMBED_CACHE.popitem(last=False)


# ---------------------------------------------------------------- L2 Redis 共享向量缓存


def _embed_l2_model() -> str:
    return _LAST_EMBED_MODEL or _DEFAULT_EMBED_MODEL


def _embed_l2_key(model: str, text_hash: str) -> str:
    """L2 键：embed:v1:{model}:{text_sha256}（text_hash 已包含 query/doc 作用域）。"""
    return f"embed:v1:{model}:{text_hash}"


def _embed_l2_get(model: str, text_hash: str) -> list | None:
    """读取 L2 Redis 向量缓存；未配置、未命中或任何异常均返回 None（静默降级）。"""
    client = get_redis()
    if client is None:
        return None
    try:
        raw = client.get(_embed_l2_key(model, text_hash))
    except Exception as exc:  # noqa: BLE001 - Redis 异常静默降级
        logger.debug("[recall] BGE 向量 L2 Redis 读取失败，静默降级：%s", type(exc).__name__)
        return None
    if raw is None:
        record_embed_cache("l2_redis", "miss")
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, list) or not data:
            raise ValueError("invalid cached vector")
        vector = [float(value) for value in data]
    except Exception:  # noqa: BLE001 - 损坏缓存按未命中处理
        record_embed_cache("l2_redis", "miss")
        return None
    record_embed_cache("l2_redis", "hit")
    return vector


def _embed_l2_put_many(model: str, items: list[tuple[str, list]]) -> None:
    """回写 L2 Redis 向量缓存；TTL 取 EMBED_CACHE_TTL_SECONDS，异常静默降级。"""
    if not items:
        return
    client = get_redis()
    if client is None:
        return
    try:
        ttl = int(getattr(settings, "EMBED_CACHE_TTL_SECONDS", 86400) or 86400)
    except (TypeError, ValueError):
        ttl = 86400
    try:
        for text_hash, vector in items:
            client.set(
                _embed_l2_key(model, text_hash),
                json.dumps(vector, separators=(",", ":")),
                ex=ttl,
            )
    except Exception as exc:  # noqa: BLE001 - 写缓存失败不影响主流程
        logger.debug("[recall] BGE 向量 L2 Redis 写入失败，静默降级：%s", type(exc).__name__)


def _embed_texts(embed_url: str, texts: list[str], *, is_query: bool) -> tuple[list | None, str | None]:
    """调用本机 worker 的 /embed 批量编码；L1 LRU → L2 Redis 依次命中，命中的文本不再外发。

    返回 (与 texts 对齐的向量列表, model)；任何失败都返回 (None, None) 由上层降级词面检索。
    """
    scope = "q" if is_query else "d"
    keys = [hashlib.sha256(f"{scope}:{text}".encode("utf-8")).hexdigest() for text in texts]
    vectors: list = [None] * len(texts)
    l2_model = _embed_l2_model()
    for i, key in enumerate(keys):
        cached = _embed_cache_get(key)
        if cached is not None:
            record_embed_cache("l1_memory", "hit")
            vectors[i] = cached
            continue
        record_embed_cache("l1_memory", "miss")
        l2_vector = _embed_l2_get(l2_model, key)
        if l2_vector is not None:
            # L2 命中：回填 L1，避免重复访问 Redis 与 worker
            _embed_cache_put(key, l2_vector)
            vectors[i] = l2_vector
    pending = [i for i in range(len(texts)) if vectors[i] is None]
    model = None
    if pending:
        for batch_start in range(0, len(pending), 128):
            batch_indices = pending[batch_start:batch_start + 128]
            payload_texts = [texts[i] for i in batch_indices]
            try:
                resp = httpx.post(
                    f"{embed_url.rstrip('/')}/embed",
                    json={"texts": payload_texts, "is_query": is_query},
                    timeout=getattr(settings, "EMBED_WORKER_TIMEOUT_SECONDS", 15.0),
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception:
                logger.warning(
                    "[recall] 本机向量服务 /embed 调用失败（is_query=%s，未命中 %d 条），自动降级词面检索",
                    is_query, len(payload_texts),
                )
                return None, None
            fetched = data.get("vectors") if isinstance(data, dict) else None
            model = data.get("model") if isinstance(data, dict) else None
            if (not isinstance(fetched, list) or len(fetched) != len(payload_texts)
                    or not all(isinstance(vec, (list, tuple)) and vec for vec in fetched)):
                logger.warning("[recall] 本机向量服务 /embed 响应结构异常（is_query=%s），自动降级词面检索", is_query)
                return None, None
            if isinstance(model, str) and model.strip():
                global _LAST_EMBED_MODEL
                _LAST_EMBED_MODEL = model.strip()
                write_model = _LAST_EMBED_MODEL
            else:
                model = None
                write_model = _embed_l2_model()
            l2_items: list[tuple[str, list]] = []
            for i, vec in zip(batch_indices, fetched):
                float_vec = [float(value) for value in vec]
                _embed_cache_put(keys[i], float_vec)
                vectors[i] = float_vec
                l2_items.append((keys[i], float_vec))
            # 成功后回写 L1 与 L2（Redis 未配置/异常时静默降级）
            _embed_l2_put_many(write_model, l2_items)
    if any(vector is None for vector in vectors):
        return None, None
    return vectors, (model or _LAST_EMBED_MODEL)


def _cosine(vec_a: list, vec_b: list) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


# ---------------------------------------------------------------- 词面降级：中文 2-gram + 英文词项 TF-IDF


def _lexical_tokens(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens: list[str] = []
    for run in _ZH_RUN.findall(lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    tokens.extend(_EN_WORD.findall(_ZH_RUN.sub(" ", lowered)))
    return tokens


def _tfidf_cosines(query_text: str, doc_texts: list[str]) -> list[float]:
    docs = [_lexical_tokens(text) for text in doc_texts]
    query = _lexical_tokens(query_text)
    total = len(docs) + 1
    df: dict[str, int] = {}
    for tokens in docs + [query]:
        for term in set(tokens):
            df[term] = df.get(term, 0) + 1

    def vectorize(tokens: list[str]) -> dict[str, float]:
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        size = max(1, len(tokens))
        return {
            term: (count / size) * (math.log((total + 1) / (df.get(term, 0) + 1)) + 1.0)
            for term, count in counts.items()
        }

    def sparse_cosine(vec_a: dict[str, float], vec_b: dict[str, float]) -> float:
        if len(vec_a) > len(vec_b):
            vec_a, vec_b = vec_b, vec_a
        dot = sum(value * vec_b.get(term, 0.0) for term, value in vec_a.items())
        norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
        norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
        if norm_a <= 0.0 or norm_b <= 0.0:
            return 0.0
        return max(0.0, min(1.0, dot / (norm_a * norm_b)))

    query_vec = vectorize(query)
    return [sparse_cosine(query_vec, vectorize(tokens)) for tokens in docs]


# ---------------------------------------------------------------- 岗位关键词与技能命中


def _normalize_term(term: str) -> str:
    return (term or "").strip().lower()


def _term_in_text(term: str, text_lower: str) -> bool:
    if not term:
        return False
    if _ASCII_TERM.fullmatch(term):
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text_lower) is not None
    return term in text_lower


def _extract_job_keywords(job_text: str, skill_table_terms: list[str], pool_terms: list[str]) -> list[str]:
    """岗位技能词 = skills 表全部技能词 + 池内候选人非 rejected 技能词 + 内置常见技术词表，
    在岗位文本（小写化）中大小写不敏感匹配去重。"""
    text_lower = job_text.lower()
    matched: dict[str, str] = {}
    for term in skill_table_terms + pool_terms + _COMMON_TECH_TERMS:
        cleaned = (term or "").strip()
        key = _normalize_term(cleaned)
        if not key or len(key) > 60 or key in matched:
            continue
        if _term_in_text(key, text_lower):
            matched[key] = cleaned
    return list(matched.values())


def _match_candidate_skills(skills: list[tuple[str, str]], job_keywords: list[str]) -> tuple[list[str], list[str], list[str]]:
    confirmed: dict[str, str] = {}
    unreviewed: dict[str, str] = {}
    rejected: dict[str, str] = {}
    display = {_normalize_term(term): term for term in job_keywords}
    for name, status in skills:
        key = _normalize_term(name)
        if not key or key not in display:
            continue
        bucket = {"confirmed": confirmed, "unreviewed": unreviewed}.get(status)
        if bucket is not None:
            bucket.setdefault(key, display[key])
        elif status == "rejected":
            rejected.setdefault(key, display[key])
    return list(confirmed.values()), list(unreviewed.values()), list(rejected.values())


def _location_matches(job_location, expected_location) -> bool:
    job_loc = (job_location or "").strip()
    expected = (expected_location or "").strip()
    if not job_loc:
        return True
    if not expected:
        return False
    return job_loc in expected or expected in job_loc


def _reason_summary(
    semantic_score: float,
    confirmed: list[str],
    unreviewed: list[str],
    rejected: list[str],
    *,
    is_semantic_backend: bool = True,
) -> str:
    label = "语义相似度" if is_semantic_backend else "词面相似度"
    segments = [f"{label} {semantic_score:.1f}%"]
    if confirmed:
        segments.append(f"命中已确认技能 {'、'.join(confirmed)}")
    if unreviewed:
        segments.append(f"待核对技能 {'、'.join(unreviewed)}")
    if rejected:
        segments.append(f"已排除驳回技能 {'、'.join(rejected)}")
    return "，".join(segments)


# ---------------------------------------------------------------- 主入口


def recall_candidates_for_job(
    db: Session, *, current_user: User, job_id: int, payload: CandidateRecallRequest
) -> CandidateRecallResponse:
    started = time.perf_counter()
    _require_recall_access(current_user)
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "招聘需求不存在")
    if current_user.role == UserRole.headhunter:
        if db.query(Job).filter(Job.id == job_id, task_visibility(current_user)).first() is None:
            raise HTTPException(403, "未承接该招聘需求或承接已失效，无法召回候选人")

    # 权限前置过滤后的候选人池
    candidates = _load_candidate_pool(db, current_user=current_user, job=job)
    pool_size = len(candidates)
    profiles = _materialize_candidates(db, candidates)
    job_data = {
        "id": job.id, "version": job.version, "title": job.title,
        "department": job.department, "location": job.location,
        "requirements": job.requirements, "description": job.description,
    }
    skill_table_terms = [name for (name,) in db.query(Skill.name).all()]
    # 只读数据已全部读入内存：先释放事务连接，再做外部向量调用
    db.rollback()

    mode = payload.mode
    job_text = _job_query_text(job_data)
    cand_texts = [_candidate_profile_text(profile) for profile in profiles]

    # 向量编码与自动降级
    embed_url = (getattr(settings, "EMBED_WORKER_URL", "") or "").strip() or (getattr(settings, "SKILL_WORKER_URL", "") or "").strip()
    retrieval_backend = "lexical_fallback"
    model_used = _LEXICAL_FALLBACK_MODEL
    semantic_scores: list[float] | None = None
    if mode in ("hybrid", "semantic") and embed_url and profiles and job_text:
        job_vecs, _ = _embed_texts(embed_url, [job_text], is_query=True)
        cand_vecs, embed_model = _embed_texts(embed_url, cand_texts, is_query=False)
        if job_vecs and cand_vecs is not None:
            job_vec = job_vecs[0]
            semantic_scores = [round(_cosine(job_vec, vec) * 100.0, 1) for vec in cand_vecs]
            retrieval_backend = "bge_local"
            model_used = embed_model or _DEFAULT_EMBED_MODEL
    if semantic_scores is None:
        lexical = _tfidf_cosines(job_text, cand_texts)
        semantic_scores = [round(score * 100.0, 1) for score in lexical]

    # 岗位关键词与三路打分
    pool_terms = [name for profile in profiles for name, status in profile["skills"] if status != "rejected"]
    job_keywords = _extract_job_keywords(job_text, skill_table_terms, pool_terms)

    scored: list[dict] = []
    for index, profile in enumerate(profiles):
        semantic_score = semantic_scores[index]
        confirmed, unreviewed, rejected = _match_candidate_skills(profile["skills"], job_keywords)
        has_extracted_skills = bool(profile["skills"])
        skill_score = round(min(1.0, (
            len(confirmed) * 1.0 + len(unreviewed) * 0.6
        ) / max(1, len(job_keywords))) * 100.0, 1)
        meta = 0.0
        if profile["parsed"]:
            meta += 0.5
        if _location_matches(job_data["location"], profile["expected_location"]):
            meta += 0.3
        if profile["current_position"] or profile["years_of_experience"] is not None:
            meta += 0.2
        meta_score = round(min(1.0, meta) * 100.0, 1)
        if mode == "hybrid" and has_extracted_skills and job_keywords:
            primary = 0.55 * semantic_score + 0.35 * skill_score + 0.10 * meta_score
        elif mode == "hybrid":
            primary = 0.85 * semantic_score + 0.15 * meta_score
        else:  # semantic / lexical 模式直接按对应检索相似度排序
            primary = semantic_score
        scored.append({
            "profile": profile,
            "semantic_score": semantic_score,
            "skill_score": skill_score,
            "meta_score": meta_score,
            "hybrid_score": round(primary, 1),
            "confirmed": confirmed,
            "unreviewed": unreviewed,
            "rejected": rejected,
            "has_extracted_skills": has_extracted_skills,
        })

    scored.sort(key=lambda row: row["hybrid_score"], reverse=True)
    items = [
        RecallCandidateItem(
            candidate_id=row["profile"]["id"],
            candidate_name=row["profile"]["name"],
            current_position=row["profile"]["current_position"],
            current_company=row["profile"]["current_company"],
            years_of_experience=row["profile"]["years_of_experience"],
            education=row["profile"]["education"],
            expected_location=row["profile"]["expected_location"],
            primary_resume_id=row["profile"]["resume_id"],
            primary_resume_parsed=row["profile"]["parsed"],
            hybrid_score=row["hybrid_score"],
            semantic_score=row["semantic_score"],
            skill_score=row["skill_score"],
            meta_score=row["meta_score"],
            matched_confirmed_skills=row["confirmed"],
            matched_unreviewed_skills=row["unreviewed"],
            excluded_rejected_skills=row["rejected"],
            has_extracted_skills=row["has_extracted_skills"],
            reason_summary=_reason_summary(
                row["semantic_score"],
                row["confirmed"],
                row["unreviewed"],
                row["rejected"],
                is_semantic_backend=(retrieval_backend == "bge_local"),
            ),
        )
        for row in scored[: payload.top_k]
    ]

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 1)
    return CandidateRecallResponse(
        job_id=job_data["id"],
        job_version=job_data["version"],
        job_title=job_data["title"],
        mode=mode,
        retrieval_backend=retrieval_backend,
        model_used=model_used,
        pool_size=pool_size,
        elapsed_ms=elapsed_ms,
        job_keywords=job_keywords,
        items=items,
    )
