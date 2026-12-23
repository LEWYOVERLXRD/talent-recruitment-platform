"""混合语义召回（以岗找人 Top-K）：权限前置、脱敏、引擎降级与三模式排序的隔离测试。"""
from datetime import datetime
from types import SimpleNamespace as NS

import pytest

from app.models import (
    Candidate,
    Job,
    JobAssignment,
    ParseStatus,
    Resume,
    ResumeSkill,
    Skill,
    ServiceProvider,
)
from app.services import recall_service
from test_permissions import client_for, db

RECALL_URL = "/api/v1/jobs/10/recall-candidates"

_ITEM_FIELDS = {
    "candidate_id", "candidate_name", "current_position", "current_company",
    "years_of_experience", "education", "expected_location", "primary_resume_id",
    "primary_resume_parsed", "hybrid_score", "semantic_score", "skill_score",
    "meta_score", "matched_confirmed_skills", "matched_unreviewed_skills",
    "excluded_rejected_skills", "has_extracted_skills", "reason_summary",
}


@pytest.fixture(autouse=True)
def _reset_embed_cache():
    recall_service._EMBED_CACHE.clear()
    yield
    recall_service._EMBED_CACHE.clear()


@pytest.fixture
def recall_db(db):
    job = db.get(Job, 10)
    job.department = "平台研发部"
    job.location = "上海"
    job.requirements = "精通 Python 与 FastAPI，熟悉 Docker、Redis 与消息队列"
    job.description = "负责高并发微服务架构、分布式缓存与后端服务设计"
    profiles = {
        20: {"current_position": "资深后端工程师", "current_company": "AUDIT_TECH_A",
             "years_of_experience": 8, "education": "本科", "expected_location": "上海"},
        21: {"current_position": "Java 分布式工程师", "current_company": "AUDIT_TECH_B",
             "years_of_experience": 6, "education": "硕士", "expected_location": "上海"},
    }
    for cid, fields in profiles.items():
        for key, value in fields.items():
            setattr(db.get(Candidate, cid), key, value)
    provider2 = db.query(ServiceProvider).filter_by(user_id=2).one()
    db.add(Candidate(id=24, name="AUDIT_CANDIDATE_C", created_by=2, provider_id=provider2.id,
                     owner_user_id=2, current_position="后端工程师", years_of_experience=5,
                     expected_location="上海"))
    skills = {}
    for name in ("Python", "FastAPI", "Docker", "PyTorch"):
        row = Skill(name=name, normalized_name=name.lower())
        db.add(row)
        db.flush()
        skills[name] = row
    resume20 = Resume(candidate_id=20, file_path="SYNTHETIC_20.txt", file_type="txt", version=1,
                      parse_status=ParseStatus.success, is_primary=True, parsed_text=(
                          "八年 Python 后端开发经验，主导 FastAPI 微服务与 Redis 缓存设计，"
                          "电话 13912345678 邮箱 leak@example.com"))
    resume21 = Resume(candidate_id=21, file_path="SYNTHETIC_21.txt", file_type="txt", version=1,
                      parse_status=ParseStatus.success, is_primary=True,
                      parsed_text="六年 Java 开发经验，负责 Kafka 消息中间件与 MySQL 分库分表。")
    resume24 = Resume(candidate_id=24, file_path="SYNTHETIC_24.txt", file_type="txt", version=1,
                      parse_status=ParseStatus.success, is_primary=True,
                      parsed_text="五年 Python 后端开发经验，参与微服务与缓存治理。")
    db.add_all([resume20, resume21, resume24])
    db.flush()
    now = datetime.now()
    db.add_all([
        ResumeSkill(resume_id=resume20.id, skill_id=skills["Python"].id, evidence="Python",
                    extracted_at=now, review_status="confirmed"),
        ResumeSkill(resume_id=resume20.id, skill_id=skills["FastAPI"].id, evidence="FastAPI",
                    extracted_at=now, review_status="unreviewed"),
        ResumeSkill(resume_id=resume20.id, skill_id=skills["Docker"].id, evidence="Docker",
                    extracted_at=now, review_status="rejected"),
        ResumeSkill(resume_id=resume21.id, skill_id=skills["PyTorch"].id, evidence="PyTorch",
                    extracted_at=now, review_status="confirmed"),
        ResumeSkill(resume_id=resume24.id, skill_id=skills["Python"].id, evidence="Python",
                    extracted_at=now, review_status="unreviewed"),
    ])
    db.add(Candidate(id=23, name="AUDIT_PRIVATE_JOBSEEKER", candidate_user_id=7, created_by=7))
    db.commit()
    return db


