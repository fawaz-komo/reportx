from __future__ import annotations

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin
from app.models.enums import Confidence, EdgeNodeType, RelationType
from app.models.types import enum_column


class GraphEdge(IdMixin, TimestampMixin, Base):
    """A stored, user-editable relationship between two records of the same assessment.

    Endpoints are polymorphic (type + id), so the database cannot enforce them with foreign keys.
    Integrity is enforced in `app.services.relationships` (validation on write) and
    `app.services.integrity` (edges are deleted whenever an endpoint record is deleted).
    Structural relationships (contains / exposes / has_remediation) are *not* stored here: they are
    derived from real foreign keys when the graph is built.
    """

    __tablename__ = "graph_edges"
    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "source_type",
            "source_id",
            "relation_type",
            "target_type",
            "target_id",
            name="uq_graph_edges_unique_edge",
        ),
        CheckConstraint("NOT (source_type = target_type AND source_id = target_id)", name="no_self_loop"),
        Index("ix_graph_edges_source", "source_type", "source_id"),
        Index("ix_graph_edges_target", "target_type", "target_id"),
    )

    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    source_type: Mapped[EdgeNodeType] = mapped_column(enum_column(EdgeNodeType, name="edgesourcetype"))
    source_id: Mapped[str] = mapped_column(String(36))
    target_type: Mapped[EdgeNodeType] = mapped_column(enum_column(EdgeNodeType, name="edgetargettype"))
    target_id: Mapped[str] = mapped_column(String(36))
    relation_type: Mapped[RelationType] = mapped_column(enum_column(RelationType))
    confidence: Mapped[Confidence] = mapped_column(enum_column(Confidence), default=Confidence.confirmed)
    description: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
