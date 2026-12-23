"""阶段二展示名字段回归：只验证新增只读展示名，不改变任何权限与状态机。"""
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app.core.config import settings
from app.models import AgencyMember, Candidate, MatchAnalysis, Resume, User, UserRole
from app.services import skill_service
from test_delivery import make_delivery
from test_job_assignments import active_agency_task, assignment_db
from test_permissions import client_for, db
from test_resume_skills import ai_skills, parsed


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RESUME_STORAGE_DIR", tmp_path / "private", raising=False)
    return tmp_path / "private"


def test_recommendation_and_communication_display_names_respect_snapshot(assignment_db, files):
    db = assignment_db
    candidate = db.get(Candidate, 20)
    candidate.current_position = "SNAPSHOT_POSITION"
    db.commit()
    job, _assignment, candidate, comm, _resume, submitted = make_delivery(db, files)
    candidate = db.get(Candidate, 20)
    candidate.name = "LIVE_NAME_AFTER_DELIVERY"
    candidate.current_position = "LIVE_POSITION"
    db.commit()

    with client_for(db, 4) as customer:
        listing = customer.get("/api/v1/recommendations")
        assert listing.status_code == 200, listing.text
        row = next(item for item in listing.json()["items"] if item["id"] == submitted["id"])
        assert row["candidate_name"] == "AUDIT_CANDIDATE_A"
        assert row["candidate_position"] == "SNAPSHOT_POSITION"
        assert row["recommended_by_name"] == "AGENCY_A"

        detail = customer.get(f"/api/v1/recommendations/{submitted['id']}")
        assert detail.status_code == 200, detail.text
        data = detail.json()
        assert data["candidate_name"] == "AUDIT_CANDIDATE_A"
        assert data["candidate_position"] == "SNAPSHOT_POSITION"
        assert data["recommended_by_name"] == "AGENCY_A"

    with client_for(db, 8) as hunter:
        detail = hunter.get(f"/api/v1/recommendations/{submitted['id']}")
        assert detail.status_code == 200, detail.text
        data = detail.json()
        assert data["candidate_name"] == "LIVE_NAME_AFTER_DELIVERY"
        assert data["candidate_position"] == "LIVE_POSITION"
        assert data["recommended_by_name"] == "AGENCY_MANAGER_A"

        comm_list = hunter.get(f"/api/v1/candidates/{candidate.id}/communications")
        assert comm_list.status_code == 200, comm_list.text
        comm_item = next(item for item in comm_list.json()["items"] if item["id"] == comm.id)
        assert comm_item["job_title"] == job.title
        assert comm_item["created_by_name"] == "AGENCY_MANAGER_A"

        comm_detail = hunter.get(f"/api/v1/communications/{comm.id}")
        assert comm_detail.status_code == 200, comm_detail.text
        assert comm_detail.json()["job_title"] == job.title
        assert comm_detail.json()["created_by_name"] == "AGENCY_MANAGER_A"

        created = hunter.post(f"/api/v1/candidates/{candidate.id}/communications", json={
            "job_id": job.id, "comm_type": "call", "content": "补充沟通记录",
            "result": "considering", "communicated_at": datetime.now(timezone.utc).isoformat(),
        })
        assert created.status_code == 200, created.text
        assert created.json()["job_title"] == job.title
        assert created.json()["created_by_name"] == "AGENCY_MANAGER_A"

    with client_for(db, 4) as customer:
        feedback = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": submitted["version"], "conclusion": "accepted",
            "feedback_type": "recommendation", "content": "资料相关，进入招聘流程。",
        })
        assert feedback.status_code == 200, feedback.text
        assert feedback.json()["actor_name"] == "CLIENT_MANAGER"
        history = customer.get(f"/api/v1/recommendations/{submitted['id']}/feedbacks")
        assert history.status_code == 200, history.text
        assert history.json()["items"][0]["actor_name"] == "CLIENT_MANAGER"


