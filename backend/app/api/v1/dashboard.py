from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.models import Assessment, Asset, Evidence, Finding, GraphEdge, Note, Remediation, Report, Service
from app.models.enums import (
    SEVERITY_ORDER,
    AssessmentStatus,
    AssetStatus,
    EdgeNodeType,
    FindingStatus,
    RelationType,
    RemediationStatus,
)
from app.schemas.dashboard import AssessmentProgress, DashboardStats, OutstandingTask, RecentItem, Totals
from app.services.access import get_assessment
from app.api.v1.assessments import with_counts
from app.services.nodes import humanize

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "",
    response_model=DashboardStats,
    summary="Dashboard statistics",
    description="Everything is computed from stored records. Pass assessment_id to scope to one assessment; otherwise all non-archived assessments of the user are included.",
)
def dashboard(db: DbSession, user: CurrentUser, assessment_id: Annotated[str | None, Query()] = None):
    if assessment_id:
        scope = [get_assessment(db, user, assessment_id)]
    else:
        scope = list(db.scalars(select(Assessment).where(Assessment.owner_id == user.id, Assessment.archived_at.is_(None))))
    ids = [a.id for a in scope]
    names = {a.id: a.name for a in scope}

    def count(model) -> int:
        return db.scalar(select(func.count()).select_from(model).where(model.assessment_id.in_(ids))) if ids else 0

    totals = Totals(
        assessments=len(scope),
        active_assessments=sum(1 for a in scope if a.status == AssessmentStatus.active),
        assets=count(Asset),
        services=count(Service),
        findings=count(Finding),
        evidence=count(Evidence),
        notes=count(Note),
        reports=count(Report),
    )

    by_sev = {s.value: 0 for s in SEVERITY_ORDER}
    by_status = {s.value: 0 for s in FindingStatus}
    if ids:
        for sev, n in db.execute(select(Finding.severity, func.count()).where(Finding.assessment_id.in_(ids)).group_by(Finding.severity)):
            by_sev[sev.value] = n
        for st, n in db.execute(select(Finding.status, func.count()).where(Finding.assessment_id.in_(ids)).group_by(Finding.status)):
            by_status[st.value] = n

    # ---- recent items
    recents: list[RecentItem] = []
    recent_findings: list[RecentItem] = []
    if ids:
        for f in db.scalars(select(Finding).where(Finding.assessment_id.in_(ids)).order_by(Finding.updated_at.desc()).limit(8)):
            item = RecentItem(type="finding", id=f.id, title=f"{f.display_id} · {f.title}", subtitle=humanize(f.status),
                              severity=f.severity.value, status=f.status.value, assessment_id=f.assessment_id,
                              assessment_name=names[f.assessment_id], updated_at=f.updated_at)
            recent_findings.append(item)
        recents += recent_findings
        for e in db.scalars(select(Evidence).where(Evidence.assessment_id.in_(ids)).order_by(Evidence.updated_at.desc()).limit(8)):
            recents.append(RecentItem(type="evidence", id=e.id, title=e.filename, subtitle=e.content_type, assessment_id=e.assessment_id,
                                      assessment_name=names[e.assessment_id], updated_at=e.updated_at))
        for n in db.scalars(select(Note).where(Note.assessment_id.in_(ids)).order_by(Note.updated_at.desc()).limit(8)):
            recents.append(RecentItem(type="note", id=n.id, title=n.title, assessment_id=n.assessment_id,
                                      assessment_name=names[n.assessment_id], updated_at=n.updated_at))
        for a in db.scalars(select(Asset).where(Asset.assessment_id.in_(ids)).order_by(Asset.updated_at.desc()).limit(8)):
            recents.append(RecentItem(type="asset", id=a.id, title=a.name, subtitle=humanize(a.status), status=a.status.value,
                                      assessment_id=a.assessment_id, assessment_name=names[a.assessment_id], updated_at=a.updated_at))
        for r in db.scalars(select(Report).where(Report.assessment_id.in_(ids)).order_by(Report.updated_at.desc()).limit(8)):
            recents.append(RecentItem(type="report", id=r.id, title=r.title, subtitle=humanize(r.status), status=r.status.value,
                                      assessment_id=r.assessment_id, assessment_name=names[r.assessment_id], updated_at=r.updated_at))
    recents.sort(key=lambda i: i.updated_at, reverse=True)

    # ---- outstanding tasks (derived; nothing is stored)
    tasks: list[OutstandingTask] = []

    def add(kind, message, aid, entity_type=None, entity_id=None, severity=None):
        tasks.append(OutstandingTask(kind=kind, message=message, assessment_id=aid, assessment_name=names[aid],
                                     entity_type=entity_type, entity_id=entity_id, severity=severity))

    if ids:
        supported = set(db.scalars(select(GraphEdge.target_id).where(
            GraphEdge.assessment_id.in_(ids), GraphEdge.relation_type == RelationType.supports,
            GraphEdge.target_type == EdgeNodeType.finding)))
        with_rem = set(db.scalars(select(Remediation.finding_id).where(Remediation.assessment_id.in_(ids))))
        findings = list(db.scalars(select(Finding).where(Finding.assessment_id.in_(ids), Finding.status != FindingStatus.false_positive)))
        for f in findings:
            if f.status in (FindingStatus.draft, FindingStatus.needs_review):
                add("review_finding", f"{f.display_id} is {humanize(f.status).lower()}: {f.title}", f.assessment_id, "finding", f.id, f.severity.value)
            if f.status == FindingStatus.confirmed and f.id not in supported:
                add("missing_evidence", f"{f.display_id} is confirmed but has no supporting evidence", f.assessment_id, "finding", f.id, f.severity.value)
            if f.status in (FindingStatus.confirmed, FindingStatus.needs_review) and f.id not in with_rem:
                add("missing_remediation", f"{f.display_id} has no remediation recommendation", f.assessment_id, "finding", f.id, f.severity.value)
        for a in db.scalars(select(Asset).where(Asset.assessment_id.in_(ids), Asset.status == AssetStatus.needs_review)):
            add("review_asset", f"Asset {a.name} needs review", a.assessment_id, "asset", a.id)
        reported = set()
        for aid in ids:
            has_report = db.scalar(select(func.count()).select_from(Report).where(Report.assessment_id == aid))
            n_conf = sum(1 for f in findings if f.assessment_id == aid and f.status == FindingStatus.confirmed)
            if n_conf and not has_report:
                add("no_report", f"{n_conf} confirmed finding(s) but no report yet", aid)
    sev_rank = {s.value: i for i, s in enumerate(SEVERITY_ORDER)}
    tasks.sort(key=lambda t: (sev_rank.get(t.severity or "", 9), t.kind))

    # ---- progress: share of checklist items satisfied for each assessment
    progress: list[AssessmentProgress] = []
    for a in scope:
        a_tasks = [t for t in tasks if t.assessment_id == a.id]
        n_find = sum(1 for _ in db.scalars(select(Finding.id).where(Finding.assessment_id == a.id)))
        if n_find == 0:
            pct = 0
        else:
            statuses = list(db.scalars(select(Finding.status).where(Finding.assessment_id == a.id)))
            done = sum(1 for s in statuses if s in (FindingStatus.confirmed, FindingStatus.remediated, FindingStatus.false_positive))
            pct = round(100 * done / n_find)
        progress.append(AssessmentProgress(id=a.id, name=a.name, status=a.status.value, is_demo=a.is_demo, progress_pct=pct,
                                           findings=n_find, open_tasks=len(a_tasks), updated_at=a.updated_at))
    progress.sort(key=lambda p: p.updated_at, reverse=True)

    recent_assessments = with_counts(db, sorted(scope, key=lambda a: a.updated_at, reverse=True)[:5])
    return DashboardStats(
        scope_assessment_id=assessment_id,
        totals=totals,
        findings_by_severity=by_sev,
        findings_by_status=by_status,
        recent_assessments=recent_assessments,
        recent_findings=recent_findings[:5],
        recent_activity=recents[:10],
        assessment_progress=progress,
        outstanding_tasks=tasks[:15],
        outstanding_total=len(tasks),
    )
