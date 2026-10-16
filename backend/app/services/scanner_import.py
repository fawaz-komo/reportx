"""Import findings from scanner exports: Nessus (.nessus), Burp Suite (XML), OWASP ZAP (XML or JSON), Nuclei (JSONL / JSON).

The file is untrusted input, so parsing is conservative:
  * XML goes through defusedxml (entities and external references refused; the plain internal DTD that
    Burp writes is accepted), JSON through the standard parser, both with a size cap.
  * Issue, target and text sizes are capped and every string is stripped of control characters and truncated.
  * Scanner text may contain HTML (Burp, ZAP). It is turned into plain text, never stored as markup.
  * Request/response bodies, Nessus plugin output and similar raw scan data are NOT imported: they can hold
    credentials and client data, and a pentester should attach curated evidence deliberately.

What the import does:
  * One finding per scanner rule (plugin / template / alert type), linked with "affects" to every asset or
    service where it was seen. That is how a report lists a finding that hits ten hosts.
  * Findings start as `needs_review`. Nothing is marked confirmed, and scanner severity is only a starting point.
  * Re-importing is safe: a rule that was imported before (matched by `import_key`) gets only the new
    "affects" links. Title, text, severity and status that you edited are never overwritten.
  * Hosts and sites that are not in the assessment are created with the status `discovered`, never `in_scope`,
    so a scan can not silently widen the declared scope.
  * Informational results are skipped unless asked for (they are most of a typical Nessus or Nuclei export).
"""

from __future__ import annotations

import html
import ipaddress
import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, ConflictError
from app.models import Asset, Finding, GraphEdge, Remediation, Service
from app.models.enums import (
    AssetStatus,
    AssetType,
    Confidence,
    EdgeNodeType,
    FindingStatus,
    Protocol,
    RelationType,
    RemediationPriority,
    RemediationStatus,
    Severity,
)
from app.schemas.finding import CVSS_VECTOR_RE
from app.services.cvss import base_score

TOOLS = ("nessus", "burp", "zap", "nuclei")
TOOL_LABELS = {"nessus": "Nessus", "burp": "Burp Suite", "zap": "OWASP ZAP", "nuclei": "Nuclei"}

MAX_BYTES = 25 * 1024 * 1024
MAX_ISSUES = 5000
MAX_TARGETS = 50000  # total (issue, target) pairs in one file
MAX_TARGETS_PER_ISSUE = 2000
MAX_LISTED_ISSUES = 300
MAX_SAMPLE_TARGETS = 5
MAX_STEP_LINES = 25

SEVERITY_ORDER = [Severity.critical, Severity.high, Severity.medium, Severity.low, Severity.informational]

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAG = re.compile(r"<[^>]*>")
_BLOCK_END = re.compile(r"</(p|div|li|h[1-6]|tr|ul|ol)>|<br\s*/?>", re.I)
_BLANKS = re.compile(r"\n{3,}")
_CVE = re.compile(r"^CVE-\d{4}-\d{4,9}$", re.I)


class ScannerImportError(AppError):
    status_code = 422
    code = "invalid_scanner_file"


# ----------------------------------------------------------------------------- data model


@dataclass
class Target:
    name: str
    address: str | None
    asset_type: AssetType
    port: int | None = None
    protocol: str | None = None
    service: str | None = None
    detail: str = ""

    @property
    def label(self) -> str:
        if self.port:
            return f"{self.name}:{self.port}/{self.protocol or 'tcp'}"
        return self.name


@dataclass
class Issue:
    tool: str
    rule_id: str
    title: str
    severity: Severity
    description: str = ""
    solution: str = ""
    references: list[str] = field(default_factory=list)
    cwe: str | None = None
    cvss_vector: str | None = None
    cvss_score: float | None = None
    targets: list[Target] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.tool}:{self.rule_id}"[:200]


@dataclass
class ParseResult:
    tool: str
    issues: list[Issue]
    skipped_informational: int = 0
    skipped_targets: int = 0


