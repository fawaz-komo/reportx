from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import and_, func, or_, select

from app.api.deps import CurrentUser, DbSession, Pagination, SettingsDep, SortOrder
from app.core.errors import NotFoundError, ValidationFailed
from app.core.logging import audit
from app.core.ratelimit import RateLimiter
from app.models import Evidence, GraphEdge
from app.models.enums import EdgeNodeType, RelationType
from app.schemas.common import Page, ShortId
from app.schemas.evidence import EvidenceDetail, EvidenceRead, EvidenceUpdate
from app.services import storage
from app.services.access import apply_sort, get_assessment, get_record, ilike_any, owned_select, page_response, paginate
from app.services.relationships import create_edge, linked_nodes

router = APIRouter(prefix="/evidence", tags=["Evidence"])

SORTS = {
    "created_at": Evidence.created_at,
    "updated_at": Evidence.updated_at,
    "filename": Evidence.filename,
    "size_bytes": Evidence.size_bytes,
    "collected_at": Evidence.collected_at,
    "_tiebreak": Evidence.id,
}


def upload_limiter(request: Request, user: CurrentUser) -> None:
    limiter: RateLimiter = request.app.state.limiters["upload"]
    limiter.check(f"upload:{user.id}")


def _reads(db, items: list[Evidence]) -> list[EvidenceRead]:
    ids = [e.id for e in items]
    counts: dict[str, int] = {i: 0 for i in ids}
    if ids:
        for eid, n in db.execute(
            select(GraphEdge.source_id, func.count())
            .where(GraphEdge.source_type == EdgeNodeType.evidence, GraphEdge.source_id.in_(ids))
            .group_by(GraphEdge.source_id)
        ).all():
            counts[eid] += n
        for eid, n in db.execute(
            select(GraphEdge.target_id, func.count())
            .where(GraphEdge.target_type == EdgeNodeType.evidence, GraphEdge.target_id.in_(ids))
            .group_by(GraphEdge.target_id)
        ).all():
            counts[eid] += n
    out = []
    for e in items:
        read = EvidenceRead.model_validate(e)
        read.preview = storage.preview_kind(e.content_type)
        read.link_count = counts[e.id]
        out.append(read)
    return out


@router.get("", response_model=Page[EvidenceRead], summary="List evidence")
def list_evidence(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    kind: Annotated[str | None, Query(pattern="^(image|text|pdf)$")] = None,
    finding_id: Annotated[str | None, Query(description="Evidence supporting this finding")] = None,
    asset_id: Annotated[str | None, Query(description="Evidence captured from this asset")] = None,
    sort: str = "created_at",
    order: SortOrder = "desc",
):
    stmt = owned_select(Evidence, user, assessment_id, db=db)
    if q:
        stmt = stmt.where(ilike_any([Evidence.filename, Evidence.description], q))
    if kind == "image":
        stmt = stmt.where(Evidence.content_type.like("image/%"))
    elif kind == "text":
        stmt = stmt.where(Evidence.content_type == "text/plain")
    elif kind == "pdf":
        stmt = stmt.where(Evidence.content_type == "application/pdf")
    if finding_id:
        stmt = stmt.where(
            Evidence.id.in_(
                select(GraphEdge.source_id).where(
                    GraphEdge.relation_type == RelationType.supports,
                    GraphEdge.target_type == EdgeNodeType.finding,
                    GraphEdge.target_id == finding_id,
                )
            )
        )
    if asset_id:
        stmt = stmt.where(
            Evidence.id.in_(
                select(GraphEdge.source_id).where(
                    GraphEdge.relation_type == RelationType.captured_from,
                    GraphEdge.target_type == EdgeNodeType.asset,
                    GraphEdge.target_id == asset_id,
                )
            )
        )
    stmt = apply_sort(stmt, sort, order, SORTS)
    items, total, pages = paginate(db, stmt, params)
    return page_response(_reads(db, items), total, pages, params)


