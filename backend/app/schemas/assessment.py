from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, model_validator

from app.models.enums import AssessmentStatus
from app.schemas.common import LongText, MediumText, Name200, ORMModel, StrictModel


def _check_dates(start: date | None, end: date | None) -> None:
    if start and end and end < start:
        raise ValueError("end_date must not be before start_date.")


class AssessmentBase(StrictModel):
    name: Name200
    client: str | None = Field(None, max_length=200)
    scope: MediumText = ""
    objectives: MediumText = ""
    start_date: date | None = None
    end_date: date | None = None
    status: AssessmentStatus = AssessmentStatus.planning
    notes: LongText = ""

    @model_validator(mode="after")
    def _dates(self):
        _check_dates(self.start_date, self.end_date)
        return self


class AssessmentCreate(AssessmentBase):
    pass


class AssessmentUpdate(StrictModel):
    name: Name200 | None = None
    client: str | None = Field(None, max_length=200)
    scope: MediumText | None = None
    objectives: MediumText | None = None
    start_date: date | None = None
    end_date: date | None = None
    status: AssessmentStatus | None = None
    notes: LongText | None = None


class AssessmentCounts(BaseModel):
    assets: int = 0
    services: int = 0
    findings: int = 0
    evidence: int = 0
    notes: int = 0
    reports: int = 0


class AssessmentRead(ORMModel):
    id: str
    name: str
    client: str | None
    scope: str
    objectives: str
    start_date: date | None
    end_date: date | None
    status: AssessmentStatus
    notes: str
    archived_at: datetime | None
    is_archived: bool
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    counts: AssessmentCounts = AssessmentCounts()
