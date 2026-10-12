"""Ownership / authorization helpers.

Every record belongs to an assessment and every assessment belongs to a user. All lookups go through
these helpers, so a record that belongs to someone else is indistinguishable from one that does not
exist (404), which prevents insecure direct object references.
"""

from __future__ import annotations

from math import ceil
from typing import Any, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.api.deps import PageParams
from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.models import Assessment, User

M = TypeVar("M")

LABELS = {
    "Assessment": "Assessment",
    "Asset": "Asset",
    "Service": "Service",
    "Finding": "Finding",
    "Remediation": "Remediation",
    "Evidence": "Evidence item",
    "Note": "Note",
    "Report": "Report",
    "GraphEdge": "Relationship",
}


def archived_error() -> ConflictError:
    return ConflictError(
        "This assessment is archived and read-only. Unarchive it to make changes.", code="assessment_archived"
    )


def get_assessment(db: Session, user: User, assessment_id: str, *, writable: bool = False) -> Assessment:
    obj = db.scalar(select(Assessment).where(Assessment.id == assessment_id, Assessment.owner_id == user.id))
    if obj is None:
        raise NotFoundError("Assessment")
    if writable and obj.archived_at is not None:
        raise archived_error()
    return obj


def get_record(db: Session, user: User, model: type[M], record_id: str, *, writable: bool = False) -> M:
    """Fetch a record that belongs to one of the user's assessments (404 otherwise)."""
    stmt = (
        select(model, Assessment.archived_at)
        .join(Assessment, Assessment.id == model.assessment_id)  # type: ignore[attr-defined]
        .where(model.id == record_id, Assessment.owner_id == user.id)  # type: ignore[attr-defined]
    )
    row = db.execute(stmt).first()
    if row is None:
        raise NotFoundError(LABELS.get(model.__name__, model.__name__))
    obj, archived_at = row
    if writable and archived_at is not None:
        raise archived_error()
    return obj


def owned_select(model: type[M], user: User, assessment_id: str | None = None, *, db: Session | None = None) -> Select:
    stmt = select(model).where(
        model.assessment_id.in_(select(Assessment.id).where(Assessment.owner_id == user.id))  # type: ignore[attr-defined]
    )
    if assessment_id is not None:
        if db is not None:
            get_assessment(db, user, assessment_id)  # 404 if it is not the caller's
        stmt = stmt.where(model.assessment_id == assessment_id)  # type: ignore[attr-defined]
    return stmt


def escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def ilike_any(columns: list[Any], term: str):
    pattern = f"%{escape_like(term.strip())}%"
    from sqlalchemy import or_

    return or_(*[col.ilike(pattern, escape="\\") for col in columns])


def apply_sort(stmt: Select, sort: str, order: str, allowed: dict[str, Any]) -> Select:
    if sort not in allowed:
        raise ValidationFailed(f"Cannot sort by '{sort}'. Allowed: {', '.join(sorted(allowed))}.", field="sort")
    column = allowed[sort]
    primary = column.asc() if order == "asc" else column.desc()
    # Stable tiebreaker so pagination is deterministic.
    tiebreak = allowed.get("_tiebreak")
    stmt = stmt.order_by(primary)
    if tiebreak is not None:
        stmt = stmt.order_by(tiebreak)
    return stmt


def paginate(db: Session, stmt: Select, params: PageParams) -> tuple[list[Any], int, int]:
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = list(db.scalars(stmt.limit(params.page_size).offset((params.page - 1) * params.page_size)).all())
    pages = max(1, ceil(total / params.page_size))
    return items, total, pages


def page_response(items: list[Any], total: int, pages: int, params: PageParams) -> dict[str, Any]:
    return {"items": items, "total": total, "page": params.page, "page_size": params.page_size, "pages": pages}
