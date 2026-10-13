from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import Confidence, EdgeNodeType, RelationType
from app.schemas.common import ORMModel, ShortId, StrictModel


class GraphNode(BaseModel):
    id: str  # "<type>:<ref_id>"
    type: str
    ref_id: str
    label: str
    subtitle: str | None = None
    severity: str | None = None
    status: str | None = None
    assessment_id: str
    updated_at: datetime | None = None


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    relation_type: str
    confidence: str
    structural: bool
    editable: bool
    relationship_id: str | None = None
    description: str = ""


class GraphStats(BaseModel):
    nodes: int
    edges: int
    truncated: bool
    nodes_by_type: dict[str, int]


class GraphResponse(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdgeOut]
    stats: GraphStats


class GraphNodeDetail(BaseModel):
    node: GraphNode
    properties: dict
    neighbors: list[GraphNode]
    edges: list[GraphEdgeOut]


class EdgeCreate(StrictModel):
    source_type: EdgeNodeType
    source_id: ShortId
    target_type: EdgeNodeType
    target_id: ShortId
    relation_type: RelationType
    confidence: Confidence = Confidence.confirmed
    description: str = Field("", max_length=5000)


class EdgeUpdate(StrictModel):
    relation_type: RelationType | None = None
    confidence: Confidence | None = None
    description: str | None = Field(None, max_length=5000)


class EdgeEndpoint(BaseModel):
    type: str
    id: str
    label: str


class EdgeRead(BaseModel):
    id: str
    assessment_id: str
    source: EdgeEndpoint
    target: EdgeEndpoint
    relation_type: RelationType
    confidence: Confidence
    description: str
    created_at: datetime
    updated_at: datetime
