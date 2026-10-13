from __future__ import annotations

from datetime import datetime

from app.schemas.common import LinkedNode, MediumText, Name255, ORMModel, StrictModel


class EvidenceUpdate(StrictModel):
    filename: Name255 | None = None
    description: MediumText | None = None
    collected_at: datetime | None = None


class EvidenceRead(ORMModel):
    id: str
    assessment_id: str
    filename: str
    description: str
    collected_at: datetime | None
    content_type: str
    size_bytes: int
    sha256: str
    preview: str = "none"  # "image" | "text" | "none"
    created_at: datetime
    updated_at: datetime
    link_count: int = 0


class EvidenceDetail(EvidenceRead):
    findings: list[LinkedNode] = []
    assets: list[LinkedNode] = []
    services: list[LinkedNode] = []
    notes_linked: list[LinkedNode] = []
