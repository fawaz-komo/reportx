"""Report assembly and safe rendering (Markdown + HTML).

A report is rendered from the *current* saved records every time, restricted to:
  * the report's own assessment, and
  * the findings / assets / evidence / remediations explicitly selected on the report.
Nothing from other assessments can appear, because selections are validated on write and every
query below is additionally filtered by the report's assessment id.

Rendering safety:
  * HTML output escapes every value; author-written Markdown goes through markdown-it with raw HTML
    disabled, images disabled and the library's URL validation (no javascript: links).
  * The HTML document carries a restrictive Content-Security-Policy meta tag.
  * Markdown output neutralises raw HTML outside of code fences / code spans.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from markdown_it import MarkdownIt
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Assessment, Asset, Evidence, Finding, GraphEdge, Remediation, Report, Service
from app.models.enums import (
    SEVERITY_ORDER,
    SEVERITY_RANK,
    EdgeNodeType,
    FindingStatus,
    RelationType,
    ReportTemplate,
)
from app.services.nodes import humanize

DEFAULT_METHODOLOGY = (
    "Testing followed a structured penetration-testing approach: scoping and rules of engagement, "
    "reconnaissance and enumeration, vulnerability identification, controlled exploitation to confirm impact, "
    "and documentation of evidence and remediation guidance. Activities were limited to the agreed scope."
)

_md = MarkdownIt("commonmark", {"html": False, "linkify": False, "breaks": False}).disable("image")


def _link_open(self, tokens, idx, options, env):
    token = tokens[idx]
    token.attrSet("rel", "noopener noreferrer nofollow")
    token.attrSet("target", "_blank")
    return self.renderToken(tokens, idx, options, env)


_md.add_render_rule("link_open", _link_open)


# ---------------------------------------------------------------------------- data


@dataclass
class FindingBlock:
    finding: Finding
    affected: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    remediations: list[Remediation] = field(default_factory=list)


@dataclass
class AssetBlock:
    asset: Asset
    services: list[Service]


@dataclass
class EvidenceBlock:
    evidence: Evidence
    findings: list[str]


@dataclass
class ReportData:
    report: Report
    assessment: Assessment
    generated_at: datetime
    findings: list[FindingBlock]
    assets: list[AssetBlock]
    evidence: list[EvidenceBlock]
    remediation_rows: list[tuple[Finding, Remediation]]
    risk_counts: dict[str, int]

    @property
    def stats(self) -> dict[str, int]:
        return {
            "findings": len(self.findings),
            "assets": len(self.assets),
            "evidence": len(self.evidence),
            "remediations": len(self.remediation_rows),
        }


def build_report_data(db: Session, report: Report) -> ReportData:
    aid = report.assessment_id
    assessment = db.get(Assessment, aid)
    assert assessment is not None

    # Selections are re-filtered by assessment id as defence in depth.
    findings = sorted(
        [f for f in report.findings if f.assessment_id == aid],
        key=lambda f: (SEVERITY_RANK.get(f.severity.value, 99), f.number),
    )
    assets = [a for a in report.assets if a.assessment_id == aid]
    evidence = [e for e in report.evidence_items if e.assessment_id == aid]
    remediations = [r for r in report.remediations if r.assessment_id == aid]
    finding_ids = {f.id for f in findings}
    asset_ids = {a.id for a in assets}
    evidence_ids = {e.id for e in evidence}
    remediation_ids = {r.id for r in remediations}

    services_by_asset: dict[str, list[Service]] = {a.id: [] for a in assets}
    if asset_ids:
        for s in db.scalars(select(Service).where(Service.assessment_id == aid, Service.asset_id.in_(asset_ids)).order_by(Service.port)):
            services_by_asset[s.asset_id].append(s)
    service_to_asset = {s.id: s.asset_id for lst in services_by_asset.values() for s in lst}
    asset_names = {a.id: a.name for a in assets}
    service_labels = {s.id: f"{asset_names[s.asset_id]} :{s.port}/{s.protocol.value} ({s.name})" for lst in services_by_asset.values() for s in lst}

    affected: dict[str, list[str]] = {fid: [] for fid in finding_ids}
    supports: dict[str, list[str]] = {fid: [] for fid in finding_ids}  # finding -> evidence ids
    if finding_ids:
        edges = db.scalars(
            select(GraphEdge).where(
                GraphEdge.assessment_id == aid,
                or_(
                    and_(
                        GraphEdge.relation_type == RelationType.affects,
                        GraphEdge.source_type == EdgeNodeType.finding,
                        GraphEdge.source_id.in_(finding_ids),
                    ),
                    and_(
                        GraphEdge.relation_type == RelationType.supports,
                        GraphEdge.target_type == EdgeNodeType.finding,
                        GraphEdge.target_id.in_(finding_ids),
                    ),
                ),
            )
        ).all()
        for e in edges:
            if e.relation_type == RelationType.affects:
                if e.target_type == EdgeNodeType.asset and e.target_id in asset_ids:
                    affected[e.source_id].append(asset_names[e.target_id])
                elif e.target_type == EdgeNodeType.service and e.target_id in service_to_asset:
                    affected[e.source_id].append(service_labels[e.target_id])
            elif e.source_id in evidence_ids:
                supports[e.target_id].append(e.source_id)

    evidence_by_id = {e.id: e for e in evidence}
    rem_by_finding: dict[str, list[Remediation]] = {fid: [] for fid in finding_ids}
    for r in remediations:
        if r.finding_id in rem_by_finding:
            rem_by_finding[r.finding_id].append(r)

    blocks = [
        FindingBlock(
            finding=f,
            affected=sorted(set(affected[f.id]), key=str.lower),
            evidence=sorted((evidence_by_id[i] for i in set(supports[f.id])), key=lambda e: e.filename.lower()),
            remediations=sorted(rem_by_finding[f.id], key=lambda r: r.created_at),
        )
        for f in findings
    ]
    ev_to_findings: dict[str, list[str]] = {e.id: [] for e in evidence}
    for b in blocks:
        for e in b.evidence:
            ev_to_findings[e.id].append(b.finding.display_id)

    risk = {s.value: 0 for s in SEVERITY_ORDER}
    for f in findings:
        risk[f.severity.value] += 1

    return ReportData(
        report=report,
        assessment=assessment,
        generated_at=datetime.now(timezone.utc),
        findings=blocks,
        assets=[AssetBlock(a, services_by_asset[a.id]) for a in sorted(assets, key=lambda a: a.name.lower())],
        evidence=[EvidenceBlock(e, sorted(ev_to_findings[e.id])) for e in sorted(evidence, key=lambda e: e.filename.lower())],
        remediation_rows=[(b.finding, r) for b in blocks for r in b.remediations],
        risk_counts=risk,
    )


# ---------------------------------------------------------------------------- default selection


def default_selection(db: Session, assessment_id: str) -> dict[str, list[str]]:
    """Sensible starting selection for a new report (the user can change it)."""
    findings = db.scalars(
        select(Finding).where(Finding.assessment_id == assessment_id, Finding.status != FindingStatus.false_positive)
    ).all()
    fids = [f.id for f in findings]
    asset_ids = set(
        db.scalars(select(Asset.id).where(Asset.assessment_id == assessment_id, Asset.status == "in_scope")).all()
    )
    evidence_ids: set[str] = set()
    if fids:
        for e in db.scalars(
            select(GraphEdge).where(
                GraphEdge.assessment_id == assessment_id,
                GraphEdge.relation_type.in_([RelationType.supports, RelationType.affects]),
            )
        ):
            if e.relation_type == RelationType.supports and e.target_id in fids:
                evidence_ids.add(e.source_id)
            elif (
                e.relation_type == RelationType.affects
                and e.source_id in fids
                and e.target_type == EdgeNodeType.asset
            ):
                asset_ids.add(e.target_id)
    rem_ids = (
        list(db.scalars(select(Remediation.id).where(Remediation.finding_id.in_(fids))).all()) if fids else []
    )
    return {
        "finding_ids": fids,
        "asset_ids": sorted(asset_ids),
        "evidence_ids": sorted(evidence_ids),
        "remediation_ids": rem_ids,
    }


# ---------------------------------------------------------------------------- intermediate representation


@dataclass
class Cell:
    text: str
    cls: str = ""


Block = tuple  # ("h", level, text) | ("md", text) | ("p", text) | ("kv", [(k, v)]) | ("table", headers, rows) | ("list", items)


def _fmt_date(d: Any) -> str:
    return d.isoformat() if d else "—"


def _fmt_dt(d: datetime | None) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if d else "—"


def build_blocks(data: ReportData) -> list[Block]:
    r, a = data.report, data.assessment
    template = r.template
    blocks: list[Block] = [("title", r.title)]
    blocks.append(
        (
            "kv",
            [
                ("Assessment", a.name),
                ("Client", a.client or "—"),
                ("Prepared by", r.author or "—"),
                ("Assessment period", f"{_fmt_date(a.start_date)} to {_fmt_date(a.end_date)}"),
                ("Report type", {"standard": "Penetration test report", "technical": "Technical findings report", "retest": "Retest summary"}[template.value]),
                ("Report status", humanize(r.status)),
                ("Generated", _fmt_dt(data.generated_at)),
            ],
        )
    )
    n = 0

    def section(title: str) -> None:
        nonlocal n
        n += 1
        blocks.append(("h", 2, f"{n}. {title}"))

    if template in (ReportTemplate.standard, ReportTemplate.retest):
        section("Executive summary")
        blocks.append(("md", r.executive_summary.strip() or "_The executive summary has not been written yet._"))

    section("Scope")
    blocks.append(("md", a.scope.strip() or "_No scope has been recorded for this assessment._"))
    if a.objectives.strip():
        blocks.append(("h", 3, "Objectives"))
        blocks.append(("md", a.objectives))
    if data.assets:
        blocks.append(("h", 3, "Assets covered by this report"))
        blocks.append(
            (
                "table",
                ["Asset", "Type", "Address", "Scope status"],
                [[x.asset.name, humanize(x.asset.asset_type), x.asset.address or "—", humanize(x.asset.status)] for x in data.assets],
            )
        )

    section("Methodology")
    blocks.append(("md", r.methodology.strip() or DEFAULT_METHODOLOGY))

    section("Risk summary")
    total = sum(data.risk_counts.values())
    blocks.append(("p", f"This report contains {total} finding{'s' if total != 1 else ''}."))
    blocks.append(
        (
            "table",
            ["Severity", "Findings"],
            [[Cell(humanize(s), s.value), str(data.risk_counts[s.value])] for s in SEVERITY_ORDER],
        )
    )
    if data.findings:
        blocks.append(
            (
                "table",
                ["ID", "Finding", "Severity", "Status", "CVSS"],
                [
                    [
                        b.finding.display_id,
                        b.finding.title,
                        Cell(humanize(b.finding.severity), b.finding.severity.value),
                        humanize(b.finding.status),
                        f"{b.finding.cvss_score:.1f}" if b.finding.cvss_score is not None else "—",
                    ]
                    for b in data.findings
                ],
            )
        )

    if template == ReportTemplate.retest:
        section("Retest status")
        blocks.append(
            (
                "table",
                ["ID", "Finding", "Severity", "Finding status", "Remediation status"],
                [
                    [
                        b.finding.display_id,
                        b.finding.title,
                        Cell(humanize(b.finding.severity), b.finding.severity.value),
                        humanize(b.finding.status),
                        ", ".join(sorted({humanize(x.status) for x in b.remediations})) or "No remediation recorded",
                    ]
                    for b in data.findings
                ],
            )
        )
    else:
        section("Findings")
        if not data.findings:
            blocks.append(("p", "No findings were selected for this report."))
        technical = template == ReportTemplate.technical
        for b in data.findings:
            f = b.finding
            blocks.append(("h", 3, f"{f.display_id} · {f.title}"))
            meta = [
                ("Severity", humanize(f.severity)),
                ("Status", humanize(f.status)),
            ]
            if f.cvss_score is not None:
                meta.append(("CVSS base score", f"{f.cvss_score:.1f}"))
            if f.cvss_vector and technical:
                meta.append(("CVSS vector", f.cvss_vector))
            if f.cwe:
                meta.append(("Weakness", f.cwe))
            if f.likelihood:
                meta.append(("Likelihood", humanize(f.likelihood)))
            meta.append(("Affected", ", ".join(b.affected) or "—"))
            blocks.append(("kv", meta))
            if f.description.strip():
                blocks.append(("h", 4, "Description"))
                blocks.append(("md", f.description))
            if f.impact.strip():
                blocks.append(("h", 4, "Impact"))
                blocks.append(("md", f.impact))
            if technical and f.reproduction_steps.strip():
                blocks.append(("h", 4, "Reproduction steps"))
                blocks.append(("md", f.reproduction_steps))
            if b.evidence:
                blocks.append(("h", 4, "Evidence"))
                blocks.append(("list", [f"{e.filename} (SHA-256 {e.sha256[:12]}…)" for e in b.evidence]))
            if b.remediations:
                blocks.append(("h", 4, "Remediation"))
                for rem in b.remediations:
                    blocks.append(("p", f"{rem.title} — priority: {humanize(rem.priority)}"))
                    if rem.description.strip():
                        blocks.append(("md", rem.description))
            if f.references:
                blocks.append(("h", 4, "References"))
                blocks.append(("list", list(f.references)))

    if template != ReportTemplate.retest:
        section("Remediation summary")
        if data.remediation_rows:
            order = {"immediate": 0, "short_term": 1, "long_term": 2}
            rows = sorted(data.remediation_rows, key=lambda p: (order[p[1].priority.value], p[0].number))
            blocks.append(
                (
                    "table",
                    ["Priority", "Recommendation", "Finding", "Status"],
                    [[humanize(rem.priority), rem.title, f.display_id, humanize(rem.status)] for f, rem in rows],
                )
            )
        else:
            blocks.append(("p", "No remediation recommendations were selected for this report."))

    if template == ReportTemplate.technical and data.assets:
        section("Appendix: assets and services")
        for x in data.assets:
            blocks.append(("h", 3, x.asset.name))
            if x.services:
                blocks.append(
                    (
                        "table",
                        ["Port", "Protocol", "Service", "Version"],
                        [[str(s.port), s.protocol.value.upper(), s.name, s.version or "—"] for s in x.services],
                    )
                )
            else:
                blocks.append(("p", "No services recorded."))

    section("Evidence index")
    if data.evidence:
        blocks.append(
            (
                "table",
                ["File", "Description", "Collected", "SHA-256", "Findings"],
                [
                    [
                        x.evidence.filename,
                        x.evidence.description.strip().splitlines()[0][:200] if x.evidence.description.strip() else "—",
                        _fmt_dt(x.evidence.collected_at),
                        x.evidence.sha256,
                        ", ".join(x.findings) or "—",
                    ]
                    for x in data.evidence
                ],
            )
        )
    else:
        blocks.append(("p", "No evidence items were selected for this report."))
    return blocks


# ---------------------------------------------------------------------------- Markdown


_CODE_SPAN = re.compile(r"(`[^`\n]*`)")
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


def _md_inline(text: str) -> str:
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def neutralize_markdown(text: str) -> str:
    """Escape raw HTML in author-written Markdown, leaving fenced code and inline code untouched."""
    out: list[str] = []
    fence: str | None = None
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        m = _FENCE.match(line)
        if m:
            marker = m.group(1)
            if fence is None:
                fence = marker[0]
                out.append(line)
                continue
            if marker[0] == fence:
                fence = None
                out.append(line)
                continue
        if fence is not None:
            out.append(line)
            continue
        parts = _CODE_SPAN.split(line)
        out.append("".join(p if i % 2 else p.replace("<", "&lt;") for i, p in enumerate(parts)))
    return "\n".join(out)


def to_markdown(blocks: list[Block]) -> str:
    lines: list[str] = []
    for block in blocks:
        kind = block[0]
        if kind == "title":
            lines += [f"# {_md_inline(block[1])}", ""]
        elif kind == "h":
            lines += [f"{'#' * block[1]} {_md_inline(block[2])}", ""]
        elif kind == "md":
            lines += [neutralize_markdown(block[1]).rstrip(), ""]
        elif kind == "p":
            lines += [_md_inline(block[1]), ""]
        elif kind == "kv":
            lines += [f"- **{_md_inline(k)}:** {_md_inline(v)}" for k, v in block[1]] + [""]
        elif kind == "list":
            lines += [f"- {_md_inline(item)}" for item in block[1]] + [""]
        elif kind == "table":
            headers, rows = block[1], block[2]
            lines.append("| " + " | ".join(_md_inline(h) for h in headers) + " |")
            lines.append("|" + "|".join(" --- " for _ in headers) + "|")
            for row in rows:
                lines.append("| " + " | ".join(_md_inline(c.text if isinstance(c, Cell) else c) for c in row) + " |")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------- HTML

_CSS = """
:root{color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#f4f6f8;color:#1b2430;font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main.report{max-width:900px;margin:32px auto;background:#fff;padding:48px 56px;border:1px solid #dde3ea;border-radius:6px}
h1{font-size:30px;margin:0 0 20px;letter-spacing:-.4px}
h2{font-size:21px;margin:36px 0 12px;padding-bottom:6px;border-bottom:2px solid #e3e8ee}
h3{font-size:17px;margin:28px 0 8px}
h4{font-size:13px;margin:16px 0 4px;text-transform:uppercase;letter-spacing:.6px;color:#5a6877}
p{margin:8px 0}
dl.kv{display:grid;grid-template-columns:max-content 1fr;gap:4px 18px;margin:12px 0 20px;padding:14px 18px;background:#f6f8fa;border-radius:6px}
dl.kv dt{font-weight:600;color:#445263}dl.kv dd{margin:0;overflow-wrap:anywhere}
table{border-collapse:collapse;width:100%;margin:12px 0 18px;font-size:13.5px}
th,td{border:1px solid #dde3ea;padding:7px 10px;text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#f0f3f6}
td.sev,span.sev{font-weight:700}
.sev-critical{color:#b4232f}.sev-high{color:#c4570c}.sev-medium{color:#9a7400}.sev-low{color:#1f7a4d}.sev-informational{color:#456}
pre{background:#f3f5f7;border:1px solid #dde3ea;border-radius:5px;padding:10px 12px;overflow-x:auto;font-size:12.5px;white-space:pre-wrap;overflow-wrap:anywhere}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.92em;background:#f3f5f7;padding:1px 4px;border-radius:3px}
pre code{background:none;padding:0}
ul{margin:6px 0 12px 22px;padding:0}
blockquote{margin:10px 0;padding:2px 14px;border-left:3px solid #c9d2dc;color:#44515f}
.finding{break-inside:avoid-page}
@media print{body{background:#fff}main.report{border:0;margin:0;max-width:none;padding:0}h2{break-after:avoid}.finding{break-inside:avoid}}
"""

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"


def _e(value: Any) -> str:
    return html.escape(str(value), quote=True)


def render_markdown_html(text: str) -> str:
    return _md.render(text)


def to_html(blocks: list[Block], title: str) -> str:
    out: list[str] = []
    for block in blocks:
        kind = block[0]
        if kind == "title":
            out.append(f"<h1>{_e(block[1])}</h1>")
        elif kind == "h":
            level = min(max(block[1], 2), 4)
            cls = ' class="finding-title"' if level == 3 else ""
            out.append(f"<h{level}{cls}>{_e(block[2])}</h{level}>")
        elif kind == "md":
            out.append(render_markdown_html(block[1]))
        elif kind == "p":
            out.append(f"<p>{_e(block[1])}</p>")
        elif kind == "kv":
            out.append(
                '<dl class="kv">'
                + "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>" for k, v in block[1])
                + "</dl>"
            )
        elif kind == "list":
            out.append("<ul>" + "".join(f"<li>{_e(i)}</li>" for i in block[1]) + "</ul>")
        elif kind == "table":
            headers, rows = block[1], block[2]
            head = "".join(f"<th>{_e(h)}</th>" for h in headers)
            body = ""
            for row in rows:
                cells = ""
                for c in row:
                    if isinstance(c, Cell) and c.cls:
                        cells += f'<td class="sev sev-{_e(c.cls)}">{_e(c.text)}</td>'
                    else:
                        cells += f"<td>{_e(c.text if isinstance(c, Cell) else c)}</td>"
                body += f"<tr>{cells}</tr>"
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="{_e(CSP)}">'
        f"<title>{_e(title)}</title><style>{_CSS}</style></head>"
        f'<body><main class="report">{"".join(out)}</main></body></html>\n'
    )


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return slug[:80] or "report"
