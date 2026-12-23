"""套餐 B 子任务 2（AI & LoRA Pipeline）：伪技能过滤、超 80 截断、worker 滑窗、防常态 null 与技能反哺面试题。"""
import hashlib
import json
import logging
import sys
import types
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.models import Communication, Resume, ResumeSkill, Skill, User
from app.schemas.delivery import RecommendationStage, RecommendationSubmit, RecommendationUpdate
from app.schemas.interview_question import InterviewQuestionGenerateIn
from app.services import delivery_service, interview_question_service, skill_service
from test_interview_questions import _seed_context, _valid_llm_json, db_session
from test_job_assignments import assignment_db
from test_permissions import db  # noqa: F401  供 assignment_db 依赖链解析

REPO_ROOT = Path(__file__).resolve().parents[2]


def _fake_segment_spans(text):
    spans, start = [], 0
    for i, ch in enumerate(text):
        if ch in "。！？；\n":
            spans.append((start, i + 1))
            start = i + 1
    if start < len(text):
        spans.append((start, len(text)))
    return [(s, e, text[s:e]) for s, e in spans]


def _load_worker_module():
    if "model_worker.worker" in sys.modules:
        return sys.modules["model_worker.worker"]
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    common = types.ModuleType("experiments.common")
    common.segment_spans = _fake_segment_spans
    backbone = types.ModuleType("experiments.model")
    backbone.build_pretrained_backbone = Mock()
    predict = types.ModuleType("experiments.predict")
    predict.run_inference = Mock()
    lora = types.ModuleType("lora_compare.lora_model")
    lora.build_lora_model, lora.load_adapter = Mock(), Mock()
    stubs = {
        "torch": types.ModuleType("torch"),
        "experiments": types.ModuleType("experiments"),
        "lora_compare": types.ModuleType("lora_compare"),
        "experiments.common": common,
        "experiments.model": backbone,
        "experiments.predict": predict,
        "lora_compare.lora_model": lora,
    }
    for name, module in stubs.items():
        sys.modules.setdefault(name, module)
    import model_worker.worker as worker

    injected = str(worker.EXPERIMENT_WORKSPACE)
    if injected in sys.path:
        sys.path.remove(injected)
    return worker


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RESUME_STORAGE_DIR", tmp_path / "private", raising=False)
    return tmp_path / "private"


@pytest.mark.parametrize("key", ["的", "年", "字", "a", "Z", "q", "2020", "007", "###", "___", "-", "熟悉", "掌握",
                                 "负责", "精通", "了解", "参与", "具备", "良好", "优秀", "相关", "经验", "技能",
                                 "项目", "工作", "开发"])
def test_noise_skill_keys_are_filtered(key):
    assert skill_service._is_noise_skill(key) is True


@pytest.mark.parametrize("key", ["C", "R", "c", "r", "C++", "C#", "Python", "Go", "Java", "数据分析", "机器学习"])
def test_real_skill_keys_are_kept(key):
    assert skill_service._is_noise_skill(key) is False


def _worker_url(monkeypatch):
    monkeypatch.setattr(settings, "SKILL_WORKER_URL", "http://127.0.0.1:8766", raising=False)


def _resp(payload):
    return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)


def _mentions(text, count, label="explicit_use"):
    return [{"skill": f"Skill{i}", "evidence_sentence": text, "label": label} for i in range(count)]


def test_local_worker_truncates_to_first_80_items(monkeypatch):
    _worker_url(monkeypatch)
    text = "Python SQL 大规模微服务与分布式训练原文"
    payload = {"model": "rbt3+lora", "mentions": _mentions(text, 90)}
    with patch("httpx.post", return_value=_resp(payload)):
        items, model_used = skill_service.fetch_local_worker_items(text)
    assert model_used == "rbt3+lora"
    assert len(items) == 80
    assert [item["name"] for item in items] == [f"Skill{i}" for i in range(80)]


def test_local_worker_timeout_returns_chinese_504(monkeypatch):
    _worker_url(monkeypatch)
    with patch("httpx.post", side_effect=httpx.TimeoutException("read timed out")):
        with pytest.raises(HTTPException) as exc:
            skill_service.fetch_local_worker_items("Python 原文")
    assert exc.value.status_code == 504
    assert exc.value.detail == "本机技能抽取服务请求超时，请稍后重试"


def test_local_worker_failure_returns_chinese_502_without_class_name(monkeypatch):
    _worker_url(monkeypatch)
    with patch("httpx.post", side_effect=RuntimeError("BOOM_ENGLISH_DETAIL")):
        with pytest.raises(HTTPException) as exc:
            skill_service.fetch_local_worker_items("Python 原文")
    assert exc.value.status_code == 502
    assert exc.value.detail == "本机技能抽取服务暂时不可用，请稍后重试"
    assert "RuntimeError" not in exc.value.detail


