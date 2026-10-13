"""Creating, validating and querying stored graph relationships."""

from __future__ import annotations

from typing import Iterable

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailed
from app.models import GraphEdge, User
from app.models.enums import (
    ALLOWED_EDGES,
    SYMMETRIC_RELATIONS,
    Confidence,
    EdgeNodeType,
    RelationType,
)
from app.schemas.common import LinkedNode
from app.services.access import get_record
from app.services.nodes import NODE_MODELS, fetch_nodes, node_label, node_subtitle


def _model(node_type: EdgeNodeType | str):
    return NODE_MODELS[EdgeNodeType(node_type).value]


def check_allowed(relation: RelationType, source_type: EdgeNodeType, target_type: EdgeNodeType) -> None:
    allowed = ALLOWED_EDGES.get(relation)
    if allowed is None:
        raise ValidationFailed(
            f"'{relation.value}' is a structural relationship and cannot be created manually.", field="relation_type"
        )
    if (source_type, target_type) not in allowed:
        pairs = ", ".join(f"{s.value} → {t.value}" for s, t in sorted(allowed, key=lambda p: (p[0].value, p[1].value)))
        raise ValidationFailed(
            f"'{relation.value}' cannot connect {source_type.value} → {target_type.value}. Allowed: {pairs}.",
            field="relation_type",
        )


def create_edge(
    db: Session,
    user: User,
    *,
    source_type: EdgeNodeType,
    source_id: str,
    target_type: EdgeNodeType,
    target_id: str,
    relation_type: RelationType,
    confidence: Confidence = Confidence.confirmed,
    description: str = "",
    commit: bool = True,
) -> GraphEdge:
    check_allowed(relation_type, source_type, target_type)
    if source_type == target_type and source_id == target_id:
        raise ValidationFailed("A record cannot be related to itself.", field="target_id")
    # Both endpoints must exist, belong to the caller, and be writable (assessment not archived).
    source = get_record(db, user, _model(source_type), source_id, writable=True)
    target = get_record(db, user, _model(target_type), target_id, writable=True)
    if source.assessment_id != target.assessment_id:  # type: ignore[attr-defined]
        raise ValidationFailed("Both records must belong to the same assessment.", field="target_id")
    assessment_id = source.assessment_id  # type: ignore[attr-defined]

    clauses = [
        and_(
            GraphEdge.source_type == source_type,
            GraphEdge.source_id == source_id,
            GraphEdge.target_type == target_type,
            GraphEdge.target_id == target_id,
            GraphEdge.relation_type == relation_type,
        )
    ]
    if relation_type in SYMMETRIC_RELATIONS:
        clauses.append(
            and_(
                GraphEdge.source_type == target_type,
                GraphEdge.source_id == target_id,
                GraphEdge.target_type == source_type,
                GraphEdge.target_id == source_id,
                GraphEdge.relation_type == relation_type,
            )
        )
    if db.scalar(select(GraphEdge.id).where(or_(*clauses))):
        raise ConflictError("This relationship already exists.", code="relationship_exists")

    edge = GraphEdge(
        assessment_id=assessment_id,
        source_type=source_type,
        source_id=source_id,
        target_type=target_type,
        target_id=target_id,
        relation_type=relation_type,
        confidence=confidence,
        description=description,
        created_by_id=user.id,
    )
    db.add(edge)
    if commit:
        db.commit()
    else:
        db.flush()
    return edge


def sync_links(
    db: Session,
    user: User,
    *,
    source_type: EdgeNodeType,
    source_id: str,
    relation: RelationType,
    targets: Iterable[tuple[EdgeNodeType, str]],
    managed_target_types: set[EdgeNodeType],
) -> None:
    """Make the set of outgoing `relation` edges (to the managed target types) equal `targets`.

    Existing edges that are kept retain their confidence and description. New edges are 'confirmed'.
    The caller commits.
    """
    desired = {(EdgeNodeType(t), i) for t, i in targets}
    existing = db.scalars(
        select(GraphEdge).where(
            GraphEdge.source_type == source_type,
            GraphEdge.source_id == source_id,
            GraphEdge.relation_type == relation,
            GraphEdge.target_type.in_(list(managed_target_types)),
        )
    ).all()
    current = {(e.target_type, e.target_id): e for e in existing}
    for key, edge in current.items():
        if key not in desired:
            db.delete(edge)
    for target_type, target_id in desired:
        if target_type not in managed_target_types:
            raise ValidationFailed(f"A {target_type.value} cannot be linked here.", field="references")
        if (target_type, target_id) not in current:
            create_edge(
                db,
                user,
                source_type=source_type,
                source_id=source_id,
                target_type=target_type,
                target_id=target_id,
                relation_type=relation,
                commit=False,
            )


def linked_nodes(db: Session, node_type: EdgeNodeType, node_id: str) -> list[LinkedNode]:
    """All stored relationships touching a node, as labelled linked nodes (both directions)."""
    edges = db.scalars(
        select(GraphEdge).where(
            or_(
                and_(GraphEdge.source_type == node_type, GraphEdge.source_id == node_id),
                and_(GraphEdge.target_type == node_type, GraphEdge.target_id == node_id),
            )
        )
    ).all()
    keys: set[tuple[str, str]] = set()
    for e in edges:
        other = (e.target_type.value, e.target_id) if (e.source_type == node_type and e.source_id == node_id) else (
            e.source_type.value,
            e.source_id,
        )
        keys.add(other)
    objs = fetch_nodes(db, keys)
    out: list[LinkedNode] = []
    for e in edges:
        outgoing = e.source_type == node_type and e.source_id == node_id
        other_type, other_id = (e.target_type.value, e.target_id) if outgoing else (e.source_type.value, e.source_id)
        obj = objs.get((other_type, other_id))
        if obj is None:  # defensive: integrity hooks should make this impossible
            continue
        out.append(
            LinkedNode(
                type=other_type,
                id=other_id,
                label=node_label(other_type, obj),
                subtitle=node_subtitle(other_type, obj),
                relationship_id=e.id,
                relation_type=e.relation_type.value,
                confidence=e.confidence.value,
                direction="out" if outgoing else "in",
            )
        )
    return out


def outgoing_links(
    db: Session, source_type: EdgeNodeType, source_ids: list[str], relation: RelationType
) -> dict[str, list[LinkedNode]]:
    """Batch version of `linked_nodes` for outgoing edges of one relation type (avoids N+1 on lists)."""
    result: dict[str, list[LinkedNode]] = {i: [] for i in source_ids}
    if not source_ids:
        return result
    edges = db.scalars(
        select(GraphEdge).where(
            GraphEdge.source_type == source_type,
            GraphEdge.source_id.in_(source_ids),
            GraphEdge.relation_type == relation,
        )
    ).all()
    objs = fetch_nodes(db, {(e.target_type.value, e.target_id) for e in edges})
    for e in edges:
        obj = objs.get((e.target_type.value, e.target_id))
        if obj is None:
            continue
        result[e.source_id].append(
            LinkedNode(
                type=e.target_type.value,
                id=e.target_id,
                label=node_label(e.target_type.value, obj),
                subtitle=node_subtitle(e.target_type.value, obj),
                relationship_id=e.id,
                relation_type=e.relation_type.value,
                confidence=e.confidence.value,
                direction="out",
            )
        )
    return result
