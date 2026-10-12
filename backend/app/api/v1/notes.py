from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, Pagination, SortOrder
from app.core.errors import ValidationFailed
from app.core.logging import audit
from app.models import GraphEdge, Note, NoteRevision
from app.models.enums import EdgeNodeType, RelationType
from app.schemas.common import Page
from app.schemas.note import NoteCreate, NoteRead, NoteRevisionRead, NoteUpdate
from app.services.access import apply_sort, get_assessment, get_record, ilike_any, owned_select, page_response, paginate
from app.services.relationships import outgoing_links, sync_links

router = APIRouter(prefix="/notes", tags=["Notes"])

SORTS = {"updated_at": Note.updated_at, "created_at": Note.created_at, "title": Note.title, "_tiebreak": Note.id}
ALL_TARGETS = {
    EdgeNodeType.asset,
    EdgeNodeType.service,
    EdgeNodeType.finding,
    EdgeNodeType.evidence,
    EdgeNodeType.remediation,
}


def _reads(db, notes: list[Note]) -> list[NoteRead]:
    ids = [n.id for n in notes]
    revision_counts = dict(
        db.execute(
            select(NoteRevision.note_id, func.count()).where(NoteRevision.note_id.in_(ids)).group_by(NoteRevision.note_id)
        ).all()
        if ids
        else []
    )
    links = outgoing_links(db, EdgeNodeType.note, ids, RelationType.references)
    out = []
    for n in notes:
        read = NoteRead.model_validate(n)
        read.revision_count = revision_counts.get(n.id, 0)
        read.references = links[n.id]
        out.append(read)
    return out


def _set_references(db, user, note: Note, references) -> None:
    sync_links(
        db,
        user,
        source_type=EdgeNodeType.note,
        source_id=note.id,
        relation=RelationType.references,
        targets=[(r.type, r.id) for r in references],
        managed_target_types=ALL_TARGETS,
    )


@router.get("", response_model=Page[NoteRead], summary="List notes")
def list_notes(
    db: DbSession,
    user: CurrentUser,
    params: Pagination,
    assessment_id: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    references_type: Annotated[EdgeNodeType | None, Query()] = None,
    references_id: Annotated[str | None, Query()] = None,
    sort: str = "updated_at",
    order: SortOrder = "desc",
):
    stmt = owned_select(Note, user, assessment_id, db=db)
    if q:
        stmt = stmt.where(ilike_any([Note.title, Note.content], q))
    if references_type and references_id:
        stmt = stmt.where(
            Note.id.in_(
                select(GraphEdge.source_id).where(
                    GraphEdge.source_type == EdgeNodeType.note,
                    GraphEdge.relation_type == RelationType.references,
                    GraphEdge.target_type == references_type,
                    GraphEdge.target_id == references_id,
                )
            )
        )
    elif references_type or references_id:
        raise ValidationFailed("references_type and references_id must be used together.", field="references_type")
    stmt = apply_sort(stmt, sort, order, SORTS)
    items, total, pages = paginate(db, stmt, params)
    return page_response(_reads(db, items), total, pages, params)


@router.post("", response_model=NoteRead, status_code=status.HTTP_201_CREATED, summary="Create a note")
def create_note(body: NoteCreate, db: DbSession, user: CurrentUser):
    get_assessment(db, user, body.assessment_id, writable=True)
    note = Note(
        assessment_id=body.assessment_id, title=body.title, content=body.content, created_by_id=user.id
    )
    db.add(note)
    db.flush()
    _set_references(db, user, note, body.references)
    db.commit()
    audit(user.id, "create", "note", note.id, assessment_id=note.assessment_id)
    return _reads(db, [note])[0]


@router.get("/{note_id}", response_model=NoteRead, summary="Get a note")
def get_note(note_id: str, db: DbSession, user: CurrentUser):
    return _reads(db, [get_record(db, user, Note, note_id)])[0]


@router.patch("/{note_id}", response_model=NoteRead, summary="Update a note (previous version is kept in history)")
def update_note(note_id: str, body: NoteUpdate, db: DbSession, user: CurrentUser):
    note = get_record(db, user, Note, note_id, writable=True)
    data = body.model_dump(exclude_unset=True, exclude={"references"})
    for key, value in data.items():
        if value is None:
            raise ValidationFailed("This field cannot be null.", field=key)
    changed = any(getattr(note, key) != value for key, value in data.items())
    if changed:
        next_rev = (db.scalar(select(func.coalesce(func.max(NoteRevision.revision), 0)).where(NoteRevision.note_id == note.id)) or 0) + 1
        db.add(
            NoteRevision(note_id=note.id, revision=next_rev, title=note.title, content=note.content, edited_by_id=user.id)
        )
        for key, value in data.items():
            setattr(note, key, value)
    if body.references is not None:
        _set_references(db, user, note, body.references)
    db.commit()
    audit(user.id, "update", "note", note.id, assessment_id=note.assessment_id)
    return _reads(db, [note])[0]


@router.get("/{note_id}/history", response_model=list[NoteRevisionRead], summary="Previous versions of a note")
def note_history(note_id: str, db: DbSession, user: CurrentUser):
    note = get_record(db, user, Note, note_id)
    return list(note.revisions)


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a note")
def delete_note(note_id: str, db: DbSession, user: CurrentUser):
    note = get_record(db, user, Note, note_id, writable=True)
    assessment_id = note.assessment_id
    db.delete(note)
    db.commit()
    audit(user.id, "delete", "note", note_id, assessment_id=assessment_id)