def test_local_worker_filters_noise_and_logs_no_pii(monkeypatch, caplog):
    _worker_url(monkeypatch)
    secret = "手机 13812345678 邮箱 secret@example.com 简历正文"
    payload = {"model": "rbt3+lora", "mentions": [
        {"skill": "的", "evidence_sentence": secret, "label": "explicit_use"},
        {"skill": "2020", "evidence_sentence": secret, "label": "explicit_use"},
        {"skill": "熟悉", "evidence_sentence": secret, "label": "explicit_use"},
        {"skill": "绝密未用技能", "evidence_sentence": secret, "label": "future_plan"},
        {"skill": "Python", "evidence_sentence": secret, "label": "explicit_use"},
    ]}
    with patch("httpx.post", return_value=_resp(payload)):
        with caplog.at_level(logging.INFO, logger="app.services.skill_service"):
            items, _ = skill_service.fetch_local_worker_items(secret)
    assert [item["name"] for item in items] == ["Python"]
    assert "13812345678" not in caplog.text
    assert "secret@example.com" not in caplog.text
    assert "绝密未用技能" not in caplog.text


def test_local_worker_evidence_failures_partial_skip_and_total_502(monkeypatch):
    _worker_url(monkeypatch)
    text = "Python 与 SQL 均为原文表述"
    partial = {"model": "rbt3+lora", "mentions": [
        {"skill": "Python", "evidence_sentence": "Python", "label": "explicit_use"},
        {"skill": "SQL", "evidence_sentence": "fabricated evidence", "label": "explicit_use"},
    ]}
    with patch("httpx.post", return_value=_resp(partial)):
        items, _ = skill_service.fetch_local_worker_items(text)
    assert [item["name"] for item in items] == ["Python"]

    total = {"model": "rbt3+lora", "mentions": [
        {"skill": "Python", "evidence_sentence": "fabricated evidence", "label": "explicit_use"},
        {"skill": "SQL", "evidence_sentence": "also fabricated", "label": "explicit_use"},
    ]}
    with patch("httpx.post", return_value=_resp(total)):
        with pytest.raises(HTTPException) as exc:
            skill_service.fetch_local_worker_items(text)
    assert exc.value.status_code == 502
    assert exc.value.detail == "本机技能抽取服务返回证据未通过原文校验"


def test_parse_extraction_truncates_at_80_and_skips_noise():
    text = "Python SQL 简历原文"
    skills = [{"name": f"Lang{i}", "category": None, "evidence": "Python"} for i in range(85)]
    skills += [{"name": key, "category": None, "evidence": "Python"} for key in ("的", "2020", "熟悉")]
    items = skill_service.parse_extraction(json.dumps({"skills": skills}), text)
    assert len(items) == 80
    assert [item["name"] for item in items[:2]] == ["Lang0", "Lang1"]
    assert items[79]["name"] == "Lang79"
    assert all(not skill_service._is_noise_skill(skill_service.normalize(item["name"])) for item in items)


def test_parse_extraction_noise_only_returns_empty():
    raw = json.dumps({"skills": [{"name": "熟悉", "category": None, "evidence": "原文"}]})
    assert skill_service.parse_extraction(raw, "原文内容与熟悉表述") == []


def test_match_prompt_demands_conservative_score_over_null():
    from app.services import match_service

    assert "不得随意返回 null" in match_service.SYSTEM_PROMPT
    assert "仅在候选人完全无任何有效信息时才可为 null" in match_service.SYSTEM_PROMPT


def test_chunk_text_sliding_window_overlap_and_coverage():
    worker = _load_worker_module()
    text = "技" * 300
    chunks = worker.chunk_text(text, limit=140)
    assert chunks[0][0] == 0 and chunks[-1][1] == len(text)
    assert len(set(chunks)) == len(chunks)
    for (s1, e1), (s2, e2) in zip(chunks, chunks[1:]):
        assert e1 - s2 == 16
        assert s2 > s1 and e2 > e1
    merged = []
    for s, e in chunks:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    assert merged == [(0, len(text))]


def test_chunk_text_covers_mixed_sentences_without_stall():
    worker = _load_worker_module()
    text = "第一句。" + "无标点超长" * 30 + "。收尾。"
    chunks = worker.chunk_text(text, limit=140)
    assert chunks and len(set(chunks)) == len(chunks)
    for (s1, _e1), (s2, _e2) in zip(chunks, chunks[1:]):
        assert s2 > s1
    merged = []
    for s, e in chunks:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    assert merged == [(0, len(text))]


