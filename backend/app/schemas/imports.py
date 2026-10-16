from __future__ import annotations

from pydantic import BaseModel


class ImportPort(BaseModel):
    port: int
    protocol: str
    name: str
    version: str | None
    action: str  # new | update | unchanged


class ImportHost(BaseModel):
    name: str
    address: str
    action: str  # new | existing
    ports: list[ImportPort]


class ImportCounts(BaseModel):
    hosts_new: int
    hosts_existing: int
    services_new: int
    services_updated: int
    services_unchanged: int
    skipped_hosts: int
    skipped_ports: int


class NmapImportResult(BaseModel):
    committed: bool
    counts: ImportCounts
    hosts: list[ImportHost]
    hosts_listed: int
    hosts_truncated: bool


class ScannerIssue(BaseModel):
    title: str
    severity: str
    rule_id: str
    action: str  # new | existing
    targets_total: int
    links_new: int
    sample_targets: list[str]


class ScannerCounts(BaseModel):
    findings_new: int
    findings_existing: int
    assets_new: int
    services_new: int
    links_new: int
    remediations_new: int
    skipped_informational: int
    skipped_targets: int


class ScannerImportResult(BaseModel):
    committed: bool
    tool: str
    tool_label: str
    counts: ScannerCounts
    issues: list[ScannerIssue]
    issues_listed: int
    issues_truncated: bool
