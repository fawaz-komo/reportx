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