def test_delivery_snapshot_embeds_reviewed_skills(assignment_db, files):
    db = assignment_db
    from test_delivery import active_task, add_candidate

    job, assignment = active_task(db)
    candidate = add_candidate(db)
    comm = Communication(candidate_id=candidate.id, job_id=job.id, comm_type="wechat",
                         content="Candidate is interested", result="considering",
                         communicated_at=datetime(2026, 10, 22), created_by=8)
    db.add(comm)
    db.commit()
    path = files / "skills_resume.txt"
    files.mkdir(parents=True, exist_ok=True)
    path.write_text("Python and Docker delivery experience", encoding="utf-8")
    resume = Resume(candidate_id=candidate.id, file_path=path.name, original_name="skills_resume.txt",
                   file_type="txt", parsed_text="Python and Docker delivery experience", parse_status="success",
                   is_primary=True, version=1, file_size=path.stat().st_size,
                   file_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    db.add(resume)
    db.commit()
    python = Skill(name="Python", normalized_name="python")
    docker = Skill(name="Docker", normalized_name="docker")
    chain = Skill(name="Blockchain", normalized_name="blockchain")
    db.add_all([python, docker, chain])
    db.commit()
    now = datetime.now()
    db.add_all([
        ResumeSkill(resume_id=resume.id, skill_id=python.id, evidence="Python", review_status="confirmed",
                    extracted_at=now),
        ResumeSkill(resume_id=resume.id, skill_id=docker.id, evidence="Docker", review_status="unreviewed",
                    extracted_at=now),
        ResumeSkill(resume_id=resume.id, skill_id=chain.id, evidence="Blockchain", review_status="rejected",
                    extracted_at=now),
    ])
    db.commit()
    draft = delivery_service.create_recommendation(db, db.get(User, 8), assignment.id, candidate.id)
    updated = delivery_service.update_recommendation(db, db.get(User, 8), draft["id"],
        RecommendationUpdate(expected_version=1, resume_id=resume.id, communication_id=comm.id,
                             recommendation_note="Strong fit based on verified skills."))
    staged = delivery_service.stage_recommendation(db, db.get(User, 8), draft["id"],
        RecommendationStage(expected_version=updated["version"], status="pending_recommend", communication_id=comm.id))
    submitted = delivery_service.submit_recommendation(db, db.get(User, 8), draft["id"],
        RecommendationSubmit(expected_version=staged["version"],
                             share_basis="Candidate explicitly confirmed sharing this resume.",
                             share_confirmed_at=datetime.now(timezone.utc)))
    skills = submitted["delivery_snapshot"]["skills"]
    assert {(item["name"], item["review_status"]) for item in skills} == {
        ("Python", "confirmed"), ("Docker", "unreviewed"), ("Blockchain", "rejected")}


def test_verified_skills_flow_into_interview_input(db_session):
    ctx = _seed_context(db_session)
    snap = dict(ctx.rec.delivery_snapshot)
    snap["skills"] = [
        {"id": 1, "skill_id": 1, "name": "Python", "category": None,
         "evidence": "手机 13812345678 熟悉 Python", "review_status": "confirmed"},
        {"id": 2, "skill_id": 2, "name": "Python", "category": None,
         "evidence": "重复技能", "review_status": "confirmed"},
        {"id": 3, "skill_id": 3, "name": "区块链", "category": None,
         "evidence": "邮箱 secret@example.com 提及区块链", "review_status": "rejected"},
        {"id": 4, "skill_id": 4, "name": "Docker", "category": None,
         "evidence": "Docker", "review_status": "unreviewed"},
    ]
    ctx.rec.delivery_snapshot = snap
    db_session.commit()
    captured = []

    def fake_chat(sys_prompt, user_prompt):
        captured.append((sys_prompt, user_prompt))
        return SimpleNamespace(content=_valid_llm_json(), model_used="mock-primary")

    with patch("app.services.interview_question_service.llm.chat_with_model", side_effect=fake_chat):
        created = interview_question_service.generate_interview_questions(
            db_session, ctx.rec_a, ctx.rec.id, InterviewQuestionGenerateIn(expected_version=2))
    assert created.input_summary["verified_skills"] == {"confirmed": ["Python"], "rejected": ["区块链"]}
    assert json.loads(captured[0][1]) == created.input_summary
    assert "13812345678" not in captured[0][1]
    assert "secret@example.com" not in captured[0][1]
    assert "回避 rejected 被驳回技能" in captured[0][0]


def test_legacy_snapshot_without_skills_has_no_verified_skills(db_session):
    ctx = _seed_context(db_session)
    assert "skills" not in ctx.rec.delivery_snapshot
    assert "verified_skills" not in interview_question_service._build_sanitized_input(ctx.rec)
