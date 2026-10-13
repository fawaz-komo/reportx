"""Resolving (type, id) node references into labelled nodes."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assessment, Asset, Evidence, Finding, Note, Remediation, Service
from app.models.enums import NodeType
from app.schemas.common import NodeRef

NODE_MODELS: dict[str, Any] = {
    NodeType.assessment.value: Assessment,
    NodeType.asset.value: Asset,
    NodeType.service.value: Service,
    NodeType.finding.value: Finding,
    NodeType.evidence.value: Evidence,
    NodeType.note.value: Note,
    NodeType.remediation.value: Remediation,
}


def humanize(value: Any) -> str:
    return str(getattr(value, "value", value)).replace("_", " ").capitalize()


def node_label(node_type: str, obj: Any, asset_names: dict[str, str] | None = None) -> str:
    if node_type == "assessment":
        return obj.name
    if node_type == "asset":
        return obj.name
    if node_type == "service":
        return f"{obj.name} :{obj.port}/{obj.protocol.value}"
    if node_type == "finding":
        return obj.title
    if node_type == "evidence":
        return obj.filename
    if node_type in ("note", "remediation"):
        return obj.title
    return str(getattr(obj, "id", ""))


def node_subtitle(node_type: str, obj: Any) -> str | None:
    if node_type == "assessment":
        return f"{humanize(obj.status)}" + (f" · {obj.client}" if obj.client else "")
    if node_type == "asset":
        return f"{humanize(obj.asset_type)} · {humanize(obj.status)}"
    if node_type == "service":
        return f"{obj.version}" if obj.version else "Service"
    if node_type == "finding":
        return f"{obj.display_id} · {humanize(obj.severity)} · {humanize(obj.status)}"
    if node_type == "evidence":
        return f"{obj.content_type} · {obj.size_bytes:,} bytes"
    if node_type == "note":
        return "Note"
    if node_type == "remediation":
        return f"{humanize(obj.priority)} · {humanize(obj.status)}"
    return None


def fetch_nodes(db: Session, keys: Iterable[tuple[str, str]]) -> dict[tuple[str, str], Any]:
    """Batch-load ORM objects for (type, id) keys, one query per type."""
    grouped: dict[str, set[str]] = defaultdict(set)
    for node_type, node_id in keys:
        grouped[node_type].add(node_id)
    result: dict[tuple[str, str], Any] = {}
    for node_type, ids in grouped.items():
        model = NODE_MODELS.get(node_type)
        if model is None or not ids:
            continue
        for obj in db.scalars(select(model).where(model.id.in_(ids))).all():
            result[(node_type, obj.id)] = obj
    return result


def to_ref(node_type: str, obj: Any) -> NodeRef:
    return NodeRef(type=node_type, id=obj.id, label=node_label(node_type, obj), subtitle=node_subtitle(node_type, obj))
