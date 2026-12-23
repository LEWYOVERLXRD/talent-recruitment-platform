"""展示名字段的统一批量查询；只返回展示名，不返回联系方式或凭据。"""
from sqlalchemy.orm import Session

from app.models import Agency, Job, Resume, User


def display_name(user) -> str | None:
    if user is None:
        return None
    return user.real_name or user.username


def _clean_ids(ids) -> set[int]:
    return {value for value in ids if value is not None}


def user_display_names(db: Session, ids) -> dict[int, str]:
    values = _clean_ids(ids)
    if not values:
        return {}
    rows = db.query(User.id, User.real_name, User.username).filter(User.id.in_(values)).all()
    return {row.id: (row.real_name or row.username) for row in rows}


def job_titles(db: Session, ids) -> dict[int, str]:
    values = _clean_ids(ids)
    if not values:
        return {}
    rows = db.query(Job.id, Job.title).filter(Job.id.in_(values)).all()
    return {row.id: row.title for row in rows}


def resume_names(db: Session, ids) -> dict[int, str]:
    values = _clean_ids(ids)
    if not values:
        return {}
    rows = db.query(Resume.id, Resume.original_name).filter(Resume.id.in_(values)).all()
    return {row.id: row.original_name for row in rows}


def agency_names(db: Session, ids) -> dict[int, str]:
    values = _clean_ids(ids)
    if not values:
        return {}
    rows = db.query(Agency.id, Agency.name).filter(Agency.id.in_(values)).all()
    return {row.id: row.name for row in rows}
