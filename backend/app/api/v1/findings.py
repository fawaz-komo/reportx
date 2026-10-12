from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import case, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbSession, Pagination, SortOrder
from app.core.errors import ConflictError, ValidationFailed
from app.core.logging import audit
from app.models import Asset, Finding, GraphEdge, Remediation, Service
from app.models.enums import (
    SEVERITY_RANK,
    EdgeNodeType,
    FindingStatus,
    RelationType,
    RemediationStatus,
    Severity,
)
from app.schemas.common import Page
from app.schemas.finding import (
    FindingCreate,
    FindingDetail,
    FindingRead,
    FindingUpdate,
    RemediationCreate,
    RemediationRead,
    RemediationUpdate,
)
from app.services.access import apply_sort, get_assessment, get_record, ilike_any, owned_select, page_response, paginate
from app.services.findings import finding_reads, next_number, reconcile_cvss
from app.services.relationships import linked_nodes, sync_links

router = APIRouter(tags=["Findings & remediation"])

_SEVERITY_SORT = case(*[(Finding.severity == k, v) for k, v in SEVERITY_RANK.items()], else_=99)
SORTS = {
    "updated_at": Finding.updated_at,
    "created_at": Finding.created_at,
    "number": Finding.number,
    "title": Finding.title,
    "severity": _SEVERITY_SORT,
    "status": Finding.status,
    "cvss_score": Finding.cvss_score,
    "_tiebreak": Finding.id,
}
REM_SORTS = {"created_at": Remediation.created_at, "updated_at": Remediation.updated_at, "title": Remediation.title, "_tiebreak": Remediation.id}


def _sync_affected(db, user, finding: Finding, asset_ids: list[str] | None, service_ids: list[str] | None) -> None:
    """Replace the finding's `affects` links. `None` means 'leave unchanged' for that kind."""
    for ids, node_type in ((asset_ids, EdgeNodeType.asset), (service_ids, EdgeNodeType.service)):
        if ids is None:
            continue
        sync_links(
            db,
            user,
            source_type=EdgeNodeType.finding,
            source_id=finding.id,
            relation=RelationType.affects,
            targets=[(node_type, i) for i in dict.fromkeys(ids)],
            managed_target_types={node_type},
        )


@router.get("/findings", response_model=Page[FindingRead], summary="List findings")
def list_findings(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    q: Annotated[str | None, Query(max_length=200, description="Matches title, description, CWE or an id like F-003")] = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    status_filter: Annotated[list[FindingStatus] | None, Query(alias="status")] = None,
    asset_id: Annotated[str | None, Query(description="Findings affecting this asset or any of its services")] = None,
    sort: str = "updated_at",
    order: SortOrder = "desc",
):
    stmt = owned_select(Finding, user, assessment_id, db=db)
    if severity:
        stmt = stmt.where(Finding.severity.in_(severity))
    if status_filter:
        stmt = stmt.where(Finding.status.in_(status_filter))
    if q:
        clauses = [ilike_any([Finding.title, Finding.description, Finding.cwe], q)]
        m = re.fullmatch(r"(?i)f-?(\d{1,6})", q.strip())
        if m:
            clauses.append(Finding.number == int(m.group(1)))
        stmt = stmt.where(or_(*clauses))
    if asset_id:
        service_ids = select(Service.id).where(Service.asset_id == asset_id)
        affected = select(GraphEdge.source_id).where(
            GraphEdge.relation_type == RelationType.affects,
            GraphEdge.source_type == EdgeNodeType.finding,
            or_(
                (GraphEdge.target_type == EdgeNodeType.asset) & (GraphEdge.target_id == asset_id),
                (GraphEdge.target_type == EdgeNodeType.service) & GraphEdge.target_id.in_(service_ids),
            ),
        )
        stmt = stmt.where(Finding.id.in_(affected))
    stmt = apply_sort(stmt, sort, order, SORTS)
    items, total, pages = paginate(db, stmt, params)
    return page_response(finding_reads(db, items), total, pages, params)


@router.post("/findings", response_model=FindingRead, status_code=status.HTTP_201_CREATED, summary="Create a finding")
def create_finding(body: FindingCreate, db: DbSession, user: CurrentUser):
    assessment = get_assessment(db, user, body.assessment_id, writable=True)
    data = body.model_dump(exclude={"affected_asset_ids", "affected_service_ids", "references"})
    data["cvss_score"] = reconcile_cvss(data.get("cvss_vector"), data.get("cvss_score"), score_in_update=body.cvss_score is not None)
    obj = None
    for _attempt in range(5):  # numbering races: the unique constraint is the arbiter
        obj = Finding(**data, number=next_number(db, assessment.id), reference_links=body.references)
        db.add(obj)
        try:
            db.flush()
            break
        except IntegrityError:
            db.rollback()
            assessment = get_assessment(db, user, body.assessment_id, writable=True)
            obj = None
    if obj is None:
        raise ConflictError("Could not allocate a finding number. Please retry.")
    _sync_affected(db, user, obj, body.affected_asset_ids, body.affected_service_ids)
    db.commit()
    audit(user.id, "create", "finding", obj.id, assessment_id=obj.assessment_id)
    return finding_reads(db, [obj])[0]


