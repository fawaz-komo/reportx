from __future__ import annotations

from datetime import datetime
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, StringConstraints

T = TypeVar("T")

# Required, trimmed, bounded strings.
Name255 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Name200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Name120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Name100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
OptName255 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
# Long free text (Markdown source). Not stripped so intentional formatting survives.
LongText = Annotated[str, StringConstraints(max_length=100_000)]
MediumText = Annotated[str, StringConstraints(max_length=20_000)]
ShortId = Annotated[str, StringConstraints(min_length=36, max_length=36)]


class StrictModel(BaseModel):
    """Request bodies reject unknown fields, which blocks mass-assignment style mistakes."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class NodeRef(BaseModel):
    type: str
    id: str
    label: str
    subtitle: str | None = None


class LinkedNode(NodeRef):
    """A node reached through a stored relationship."""

    relationship_id: str | None = None
    relation_type: str | None = None
    confidence: str | None = None
    direction: str | None = None  # "out" | "in"


class Timestamps(ORMModel):
    created_at: datetime
    updated_at: datetime
