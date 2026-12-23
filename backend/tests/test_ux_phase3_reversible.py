"""阶段三状态防错可逆端点回归：revert / reopen / delete draft。"""
from datetime import datetime, timezone

import pytest

from app.core.config import settings
from app.models import Application, ApplicationReviewStatus, Recommendation, User
from app.services import delivery_service
from test_delivery import active_task, add_candidate, make_delivery
from test_job_assignments import assignment_db
from test_jobseeker_workflow import client_for
from test_package_b_fixes import submit_application
from test_permissions import db


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RESUME_STORAGE_DIR", tmp_path / "private", raising=False)
    return tmp_path / "private"


def test_application_revert_state_machine_and_permissions(db, files):
    with client_for(db, 7) as seeker:
        application_id = submit_application(seeker, db)
    with client_for(db, 2) as publisher:
        assert publisher.post(f"/api/v1/applications/{application_id}/revert", json={}).status_code == 409
        assert publisher.patch(f"/api/v1/applications/{application_id}/status",
                               json={"status": "screening"}).status_code == 200
        reverted = publisher.post(f"/api/v1/applications/{application_id}/revert", json={"reason": "误操作"})
        assert reverted.status_code == 200, reverted.text
        assert reverted.json()["status"] == "submitted"
        assert publisher.post(f"/api/v1/applications/{application_id}/revert", json={}).status_code == 409

        assert publisher.patch(f"/api/v1/applications/{application_id}/status",
                               json={"status": "screening"}).status_code == 200
        assert publisher.patch(f"/api/v1/applications/{application_id}/status",
                               json={"status": "interview"}).status_code == 200
        reverted = publisher.post(f"/api/v1/applications/{application_id}/revert", json={})
        assert reverted.status_code == 200, reverted.text
        assert reverted.json()["status"] == "screening"

        assert publisher.patch(f"/api/v1/applications/{application_id}/status",
                               json={"status": "interview"}).status_code == 200
        assert publisher.patch(f"/api/v1/applications/{application_id}/status",
                               json={"status": "offer"}).status_code == 200
        reverted = publisher.post(f"/api/v1/applications/{application_id}/revert", json={})
        assert reverted.status_code == 200, reverted.text
        assert reverted.json()["status"] == "interview"

        rejected = publisher.patch(f"/api/v1/applications/{application_id}/status", json={
            "status": "rejected", "rejection_reason_category": "经验不匹配",
            "rejection_reason_note": "岗位经验要求与当前经历不匹配。",
        })
        assert rejected.status_code == 200, rejected.text
        assert rejected.json()["rejection_reason_note"] == "岗位经验要求与当前经历不匹配。"
        reverted = publisher.post(f"/api/v1/applications/{application_id}/revert", json={})
        assert reverted.status_code == 200, reverted.text
        assert reverted.json()["status"] == "screening"
        assert reverted.json()["rejection_reason_category"] is None
        assert reverted.json()["rejection_reason_note"] is None

    with client_for(db, 3) as other_hunter:
        assert other_hunter.post(f"/api/v1/applications/{application_id}/revert", json={}).status_code == 404
    with client_for(db, 4) as recruiter:
        assert recruiter.post(f"/api/v1/applications/{application_id}/revert", json={}).status_code == 403


def test_withdrawn_application_cannot_revert_cannot_recommend_or_be_reviewed(db, files):
    with client_for(db, 7) as seeker:
        application_id = submit_application(seeker, db)
        withdrawn = seeker.post(f"/api/v1/applications/{application_id}/withdraw")
        assert withdrawn.status_code == 200, withdrawn.text
        assert withdrawn.json()["status"] == "withdrawn"
    with client_for(db, 2) as publisher:
        assert publisher.post(f"/api/v1/applications/{application_id}/revert", json={}).status_code == 409
        rows = publisher.get("/api/v1/applications").json()
        row = next(item for item in rows if item["id"] == application_id)
        assert row["can_recommend"] is False
        review = publisher.post(f"/api/v1/applications/{application_id}/review", json={
            "decision": "pending", "review_note": "不应允许修改已撤回投递",
        })
        assert review.status_code == 409
        assert "已撤回" in review.json()["detail"]


