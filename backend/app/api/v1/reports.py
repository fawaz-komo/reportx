from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, Pagination
from app.core.errors import ValidationFailed
from app.core.logging import audit
from app.models import Asset, Evidence, Finding, Remediation, Report
from app.schemas.common import Page
from app.schemas.report import ReportCreate, ReportPreview, ReportRead, ReportUpdate
from app.services import report_pdf
from app.services import reports as svc
from app.services.access import get_assessment, get_record, ilike_any, owned_select, page_response, paginate

router = APIRouter(prefix="/reports", tags=["Reports"])


def _read(r: Report) -> ReportRead:
    read = ReportRead.model_validate(r)
    read.finding_ids = [f.id for f in r.findings]
    read.asset_ids = [a.id for a in r.assets]
    read.evidence_ids = [e.id for e in r.evidence_items]
    read.remediation_ids = [x.id for x in r.remediations]
    return read


def _load(db, assessment_id: str, model, ids: list[str] | None, label: str) -> list:
    """Load selected records, rejecting any id that is not part of the report's assessment."""
    if not ids:
        return []
    unique = list(dict.fromkeys(ids))
    rows = db.scalars(select(model).where(model.id.in_(unique), model.assessment_id == assessment_id)).all()
    if len(rows) != len(unique):
        raise ValidationFailed(f"One or more {label} do not exist in this assessment.", field=f"{label}")
    return list(rows)


def _apply_selection(db, report: Report, body) -> None:
    aid = report.assessment_id
    if body.finding_ids is not None:
        report.findings = _load(db, aid, Finding, body.finding_ids, "finding_ids")
    if body.asset_ids is not None:
        report.assets = _load(db, aid, Asset, body.asset_ids, "asset_ids")
    if body.evidence_ids is not None:
        report.evidence_items = _load(db, aid, Evidence, body.evidence_ids, "evidence_ids")
    if body.remediation_ids is not None:
        report.remediations = _load(db, aid, Remediation, body.remediation_ids, "remediation_ids")


@router.get("", response_model=Page[ReportRead], summary="List reports")
def list_reports(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
):
    stmt = owned_select(Report, user, assessment_id, db=db)
    if q:
        stmt = stmt.where(ilike_any([Report.title, Report.author], q))
    stmt = stmt.order_by(Report.updated_at.desc(), Report.id)
    items, total, pages = paginate(db, stmt, params)
    return page_response([_read(r) for r in items], total, pages, params)


@router.post("", response_model=ReportRead, status_code=status.HTTP_201_CREATED, summary="Create a report")
def create_report(body: ReportCreate, db: DbSession, user: CurrentUser):
    assessment = get_assessment(db, user, body.assessment_id, writable=True)
    data = body.model_dump(exclude={"finding_ids", "asset_ids", "evidence_ids", "remediation_ids"})
    if not data["author"]:
        data["author"] = (user.preferences or {}).get("report_author") or user.display_name
    report = Report(**data)
    db.add(report)
    defaults = svc.default_selection(db, assessment.id)
    for key in ("finding_ids", "asset_ids", "evidence_ids", "remediation_ids"):
        if getattr(body, key) is None:
            setattr(body, key, defaults[key])
    _apply_selection(db, report, body)
    db.commit()
    audit(user.id, "create", "report", report.id, assessment_id=report.assessment_id)
    return _read(report)


@router.get("/{report_id}", response_model=ReportRead, summary="Get a report definition")
def get_report(report_id: str, db: DbSession, user: CurrentUser):
    return _read(get_record(db, user, Report, report_id))


@router.patch("/{report_id}", response_model=ReportRead, summary="Update a report and its selections")
def update_report(report_id: str, body: ReportUpdate, db: DbSession, user: CurrentUser):
    report = get_record(db, user, Report, report_id, writable=True)
    data = body.model_dump(exclude_unset=True, exclude={"finding_ids", "asset_ids", "evidence_ids", "remediation_ids"})
    for key, value in data.items():
        if value is None:
            raise ValidationFailed("This field cannot be null.", field=key)
        setattr(report, key, value)
    _apply_selection(db, report, body)
    report.updated_at = datetime.now(timezone.utc)
    db.commit()
    audit(user.id, "update", "report", report.id, assessment_id=report.assessment_id)
    return _read(report)


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a report")
def delete_report(report_id: str, db: DbSession, user: CurrentUser):
    report = get_record(db, user, Report, report_id, writable=True)
    assessment_id = report.assessment_id
    db.delete(report)
    db.commit()
    audit(user.id, "delete", "report", report_id, assessment_id=assessment_id)


@router.get("/{report_id}/preview", response_model=ReportPreview, summary="Render the report from current saved data")
def preview_report(report_id: str, db: DbSession, user: CurrentUser):
    report = get_record(db, user, Report, report_id)
    data = svc.build_report_data(db, report)
    blocks = svc.build_blocks(data)
    return ReportPreview(
        report=_read(report),
        html=svc.to_html(blocks, report.title),
        markdown=svc.to_markdown(blocks),
        generated_at=data.generated_at,
        stats=data.stats,
    )


@router.get("/{report_id}/export", summary="Export the report as Markdown, HTML or PDF (always rendered from current data)")
def export_report(
    report_id: str,
    db: DbSession,
    user: CurrentUser,
    format: Annotated[Literal["markdown", "html", "pdf"], Query()] = "markdown",
):
    report = get_record(db, user, Report, report_id)
    data = svc.build_report_data(db, report)
    blocks = svc.build_blocks(data)
    slug = svc.slugify(report.title)
    audit(user.id, "export", "report", report.id, assessment_id=report.assessment_id, format=format)
    if format == "html":
        body, media, ext = svc.to_html(blocks, report.title), "text/html; charset=utf-8", "html"
    elif format == "pdf":
        body, media, ext = report_pdf.to_pdf(blocks, report.title, report.author or ""), "application/pdf", "pdf"
    else:
        body, media, ext = svc.to_markdown(blocks), "text/markdown; charset=utf-8", "md"
    return Response(
        content=body,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{slug}.{ext}"',
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
            "Cache-Control": "private, no-store",
        },
    )
