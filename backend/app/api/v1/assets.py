from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbSession, Pagination, SortOrder
from app.core.errors import ConflictError, ValidationFailed
from app.core.logging import audit
from app.models import Asset, GraphEdge, Service
from app.models.enums import AssetStatus, AssetType, EdgeNodeType, RelationType
from app.schemas.asset import (
    AssetCreate,
    AssetDetail,
    AssetRead,
    AssetUpdate,
    ServiceCreate,
    ServiceRead,
    ServiceUpdate,
)
from app.schemas.common import LinkedNode, Page
from app.services.access import apply_sort, get_assessment, get_record, ilike_any, owned_select, page_response, paginate
from app.services.nodes import fetch_nodes, node_label, node_subtitle
from app.services.relationships import linked_nodes

router = APIRouter(tags=["Assets & services"])

ASSET_SORTS = {
    "name": Asset.name,
    "updated_at": Asset.updated_at,
    "created_at": Asset.created_at,
    "status": Asset.status,
    "asset_type": Asset.asset_type,
    "_tiebreak": Asset.id,
}
SERVICE_SORTS = {
    "port": Service.port,
    "name": Service.name,
    "updated_at": Service.updated_at,
    "_tiebreak": Service.id,
}


def _asset_reads(db, assets: list[Asset]) -> list[AssetRead]:
    ids = [a.id for a in assets]
    service_counts: dict[str, int] = {}
    service_owner: dict[str, str] = {}
    if ids:
        for asset_id, sid in db.execute(select(Service.asset_id, Service.id).where(Service.asset_id.in_(ids))).all():
            service_counts[asset_id] = service_counts.get(asset_id, 0) + 1
            service_owner[sid] = asset_id
    finding_sets: dict[str, set[str]] = {i: set() for i in ids}
    if ids:
        edges = db.execute(
            select(GraphEdge.source_id, GraphEdge.target_type, GraphEdge.target_id).where(
                GraphEdge.relation_type == RelationType.affects,
                or_(
                    (GraphEdge.target_type == EdgeNodeType.asset) & GraphEdge.target_id.in_(ids),
                    (GraphEdge.target_type == EdgeNodeType.service) & GraphEdge.target_id.in_(list(service_owner) or [""]),
                ),
            )
        ).all()
        for finding_id, target_type, target_id in edges:
            asset_id = target_id if target_type == EdgeNodeType.asset else service_owner.get(target_id)
            if asset_id in finding_sets:
                finding_sets[asset_id].add(finding_id)
    out = []
    for a in assets:
        read = AssetRead.model_validate(a)
        read.service_count = service_counts.get(a.id, 0)
        read.finding_count = len(finding_sets[a.id])
        out.append(read)
    return out


def _unique_asset_name(db, assessment_id: str, name: str, exclude_id: str | None = None) -> None:
    stmt = select(Asset.id).where(Asset.assessment_id == assessment_id, func.lower(Asset.name) == name.lower())
    if exclude_id:
        stmt = stmt.where(Asset.id != exclude_id)
    if db.scalar(stmt):
        raise ConflictError("An asset with this name already exists in the assessment.", code="asset_exists")


@router.get("/assets", response_model=Page[AssetRead], summary="List assets")
def list_assets(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status_filter: Annotated[AssetStatus | None, Query(alias="status")] = None,
    asset_type: AssetType | None = None,
    sort: str = "name",
    order: SortOrder = "asc",
):
    stmt = owned_select(Asset, user, assessment_id, db=db)
    if status_filter:
        stmt = stmt.where(Asset.status == status_filter)
    if asset_type:
        stmt = stmt.where(Asset.asset_type == asset_type)
    if q:
        stmt = stmt.where(ilike_any([Asset.name, Asset.address, Asset.description], q))
    stmt = apply_sort(stmt, sort, order, ASSET_SORTS)
    items, total, pages = paginate(db, stmt, params)
    return page_response(_asset_reads(db, items), total, pages, params)


@router.post("/assets", response_model=AssetRead, status_code=status.HTTP_201_CREATED, summary="Create an asset")
def create_asset(body: AssetCreate, db: DbSession, user: CurrentUser):
    assessment = get_assessment(db, user, body.assessment_id, writable=True)
    _unique_asset_name(db, assessment.id, body.name)
    obj = Asset(**body.model_dump())
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("An asset with this name already exists in the assessment.", code="asset_exists")
    audit(user.id, "create", "asset", obj.id, assessment_id=obj.assessment_id)
    return _asset_reads(db, [obj])[0]