@router.post(
    "",
    response_model=EvidenceRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload an evidence file (multipart/form-data)",
    dependencies=[Depends(upload_limiter)],
)
async def upload_evidence(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    settings: SettingsDep,
    file: Annotated[UploadFile, File(description="PNG, JPEG, PDF or a text/code/log file")],
    assessment_id: Annotated[str, Form()],
    description: Annotated[str, Form(max_length=20_000)] = "",
    collected_at: Annotated[datetime | None, Form()] = None,
    finding_ids: Annotated[list[ShortId] | None, Form()] = None,
    asset_ids: Annotated[list[ShortId] | None, Form()] = None,
    service_ids: Annotated[list[ShortId] | None, Form()] = None,
):
    assessment = get_assessment(db, user, assessment_id, writable=True)
    stored = await storage.store_upload(settings, file, assessment.id)
    try:
        obj = Evidence(
            assessment_id=assessment.id,
            filename=stored.filename,
            description=description,
            collected_at=collected_at or datetime.now(timezone.utc),
            content_type=stored.content_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            storage_key=stored.storage_key,
            uploaded_by_id=user.id,
        )
        db.add(obj)
        db.flush()
        for fid in dict.fromkeys(finding_ids or []):
            create_edge(db, user, source_type=EdgeNodeType.evidence, source_id=obj.id, target_type=EdgeNodeType.finding,
                        target_id=fid, relation_type=RelationType.supports, commit=False)
        for aid in dict.fromkeys(asset_ids or []):
            create_edge(db, user, source_type=EdgeNodeType.evidence, source_id=obj.id, target_type=EdgeNodeType.asset,
                        target_id=aid, relation_type=RelationType.captured_from, commit=False)
        for sid in dict.fromkeys(service_ids or []):
            create_edge(db, user, source_type=EdgeNodeType.evidence, source_id=obj.id, target_type=EdgeNodeType.service,
                        target_id=sid, relation_type=RelationType.captured_from, commit=False)
        db.commit()
    except BaseException:
        db.rollback()
        storage.delete_files(settings, [stored.storage_key])  # never keep an orphaned file
        raise
    audit(user.id, "upload", "evidence", obj.id, assessment_id=obj.assessment_id, size_bytes=obj.size_bytes)
    return _reads(db, [obj])[0]


@router.get("/{evidence_id}", response_model=EvidenceDetail, summary="Get evidence metadata and links")
def get_evidence(evidence_id: str, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Evidence, evidence_id)
    detail = EvidenceDetail(**_reads(db, [obj])[0].model_dump())
    for link in linked_nodes(db, EdgeNodeType.evidence, obj.id):
        if link.type == "finding":
            detail.findings.append(link)
        elif link.type == "asset":
            detail.assets.append(link)
        elif link.type == "service":
            detail.services.append(link)
        elif link.type == "note":
            detail.notes_linked.append(link)
    return detail


@router.patch("/{evidence_id}", response_model=EvidenceRead, summary="Update evidence metadata")
def update_evidence(evidence_id: str, body: EvidenceUpdate, db: DbSession, user: CurrentUser):
    obj = get_record(db, user, Evidence, evidence_id, writable=True)
    data = body.model_dump(exclude_unset=True)
    if "filename" in data:
        if data["filename"] is None:
            raise ValidationFailed("This field cannot be null.", field="filename")
        new_name = storage.sanitize_filename(data["filename"])
        if storage.extension_of(new_name) != storage.extension_of(obj.filename):
            raise ValidationFailed("The file extension cannot be changed.", field="filename")
        data["filename"] = new_name
    if "description" in data and data["description"] is None:
        raise ValidationFailed("This field cannot be null.", field="description")
    for key, value in data.items():
        setattr(obj, key, value)
    db.commit()
    audit(user.id, "update", "evidence", obj.id, assessment_id=obj.assessment_id)
    return _reads(db, [obj])[0]


@router.delete("/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete evidence and its file")
def delete_evidence(evidence_id: str, db: DbSession, user: CurrentUser, settings: SettingsDep):
    obj = get_record(db, user, Evidence, evidence_id, writable=True)
    key, assessment_id = obj.storage_key, obj.assessment_id
    db.delete(obj)
    db.commit()
    storage.delete_files(settings, [key])
    audit(user.id, "delete", "evidence", evidence_id, assessment_id=assessment_id)


@router.get(
    "/{evidence_id}/content",
    summary="Download or preview an evidence file (authenticated)",
    response_class=FileResponse,
)
def evidence_content(
    evidence_id: str,
    db: DbSession,
    user: CurrentUser,
    settings: SettingsDep,
    download: Annotated[bool, Query(description="Force a download instead of inline display")] = False,
):
    obj = get_record(db, user, Evidence, evidence_id)
    path = storage.path_for_key(settings, obj.storage_key)
    if not path.is_file():
        raise NotFoundError("Evidence file")
    previewable = storage.preview_kind(obj.content_type) != "none"
    media_type = "text/plain; charset=utf-8" if obj.content_type == "text/plain" else obj.content_type
    audit(user.id, "download" if download or not previewable else "preview", "evidence", obj.id, assessment_id=obj.assessment_id)
    return FileResponse(
        path,
        media_type=media_type,
        filename=obj.filename,
        content_disposition_type="inline" if (previewable and not download) else "attachment",
        headers={
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