# ----------------------------------------------------------------------------- cleaning helpers


def _clean(value: object, limit: int) -> str:
    return _CONTROL.sub("", "" if value is None else str(value)).strip()[:limit]


def _text(value: object, limit: int = 20000) -> str:
    """Plain text from a scanner field that may contain HTML."""
    raw = _CONTROL.sub("", "" if value is None else str(value))
    raw = _BLOCK_END.sub("\n", raw)
    raw = html.unescape(_TAG.sub("", raw))
    lines = [ln.rstrip() for ln in raw.replace("\r", "").split("\n")]
    return _BLANKS.sub("\n\n", "\n".join(lines)).strip()[:limit]


def _cwe(value: object) -> str | None:
    m = re.search(r"(\d{1,5})", str(value or ""))
    return f"CWE-{int(m.group(1))}" if m and int(m.group(1)) > 0 else None


def _vector(value: object) -> str | None:
    v = _clean(value, 120)
    if v and not v.startswith("CVSS:"):
        v = f"CVSS:3.0/{v}"
    return v if CVSS_VECTOR_RE.match(v) else None


def _score(value: object) -> float | None:
    try:
        s = float(value)
    except (TypeError, ValueError):
        return None
    return round(s, 1) if 0 <= s <= 10 else None


def _references(values: list[str]) -> list[str]:
    """Keep web links and CVE ids only; anything else (file:, javascript:, free text) is dropped."""
    out: list[str] = []
    for v in values:
        v = _clean(v, 2000)
        if not v:
            continue
        if _CVE.match(v):
            v = v.upper()
        elif not re.match(r"^https?://\S+$", v, re.I):
            continue
        if v not in out:
            out.append(v)
        if len(out) >= 50:
            break
    return out


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value.strip("[]"))
        return True
    except ValueError:
        return False


def _host_target(name: str, address: str | None = None, port: int | None = None, protocol: str | None = None,
                 service: str | None = None, detail: str = "") -> Target | None:
    name = _clean(name, 255)
    if not name:
        return None
    address = _clean(address, 255) or (name if _is_ip(name) else None)
    if port is not None and not 1 <= port <= 65535:
        port = None
    proto = (protocol or "tcp").lower()
    if proto not in {p.value for p in Protocol}:
        proto = "tcp"
    return Target(
        name=name, address=address, asset_type=AssetType.ip_address if _is_ip(name) else AssetType.host,
        port=port, protocol=proto if port else None, service=_clean(service, 100) or None, detail=_clean(detail, 300),
    )


def _web_target(url: str, detail: str = "", fallback_ip: str | None = None) -> Target | None:
    url = _clean(url, 2000)
    try:
        parts = urlsplit(url if "://" in url else f"http://{url}")
        scheme, host, port = parts.scheme.lower(), (parts.hostname or "").lower(), parts.port
    except ValueError:
        return None
    if scheme not in ("http", "https") or not host:
        return None
    default = 443 if scheme == "https" else 80
    shown_host = f"[{host}]" if ":" in host else host
    origin = f"{scheme}://{shown_host}" + (f":{port}" if port and port != default else "")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return Target(
        name=origin[:255], address=host[:255], asset_type=AssetType.web_application,
        detail=_clean(detail or path, 300),
    )


# ----------------------------------------------------------------------------- readers


def _xml_root(data: bytes):
    try:
        return SafeET.fromstring(data, forbid_dtd=False, forbid_entities=True, forbid_external=True)
    except DefusedXmlException:
        raise ScannerImportError("The file uses XML features that are not allowed (entities or external references).")
    except Exception:  # noqa: BLE001 - parser errors vary; never echo them back
        raise ScannerImportError("The file is not valid XML.")


def _json(data: bytes):
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError, UnicodeDecodeError):
        raise ScannerImportError("The file is not valid JSON.")