def bge_client(monkeypatch, calls, *, vectors=None, error=None):
    """伪造 EMBED_WORKER_URL 与 httpx.post：按文本是否含 Python 决定向量方向。"""

    def fake_post(url, json=None, timeout=None):
        calls.append({"url": url, "json": json})
        if error is not None:
            raise error
        rows = vectors() if vectors else (
            [[1.0, 0.0] if "Python" in text else [0.0, 1.0] for text in json["texts"]]
        )
        return NS(raise_for_status=lambda: None,
                  json=lambda: {"model": "BAAI/bge-small-zh-v1.5", "dim": 2, "vectors": rows})

    monkeypatch.setattr(recall_service.settings, "EMBED_WORKER_URL", "http://127.0.0.1:8799", raising=False)
    monkeypatch.setattr(recall_service, "httpx", NS(post=fake_post))


# ---------------------------------------------------------------- 权限红线


@pytest.mark.parametrize("uid", [4, 7])
def test_non_recall_roles_are_rejected(recall_db, uid):
    with client_for(recall_db, uid) as client:
        assert client.post(RECALL_URL, json={}).status_code == 403


def test_unassigned_hunter_is_forbidden(recall_db):
    with client_for(recall_db, 14) as client:
        assert client.post(RECALL_URL, json={}).status_code == 403


def test_missing_job_returns_404(recall_db):
    with client_for(recall_db, 2) as client:
        assert client.post("/api/v1/jobs/999/recall-candidates", json={}).status_code == 404


def test_assigned_hunter_pool_is_provider_scoped(recall_db):
    with client_for(recall_db, 2) as client:
        response = client.post(RECALL_URL, json={"top_k": 50})
    assert response.status_code == 200
    data = response.json()
    ids = {item["candidate_id"] for item in data["items"]}
    assert ids == {20, 24}
    assert data["pool_size"] == 2
    assert ids.isdisjoint({21, 22, 23})  # 不越权捞其他主体与求职者私库


def test_other_hunter_sees_only_own_pool(recall_db):
    with client_for(recall_db, 3) as client:
        response = client.post(RECALL_URL, json={"top_k": 50})
    assert response.status_code == 200
    data = response.json()
    ids = {item["candidate_id"] for item in data["items"]}
    assert ids == {21}
    assert data["pool_size"] == 1


def test_admin_pool_covers_headhunter_library_only(recall_db):
    with client_for(recall_db, 1) as client:
        response = client.post(RECALL_URL, json={"top_k": 50})
    assert response.status_code == 200
    data = response.json()
    ids = {item["candidate_id"] for item in data["items"]}
    assert ids == {20, 21, 24}
    assert data["pool_size"] == 3
    assert ids.isdisjoint({22, 23})  # 不混入未投递求职者私库档案


# ---------------------------------------------------------------- BGE 主路径与脱敏


def test_bge_backend_ranking_and_sanitization(recall_db, monkeypatch):
    calls = []
    bge_client(monkeypatch, calls)
    with client_for(recall_db, 1) as client:
        response = client.post(RECALL_URL, json={"top_k": 10})
    assert response.status_code == 200
    data = response.json()
    assert data["retrieval_backend"] == "bge_local"
    assert data["model_used"] == "BAAI/bge-small-zh-v1.5"
    # 语义并列时：confirmed 技能权重高于 unreviewed，rejected 计 0 分
    assert [item["candidate_id"] for item in data["items"]] == [20, 24, 21]
    top = data["items"][0]
    assert top["matched_confirmed_skills"] == ["Python"]
    assert top["matched_unreviewed_skills"] == ["FastAPI"]
    assert top["excluded_rejected_skills"] == ["Docker"]
    assert top["has_extracted_skills"] is True and top["primary_resume_parsed"] is True
    assert top["skill_score"] > data["items"][1]["skill_score"]
    assert "Python" in top["reason_summary"] and "Docker" in top["reason_summary"]
    assert {"Python", "FastAPI", "Docker", "Redis"} <= set(data["job_keywords"])
    # 送往 /embed 的文本全部脱敏：不泄露手机号与邮箱
    sent = [text for call in calls for text in call["json"]["texts"]]
    assert sent and all("13912345678" not in text and "leak@example.com" not in text for text in sent)
    assert any("[已脱敏电话]" in text and "[已脱敏邮箱]" in text for text in sent)
    # 岗位文本按查询编码、候选人文本按文档编码
    assert calls[0]["url"].endswith("/embed") and calls[0]["json"]["is_query"] is True
    assert calls[-1]["json"]["is_query"] is False
    assert calls[-1]["json"]["texts"], "候选人画像必须批量送编码"


