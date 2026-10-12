from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.assessment import AssessmentRead


class Totals(BaseModel):
    assessments: int
    active_assessments: int
    assets: int
    services: int
    findings: int
    evidence: int
    notes: int
    reports: int


class AssessmentProgress(BaseModel):
    id: str
    name: str
    status: str
    is_demo: bool
    progress_pct: int
    findings: int
    open_tasks: int
    updated_at: datetime


class OutstandingTask(BaseModel):
    kind: str
    message: str
    assessment_id: str
    assessment_name: str
    entity_type: str | None = None
    entity_id: str | None = None
    severity: str | None = None


class RecentItem(BaseModel):
    type: str
    id: str
    title: str
    subtitle: str | None = None
    severity: str | None = None
    status: str | None = None
    assessment_id: str
    assessment_name: str
    updated_at: datetime


class DashboardStats(BaseModel):
    scope_assessment_id: str | None
    totals: Totals
    findings_by_severity: dict[str, int]
    findings_by_status: dict[str, int]
    recent_assessments: list[AssessmentRead]
    recent_findings: list[RecentItem]
    recent_activity: list[RecentItem]
    assessment_progress: list[AssessmentProgress]
    outstanding_tasks: list[OutstandingTask]
    outstanding_total: int