def detect_tool(data: bytes) -> str:
    head = data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1]
    if head == b"<":
        root = _xml_root(data)
        tag = root.tag
        if tag.startswith("NessusClientData"):
            return "nessus"
        if tag == "issues":
            return "burp"
        if tag == "OWASPZAPReport":
            return "zap"
        raise ScannerImportError("This XML is not a Nessus, Burp or ZAP export.")
    if head in (b"{", b"["):
        text = data[:200000].decode("utf-8", "ignore")
        # A ZAP JSON report has a top-level "site" list; Nuclei output has "template-id" entries.
        if '"template-id"' in text:
            return "nuclei"
        if '"site"' in text and '"alerts"' in text:
            return "zap"
        return "nuclei"
    raise ScannerImportError("Could not recognise this file. Supported: Nessus .nessus, Burp XML, ZAP XML/JSON, Nuclei JSON/JSONL.")


class _Collector:
    """Merges (rule -> targets) while enforcing the caps."""

    def __init__(self, tool: str, include_info: bool):
        self.tool, self.include_info = tool, include_info
        self.issues: dict[str, Issue] = {}
        self.total_targets = 0
        self.skipped_info = 0
        self.skipped_targets = 0
        self._seen: dict[str, set[tuple]] = {}

    def add(self, rule_id: str, title: str, severity: Severity, target: Target | None, **meta) -> None:
        if severity == Severity.informational and not self.include_info:
            self.skipped_info += 1
            return
        if target is None:
            self.skipped_targets += 1
            return
        rule_id = _clean(rule_id, 120) or _clean(title, 120)
        issue = self.issues.get(rule_id)
        if issue is None:
            if len(self.issues) >= MAX_ISSUES:
                raise ScannerImportError(f"The file has more than {MAX_ISSUES} distinct issues; split or filter the export.")
            issue = Issue(tool=self.tool, rule_id=rule_id, title=_clean(title, 255) or rule_id, severity=severity)
            for k, v in meta.items():
                setattr(issue, k, v)
            self.issues[rule_id] = issue
            self._seen[rule_id] = set()
        key = (target.name.lower(), target.port, target.protocol)
        seen = self._seen[rule_id]
        if key in seen:
            for existing in issue.targets:  # same place seen again (another URL or parameter): keep one more detail
                if (existing.name.lower(), existing.port, existing.protocol) == key:
                    if target.detail and target.detail not in existing.detail and len(existing.detail) < 280:
                        existing.detail = f"{existing.detail}; {target.detail}"[:300] if existing.detail else target.detail
                    break
            return
        self.total_targets += 1
        if self.total_targets > MAX_TARGETS:
            raise ScannerImportError(f"The file has more than {MAX_TARGETS} findings in total; split or filter the export.")
        if len(issue.targets) >= MAX_TARGETS_PER_ISSUE:
            self.skipped_targets += 1
            return
        seen.add(key)
        issue.targets.append(target)

    def result(self) -> ParseResult:
        issues = sorted(self.issues.values(), key=lambda i: (SEVERITY_ORDER.index(i.severity), i.title.lower()))
        return ParseResult(self.tool, issues, self.skipped_info, self.skipped_targets)


def _find_text(el, tag: str, limit: int = 20000) -> str:
    child = el.find(tag)
    return _text(child.text, limit) if child is not None and child.text else ""


# ---- Nessus

_NESSUS_SEV = {"0": Severity.informational, "1": Severity.low, "2": Severity.medium, "3": Severity.high, "4": Severity.critical}