@router.get("/findings/{finding_id}", response_model=FindingDetail, summary="Get a finding with all linked records")
def get_finding(finding_id: str, db: DbSession, user: CurrentUser):
    f = get_record(db, user, Finding, finding_id)
    base = finding_reads(db, [f])[0]
    detail = FindingDetail(**base.model_dump())
    detail.remediations = [RemediationRead.model_validate(r) for r in f.remediations]
    for link in linked_nodes(db, EdgeNodeType.finding, f.id):
        if link.relation_type == "affects" and link.direction == "out":
            (detail.affected_assets if link.type == "asset" else detail.affected_services).append(link)
        elif link.relation_type == "supports" and link.type == "evidence":
            detail.evidence.append(link)
        elif link.type == "finding":
            detail.related_findings.append(link)
        elif link.type == "note":
            detail.notes_linked.append(link)
    return detail


@router.patch("/findings/{finding_id}", response_model=FindingRead, summary="Update a finding")
def update_finding(finding_id: str, body: FindingUpdate, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Finding, finding_id, writable=True)
    data = body.model_dump(exclude_unset=True, exclude={"affected_asset_ids", "affected_service_ids", "references"})
    for key in ("title", "description", "severity", "status", "impact", "reproduction_steps"):
        if key in data and data[key] is None:
            raise ValidationFailed("This field cannot be null.", field=key)
    vector_in = "cvss_vector" in data
    score_in = "cvss_score" in data
    if vector_in or score_in:
        vector = data["cvss_vector"] if vector_in else obj.cvss_vector
        score = data["cvss_score"] if score_in else obj.cvss_score
        if score_in and score is not None:
            score = round(score, 1)
        data["cvss_score"] = reconcile_cvss(
            vector, score, vector_in_update=vector_in and vector is not None, score_in_update=score_in
        )
    for key, value in data.items():
        setattr(obj, key, value)
    if "references" in body.model_fields_set:
        obj.reference_links = body.references or []
    _sync_affected(db, user, obj, body.affected_asset_ids, body.affected_service_ids)
    db.commit()
    audit(user.id, "update", "finding", obj.id, assessment_id=obj.assessment_id)
    return finding_reads(db, [obj])[0]


@router.delete("/findings/{finding_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a finding")
def delete_finding(finding_id: str, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Finding, finding_id, writable=True)
    assessment_id = obj.assessment_id
    db.delete(obj)  # cascades remediations; integrity hooks remove graph edges; FK cascade clears report selections
    db.commit()
    audit(user.id, "delete", "finding", finding_id, assessment_id=assessment_id)


# ---- remediation -------------------------------------------------------------------------------


@router.get("/remediations", response_model=Page[RemediationRead], summary="List remediation recommendations")
def list_remediations(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    finding_id: str | None = None,
    status_filter: Annotated[RemediationStatus | None, Query(alias="status")] = None,
    sort: str = "created_at",
    order: SortOrder = "asc",
):
    stmt = owned_select(Remediation, user, assessment_id, db=db)
    if finding_id:
        stmt = stmt.where(Remediation.finding_id == finding_id)
    if status_filter:
        stmt = stmt.where(Remediation.status == status_filter)
    stmt = apply_sort(stmt, sort, order, REM_SORTS)
    items, total, pages = paginate(db, stmt, params)
    return page_response(items, total, pages, params)


@router.post("/remediations", response_model=RemediationRead, status_code=status.HTTP_201_CREATED, summary="Add a remediation to a finding")
def create_remediation(body: RemediationCreate, db: DbSession, user: CurrentUser):
    finding = get_record(db, user, Finding, body.finding_id, writable=True)
    obj = Remediation(assessment_id=finding.assessment_id, **body.model_dump())
    db.add(obj)
    db.commit()
    audit(user.id, "create", "remediation", obj.id, assessment_id=obj.assessment_id)
    return obj


@router.get("/remediations/{remediation_id}", response_model=RemediationRead, summary="Get a remediation")
def get_remediation(remediation_id: str, db: DbSession, user: CurrentUser):
    return get_record(db, user, Remediation, remediation_id)


@router.patch("/remediations/{remediation_id}", response_model=RemediationRead, summary="Update a remediation")
def update_remediation(remediation_id: str, body: RemediationUpdate, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Remediation, remediation_id, writable=True)
    data = body.model_dump(exclude_unset=True)
    for key, value in data.items():
        if value is None:
            raise ValidationFailed("This field cannot be null.", field=key)
        setattr(obj, key, value)
    db.commit()
    audit(user.id, "update", "remediation", obj.id, assessment_id=obj.assessment_id)
    return obj


@router.delete("/remediations/{remediation_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a remediation")
def delete_remediation(remediation_id: str, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Remediation, remediation_id, writable=True)
    assessment_id = obj.assessment_id
    db.delete(obj)
    db.commit()
    audit(user.id, "delete", "remediation", remediation_id, assessment_id=assessment_id)
