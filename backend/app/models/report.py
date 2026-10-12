from __future__ import annotations

from sqlalchemy import Column, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin
from app.models.enums import ReportStatus, ReportTemplate
from app.models.types import enum_column


def _assoc(name: str, target_table: str, target_col: str) -> Table:
    return Table(
        name,
        Base.metadata,
        Column("report_id", String(36), ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        Column(target_col, String(36), ForeignKey(f"{target_table}.id", ondelete="CASCADE"), primary_key=True),
    )


report_findings = _assoc("report_findings", "findings", "finding_id")
report_assets = _assoc("report_assets", "assets", "asset_id")
report_evidence = _assoc("report_evidence", "evidence", "evidence_id")
report_remediations = _assoc("report_remediations", "remediations", "remediation_id")


class Report(IdMixin, TimestampMixin, Base):
    __tablename__ = "reports"

    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    template: Mapped[ReportTemplate] = mapped_column(enum_column(ReportTemplate), default=ReportTemplate.standard)
    status: Mapped[ReportStatus] = mapped_column(enum_column(ReportStatus), default=ReportStatus.draft)
    author: Mapped[str] = mapped_column(String(120), default="")
    executive_summary: Mapped[str] = mapped_column(Text, default="")
    methodology: Mapped[str] = mapped_column(Text, default="")

    # Selections are real many-to-many tables with ON DELETE CASCADE, so deleting a finding/asset/evidence/
    # remediation silently removes it from reports without leaving dangling ids.
    findings = relationship("Finding", secondary=report_findings, order_by="Finding.number")
    assets = relationship("Asset", secondary=report_assets, order_by="Asset.name")
    evidence_items = relationship("Evidence", secondary=report_evidence, order_by="Evidence.created_at")
    remediations = relationship("Remediation", secondary=report_remediations, order_by="Remediation.created_at")