def parse_nessus(data: bytes, include_info: bool) -> ParseResult:
    root = _xml_root(data)
    if not root.tag.startswith("NessusClientData"):
        raise ScannerImportError("This does not look like a Nessus export (expected NessusClientData_v2).")
    col = _Collector("nessus", include_info)
    for host in root.iter("ReportHost"):
        props = {t.get("name"): (t.text or "") for t in host.findall("HostProperties/tag")}
        raw_name = _clean(host.get("name"), 255)
        fqdn = _clean(props.get("host-fqdn"), 255)
        ip = _clean(props.get("host-ip"), 255) or (raw_name if _is_ip(raw_name) else "")
        name = fqdn or raw_name or ip
        for item in host.findall("ReportItem"):
            sev = _NESSUS_SEV.get(item.get("severity", ""), Severity.informational)
            try:
                port = int(item.get("port") or 0)
            except ValueError:
                port = 0
            target = _host_target(name, ip or None, port or None, item.get("protocol"), item.get("svc_name"))
            refs = [ln for ln in re.split(r"\s+", _find_text(item, "see_also", 8000)) if ln]
            refs += [(c.text or "").strip() for c in item.findall("cve")]
            vector = _vector(item.findtext("cvss3_vector"))
            col.add(
                item.get("pluginID", ""), item.get("pluginName", ""), sev, target,
                description=_find_text(item, "description") or _find_text(item, "synopsis"),
                solution=_find_text(item, "solution", 10000) if _find_text(item, "solution", 50) != "n/a" else "",
                references=_references(refs),
                cwe=_cwe(item.findtext("cwe")),
                cvss_vector=vector,
                cvss_score=None if vector else _score(item.findtext("cvss3_base_score")),
            )
    return col.result()


# ---- Burp

_BURP_SEV = {"high": Severity.high, "medium": Severity.medium, "low": Severity.low, "information": Severity.informational, "info": Severity.informational}
_HREF = re.compile(r'href="([^"]+)"', re.I)


def parse_burp(data: bytes, include_info: bool) -> ParseResult:
    root = _xml_root(data)
    if root.tag != "issues":
        raise ScannerImportError("This does not look like a Burp XML export (expected an <issues> document).")
    col = _Collector("burp", include_info)
    for issue in root.findall("issue"):
        host = issue.find("host")
        url = _clean((host.text if host is not None else "") or "", 2000)
        path = _find_text(issue, "path", 500)
        target = _web_target(url, detail=_find_text(issue, "location", 300) or path, fallback_ip=host.get("ip") if host is not None else None)
        classes = issue.findtext("vulnerabilityClassifications") or ""
        refs_html = issue.findtext("references") or ""
        background = _find_text(issue, "issueBackground")
        detail = _find_text(issue, "issueDetail")
        description = "\n\n".join(x for x in (background, detail) if x)
        col.add(
            issue.findtext("type") or "", _find_text(issue, "name", 255),
            _BURP_SEV.get((issue.findtext("severity") or "").strip().lower(), Severity.informational), target,
            description=description[:20000],
            solution="\n\n".join(x for x in (_find_text(issue, "remediationBackground"), _find_text(issue, "remediationDetail")) if x)[:10000],
            references=_references(_HREF.findall(refs_html)),
            cwe=_cwe(classes),
        )
    return col.result()


# ---- ZAP

_ZAP_SEV = {"3": Severity.high, "2": Severity.medium, "1": Severity.low, "0": Severity.informational}


def _zap_alert(col: _Collector, alert: dict, site_name: str) -> None:
    sev = _ZAP_SEV.get(str(alert.get("riskcode", "0")), Severity.informational)
    instances = alert.get("instances") or []
    refs = re.findall(r"https?://[^\s<>\"']+", str(alert.get("reference", "")))
    meta = dict(
        description=_text(alert.get("desc"), 20000), solution=_text(alert.get("solution"), 10000),
        references=_references(refs), cwe=_cwe(alert.get("cweid") if str(alert.get("cweid")) not in ("-1", "0") else None),
    )
    if not instances:
        col.add(str(alert.get("pluginid", "")), _clean(alert.get("alert") or alert.get("name"), 255), sev, _web_target(site_name), **meta)
    for inst in instances[:MAX_TARGETS_PER_ISSUE + 1]:
        method, param = _clean(inst.get("method"), 10), _clean(inst.get("param"), 100)
        detail = " ".join(x for x in (method, urlsplit(_clean(inst.get("uri"), 2000)).path or "/") if x) + (f" (parameter: {param})" if param else "")
        col.add(str(alert.get("pluginid", "")), _clean(alert.get("alert") or alert.get("name"), 255), sev,
                _web_target(_clean(inst.get("uri"), 2000) or site_name, detail=detail), **meta)


