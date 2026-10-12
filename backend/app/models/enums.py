"""Domain enumerations shared by models and schemas."""

from __future__ import annotations

from enum import Enum


class StrEnum(str, Enum):
    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value


class AssessmentStatus(StrEnum):
    planning = "planning"
    active = "active"
    review = "review"
    completed = "completed"


class AssetType(StrEnum):
    host = "host"
    domain = "domain"
    ip_address = "ip_address"
    web_application = "web_application"
    api = "api"
    network_device = "network_device"
    cloud_resource = "cloud_resource"
    other = "other"


class AssetStatus(StrEnum):
    in_scope = "in_scope"
    out_of_scope = "out_of_scope"
    discovered = "discovered"
    needs_review = "needs_review"


class Protocol(StrEnum):
    tcp = "tcp"
    udp = "udp"
    sctp = "sctp"


class Severity(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    informational = "informational"


SEVERITY_ORDER = [Severity.critical, Severity.high, Severity.medium, Severity.low, Severity.informational]
SEVERITY_RANK = {s.value: i for i, s in enumerate(SEVERITY_ORDER)}


class FindingStatus(StrEnum):
    draft = "draft"
    needs_review = "needs_review"
    confirmed = "confirmed"
    remediated = "remediated"
    false_positive = "false_positive"


class Likelihood(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"


class RemediationPriority(StrEnum):
    immediate = "immediate"
    short_term = "short_term"
    long_term = "long_term"


class RemediationStatus(StrEnum):
    open = "open"
    in_progress = "in_progress"
    implemented = "implemented"
    verified = "verified"


class NodeType(StrEnum):
    assessment = "assessment"
    asset = "asset"
    service = "service"
    finding = "finding"
    evidence = "evidence"
    note = "note"
    remediation = "remediation"


class EdgeNodeType(StrEnum):
    """Node types that may appear as an endpoint of a stored relationship."""

    asset = "asset"
    service = "service"
    finding = "finding"
    evidence = "evidence"
    note = "note"
    remediation = "remediation"


class RelationType(StrEnum):
    # Stored (user-editable) relationships
    affects = "affects"  # finding -> asset | service
    supports = "supports"  # evidence -> finding
    references = "references"  # note -> asset | service | finding | evidence | remediation
    captured_from = "captured_from"  # evidence -> asset | service
    related_to = "related_to"  # finding-finding, asset-asset, service-service
    leads_to = "leads_to"  # finding -> finding (attack chain), asset -> asset (pivot)
    # Structural (derived from foreign keys, never stored in the edge table)
    contains = "contains"  # assessment -> asset | finding | evidence | note
    exposes = "exposes"  # asset -> service
    has_remediation = "has_remediation"  # finding -> remediation


STORED_RELATION_TYPES = [
    RelationType.affects,
    RelationType.supports,
    RelationType.references,
    RelationType.captured_from,
    RelationType.related_to,
    RelationType.leads_to,
]

# (source_type, target_type) pairs allowed for every stored relation type.
ALLOWED_EDGES: dict[RelationType, set[tuple[EdgeNodeType, EdgeNodeType]]] = {
    RelationType.affects: {
        (EdgeNodeType.finding, EdgeNodeType.asset),
        (EdgeNodeType.finding, EdgeNodeType.service),
    },
    RelationType.supports: {(EdgeNodeType.evidence, EdgeNodeType.finding)},
    RelationType.references: {
        (EdgeNodeType.note, EdgeNodeType.asset),
        (EdgeNodeType.note, EdgeNodeType.service),
        (EdgeNodeType.note, EdgeNodeType.finding),
        (EdgeNodeType.note, EdgeNodeType.evidence),
        (EdgeNodeType.note, EdgeNodeType.remediation),
    },
    RelationType.captured_from: {
        (EdgeNodeType.evidence, EdgeNodeType.asset),
        (EdgeNodeType.evidence, EdgeNodeType.service),
    },
    RelationType.related_to: {
        (EdgeNodeType.finding, EdgeNodeType.finding),
        (EdgeNodeType.asset, EdgeNodeType.asset),
        (EdgeNodeType.service, EdgeNodeType.service),
    },
    RelationType.leads_to: {
        (EdgeNodeType.finding, EdgeNodeType.finding),
        (EdgeNodeType.asset, EdgeNodeType.asset),
    },
}

# Relations that have no direction in meaning; a reverse duplicate is rejected.
SYMMETRIC_RELATIONS = {RelationType.related_to}


class Confidence(StrEnum):
    confirmed = "confirmed"
    inferred = "inferred"
    unverified = "unverified"


class ReportTemplate(StrEnum):
    standard = "standard"
    technical = "technical"
    retest = "retest"


class ReportStatus(StrEnum):
    draft = "draft"
    final = "final"