def test_duplicate_application_cannot_revert_and_duplicate_permissions(db, files):
    with client_for(db, 7) as seeker:
        submit_application(seeker, db)
        duplicate_id = submit_application(seeker, db, owner_user_id=3)
    with client_for(db, 3) as hunter:
        response = hunter.post(f"/api/v1/applications/{duplicate_id}/revert", json={})
        assert response.status_code == 409


def test_reopen_from_recommended_returns_to_recommended_with_audit(assignment_db, files):
    db = assignment_db
    _job, _assignment, _candidate, _comm, _resume, submitted = make_delivery(db, files)
    with client_for(db, 4) as customer:
        rejected = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": submitted["version"], "conclusion": "rejected",
            "feedback_type": "recommendation",
            "content": "岗位要求与候选人当前经历不匹配，暂时不考虑该候选人。",
        })
        assert rejected.status_code == 200, rejected.text
        rejected_version = rejected.json()["recommendation_version"]

        stale = customer.post(f"/api/v1/recommendations/{submitted['id']}/reopen", json={
            "expected_version": rejected_version - 1, "reason": "版本已过期测试",
        })
        assert stale.status_code == 409
        assert "状态已变化" in stale.json()["detail"]

        reopened = customer.post(f"/api/v1/recommendations/{submitted['id']}/reopen", json={
            "expected_version": rejected_version, "reason": "重新核对后确认匹配，误拒。",
        })
        assert reopened.status_code == 200, reopened.text
        data = reopened.json()["data"]
        assert data["status"] == "recommended"
        assert data["version"] == rejected_version + 1
        assert data["candidate_name"] == "AUDIT_CANDIDATE_A"
        assert data["recommended_by_name"] == "AGENCY_A"
        assert "share_basis" not in data

        history = customer.get(f"/api/v1/recommendations/{submitted['id']}/feedbacks")
        assert history.status_code == 200, history.text
        last = history.json()["items"][-1]
        assert last["content"] == "【重新考虑】重新核对后确认匹配，误拒。"
        assert last["from_status"] == "rejected"
        assert last["to_status"] == "recommended"
        assert last["conclusion"] == "note"
        assert last["recommendation_version"] == rejected_version + 1
        assert last["actor_name"] == "CLIENT_MANAGER"

        detail = customer.get(f"/api/v1/recommendations/{submitted['id']}").json()
        assert detail["status"] == "recommended" and detail["version"] == rejected_version + 1

        again = customer.post(f"/api/v1/recommendations/{submitted['id']}/reopen", json={
            "expected_version": data["version"], "reason": "重复提交",
        })
        assert again.status_code == 409
        assert "仅已拒收" in again.json()["detail"]


def test_reopen_from_interviewing_returns_to_interviewing(assignment_db, files):
    db = assignment_db
    _job, _assignment, _candidate, _comm, _resume, submitted = make_delivery(db, files)
    with client_for(db, 4) as customer:
        accepted = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": submitted["version"], "conclusion": "accepted",
            "feedback_type": "recommendation", "content": "进入流程。",
        })
        assert accepted.status_code == 200, accepted.text
        interviewing = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": accepted.json()["recommendation_version"], "conclusion": "interviewing",
            "feedback_type": "interview", "content": "已安排面试。",
        })
        assert interviewing.status_code == 200, interviewing.text
        rejected = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": interviewing.json()["recommendation_version"], "conclusion": "rejected",
            "feedback_type": "interview",
            "content": "面试评估未通过，岗位要求与候选人当前情况不匹配。",
        })
        assert rejected.status_code == 200, rejected.text
        rejected_version = rejected.json()["recommendation_version"]

        reopened = customer.post(f"/api/v1/recommendations/{submitted['id']}/reopen", json={
            "expected_version": rejected_version, "reason": "面试记录复核后重新安排面试。",
        })
        assert reopened.status_code == 200, reopened.text
        data = reopened.json()["data"]
        assert data["status"] == "interviewing"
        assert data["version"] == rejected_version + 1
        history = customer.get(f"/api/v1/recommendations/{submitted['id']}/feedbacks").json()["items"]
        last = history[-1]
        assert last["from_status"] == "rejected" and last["to_status"] == "interviewing"
        assert last["content"] == "【重新考虑】面试记录复核后重新安排面试。"


