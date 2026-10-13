from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ReportStatus, ReportTemplate
from app.schemas.common import LongText, MediumText, Name255, ORMModel, ShortId, StrictModel


class ReportCreate(StrictModel):
    assessment_id: ShortId
    title: Name255
    template: ReportTemplate = ReportTemplate.standard
    status: ReportStatus = ReportStatus.draft
    author: str = Field("", max_length=120)
    executive_summary: LongText = ""
    methodology: LongText = ""
    # None => sensible default selection (see services.reports.default_selection)
    finding_ids: list[ShortId] | None = Field(None, max_length=1000)
    asset_ids: list[ShortId] | None = Field(None, max_length=1000)
    evidence_ids: list[ShortId] | None = Field(None, max_length=1000)
    remediation_ids: list[ShortId] | None = Field(None, max_length=1000)


class ReportUpdate(StrictModel):
    title: Name255 | None = None
    template: ReportTemplate | None = None
    status: ReportStatus | None = None
    author: str | None = Field(None, max_length=120)
    executive_summary: LongText | None = None
    methodology: LongText | None = None
    finding_ids: list[ShortId] | None = Field(None, max_length=1000)
    asset_ids: list[ShortId] | None = Field(None, max_length=1000)
    evidence_ids: list[ShortId] | None = Field(None, max_length=1000)
    remediation_ids: list[ShortId] | None = Field(None, max_length=1000)


class ReportRead(ORMModel):
    id: str
    assessment_id: str
    title: str
    template: ReportTemplate
    status: ReportStatus
    author: str
    executive_summary: str
    methodology: str
    created_at: datetime
    updated_at: datetime
    finding_ids: list[str] = []
    asset_ids: list[str] = []
    evidence_ids: list[str] = []
    remediation_ids: list[str] = []


class ReportPreview(BaseModel):
    report: ReportRead
    html: str
    markdown: str
    generated_at: datetime
    stats: dict