def test_match_display_names_for_list_and_detail(db):
    db.add(User(id=15, username="audit_match_runner", password_hash="UNUSED_TEST_HASH",
                role=UserRole.headhunter, enabled=True))
    resume = Resume(candidate_id=20, file_path="match.txt", original_name="match_resume.txt",
                    file_type="txt", version=1, is_primary=False)
    db.add(resume)
    db.flush()
    match = db.get(MatchAnalysis, 30)
    match.resume_id = resume.id
    match.executed_by = 15
    db.commit()

    with client_for(db, 2) as hunter:
        detail = hunter.get("/api/v1/matches/30")
        assert detail.status_code == 200, detail.text
        data = detail.json()
        assert data["job_title"] == "AUDIT_JOB_A"
        assert data["resume_name"] == "match_resume.txt"
        assert data["executed_by_name"] == "audit_match_runner"

        listing = hunter.get("/api/v1/matches", params={"job_id": 10})
        assert listing.status_code == 200, listing.text
        row = next(item for item in listing.json()["items"] if item["id"] == 30)
        assert row["job_title"] == "AUDIT_JOB_A"
        assert row["resume_name"] == "match_resume.txt"
        assert row["executed_by_name"] == "audit_match_runner"


def test_skill_reviewed_by_name(db, files):
    with client_for(db, 2) as client:
        rid = parsed(client)
        with patch.object(skill_service.llm, "chat", return_value=ai_skills()):
            first = client.post(f"/api/v1/resumes/{rid}/extract-skills",
                                json={"expected_skill_revision": 0}).json()
        relation = first["items"][0]["id"]
        reviewed = client.patch(f"/api/v1/resumes/{rid}/skills/{relation}", json={
            "expected_skill_revision": first["skill_revision"], "review_status": "confirmed",
        })
        assert reviewed.status_code == 200, reviewed.text
        item = reviewed.json()["items"][0]
        assert item["reviewed_by"] == 2
        assert item["reviewed_by_name"] == "audit_user_2"

        listed = client.get(f"/api/v1/resumes/{rid}/skills")
        assert listed.status_code == 200, listed.text
        assert listed.json()["items"][0]["reviewed_by_name"] == "audit_user_2"


def test_assignment_owner_and_event_actor_names(assignment_db):
    db = assignment_db
    _job, task_id, _candidate_id = active_agency_task(db)
    with client_for(db, 8) as manager:
        detail = manager.get(f"/api/v1/assignments/{task_id}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["owner_user_id"] == 10
        assert detail.json()["owner_name"] == "AGENCY_STAFF_A"

        listing = manager.get("/api/v1/assignments")
        assert listing.status_code == 200, listing.text
        row = next(item for item in listing.json() if item["id"] == task_id)
        assert row["owner_name"] == "AGENCY_STAFF_A"

        events = manager.get(f"/api/v1/assignments/{task_id}/events")
        assert events.status_code == 200, events.text
        rows = events.json()
        assert all(isinstance(item, dict) for item in rows)
        assert all("actor_name" in item and "from_owner_name" in item and "to_owner_name" in item
                   for item in rows)
        reassigned = next(item for item in rows if item["event_type"] == "reassigned")
        assert reassigned["actor_name"] == "AGENCY_MANAGER_A"
        assert reassigned["from_owner_name"] == "AGENCY_MANAGER_A"
        assert reassigned["to_owner_name"] == "AGENCY_STAFF_A"
        assert reassigned["payload"]["from_owner_user_id"] == 8
        assert reassigned["payload"]["to_owner_user_id"] == 10
        accepted = next(item for item in rows if item["event_type"] == "accepted")
        assert accepted["actor_name"] == "AGENCY_MANAGER_A"
        assert accepted["from_owner_name"] is None and accepted["to_owner_name"] is None


def test_agency_context_and_invitation_agency_name(assignment_db):
    db = assignment_db
    db.add(AgencyMember(agency_id=1, user_id=14, role="staff", status="invited", invited_by=8))
    db.commit()
    with client_for(db, 8) as manager:
        context = manager.get("/api/v1/agencies/context")
        assert context.status_code == 200, context.text
        assert context.json()["membership"]["agency_name"] == "AGENCY_A"
    with client_for(db, 14) as invited:
        context = invited.get("/api/v1/agencies/context")
        assert context.status_code == 200, context.text
        assert context.json()["invitations"][0]["agency_name"] == "AGENCY_A"