def test_reopen_rejects_passed_and_foreign_roles(assignment_db, files):
    db = assignment_db
    _job, _assignment, _candidate, _comm, _resume, submitted = make_delivery(db, files)
    with client_for(db, 4) as customer:
        accepted = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": submitted["version"], "conclusion": "accepted",
            "feedback_type": "recommendation", "content": "进入流程。",
        })
        interviewing = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": accepted.json()["recommendation_version"], "conclusion": "interviewing",
            "feedback_type": "interview", "content": "已安排面试。",
        })
        passed = customer.post(f"/api/v1/recommendations/{submitted['id']}/feedbacks", json={
            "expected_version": interviewing.json()["recommendation_version"], "conclusion": "passed",
            "feedback_type": "interview", "content": "面试表现符合要求。",
        })
        assert passed.status_code == 200, passed.text
        passed_version = passed.json()["recommendation_version"]
        blocked = customer.post(f"/api/v1/recommendations/{submitted['id']}/reopen", json={
            "expected_version": passed_version, "reason": "已通过不可重新考虑",
        })
        assert blocked.status_code == 409
        assert "仅已拒收" in blocked.json()["detail"]

    with client_for(db, 5) as other_customer:
        foreign = other_customer.post(f"/api/v1/recommendations/{submitted['id']}/reopen", json={
            "expected_version": passed_version, "reason": "非本企业不可操作",
        })
        assert foreign.status_code == 404
    with client_for(db, 8) as hunter:
        denied = hunter.post(f"/api/v1/recommendations/{submitted['id']}/reopen", json={
            "expected_version": passed_version, "reason": "猎头不可操作",
        })
        assert denied.status_code == 403


def test_delete_draft_releases_application_and_enforces_scope(assignment_db, files):
    db = assignment_db
    _job, assignment = active_task(db)
    candidate = add_candidate(db)
    draft = delivery_service.create_recommendation(db, db.get(User, 8), assignment.id, candidate.id)
    with client_for(db, 10) as other_hunter:
        assert other_hunter.delete(f"/api/v1/recommendations/{draft['id']}").status_code in (403, 404)
    with client_for(db, 4) as recruiter:
        assert recruiter.delete(f"/api/v1/recommendations/{draft['id']}").status_code == 403
    with client_for(db, 1) as admin:
        assert admin.delete(f"/api/v1/recommendations/{draft['id']}").status_code == 403
    with client_for(db, 8) as owner:
        deleted = owner.delete(f"/api/v1/recommendations/{draft['id']}")
        assert deleted.status_code == 200, deleted.text
        assert deleted.json() == {"deleted": True, "id": draft["id"]}
    assert db.get(Recommendation, draft["id"]) is None


def test_delete_application_draft_restores_review_status_and_delivered_is_blocked(assignment_db, files):
    db = assignment_db
    _job, _assignment, _candidate, _comm, _resume, submitted = make_delivery(db, files)
    with client_for(db, 8) as hunter:
        blocked = hunter.delete(f"/api/v1/recommendations/{submitted['id']}")
        assert blocked.status_code == 409
        assert "已交付" in blocked.json()["detail"]


def test_delete_application_draft_releases_review_status(db, files):
    with client_for(db, 7) as seeker:
        application_id = submit_application(seeker, db)
    application = db.get(Application, application_id)
    with client_for(db, 2) as publisher:
        created = publisher.post(f"/api/v1/applications/{application_id}/recommendation",
                                 json={"assignment_id": application.assignment_id})
        assert created.status_code == 201, created.text
        draft_id = created.json()["id"]
        assert db.get(Application, application_id).review_status == ApplicationReviewStatus.recommendation_draft
        deleted = publisher.delete(f"/api/v1/recommendations/{draft_id}")
        assert deleted.status_code == 200, deleted.text
        assert deleted.json() == {"deleted": True, "id": draft_id}
    db.expire_all()
    assert db.get(Recommendation, draft_id) is None
    assert db.get(Application, application_id).review_status == ApplicationReviewStatus.pending
