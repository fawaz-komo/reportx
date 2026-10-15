"""Nmap XML import.

Parsing is deliberately conservative because the file is untrusted input:
  * defusedxml is used (entity expansion and external entities are refused; Nmap's own plain
    `<!DOCTYPE nmaprun>` line is accepted),
  * size, host and port counts are capped,
  * every string is stripped of control characters and truncated to the column size,
  * only what Nmap reported is stored. Nothing is guessed, no findings are created and script (NSE)
    output is ignored.

Imported hosts are created with the status "discovered", never "in_scope", so a scan can not silently
widen the declared scope. Existing assets keep their type, status and description.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Asset, Service
from app.models.enums import AssetStatus, AssetType, Protocol

MAX_BYTES = 10 * 1024 * 1024
MAX_HOSTS = 2000
MAX_PORTS = 50000
MAX_LISTED_HOSTS = 300  # hosts echoed back in the response; counts always cover everything

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_PROTOCOLS = {p.value for p in Protocol}


class NmapImportError(AppError):
    status_code = 422
    code = "invalid_nmap_xml"


@dataclass
class ParsedPort:
    port: int
    protocol: str
    name: str
    version: str | None


@dataclass
class ParsedHost:
    name: str
    address: str
    asset_type: AssetType
    ports: list[ParsedPort] = field(default_factory=list)


@dataclass
class ParseResult:
    hosts: list[ParsedHost]
    skipped_hosts: int
    skipped_ports: int


def _clean(value: str | None, limit: int) -> str:
    return _CONTROL.sub("", value or "").strip()[:limit]


def parse_nmap_xml(data: bytes) -> ParseResult:
    if len(data) > MAX_BYTES:
        raise NmapImportError(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    try:
        root = SafeET.fromstring(data, forbid_dtd=False, forbid_entities=True, forbid_external=True)
    except DefusedXmlException:
        raise NmapImportError("The file uses XML features that are not allowed (entities or external references).")
    except Exception:  # noqa: BLE001 - parser errors vary; never echo them back
        raise NmapImportError("The file is not valid XML.")
    if root.tag != "nmaprun":
        raise NmapImportError("This does not look like Nmap XML output (expected an <nmaprun> document). Use `nmap -oX`.")

    hosts: list[ParsedHost] = []
    used_names: dict[str, str] = {}
    skipped_hosts = skipped_ports = total_ports = 0
    for host in root.findall("host"):
        state = host.find("status")
        if state is not None and state.get("state") != "up":
            skipped_hosts += 1
            continue
        address = ""
        for a in host.findall("address"):
            if a.get("addrtype") in ("ipv4", "ipv6"):
                address = _clean(a.get("addr"), 255)
                break
        if not address:
            skipped_hosts += 1  # MAC-only or malformed entries have nothing stable to key on
            continue
        names = [(h.get("type") or "", _clean(h.get("name"), 255)) for h in host.findall("hostnames/hostname")]
        names = [(t, n) for t, n in names if n]
        names.sort(key=lambda x: 0 if x[0] == "user" else 1)
        name = names[0][1] if names else address
        key = name.lower()
        if key in used_names and used_names[key] != address:
            name, key = address, address.lower()  # two different hosts sharing a name: fall back to the IP
        if key in used_names and used_names[key] == address and any(h.address == address for h in hosts):
            skipped_hosts += 1  # the same host appears twice in one file
            continue
        used_names[key] = address
        parsed = ParsedHost(name=name, address=address, asset_type=AssetType.host if names else AssetType.ip_address)
        seen: set[tuple[int, str]] = set()
        for p in host.findall("ports/port"):
            total_ports += 1
            if total_ports > MAX_PORTS:
                raise NmapImportError(f"The file has more than {MAX_PORTS} ports; split the scan.")
            st = p.find("state")
            protocol = (p.get("protocol") or "").lower()
            try:
                port = int(p.get("portid") or "")
            except ValueError:
                skipped_ports += 1
                continue
            if st is None or st.get("state") != "open" or protocol not in _PROTOCOLS or not 1 <= port <= 65535 or (port, protocol) in seen:
                skipped_ports += 1
                continue
            seen.add((port, protocol))
            svc = p.find("service")
            sname = _clean(svc.get("name") if svc is not None else None, 100) or "unknown"
            version = None
            if svc is not None:
                version = " ".join(x for x in (_clean(svc.get("product"), 100), _clean(svc.get("version"), 100)) if x)
                extra = _clean(svc.get("extrainfo"), 100)
                if extra:
                    version = f"{version} ({extra})".strip()
                version = version[:100] or None
            parsed.ports.append(ParsedPort(port=port, protocol=protocol, name=sname, version=version))
        hosts.append(parsed)
        if len(hosts) > MAX_HOSTS:
            raise NmapImportError(f"The file has more than {MAX_HOSTS} hosts; split the scan.")
    return ParseResult(hosts=hosts, skipped_hosts=skipped_hosts, skipped_ports=skipped_ports)


# ---------------------------------------------------------------------------- applying


@dataclass
class PortPlan:
    port: int
    protocol: str
    name: str
    version: str | None
    action: str  # new | update | unchanged


@dataclass
class HostPlan:
    name: str
    address: str
    action: str  # new | existing
    ports: list[PortPlan]


def apply_import(db: Session, assessment_id: str, parsed: ParseResult, *, commit: bool) -> dict:
    """Plan (and, when commit is true, perform) the import. The plan is identical either way."""
    existing = {a.name.lower(): a for a in db.scalars(select(Asset).where(Asset.assessment_id == assessment_id))}
    by_address = {a.address: a for a in existing.values() if a.address}
    plans: list[HostPlan] = []
    counts = {"hosts_new": 0, "hosts_existing": 0, "services_new": 0, "services_updated": 0, "services_unchanged": 0}

    for h in parsed.hosts:
        asset = existing.get(h.name.lower()) or by_address.get(h.address)
        is_new = asset is None
        svc_by_key: dict[tuple[int, str], Service] = {}
        if is_new:
            counts["hosts_new"] += 1
            if commit:
                asset = Asset(
                    assessment_id=assessment_id, name=h.name, asset_type=h.asset_type, address=h.address,
                    status=AssetStatus.discovered, description="Imported from Nmap XML.",
                )
                db.add(asset)
                db.flush()
                existing[h.name.lower()] = asset
                by_address[h.address] = asset
        else:
            counts["hosts_existing"] += 1
            svc_by_key = {(s.port, s.protocol.value): s for s in asset.services}
            if commit and not asset.address:
                asset.address = h.address

        port_plans: list[PortPlan] = []
        for p in h.ports:
            current = svc_by_key.get((p.port, p.protocol))
            if current is None:
                action = "new"
                if commit:
                    db.add(Service(
                        asset_id=asset.id, assessment_id=assessment_id, port=p.port,
                        protocol=Protocol(p.protocol), name=p.name, version=p.version, notes="",
                    ))
            else:
                new_name = p.name if p.name != "unknown" else current.name
                new_version = p.version if p.version else current.version
                if new_name != current.name or new_version != current.version:
                    action = "update"
                    if commit:
                        current.name, current.version = new_name, new_version
                else:
                    action = "unchanged"
            counts[{"new": "services_new", "update": "services_updated", "unchanged": "services_unchanged"}[action]] += 1
            port_plans.append(PortPlan(p.port, p.protocol, p.name, p.version, action))
        plans.append(HostPlan(h.name, h.address, "new" if is_new else "existing", port_plans))
    if commit:
        db.commit()
    return {"counts": counts, "plans": plans}
