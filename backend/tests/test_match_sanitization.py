"""人岗匹配发往云端 LLM 前的联系方式脱敏与公共脱敏函数复用测试。"""
import copy
from datetime import datetime
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.models import Job, MatchAnalysis, ParseStatus, Resume, ResumeSkill, User
from app.schemas.match_analysis import MatchCreateRequest
from app.services import interview_question_service, match_service, recall_service, skill_service
from app.utils.text_sanitize import sanitize_text
from match_fixtures import VALID_MATCH
from test_agency_candidates import agency_db  # noqa: F401
from test_permissions import db  # noqa: F401


def test_shared_text_sanitize_reused_across_services():
    """召回与面试题链路应复用公共脱敏函数，避免跨模块依赖私有实现。"""
    assert recall_service._sanitize_text is sanitize_text
    assert interview_question_service._sanitize_text is sanitize_text


def test_sanitize_match_payload_masks_contacts_without_mutating_snapshot():
    """_sanitize_match_payload 应屏蔽所有文本字段中的手机号、全角/Unicode 连字符号段、座机与邮箱，且不篡改原 snapshot。"""
    snapshot = {
        "job": {
            "title": "高级后端工程师",
            "description": "联系招聘负责人 hr_lead@example.com 或致电 010-88886666",
            "salary_min": 30000,
        },
        "candidate": {
            "current_company": "星辰科技 400-800-1234",
            "years_of_experience": 6,
        },
        "resume_text": "熟悉 Python/FastAPI，手机 138-1234-5678，备用 １３９—８７６５—４３２１，邮箱 dev.alice@example.org",
        "skills": [
            {
                "name": "Python",
                "review_status": "confirmed",
                "evidence": "负责核心接口开发，联系人 13812345678 / dev.alice@example.org",
            }
        ],
    }
    before = copy.deepcopy(snapshot)

    cleaned = match_service._sanitize_match_payload(snapshot)

    # 不得修改原始 snapshot（保证 LLM 返回后 capture() 一致性比对不受影响）
    assert snapshot == before

    serialized = json.dumps(cleaned, ensure_ascii=False)
    for secret in (
        "hr_lead@example.com",
        "dev.alice@example.org",
        "010-88886666",
        "400-800-1234",
        "138-1234-5678",
        "13812345678",
        "１３９—８７６５—４３２１",
    ):
        assert secret not in serialized
    assert "[已脱敏邮箱]" in serialized
    assert "[已脱敏电话]" in serialized
    assert cleaned["job"]["salary_min"] == 30000
    assert cleaned["candidate"]["years_of_experience"] == 6


def test_run_match_sanitizes_contacts_before_sending_to_llm(agency_db):
    """端到端验证 run_match 发往 llm.chat_with_model 的提示词与持久化 user_prompt 均已完成脱敏。"""
    db = agency_db
    job = db.get(Job, 10)
    job.description = "负责大模型平台建设，联系邮箱 hiring.team@example.com，座机 021-66668888"
    resume = Resume(
        candidate_id=40,
        file_path="SYNTHETIC_PRIVACY.txt",
        file_type="txt",
        version=1,
        parsed_text="主导 vLLM 推理服务与 FastAPI 网关，手机 139-2222-3333，邮箱 cand.bob@example.net",
        parse_status=ParseStatus.success,
    )
    db.add(resume)
    db.flush()
    skill = skill_service.get_or_create_skill(db, "FastAPI", None)
    db.add(
        ResumeSkill(
            resume_id=resume.id,
            skill_id=skill.id,
            review_status="confirmed",
            evidence="FastAPI 网关，手机 139-2222-3333",
            extracted_at=datetime(2026, 1, 1),
        )
    )
    db.commit()

    captured: dict[str, str] = {}

    def fake_chat(system_prompt: str, user_prompt: str):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        return SimpleNamespace(content=VALID_MATCH, model_used="qwen-test-mock")

    payload = MatchCreateRequest(
        job_id=10,
        candidate_id=40,
        resume_id=resume.id,
        expected_job_version=job.version,
        expected_skill_revision=resume.skill_revision,
    )
    with patch.object(match_service.llm, "chat_with_model", side_effect=fake_chat):
        out = match_service.run_match(db, current_user=db.get(User, 2), payload=payload)

    sent_prompt = captured["user"]
    for secret in ("hiring.team@example.com", "021-66668888", "139-2222-3333", "cand.bob@example.net"):
        assert secret not in sent_prompt
    assert "[已脱敏邮箱]" in sent_prompt
    assert "[已脱敏电话]" in sent_prompt
    assert "FastAPI" in sent_prompt

    saved = db.get(MatchAnalysis, out.id)
    assert saved is not None
    assert saved.input_snapshot["user_prompt"] == sent_prompt
