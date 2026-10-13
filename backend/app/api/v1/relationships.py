from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import and_, or_, select

from app.api.deps import CurrentUser, DbSession, Pagination
from app.core.errors import ConflictError, ValidationFailed
from app.core.logging import audit
from app.models import GraphEdge
from app.models.enums import (
    STORED_RELATION_TYPES,
    Confidence,
    EdgeNodeType,
    RelationType,
    SYMMETRIC_RELATIONS,
)
from app.schemas.common import Page
from app.schemas.graph import EdgeCreate, EdgeEndpoint, EdgeRead, EdgeUpdate
from app.services.access import get_record, owned_select, page_response, paginate
from app.services.nodes import fetch_nodes, node_label
from app.services.relationships import check_allowed, create_edge

router = APIRouter(prefix="/relationships", tags=["Relationships"])


def edge_reads(db, edges: list[GraphEdge]) -> list[EdgeRead]:
    objs = fetch_nodes(db, [(e.source_type.value, e.source_id) for e in edges] + [(e.target_type.value, e.target_id) for e in edges])
    out = []
    for e in edges:
        src = objs.get((e.source_type.value, e.source_id))
        tgt = objs.get((e.target_type.value, e.target_id))
        out.append(
            EdgeRead(
                id=e.id,
                assessment_id=e.assessment_id,
                source=EdgeEndpoint(type=e.source_type.value, id=e.source_id, label=node_label(e.source_type.value, src) if src else "(missing)"),
                target=EdgeEndpoint(type=e.target_type.value, id=e.target_id, label=node_label(e.target_type.value, tgt) if tgt else "(missing)"),
                relation_type=e.relation_type,
                confidence=e.confidence,
                description=e.description,
                created_at=e.created_at,
                updated_at=e.updated_at,
            )
        )
    return out


@router.get("", response_model=Page[EdgeRead], summary="List stored relationships")
def list_relationships(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    relation_type: RelationType | None = None,
    confidence: Confidence | None = None,
    node_type: Annotated[EdgeNodeType | None, Query(description="Edges touching a node (use with node_id)")] = None,
    node_id: str | None = None,
):
    stmt = owned_select(GraphEdge, user, assessment_id, db=db)
    if relation_type:
        stmt = stmt.where(GraphEdge.relation_type == relation_type)
    if confidence:
        stmt = stmt.where(GraphEdge.confidence == confidence)
    if node_type and node_id:
        stmt = stmt.where(
            or_(
                and_(GraphEdge.source_type == node_type, GraphEdge.source_id == node_id),
                and_(GraphEdge.target_type == node_type, GraphEdge.target_id == node_id),
            )
        )
    elif node_type or node_id:
        raise ValidationFailed("node_type and node_id must be used together.", field="node_type")
    stmt = stmt.order_by(GraphEdge.created_at.desc(), GraphEdge.id)
    items, total, pages = paginate(db, stmt, params)
    return page_response(edge_reads(db, items), total, pages, params)


@router.get("/types", summary="Allowed relationship types and endpoint pairs")
def relationship_types(user: CurrentUser):
    from app.models.enums import ALLOWED_EDGES

    return [
        {
            "relation_type": r.value,
            "symmetric": r in SYMMETRIC_RELATIONS,
            "allowed": [{"source": s.value, "target": t.value} for s, t in sorted(ALLOWED_EDGES[r], key=lambda p: (p[0].value, p[1].value))],
        }
        for r in STORED_RELATION_TYPES
    ]


@router.post("", response_model=EdgeRead, status_code=status.HTTP_201_CREATED, summary="Create a relationship")
def create_relationship(body: EdgeCreate, db: DbSession, user: CurrentUser):
    edge = create_edge(db, user, **body.model_dump())
    audit(user.id, "create", "relationship", edge.id, assessment_id=edge.assessment_id)
    return edge_reads(db, [edge])[0]


@router.get("/{edge_id}", response_model=EdgeRead, summary="Get a relationship")
def get_relationship(edge_id: str, db: DbSession, user: CurrentUser):
    return edge_reads(db, [get_record(db, user, GraphEdge, edge_id)])[0]


@router.patch("/{edge_id}", response_model=EdgeRead, summary="Update a relationship's type, confidence or description")
def update_relationship(edge_id: str, body: EdgeUpdate, db: DbSession, user: CurrentUser):
    edge = get_record(db, user, GraphEdge, edge_id, writable=True)
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is None:
            raise ValidationFailed("This field cannot be null.", field=key)
    new_type = data.get("relation_type", edge.relation_type)
    if new_type != edge.relation_type:
        check_allowed(new_type, edge.source_type, edge.target_type)
        duplicate = db.scalar(
            select(GraphEdge.id).where(
                GraphEdge.id != edge.id,
                GraphEdge.source_type == edge.source_type,
                GraphEdge.source_id == edge.source_id,
                GraphEdge.target_type == edge.target_type,
                GraphEdge.target_id == edge.target_id,
                GraphEdge.relation_type == new_type,
            )
        )
        if duplicate:
            raise ConflictError("This relationship already exists.", code="relationship_exists")
    for key, value in data.items():
        setattr(edge, key, value)
    db.commit()
    audit(user.id, "update", "relationship", edge.id, assessment_id=edge.assessment_id)
    return edge_reads(db, [edge])[0]


@router.delete("/{edge_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a relationship")
def delete_relationship(edge_id: str, db: DbSession, user: CurrentUser):
    edge = get_record(db, user, GraphEdge, edge_id, writable=True)
    assessment_id = edge.assessment_id
    db.delete(edge)
    db.commit()
    audit(user.id, "delete", "relationship", edge_id, assessment_id=assessment_id)
