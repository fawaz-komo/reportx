from __future__ import annotations

import re
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.models.enums import FindingStatus, Likelihood, RemediationPriority, RemediationStatus, Severity
from app.schemas.common import (
    LinkedNode,
    LongText,
    MediumText,
    Name255,
    NodeRef,
    ORMModel,
    ShortId,
    StrictModel,
)

CWE_RE = re.compile(r"^CWE-\d{1,5}$")
CVSS_VECTOR_RE = re.compile(r"^CVSS:3\.[01]/AV:[NALP]/AC:[LH]/PR:[NLH]/UI:[NR]/S:[UC]/C:[NLH]/I:[NLH]/A:[NLH]$")


def validate_references(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    if len(values) > 50:
        raise ValueError("At most 50 references are allowed.")
    cleaned = []
    for item in values:
        item = item.strip()
        if not item:
            continue
        if len(item) > 2000:
            raise ValueError("Each reference must be at most 2000 characters.")
        cleaned.append(item)
    return cleaned


class _FindingFields(StrictModel):
    @field_validator("cwe", check_fields=False)
    @classmethod
    def _cwe(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        v = v.strip().upper()
        if not CWE_RE.match(v):
            raise ValueError("CWE must look like 'CWE-89'.")
        return v

    @field_validator("cvss_vector", check_fields=False)
    @classmethod
    def _vector(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        v = v.strip()
        if not CVSS_VECTOR_RE.match(v):
            raise ValueError(
                "CVSS vector must be a CVSS 3.0/3.1 base vector, e.g. 'CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H'."
            )
        return v

    @field_validator("references", check_fields=False)
    @classmethod
    def _refs(cls, v: list[str] | None) -> list[str] | None:
        return validate_references(v)


class FindingCreate(_FindingFields):
    assessment_id: ShortId
    title: Name255
    description: LongText = ""
    severity: Severity = Severity.medium
    status: FindingStatus = FindingStatus.draft
    impact: MediumText = ""
    likelihood: Likelihood | None = None
    reproduction_steps: LongText = ""
    references: list[str] = Field(default_factory=list)
    cwe: str | None = None
    cvss_score: float | None = Field(None, ge=0, le=10)
    cvss_vector: str | None = None
    affected_asset_ids: list[ShortId] = Field(default_factory=list, max_length=200)
    affected_service_ids: list[ShortId] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def _round(self):
        if self.cvss_score is not None:
            self.cvss_score = round(self.cvss_score, 1)
        return self


class FindingUpdate(_FindingFields):
    title: Name255 | None = None
    description: LongText | None = None
    severity: Severity | None = None
    status: FindingStatus | None = None
    impact: MediumText | None = None
    likelihood: Likelihood | None = None
    reproduction_steps: LongText | None = None
    references: list[str] | None = None
    cwe: str | None = None
    cvss_score: float | None = Field(None, ge=0, le=10)
    cvss_vector: str | None = None
    affected_asset_ids: list[ShortId] | None = Field(None, max_length=200)
    affected_service_ids: list[ShortId] | None = Field(None, max_length=200)


class FindingRead(ORMModel):
    id: str
    assessment_id: str
    number: int
    display_id: str
    title: str
    description: str
    severity: Severity
    status: FindingStatus
    impact: str
    likelihood: Likelihood | None
    reproduction_steps: str
    references: list[str]
    cwe: str | None
    cvss_score: float | None
    cvss_vector: str | None
    created_at: datetime
    updated_at: datetime
    evidence_count: int = 0
    remediation_count: int = 0
    affected: list[NodeRef] = []


class RemediationCreate(StrictModel):
    finding_id: ShortId
    title: Name255
    description: LongText = ""
    priority: RemediationPriority = RemediationPriority.short_term
    status: RemediationStatus = RemediationStatus.open


class RemediationUpdate(StrictModel):
    title: Name255 | None = None
    description: LongText | None = None
    priority: RemediationPriority | None = None
    status: RemediationStatus | None = None


class RemediationRead(ORMModel):
    id: str
    assessment_id: str
    finding_id: str
    title: str
    description: str
    priority: RemediationPriority
    status: RemediationStatus
    created_at: datetime
    updated_at: datetime


class FindingDetail(FindingRead):
    remediations: list[RemediationRead] = []
    affected_assets: list[LinkedNode] = []
    affected_services: list[LinkedNode] = []
    evidence: list[LinkedNode] = []
    related_findings: list[LinkedNode] = []
    notes_linked: list[LinkedNode] = []
