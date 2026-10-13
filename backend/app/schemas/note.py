from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.models.enums import EdgeNodeType
from app.schemas.common import LinkedNode, LongText, Name255, ORMModel, ShortId, StrictModel


class NoteTarget(StrictModel):
    type: EdgeNodeType
    id: ShortId


class NoteCreate(StrictModel):
    assessment_id: ShortId
    title: Name255
    content: LongText = ""
    references: list[NoteTarget] = Field(default_factory=list, max_length=100)


class NoteUpdate(StrictModel):
    title: Name255 | None = None
    content: LongText | None = None
    references: list[NoteTarget] | None = Field(None, max_length=100)


class NoteRead(ORMModel):
    id: str
    assessment_id: str
    title: str
    content: str
    created_at: datetime
    updated_at: datetime
    revision_count: int = 0
    references: list[LinkedNode] = []


class NoteRevisionRead(ORMModel):
    id: str
    revision: int
    title: str
    content: str
    created_at: datetime
