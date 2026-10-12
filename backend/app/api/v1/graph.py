from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError, ValidationFailed
from app.models import Assessment
from app.models.enums import Confidence, NodeType, RelationType, Severity
from app.schemas.graph import GraphNodeDetail, GraphResponse
from app.services.access import get_assessment, get_record
from app.services.graph import MAX_ASSESSMENTS, build_graph, node_id, node_properties
from app.services.nodes import NODE_MODELS

router = APIRouter(prefix="/graph", tags=["Knowledge graph"])


@router.get(
    "",
    response_model=GraphResponse,
    summary="Graph data for one or more assessments",
    description=(
        "Returns the nodes and edges of the requested assessments only. `assessment_id` is required and may be "
        "repeated. Filters: `node_type`, `severity` (findings only), `relation_type`, `confidence`, `q` (label search). "
        "Edges are dropped when an endpoint is filtered out. Structural edges (`contains`, `exposes`, "
        "`has_remediation`) are read-only; stored edges carry a confidence of confirmed, inferred or unverified."
    ),
)
def get_graph(
    db: DbSession,
    user: CurrentUser,
    assessment_id: Annotated[list[str] | None, Query()] = None,
    node_type: Annotated[list[NodeType] | None, Query()] = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    relation_type: Annotated[list[RelationType] | None, Query()] = None,
    confidence: Annotated[list[Confidence] | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 2000,
):
    if not assessment_id:
        raise ValidationFailed("At least one assessment_id is required.", field="assessment_id")
    if len(set(assessment_id)) > MAX_ASSESSMENTS:
        raise ValidationFailed(f"At most {MAX_ASSESSMENTS} assessments can be graphed at once.", field="assessment_id")
    assessments = [get_assessment(db, user, i) for i in dict.fromkeys(assessment_id)]
    return build_graph(
        db,
        assessments,
        node_types={t.value for t in node_type} if node_type else None,
        severities={s.value for s in severity} if severity else None,
        relation_types={r.value for r in relation_type} if relation_type else None,
        confidences={c.value for c in confidence} if confidence else None,
        q=q,
        limit=limit,
    )


@router.get("/nodes/{node_type}/{ref_id}", response_model=GraphNodeDetail, summary="A node, its properties and neighbours")
def get_node(node_type: NodeType, ref_id: str, db: DbSession, user: CurrentUser):
    if node_type == NodeType.assessment:
        obj = get_assessment(db, user, ref_id)
        assessment = obj
    else:
        obj = get_record(db, user, NODE_MODELS[node_type.value], ref_id)
        assessment = db.get(Assessment, obj.assessment_id)
    if assessment is None:  # pragma: no cover - FK guarantees this
        raise NotFoundError("Assessment")
    graph = build_graph(db, [assessment], limit=5000)
    nid = node_id(node_type.value, ref_id)
    edges = [e for e in graph.edges if e.source == nid or e.target == nid]
    neighbor_ids = {e.source for e in edges} | {e.target for e in edges}
    neighbor_ids.discard(nid)
    by_id = {n.id: n for n in graph.nodes}
    return GraphNodeDetail(
        node=by_id[nid],
        properties=node_properties(node_type.value, obj),
        neighbors=[by_id[i] for i in sorted(neighbor_ids) if i in by_id][:300],
        edges=edges[:600],
    )
