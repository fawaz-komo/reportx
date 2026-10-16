from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.api.deps import CurrentUser, DbSession
from app.api.v1.evidence import upload_limiter
from app.core.logging import audit
from app.schemas.imports import (
    ImportCounts,
    ImportHost,
    ImportPort,
    NmapImportResult,
    ScannerCounts,
    ScannerImportResult,
    ScannerIssue,
)
from app.services import nmap_import as svc
from app.services import scanner_import as scan
from app.services.access import get_assessment

router = APIRouter(prefix="/imports", tags=["Imports"])


@router.post(
    "/nmap",
    response_model=NmapImportResult,
    summary="Import Nmap XML into an assessment's assets and services",
    description=(
        "Upload `nmap -oX` output. With `dry_run=true` (the default) nothing is saved and the response shows what "
        "would change. With `dry_run=false` the same plan is applied. New hosts get the status `discovered`; "
        "existing assets keep their type, status and description. No findings are created."
    ),
    dependencies=[Depends(upload_limiter)],
)
async def import_nmap(
    db: DbSession,
    user: CurrentUser,
    assessment_id: Annotated[str, Form(max_length=64)],
    file: Annotated[UploadFile, File()],
    dry_run: Annotated[bool, Query()] = True,
):
    assessment = get_assessment(db, user, assessment_id, writable=not dry_run)
    data = await file.read(svc.MAX_BYTES + 1)  # bounded read: never buffers more than the cap
    parsed = svc.parse_nmap_xml(data)
    result = svc.apply_import(db, assessment.id, parsed, commit=not dry_run)
    plans = result["plans"]
    listed = plans[: svc.MAX_LISTED_HOSTS]
    if not dry_run:
        audit(user.id, "import", "nmap", None, assessment_id=assessment.id, hosts=len(plans), **result["counts"])
    return NmapImportResult(
        committed=not dry_run,
        counts=ImportCounts(**result["counts"], skipped_hosts=parsed.skipped_hosts, skipped_ports=parsed.skipped_ports),
        hosts=[
            ImportHost(name=h.name, address=h.address, action=h.action, ports=[ImportPort(**p.__dict__) for p in h.ports])
            for h in listed
        ],
        hosts_listed=len(listed),
        hosts_truncated=len(plans) > len(listed),
    )


@router.post(
    "/scanner",
    response_model=ScannerImportResult,
    summary="Import findings from a Nessus, Burp, ZAP or Nuclei export",
    description=(
        "Upload a Nessus `.nessus`, Burp XML, ZAP XML/JSON or Nuclei JSON/JSONL file. `tool` may be `auto`. With "
        "`dry_run=true` (the default) nothing is saved and the response shows what would change. One finding is "
        "created per scanner rule and linked to every asset or service where it was seen. Findings start as "
        "`needs_review`; unknown hosts are added as `discovered`, never `in_scope`; raw requests, responses and "
        "plugin output are not imported. Informational results are skipped unless `include_informational=true`."
    ),
    dependencies=[Depends(upload_limiter)],
)
async def import_scanner(
    db: DbSession,
    user: CurrentUser,
    assessment_id: Annotated[str, Form(max_length=64)],
    file: Annotated[UploadFile, File()],
    tool: Annotated[str, Form(max_length=20)] = "auto",
    dry_run: Annotated[bool, Query()] = True,
    include_informational: Annotated[bool, Query()] = False,
):
    assessment = get_assessment(db, user, assessment_id, writable=not dry_run)
    data = await file.read(scan.MAX_BYTES + 1)  # bounded read: never buffers more than the cap
    parsed = scan.parse_scanner_file(data, tool=tool.strip().lower(), include_informational=include_informational)
    result = scan.apply_import(db, assessment.id, parsed, commit=not dry_run, user_id=user.id)
    plans = result["plans"]
    listed = plans[: scan.MAX_LISTED_ISSUES]
    if not dry_run:
        audit(user.id, "import", parsed.tool, None, assessment_id=assessment.id, issues=len(plans), **result["counts"])
    return ScannerImportResult(
        committed=not dry_run,
        tool=parsed.tool,
        tool_label=scan.TOOL_LABELS[parsed.tool],
        counts=ScannerCounts(**result["counts"], skipped_informational=parsed.skipped_informational, skipped_targets=parsed.skipped_targets),
        issues=[ScannerIssue(**p.__dict__) for p in listed],
        issues_listed=len(listed),
        issues_truncated=len(plans) > len(listed),
    )
