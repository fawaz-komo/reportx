from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, CheckConstraint, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin
from app.models.enums import FindingStatus, Likelihood, RemediationPriority, RemediationStatus, Severity
from app.models.types import enum_column


class Finding(IdMixin, TimestampMixin, Base):
    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("assessment_id", "number", name="uq_findings_assessment_number"),
        UniqueConstraint("assessment_id", "import_key", name="uq_findings_assessment_import_key"),
        CheckConstraint("cvss_score IS NULL OR (cvss_score >= 0 AND cvss_score <= 10)", name="cvss_range"),
    )

    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[Severity] = mapped_column(enum_column(Severity), default=Severity.medium, index=True)
    status: Mapped[FindingStatus] = mapped_column(enum_column(FindingStatus), default=FindingStatus.draft, index=True)
    impact: Mapped[str] = mapped_column(Text, default="")
    likelihood: Mapped[Likelihood | None] = mapped_column(enum_column(Likelihood), nullable=True)
    reproduction_steps: Mapped[str] = mapped_column(Text, default="")
    reference_links: Mapped[list[Any]] = mapped_column(JSON, default=list)
    cwe: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cvss_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    cvss_vector: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # "<tool>:<rule id>" for findings created by a scanner import; lets a re-import add links without duplicating.
    import_key: Mapped[str | None] = mapped_column(String(200), nullable=True)

    assessment = relationship("Assessment", back_populates="findings")
    # ORM-level cascade so deleting a finding also cleans up graph edges that point at its remediations.
    remediations = relationship(
        "Remediation", back_populates="finding", cascade="all, delete-orphan", order_by="Remediation.created_at"
    )

    @property
    def display_id(self) -> str:
        return f"F-{self.number:03d}"

    @property
    def references(self) -> list[str]:
        return list(self.reference_links or [])


class Remediation(IdMixin, TimestampMixin, Base):
    __tablename__ = "remediations"

    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[RemediationPriority] = mapped_column(
        enum_column(RemediationPriority), default=RemediationPriority.short_term
    )
    status: Mapped[RemediationStatus] = mapped_column(enum_column(RemediationStatus), default=RemediationStatus.open)

    finding = relationship("Finding", back_populates="remediations")
