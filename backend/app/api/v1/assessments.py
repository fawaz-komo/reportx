from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, or_, select

from app.api.deps import CurrentUser, DbSession, Pagination, SortOrder
from app.core.errors import ValidationFailed
from app.core.logging import audit
from app.models import Assessment, Asset, Evidence, Finding, Note, Report, Service
from app.schemas.assessment import (
    AssessmentCounts,
    AssessmentCreate,
    AssessmentRead,
    AssessmentUpdate,
)
from app.schemas.common import Page
from app.services import storage
from app.services.access import apply_sort, get_assessment, ilike_any, page_response, paginate

router = APIRouter(prefix="/assessments", tags=["Assessments"])

SORTS = {
    "updated_at": Assessment.updated_at,
    "created_at": Assessment.created_at,
    "name": Assessment.name,
    "start_date": Assessment.start_date,
    "status": Assessment.status,
    "_tiebreak": Assessment.id,
}


def with_counts(db, assessments: list[Assessment]) -> list[AssessmentRead]:
    ids = [a.id for a in assessments]
    counts: dict[str, AssessmentCounts] = {i: AssessmentCounts() for i in ids}
    if ids:
        for field, model in (
            ("assets", Asset),
            ("services", Service),
            ("findings", Finding),
            ("evidence", Evidence),
            ("notes", Note),
            ("reports", Report),
        ):
            rows = db.execute(
                select(model.assessment_id, func.count()).where(model.assessment_id.in_(ids)).group_by(model.assessment_id)
            ).all()
            for assessment_id, n in rows:
                setattr(counts[assessment_id], field, n)
    out = []
    for a in assessments:
        read = AssessmentRead.model_validate(a)
        read.counts = counts[a.id]
        out.append(read)
    return out


@router.get("", response_model=Page[AssessmentRead], summary="List assessments")
def list_assessments(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    archived: Annotated[Literal["exclude", "include", "only"], Query()] = "exclude",
    sort: str = "updated_at",
    order: SortOrder = "desc",
):
    stmt = select(Assessment).where(Assessment.owner_id == user.id)
    if archived == "exclude":
        stmt = stmt.where(Assessment.archived_at.is_(None))
    elif archived == "only":
        stmt = stmt.where(Assessment.archived_at.is_not(None))
    if status_filter:
        from app.models.enums import AssessmentStatus

        try:
            stmt = stmt.where(Assessment.status == AssessmentStatus(status_filter))
        except ValueError:
            raise ValidationFailed("Unknown status.", field="status")
    if q:
        stmt = stmt.where(ilike_any([Assessment.name, Assessment.client, Assessment.scope], q))
    stmt = apply_sort(stmt, sort, order, SORTS)
    items, total, pages = paginate(db, stmt, params)
    return page_response(with_counts(db, items), total, pages, params)


@router.post("", response_model=AssessmentRead, status_code=status.HTTP_201_CREATED, summary="Create an assessment")
def create_assessment(body: AssessmentCreate, db: DbSession, user: CurrentUser):
    obj = Assessment(owner_id=user.id, **body.model_dump())
    db.add(obj)
    db.commit()
    audit(user.id, "create", "assessment", obj.id, assessment_id=obj.id)
    return with_counts(db, [obj])[0]


@router.get("/{assessment_id}", response_model=AssessmentRead, summary="Get an assessment")
def get_one(assessment_id: str, db: DbSession, user: CurrentUser):
    return with_counts(db, [get_assessment(db, user, assessment_id)])[0]


@router.patch("/{assessment_id}", response_model=AssessmentRead, summary="Update an assessment")
def update_assessment(assessment_id: str, body: AssessmentUpdate, db: DbSession, user: CurrentUser):
    obj = get_assessment(db, user, assessment_id, writable=True)
    data = body.model_dump(exclude_unset=True)
    for non_nullable in ("name", "scope", "objectives", "status", "notes"):
        if non_nullable in data and data[non_nullable] is None:
            raise ValidationFailed("This field cannot be null.", field=non_nullable)
    start = data.get("start_date", obj.start_date)
    end = data.get("end_date", obj.end_date)
    if start and end and end < start:
        raise ValidationFailed("end_date must not be before start_date.", field="end_date")
    for key, value in data.items():
        setattr(obj, key, value)
    db.commit()
    audit(user.id, "update", "assessment", obj.id, assessment_id=obj.id)
    return with_counts(db, [obj])[0]


@router.post("/{assessment_id}/archive", response_model=AssessmentRead, summary="Archive an assessment (read-only)")
def archive(assessment_id: str, db: DbSession, user: CurrentUser):
    obj = get_assessment(db, user, assessment_id)
    if obj.archived_at is None:
        obj.archived_at = datetime.now(timezone.utc)
        db.commit()
        audit(user.id, "archive", "assessment", obj.id, assessment_id=obj.id)
    return with_counts(db, [obj])[0]


@router.post("/{assessment_id}/unarchive", response_model=AssessmentRead, summary="Restore an archived assessment")
def unarchive(assessment_id: str, db: DbSession, user: CurrentUser):
    obj = get_assessment(db, user, assessment_id)
    if obj.archived_at is not None:
        obj.archived_at = None
        db.commit()
        audit(user.id, "unarchive", "assessment", obj.id, assessment_id=obj.id)
    return with_counts(db, [obj])[0]


@router.delete("/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an assessment and all its data")
def delete_assessment(assessment_id: str, db: DbSession, user: CurrentUser, request: Request):
    obj = get_assessment(db, user, assessment_id)
    keys = list(db.scalars(select(Evidence.storage_key).where(Evidence.assessment_id == obj.id)).all())
    db.delete(obj)
    db.commit()
    storage.delete_files(request.app.state.settings, keys)
    audit(user.id, "delete", "assessment", assessment_id)
