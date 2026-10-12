"""Referential integrity for polymorphic graph edges.

`graph_edges` endpoints are (type, id) pairs, so the database cannot cascade deletes to them.
Instead, whenever an ORM object that can be an edge endpoint is deleted, its edges are removed
in the same transaction. Cascaded ORM deletes (asset -> services, finding -> remediations) also
fire these hooks. Deleting a whole assessment is covered by the `assessment_id` foreign key
(ON DELETE CASCADE) on `graph_edges`.

Never delete these records with bulk `DELETE` queries: that bypasses these hooks.
"""

from __future__ import annotations

from sqlalchemy import and_, delete, event, or_
from sqlalchemy.engine import Connection

from app.models import Asset, Evidence, Finding, GraphEdge, Note, Remediation, Service
from app.models.enums import EdgeNodeType

_ENDPOINT_MODELS: dict[type, EdgeNodeType] = {
    Asset: EdgeNodeType.asset,
    Service: EdgeNodeType.service,
    Finding: EdgeNodeType.finding,
    Evidence: EdgeNodeType.evidence,
    Note: EdgeNodeType.note,
    Remediation: EdgeNodeType.remediation,
}

_registered = False


def _make_listener(node_type: EdgeNodeType):
    def _delete_edges(_mapper, connection: Connection, target) -> None:
        connection.execute(
            delete(GraphEdge).where(
                or_(
                    and_(GraphEdge.source_type == node_type, GraphEdge.source_id == target.id),
                    and_(GraphEdge.target_type == node_type, GraphEdge.target_id == target.id),
                )
            )
        )

    return _delete_edges


def register_integrity_hooks() -> None:
    global _registered
    if _registered:
        return
    for model, node_type in _ENDPOINT_MODELS.items():
        event.listen(model, "before_delete", _make_listener(node_type))
    _registered = True