@router.get("/assets/{asset_id}", response_model=AssetDetail, summary="Get an asset with services and links")
def get_asset(asset_id: str, db: DbSession, user: CurrentUser):
    asset = get_record(db, user, Asset, asset_id)
    read = _asset_reads(db, [asset])[0]
    detail = AssetDetail(**read.model_dump())
    detail.services = [ServiceRead.model_validate(s) for s in asset.services]

    findings: dict[str, LinkedNode] = {}
    evidence: list[LinkedNode] = []
    notes: list[LinkedNode] = []
    for link in linked_nodes(db, EdgeNodeType.asset, asset.id):
        if link.type == "finding" and link.relation_type == "affects":
            findings[link.id] = link
        elif link.type == "evidence":
            evidence.append(link)
        elif link.type == "note":
            notes.append(link)
    for svc in asset.services:  # findings that affect one of the asset's services
        for link in linked_nodes(db, EdgeNodeType.service, svc.id):
            if link.type == "finding" and link.relation_type == "affects":
                findings.setdefault(link.id, link)
    detail.findings = list(findings.values())
    detail.evidence = evidence
    detail.notes_linked = notes
    return detail


@router.patch("/assets/{asset_id}", response_model=AssetRead, summary="Update an asset")
def update_asset(asset_id: str, body: AssetUpdate, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Asset, asset_id, writable=True)
    data = body.model_dump(exclude_unset=True)
    for key in ("name", "asset_type", "status", "description"):
        if key in data and data[key] is None:
            raise ValidationFailed("This field cannot be null.", field=key)
    if "name" in data:
        _unique_asset_name(db, obj.assessment_id, data["name"], exclude_id=obj.id)
    for key, value in data.items():
        setattr(obj, key, value)
    db.commit()
    audit(user.id, "update", "asset", obj.id, assessment_id=obj.assessment_id)
    return _asset_reads(db, [obj])[0]


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an asset and its services")
def delete_asset(asset_id: str, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Asset, asset_id, writable=True)
    assessment_id = obj.assessment_id
    db.delete(obj)  # ORM cascade -> services; integrity hooks -> graph edges
    db.commit()
    audit(user.id, "delete", "asset", asset_id, assessment_id=assessment_id)


# ---- services ----------------------------------------------------------------------------------


def _check_service_unique(db, asset_id: str, port: int, protocol, exclude_id: str | None = None) -> None:
    stmt = select(Service.id).where(Service.asset_id == asset_id, Service.port == port, Service.protocol == protocol)
    if exclude_id:
        stmt = stmt.where(Service.id != exclude_id)
    if db.scalar(stmt):
        raise ConflictError("This asset already has a service on that port and protocol.", code="service_exists")


@router.get("/assets/{asset_id}/services", response_model=list[ServiceRead], summary="List services of an asset")
def list_asset_services(asset_id: str, db: DbSession, user: CurrentUser):
    asset = get_record(db, user, Asset, asset_id)
    return asset.services


@router.post(
    "/assets/{asset_id}/services",
    response_model=ServiceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add a service to an asset",
)
def create_service(asset_id: str, body: ServiceCreate, db: DbSession, user: CurrentUser):
    asset = get_record(db, user, Asset, asset_id, writable=True)
    _check_service_unique(db, asset.id, body.port, body.protocol)
    obj = Service(asset_id=asset.id, assessment_id=asset.assessment_id, **body.model_dump())
    db.add(obj)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictError("This asset already has a service on that port and protocol.", code="service_exists")
    audit(user.id, "create", "service", obj.id, assessment_id=obj.assessment_id)
    return obj


@router.get("/services", response_model=Page[ServiceRead], summary="List services")
def list_services(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    asset_id: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: str = "port",
    order: SortOrder = "asc",
):
    stmt = owned_select(Service, user, assessment_id, db=db)
    if asset_id:
        stmt = stmt.where(Service.asset_id == asset_id)
    if q:
        stmt = stmt.where(ilike_any([Service.name, Service.version, Service.notes], q))
    stmt = apply_sort(stmt, sort, order, SERVICE_SORTS)
    items, total, pages = paginate(db, stmt, params)
    return page_response(items, total, pages, params)


@router.get("/services/{service_id}", response_model=ServiceRead, summary="Get a service")
def get_service(service_id: str, db: DbSession, user: CurrentUser):
    return get_record(db, user, Service, service_id)


@router.patch("/services/{service_id}", response_model=ServiceRead, summary="Update a service")
def update_service(service_id: str, body: ServiceUpdate, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Service, service_id, writable=True)
    data = body.model_dump(exclude_unset=True)
    for key in ("port", "protocol", "name", "notes"):
        if key in data and data[key] is None:
            raise ValidationFailed("This field cannot be null.", field=key)
    _check_service_unique(
        db, obj.asset_id, data.get("port", obj.port), data.get("protocol", obj.protocol), exclude_id=obj.id
    )
    for key, value in data.items():
        setattr(obj, key, value)
    db.commit()
    audit(user.id, "update", "service", obj.id, assessment_id=obj.assessment_id)
    return obj


@router.delete("/services/{service_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a service")
def delete_service(service_id: str, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Service, service_id, writable=True)
    assessment_id = obj.assessment_id
    db.delete(obj)
    db.commit()
    audit(user.id, "delete", "service", service_id, assessment_id=assessment_id)
