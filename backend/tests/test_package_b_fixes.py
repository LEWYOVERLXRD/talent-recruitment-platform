"""套餐 B 后端修复回归：求职者撤回投递与 model_used 保护命名空间。"""
import importlib
import warnings
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.api.v1.endpoints import applications, jobseeker, jobs
from app.models import Application, ApplicationStatus, JobAssignment, User, UserRole
from test_permissions import db as db_fixture


def client_for(db, uid):
    app = FastAPI()
    for router in [jobs.router, jobseeker.router, applications.router]:
        app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: db.get(User, uid)
    return TestClient(app)


def submit_application(seeker, db, *, owner_user_id=2):
    assert seeker.get("/api/v1/jobseeker/profile").status_code == 200
    job_id = next(item["id"] for item in seeker.get("/api/v1/jobs").json()["items"]
                  if item["client_company_id"] == 1)
    assignment_id = db.query(JobAssignment.id).filter_by(job_id=job_id, owner_user_id=owner_user_id).scalar()
    upload = seeker.post("/api/v1/jobseeker/resumes", files={"file": ("resume.txt", b"Python backend engineer")})
    assert upload.status_code == 200, upload.text
    created = seeker.post("/api/v1/applications", json={
        "job_id": job_id, "resume_id": upload.json()["id"], "assignment_id": assignment_id})
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_jobseeker_withdraw_submitted_application(db_fixture, tmp_path, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "RESUME_STORAGE_DIR", Path(tmp_path), raising=False)
    db = db_fixture
    with client_for(db, 7) as seeker:
        application_id = submit_application(seeker, db)
        withdrawn = seeker.post(f"/api/v1/applications/{application_id}/withdraw")
        assert withdrawn.status_code == 200, withdrawn.text
        assert withdrawn.json()["id"] == application_id
        assert withdrawn.json()["status"] == "withdrawn"
        assert seeker.post(f"/api/v1/applications/{application_id}/withdraw").status_code == 409
        mine = seeker.get("/api/v1/applications/me")
        assert mine.status_code == 200 and mine.json()[0]["status"] == "withdrawn"
    assert db.query(Application).filter_by(id=application_id).one().status == ApplicationStatus.withdrawn


def test_duplicate_application_cannot_be_withdrawn(db_fixture, tmp_path, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "RESUME_STORAGE_DIR", Path(tmp_path), raising=False)
    db = db_fixture
    with client_for(db, 7) as seeker:
        submit_application(seeker, db)
        duplicate_id = submit_application(seeker, db, owner_user_id=3)
        mine = seeker.get("/api/v1/applications/me").json()
        assert next(row for row in mine if row["id"] == duplicate_id)["record_kind"] == "duplicate"
        assert seeker.post(f"/api/v1/applications/{duplicate_id}/withdraw").status_code == 409


def test_rejected_application_cannot_be_withdrawn(db_fixture, tmp_path, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "RESUME_STORAGE_DIR", Path(tmp_path), raising=False)
    db = db_fixture
    with client_for(db, 7) as seeker:
        application_id = submit_application(seeker, db)
    with client_for(db, 2) as publisher:
        rejected = publisher.patch(f"/api/v1/applications/{application_id}/status", json={
            "status": "rejected", "rejection_reason_category": "经验不匹配",
            "rejection_reason_note": "岗位经验要求与当前经历不匹配。",
        })
        assert rejected.status_code == 200, rejected.text
    with client_for(db, 7) as seeker:
        assert seeker.post(f"/api/v1/applications/{application_id}/withdraw").status_code == 409


def test_other_jobseeker_cannot_withdraw_foreign_application(db_fixture, tmp_path, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "RESUME_STORAGE_DIR", Path(tmp_path), raising=False)
    db = db_fixture
    db.add(User(id=8, username="pkg_b_other_seeker", password_hash="UNUSED_TEST_HASH",
                role=UserRole.jobseeker, enabled=True))
    db.commit()
    with client_for(db, 7) as seeker:
        application_id = submit_application(seeker, db)
    with client_for(db, 8) as other:
        assert other.post(f"/api/v1/applications/{application_id}/withdraw").status_code == 404


def test_recruiter_cannot_withdraw_application(db_fixture, tmp_path, monkeypatch):
    from app.core import config
    monkeypatch.setattr(config.settings, "RESUME_STORAGE_DIR", Path(tmp_path), raising=False)
    db = db_fixture
    with client_for(db, 7) as seeker:
        application_id = submit_application(seeker, db)
    with client_for(db, 4) as recruiter:
        assert recruiter.post(f"/api/v1/applications/{application_id}/withdraw").status_code == 403


def test_model_used_schemas_do_not_emit_protected_namespace_warning():
    from app.schemas import interview_question, match_analysis, resume

    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        for module in (resume, match_analysis, interview_question):
            importlib.reload(module)
        resume.SkillOut(id=1, skill_id=1, name="Python", evidence="E", model_used="OFFLINE_TEST",
                        extracted_at=datetime(2026, 1, 1), review_status="unreviewed")
        match_analysis.MatchAnalysisOut(id=1, job_id=10, candidate_id=20, model_used="OFFLINE_TEST")
        match_analysis.MatchSummary(id=1, job_id=10, candidate_id=20, model_used="OFFLINE_TEST")
        interview_question.InterviewQuestionSetOut(
            id=1, recommendation_id=1, job_id=10, candidate_id=20, created_by=2,
            recommendation_version=1, recommendation_status="pending", model_used="OFFLINE_TEST",
            input_summary={}, questions=[{"question": "Q", "purpose": "P", "key_points": ["a", "b"]} for _ in range(3)],
        )
