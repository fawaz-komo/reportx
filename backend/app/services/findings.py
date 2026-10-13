"""Finding helpers: numbering, CVSS reconciliation and read-model enrichment."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.models import Finding, GraphEdge, Remediation
from app.models.enums import EdgeNodeType, RelationType
from app.schemas.common import NodeRef
from app.schemas.finding import FindingRead
from app.services.cvss import base_score
from app.services.nodes import fetch_nodes, node_label, node_subtitle


def next_number(db: Session, assessment_id: str) -> int:
    return (db.scalar(select(func.coalesce(func.max(Finding.number), 0)).where(Finding.assessment_id == assessment_id)) or 0) + 1


def reconcile_cvss(
    vector: str | None, score: float | None, *, vector_in_update: bool = True, score_in_update: bool = True
) -> float | None:
    """Return the score to store, validating consistency between a vector and a score."""
    if vector is None:
        return score
    computed = base_score(vector)
    if score is None or (vector_in_update and not score_in_update):
        return computed
    if abs(score - computed) > 0.05:
        raise ValidationFailed(
            f"cvss_score {score} does not match the vector (computed base score: {computed}). "
            "Correct the score, or clear the vector to enter a score manually.",
            field="cvss_score",
        )
    return score


def finding_reads(db: Session, findings: list[Finding]) -> list[FindingRead]:
    ids = [f.id for f in findings]
    evidence_counts: dict[str, int] = {}
    remediation_counts: dict[str, int] = {}
    affected: dict[str, list[NodeRef]] = {i: [] for i in ids}
    if ids:
        for fid, n in db.execute(
            select(GraphEdge.target_id, func.count())
            .where(
                GraphEdge.relation_type == RelationType.supports,
                GraphEdge.target_type == EdgeNodeType.finding,
                GraphEdge.target_id.in_(ids),
            )
            .group_by(GraphEdge.target_id)
        ).all():
            evidence_counts[fid] = n
        for fid, n in db.execute(
            select(Remediation.finding_id, func.count())
            .where(Remediation.finding_id.in_(ids))
            .group_by(Remediation.finding_id)
        ).all():
            remediation_counts[fid] = n
        edges = db.scalars(
            select(GraphEdge).where(
                GraphEdge.relation_type == RelationType.affects,
                GraphEdge.source_type == EdgeNodeType.finding,
                GraphEdge.source_id.in_(ids),
            )
        ).all()
        objs = fetch_nodes(db, {(e.target_type.value, e.target_id) for e in edges})
        for e in edges:
            obj = objs.get((e.target_type.value, e.target_id))
            if obj is not None:
                affected[e.source_id].append(
                    NodeRef(
                        type=e.target_type.value,
                        id=e.target_id,
                        label=node_label(e.target_type.value, obj),
                        subtitle=node_subtitle(e.target_type.value, obj),
                    )
                )
    out = []
    for f in findings:
        read = FindingRead.model_validate(f)
        read.evidence_count = evidence_counts.get(f.id, 0)
        read.remediation_count = remediation_counts.get(f.id, 0)
        read.affected = sorted(affected[f.id], key=lambda n: n.label.lower())
        out.append(read)
    return out