def test_semantic_mode_ranks_by_vector_similarity(recall_db, monkeypatch):
    calls = []
    bge_client(monkeypatch, calls)
    with client_for(recall_db, 1) as client:
        response = client.post(RECALL_URL, json={"mode": "semantic"})
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "semantic" and data["retrieval_backend"] == "bge_local"
    assert [item["candidate_id"] for item in data["items"]] == [20, 24, 21]
    assert data["items"][0]["hybrid_score"] == data["items"][0]["semantic_score"] == 100.0
    assert data["items"][-1]["semantic_score"] == 0.0


# ---------------------------------------------------------------- 词面降级


def test_missing_worker_url_uses_lexical_fallback(recall_db):
    with client_for(recall_db, 2) as client:
        response = client.post(RECALL_URL)  # 默认 payload：hybrid + top 10
    assert response.status_code == 200
    data = response.json()
    assert data["retrieval_backend"] == "lexical_fallback"
    assert data["model_used"] == "tfidf-char-ngram-fallback"
    scores = [item["hybrid_score"] for item in data["items"]]
    assert scores == sorted(scores, reverse=True)
    assert all(0.0 <= score <= 100.0 for score in scores)


def test_embed_failure_degrades_to_lexical(recall_db, monkeypatch):
    calls = []
    bge_client(monkeypatch, calls, error=RuntimeError("WORKER_DOWN"))
    with client_for(recall_db, 2) as client:
        response = client.post(RECALL_URL, json={"mode": "hybrid"})
    assert response.status_code == 200
    data = response.json()
    assert data["retrieval_backend"] == "lexical_fallback"
    assert data["model_used"] == "tfidf-char-ngram-fallback"
    assert data["items"] and calls and calls[0]["json"]["is_query"] is True


def test_embed_malformed_response_degrades_to_lexical(recall_db, monkeypatch):
    calls = []

    def broken_vectors():
        return []  # 向量数量与文本数不符

    bge_client(monkeypatch, calls, vectors=broken_vectors)
    with client_for(recall_db, 2) as client:
        response = client.post(RECALL_URL, json={"mode": "semantic"})
    assert response.status_code == 200
    data = response.json()
    assert data["retrieval_backend"] == "lexical_fallback"
    assert data["items"]


@pytest.mark.parametrize("mode", ["hybrid", "semantic", "lexical"])
def test_all_modes_return_valid_structure(recall_db, mode):
    with client_for(recall_db, 2) as client:
        response = client.post(RECALL_URL, json={"mode": mode, "top_k": 2})
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == mode
    assert data["pool_size"] == 2 and len(data["items"]) == 2
    for item in data["items"]:
        assert _ITEM_FIELDS <= set(item)
        assert 0.0 <= item["hybrid_score"] <= 100.0
        assert item["hybrid_score"] >= 0
    scores = [item["hybrid_score"] for item in data["items"]]
    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------- 空池与边界


def test_empty_pool_returns_empty_items(db):
    provider = ServiceProvider(kind="individual", user_id=14)
    db.add(provider)
    db.flush()
    db.add(JobAssignment(
        job_id=10, provider_id=provider.id, status="active", job_version=1, round_no=1,
        job_snapshot={"version": 1, "title": "AUDIT_JOB_A"}, owner_user_id=14,
        invited_by=4, invited_at=datetime(2026, 1, 1), accepted_by=14,
        accepted_at=datetime(2026, 1, 1),
    ))
    db.commit()
    with client_for(db, 14) as client:
        response = client.post(RECALL_URL, json={})
    assert response.status_code == 200
    data = response.json()
    assert data["items"] == []
    assert data["pool_size"] == 0
