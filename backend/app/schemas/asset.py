from __future__ import annotations

from datetime import datetime

from pydantic import Field

from app.models.enums import AssetStatus, AssetType, Protocol
from app.schemas.common import LinkedNode, MediumText, Name100, Name255, ORMModel, ShortId, StrictModel


class AssetCreate(StrictModel):
    assessment_id: ShortId
    name: Name255
    asset_type: AssetType = AssetType.host
    address: str | None = Field(None, max_length=255)
    description: MediumText = ""
    status: AssetStatus = AssetStatus.in_scope


class AssetUpdate(StrictModel):
    name: Name255 | None = None
    asset_type: AssetType | None = None
    address: str | None = Field(None, max_length=255)
    description: MediumText | None = None
    status: AssetStatus | None = None


class ServiceCreate(StrictModel):
    port: int = Field(ge=1, le=65535)
    protocol: Protocol = Protocol.tcp
    name: Name100
    version: str | None = Field(None, max_length=100)
    notes: MediumText = ""


class ServiceUpdate(StrictModel):
    port: int | None = Field(None, ge=1, le=65535)
    protocol: Protocol | None = None
    name: Name100 | None = None
    version: str | None = Field(None, max_length=100)
    notes: MediumText | None = None


class ServiceRead(ORMModel):
    id: str
    asset_id: str
    assessment_id: str
    port: int
    protocol: Protocol
    name: str
    version: str | None
    notes: str
    created_at: datetime
    updated_at: datetime


class AssetRead(ORMModel):
    id: str
    assessment_id: str
    name: str
    asset_type: AssetType
    address: str | None
    description: str
    status: AssetStatus
    created_at: datetime
    updated_at: datetime
    service_count: int = 0
    finding_count: int = 0


class AssetDetail(AssetRead):
    services: list[ServiceRead] = []
    findings: list[LinkedNode] = []
    evidence: list[LinkedNode] = []
    notes_linked: list[LinkedNode] = []