def parse_zap(data: bytes, include_info: bool) -> ParseResult:
    col = _Collector("zap", include_info)
    if data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] == b"<":
        root = _xml_root(data)
        if root.tag != "OWASPZAPReport":
            raise ScannerImportError("This does not look like a ZAP XML report (expected <OWASPZAPReport>).")
        for site in root.findall("site"):
            for item in site.findall("alerts/alertitem"):
                alert = {
                    "pluginid": item.findtext("pluginid"), "alert": item.findtext("alert") or item.findtext("name"),
                    "riskcode": item.findtext("riskcode"), "desc": item.findtext("desc"), "solution": item.findtext("solution"),
                    "reference": item.findtext("reference"), "cweid": item.findtext("cweid"),
                    "instances": [
                        {"uri": i.findtext("uri"), "method": i.findtext("method"), "param": i.findtext("param")}
                        for i in item.findall("instances/instance")
                    ],
                }
                _zap_alert(col, alert, site.get("name") or "")
        return col.result()
    doc = _json(data)
    if not isinstance(doc, dict) or not isinstance(doc.get("site"), list):
        raise ScannerImportError("This does not look like a ZAP JSON report (expected a top-level \"site\" list).")
    for site in doc["site"]:
        if not isinstance(site, dict):
            continue
        for alert in site.get("alerts") or []:
            if isinstance(alert, dict):
                _zap_alert(col, alert, str(site.get("@name", "")))
    return col.result()


# ---- Nuclei

_NUCLEI_SEV = {"critical": Severity.critical, "high": Severity.high, "medium": Severity.medium, "low": Severity.low, "info": Severity.informational, "unknown": Severity.informational}


def _nuclei_target(rec: dict) -> Target | None:
    where = str(rec.get("matched-at") or rec.get("host") or "")
    ip = _clean(rec.get("ip"), 255) or None
    if re.match(r"^https?://", where, re.I):
        return _web_target(where)
    host, port = where, None
    m = re.match(r"^(.*):(\d{1,5})$", where)
    if m and ":" not in m.group(1).strip("[]") or (m and where.startswith("[")):
        host, port = m.group(1), int(m.group(2))
    if rec.get("port") and port is None:
        try:
            port = int(rec["port"])
        except (TypeError, ValueError):
            port = None
    host = host.split("://")[-1].strip("[]/")
    return _host_target(host, ip if _is_ip(ip or "") else None, port, "tcp", None, detail="")


def parse_nuclei(data: bytes, include_info: bool) -> ParseResult:
    col = _Collector("nuclei", include_info)
    text = data.decode("utf-8-sig", "replace").strip()
    records: list[dict] = []
    if text.startswith("["):
        doc = _json(data)
        records = [r for r in doc if isinstance(r, dict)] if isinstance(doc, list) else []
    else:
        bad = 0
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except (ValueError, RecursionError):
                bad += 1
                continue
            if isinstance(rec, dict):
                records.append(rec)
        if not records and bad:
            raise ScannerImportError("This does not look like Nuclei output (expected one JSON object per line, from `nuclei -jsonl`).")
    if not records or not any("template-id" in r or "templateID" in r for r in records):
        raise ScannerImportError("No Nuclei results found (expected entries with a \"template-id\").")
    for rec in records:
        info = rec.get("info") if isinstance(rec.get("info"), dict) else {}
        cls = info.get("classification") if isinstance(info.get("classification"), dict) else {}
        refs = info.get("reference") or []
        refs = [refs] if isinstance(refs, str) else [str(r) for r in refs] if isinstance(refs, list) else []
        cves = cls.get("cve-id") or []
        refs += [str(c) for c in cves] if isinstance(cves, list) else []
        cwes = cls.get("cwe-id") or []
        vector = _vector(cls.get("cvss-metrics"))
        template = str(rec.get("template-id") or rec.get("templateID") or "")
        matcher = _clean(rec.get("matcher-name"), 100)
        target = _nuclei_target(rec)
        if target is not None and matcher:
            target.detail = f"matched: {matcher}"
        col.add(
            template, _clean(info.get("name"), 255) or template,
            _NUCLEI_SEV.get(str(info.get("severity", "unknown")).lower(), Severity.informational), target,
            description=_text(info.get("description"), 20000), solution=_text(info.get("remediation"), 10000),
            references=_references(refs), cwe=_cwe(cwes[0] if isinstance(cwes, list) and cwes else None),
            cvss_vector=vector, cvss_score=None if vector else _score(cls.get("cvss-score")),
        )
    return col.result()


