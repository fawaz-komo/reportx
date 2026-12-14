"""ORM models. Importing this package registers every table on `Base.metadata`."""

from app.core.db import Base
from app.models.assessment import Assessment, Asset, Service
from app.models.evidence import Evidence
from app.models.finding import Finding, Remediation
from app.models.graph import GraphEdge
from app.models.mfa import MfaRecoveryCode
from app.models.note import Note, NoteRevision
from app.models.oauth import OAuthIdentity, OAuthLoginCode
from app.models.report import Report, report_assets, report_evidence, report_findings, report_remediations
from app.models.user import User

__all__ = [
    "Base",
    "User",
    "Assessment",
    "Asset",
    "Service",
    "Finding",
    "Remediation",
    "Evidence",
    "Note",
    "NoteRevision",
    "GraphEdge",
    "OAuthIdentity",
    "OAuthLoginCode",
    "MfaRecoveryCode",
    "Report",
    "report_assets",
    "report_evidence",
    "report_findings",
    "report_remediations",
]
