"""Knowledge-graph assembly.

Nodes come from the real tables. Edges come from two sources:

* structural edges, derived from foreign keys (`contains`, `exposes`, `has_remediation`) - always
  'confirmed' and read-only in the UI;
* stored edges from `graph_edges` (`affects`, `supports`, ...) with a confidence level.

The graph is always scoped to explicit assessment ids, so it never loads unrelated assessments.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assessment, Asset, Evidence, Finding, GraphEdge, Note, Remediation, Service
from app.models.enums import Confidence, NodeType, RelationType
from app.schemas.graph import GraphEdgeOut, GraphNode, GraphResponse, GraphStats
from app.services.nodes import humanize, node_label, node_subtitle

TYPE_PRIORITY = ["assessment", "finding", "asset", "service", "remediation", "evidence", "note"]
MAX_ASSESSMENTS = 20


def node_id(node_type: str, ref_id: str) -> str:
    return f"{node_type}:{ref_id}"


def _to_node(node_type: str, obj: Any, assessment_id: str) -> GraphNode:
    severity = obj.severity.value if node_type == "finding" else None
    status = None
    if hasattr(obj, "status"):
        status = obj.status.value
    label = node_label(node_type, obj)
    if node_type == "finding":
        label = f"{obj.display_id} {obj.title}"
    return GraphNode(
        id=node_id(node_type, obj.id),
        type=node_type,
        ref_id=obj.id,
        label=label,
        subtitle=node_subtitle(node_type, obj),
        severity=severity,
        status=status,
        assessment_id=assessment_id,
        updated_at=getattr(obj, "updated_at", None),
    )


def build_graph(
    db: Session,
    assessments: list[Assessment],
    *,
    node_types: set[str] | None = None,
    severities: set[str] | None = None,
    relation_types: set[str] | None = None,
    confidences: set[str] | None = None,
    q: str | None = None,
    limit: int = 2000,
) -> GraphResponse:
    ids = [a.id for a in assessments]
    nodes: dict[str, GraphNode] = {}
    structural: list[tuple[str, str, RelationType]] = []

    for a in assessments:
        nodes[node_id("assessment", a.id)] = _to_node("assessment", a, a.id)

    for node_type, model in (
        ("asset", Asset),
        ("service", Service),
        ("finding", Finding),
        ("evidence", Evidence),
        ("note", Note),
        ("remediation", Remediation),
    ):
        for obj in db.scalars(select(model).where(model.assessment_id.in_(ids))).all():
            n = _to_node(node_type, obj, obj.assessment_id)
            nodes[n.id] = n
            if node_type in ("asset", "finding", "evidence", "note"):
                structural.append((node_id("assessment", obj.assessment_id), n.id, RelationType.contains))
            elif node_type == "service":
                structural.append((node_id("asset", obj.asset_id), n.id, RelationType.exposes))
            elif node_type == "remediation":
                structural.append((node_id("finding", obj.finding_id), n.id, RelationType.has_remediation))

    # ---- node filters
    def keep(n: GraphNode) -> bool:
        if node_types and n.type not in node_types:
            return False
        if severities and n.type == "finding" and n.severity not in severities:
            return False
        if q and q.strip().lower() not in f"{n.label} {n.subtitle or ''}".lower():
            return False
        return True

    kept = {nid: n for nid, n in nodes.items() if keep(n)}

    truncated = False
    if len(kept) > limit:
        truncated = True
        ordered = sorted(
            kept.values(),
            key=lambda n: (TYPE_PRIORITY.index(n.type), -(n.updated_at.timestamp() if n.updated_at else 0)),
        )
        kept = {n.id: n for n in ordered[:limit]}

    # ---- edges
    edges: list[GraphEdgeOut] = []
    for source, target, relation in structural:
        edges.append(
            GraphEdgeOut(
                id=f"{relation.value}:{source}>{target}",
                source=source,
                target=target,
                relation_type=relation.value,
                confidence=Confidence.confirmed.value,
                structural=True,
                editable=False,
            )
        )
    for e in db.scalars(select(GraphEdge).where(GraphEdge.assessment_id.in_(ids))).all():
        edges.append(
            GraphEdgeOut(
                id=e.id,
                source=node_id(e.source_type.value, e.source_id),
                target=node_id(e.target_type.value, e.target_id),
                relation_type=e.relation_type.value,
                confidence=e.confidence.value,
                structural=False,
                editable=True,
                relationship_id=e.id,
                description=e.description,
            )
        )

    def keep_edge(e: GraphEdgeOut) -> bool:
        if e.source not in kept or e.target not in kept:
            return False
        if relation_types and e.relation_type not in relation_types:
            return False
        if confidences and e.confidence not in confidences:
            return False
        return True

    final_edges = [e for e in edges if keep_edge(e)]
    counts = Counter(n.type for n in kept.values())
    return GraphResponse(
        nodes=list(kept.values()),
        edges=final_edges,
        stats=GraphStats(
            nodes=len(kept), edges=len(final_edges), truncated=truncated, nodes_by_type=dict(counts)
        ),
    )


def node_properties(node_type: str, obj: Any) -> dict[str, Any]:
    def clip(text: str | None, n: int = 2000) -> str | None:
        return None if text is None else (text if len(text) <= n else text[:n] + "…")

    if node_type == "assessment":
        return {
            "client": obj.client,
            "status": humanize(obj.status),
            "scope": clip(obj.scope),
            "objectives": clip(obj.objectives),
            "start_date": obj.start_date.isoformat() if obj.start_date else None,
            "end_date": obj.end_date.isoformat() if obj.end_date else None,
            "archived": obj.is_archived,
        }
    if node_type == "asset":
        return {"type": humanize(obj.asset_type), "address": obj.address, "status": humanize(obj.status), "description": clip(obj.description)}
    if node_type == "service":
        return {"asset_id": obj.asset_id, "port": obj.port, "protocol": obj.protocol.value, "name": obj.name, "version": obj.version, "notes": clip(obj.notes)}
    if node_type == "finding":
        return {
            "id": obj.display_id,
            "severity": humanize(obj.severity),
            "status": humanize(obj.status),
            "cwe": obj.cwe,
            "cvss_score": obj.cvss_score,
            "cvss_vector": obj.cvss_vector,
            "description": clip(obj.description),
        }
    if node_type == "evidence":
        return {
            "filename": obj.filename,
            "content_type": obj.content_type,
            "size_bytes": obj.size_bytes,
            "sha256": obj.sha256,
            "collected_at": obj.collected_at.isoformat() if obj.collected_at else None,
            "description": clip(obj.description),
        }
    if node_type == "note":
        return {"content": clip(obj.content)}
    if node_type == "remediation":
        return {"finding_id": obj.finding_id, "priority": humanize(obj.priority), "status": humanize(obj.status), "description": clip(obj.description)}
    return {}