PARSERS = {"nessus": parse_nessus, "burp": parse_burp, "zap": parse_zap, "nuclei": parse_nuclei}


def parse_scanner_file(data: bytes, tool: str = "auto", include_informational: bool = False) -> ParseResult:
    if len(data) > MAX_BYTES:
        raise ScannerImportError(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    if not data.strip():
        raise ScannerImportError("The file is empty.")
    if tool == "auto":
        tool = detect_tool(data)
    if tool not in PARSERS:
        raise ScannerImportError(f"Unknown tool '{tool}'. Use one of: auto, {', '.join(TOOLS)}.")
    result = PARSERS[tool](data, include_informational)
    if not result.issues:
        extra = "" if include_informational else " Informational results are skipped unless you include them."
        raise ScannerImportError(f"No findings were found in this {TOOL_LABELS[tool]} file.{extra}")
    return result


# ----------------------------------------------------------------------------- applying


@dataclass
class IssuePlan:
    title: str
    severity: str
    rule_id: str
    action: str  # new | existing
    targets_total: int
    links_new: int
    sample_targets: list[str]


def _dedupe_ids(values):  # keeps order
    return list(dict.fromkeys(values))


def apply_import(db: Session, assessment_id: str, parsed: ParseResult, *, commit: bool, user_id: str | None) -> dict:
    """Plan and apply the import inside one transaction. A dry run performs exactly the same work and rolls back,
    so the preview can never disagree with what a real import does."""
    assets_by_name = {a.name.lower(): a for a in db.scalars(select(Asset).where(Asset.assessment_id == assessment_id))}
    assets_by_addr = {a.address.lower(): a for a in assets_by_name.values() if a.address}
    services: dict[tuple[str, int, str], Service] = {
        (s.asset_id, s.port, s.protocol.value): s for s in db.scalars(select(Service).where(Service.assessment_id == assessment_id))
    }
    findings_by_key = {
        f.import_key: f for f in db.scalars(select(Finding).where(Finding.assessment_id == assessment_id, Finding.import_key.is_not(None)))
    }
    edges = {
        (e.source_id, e.target_type, e.target_id)
        for e in db.scalars(select(GraphEdge).where(
            GraphEdge.assessment_id == assessment_id, GraphEdge.relation_type == RelationType.affects,
            GraphEdge.source_type == EdgeNodeType.finding))
    }
    number = db.scalar(select(func.coalesce(func.max(Finding.number), 0)).where(Finding.assessment_id == assessment_id)) or 0
    counts = {"findings_new": 0, "findings_existing": 0, "assets_new": 0, "services_new": 0, "links_new": 0, "remediations_new": 0}
    label = TOOL_LABELS[parsed.tool]
    plans: list[IssuePlan] = []

    def asset_for(t: Target) -> Asset:
        asset = assets_by_name.get(t.name.lower())
        if asset is None and t.asset_type != AssetType.web_application:
            asset = assets_by_addr.get((t.address or "").lower()) if t.address else None
        if asset is None and t.asset_type == AssetType.web_application:
            asset = assets_by_name.get((t.address or "").lower())  # a plain host asset with this hostname
        if asset is None:
            asset = Asset(assessment_id=assessment_id, name=t.name, asset_type=t.asset_type, address=t.address,
                          status=AssetStatus.discovered, description=f"Imported from {label}.")
            db.add(asset)
            db.flush()
            assets_by_name[t.name.lower()] = asset
            if t.address:
                assets_by_addr.setdefault(t.address.lower(), asset)
            counts["assets_new"] += 1
        elif not asset.address and t.address:
            asset.address = t.address
        return asset

    try:
        for issue in parsed.issues:
            finding = findings_by_key.get(issue.key)
            is_new = finding is None
            if is_new:
                number += 1
                score = base_score(issue.cvss_vector) if issue.cvss_vector else issue.cvss_score
                steps = [f"- {t.label}" + (f" ({t.detail})" if t.detail else "") for t in issue.targets[:MAX_STEP_LINES]]
                if len(issue.targets) > MAX_STEP_LINES:
                    steps.append(f"- ...and {len(issue.targets) - MAX_STEP_LINES} more")
                finding = Finding(
                    assessment_id=assessment_id, number=number, title=issue.title, severity=issue.severity,
                    status=FindingStatus.needs_review,
                    description=(issue.description + "\n\n" if issue.description else "")
                    + f"Imported from {label} (rule {issue.rule_id}). Scanner output can contain false positives; verify before relying on it.",
                    reproduction_steps="Reported by the scanner at:\n" + "\n".join(steps),
                    reference_links=issue.references, cwe=issue.cwe, cvss_vector=issue.cvss_vector, cvss_score=score,
                    import_key=issue.key,
                )
                db.add(finding)
                db.flush()
                findings_by_key[issue.key] = finding
                counts["findings_new"] += 1
                if issue.solution:
                    db.add(Remediation(
                        assessment_id=assessment_id, finding_id=finding.id, title=f"Fix suggested by {label}"[:255],
                        description=issue.solution, priority=RemediationPriority.short_term, status=RemediationStatus.open,
                    ))
                    counts["remediations_new"] += 1
            else:
                counts["findings_existing"] += 1

            links_new = 0
            for t in issue.targets:
                asset = asset_for(t)
                node_type, node_id = EdgeNodeType.asset, asset.id
                if t.port:
                    skey = (asset.id, t.port, t.protocol or "tcp")
                    svc = services.get(skey)
                    if svc is None:
                        svc = Service(asset_id=asset.id, assessment_id=assessment_id, port=t.port, protocol=Protocol(t.protocol or "tcp"),
                                      name=t.service or "unknown", version=None, notes="")
                        db.add(svc)
                        db.flush()
                        services[skey] = svc
                        counts["services_new"] += 1
                    node_type, node_id = EdgeNodeType.service, svc.id
                if (finding.id, node_type, node_id) not in edges:
                    db.add(GraphEdge(
                        assessment_id=assessment_id, source_type=EdgeNodeType.finding, source_id=finding.id,
                        target_type=node_type, target_id=node_id, relation_type=RelationType.affects,
                        confidence=Confidence.confirmed, description="", created_by_id=user_id,
                    ))
                    edges.add((finding.id, node_type, node_id))
                    links_new += 1
            counts["links_new"] += links_new
            plans.append(IssuePlan(
                issue.title, issue.severity.value, issue.rule_id, "new" if is_new else "existing", len(issue.targets), links_new,
                [t.label for t in issue.targets[:MAX_SAMPLE_TARGETS]],
            ))
        if commit:
            db.commit()
        else:
            db.rollback()
    except IntegrityError:
        db.rollback()
        raise ConflictError("The import conflicted with a change made at the same time. Please try again.")
    return {"counts": counts, "plans": plans}
