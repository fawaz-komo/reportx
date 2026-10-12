"""Create clearly-labelled DEMO data: one demo user and one synthetic assessment.

    python -m scripts.seed                 # create (does nothing if the demo user already exists)
    python -m scripts.seed --reset         # delete the demo user's data and recreate it

Everything here is invented. Hosts use reserved documentation ranges (RFC 5737 IPs, example.* / .test
names), findings are generic, and "evidence" is a generated text log and a generated placeholder image.
The demo assessment is flagged `is_demo` and named "[DEMO] ..." so it can never be mistaken for real work.
The demo user is a normal user, so server-side authorization applies to it exactly as to everyone else.

Set DEMO_EMAIL / DEMO_PASSWORD to choose credentials. Without DEMO_PASSWORD a random password is
generated and printed once. Never run this against a database holding real client data.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import struct
import sys
import uuid
import zlib
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.security import hash_password
from app.models import (
    Assessment, Asset, Evidence, Finding, Note, Remediation, Report, Service, User,
)
from app.models.enums import (
    AssessmentStatus, AssetStatus, AssetType, Confidence, EdgeNodeType as N, FindingStatus, Likelihood,
    Protocol, RelationType as R, RemediationPriority, RemediationStatus, ReportStatus, ReportTemplate, Severity,
)
from app.services.cvss import base_score
from app.services.integrity import register_integrity_hooks
from app.services.relationships import create_edge
from app.services.storage import path_for_key

DEMO_EMAIL = os.environ.get("DEMO_EMAIL", "demo@reportx.example")
DEMO_NAME = "Demo Tester (synthetic)"
PREFIX = "[DEMO] "


def _png(width: int = 480, height: int = 270) -> bytes:
    """A generated placeholder image (a gradient with a banner) - not a real screenshot."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            if 100 <= y < 150:
                rows += bytes((250, 120, 135))  # banner
            else:
                rows += bytes((17 + x // 20, 22 + y // 14, 30 + (x + y) // 24))
    def chunk(tag: bytes, data: bytes) -> bytes:
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


LOG = """SYNTHETIC DEMO DATA - generated for ReportX demonstrations. Not from a real system.

$ curl -s -i https://shop.example.test/api/orders/1001 -H 'Authorization: Bearer <demo-user-A-token>'
HTTP/1.1 200 OK
content-type: application/json

{"id":1001,"owner":"user-b","total":"42.00"}

# Order 1001 belongs to a different demo account, but was returned to user A (broken object-level authorization).
"""

VERSION_NOTE = """SYNTHETIC DEMO DATA.

nmap -sV -p 22,80,443 192.0.2.10
22/tcp  open  ssh    OpenSSH 7.4
80/tcp  open  http   nginx 1.14.0
443/tcp open  https  nginx 1.14.0
"""


def seed(db, settings, *, password: str) -> str:
    user = User(email=DEMO_EMAIL, display_name=DEMO_NAME, organization="Demo (synthetic)",
                password_hash=hash_password(password),
                preferences={"page_size": 25, "report_author": DEMO_NAME})
    db.add(user)
    db.flush()

    today = date.today()
    a = Assessment(
        owner_id=user.id, name=PREFIX + "Example Retail web & API test", client="Example Retail Ltd (fictional)",
        scope="In scope: shop.example.test, api.example.test, 192.0.2.10 (documentation range).\nOut of scope: payment processor, third-party CDN, social engineering.",
        objectives="Assess the customer-facing web application and its API for authorization, injection and configuration weaknesses.",
        start_date=today - timedelta(days=9), end_date=today + timedelta(days=5),
        status=AssessmentStatus.active, notes="Synthetic demo engagement. Every record here is invented.", is_demo=True,
    )
    db.add(a)
    db.flush()

    def asset(name, typ, addr, desc, status=AssetStatus.in_scope):
        x = Asset(assessment_id=a.id, name=name, asset_type=typ, address=addr, description=desc, status=status)
        db.add(x); db.flush(); return x
    web = asset("shop.example.test", AssetType.web_application, "https://shop.example.test", "Customer storefront (synthetic).")
    api = asset("api.example.test", AssetType.api, "https://api.example.test/v1", "REST API used by the storefront.")
    host = asset("web-01", AssetType.host, "192.0.2.10", "Linux host running nginx.")
    cdn = asset("cdn.example.test", AssetType.domain, "cdn.example.test", "Third-party CDN. Out of scope.", AssetStatus.out_of_scope)
    admin = asset("admin.example.test", AssetType.web_application, "https://admin.example.test", "Discovered during enumeration; scope to be confirmed.", AssetStatus.needs_review)

    def svc(asset_, port, name, ver, proto=Protocol.tcp):
        s = Service(asset_id=asset_.id, assessment_id=a.id, port=port, protocol=proto, name=name, version=ver)
        db.add(s); db.flush(); return s
    ssh = svc(host, 22, "ssh", "OpenSSH 7.4")
    http = svc(host, 80, "http", "nginx 1.14.0")
    https = svc(host, 443, "https", "nginx 1.14.0")

    def finding(n, title, sev, status, desc, impact, vec=None, cwe=None, likelihood=Likelihood.medium, steps=""):
        f = Finding(assessment_id=a.id, number=n, title=title, severity=sev, status=status, description=desc, impact=impact,
                    likelihood=likelihood, cvss_vector=vec, cvss_score=base_score(vec) if vec else None, cwe=cwe,
                    reproduction_steps=steps, reference_links=["https://owasp.org/Top10/"])
        db.add(f); db.flush(); return f
    f1 = finding(1, "Broken object-level authorization on /orders/{id}", Severity.high, FindingStatus.confirmed,
                 "The orders endpoint returns any order by numeric id without checking that it belongs to the caller.",
                 "A signed-in customer can read other customers' orders.", "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:N/A:N", "CWE-639", Likelihood.high,
                 "1. Sign in as demo user A.\n2. Request an order id owned by demo user B.\n3. Observe the order is returned.")
    f2 = finding(2, "Outdated nginx version disclosed", Severity.low, FindingStatus.confirmed,
                 "The Server header and banner expose nginx 1.14.0, which is no longer maintained.", "Eases targeted attacks.", "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N", "CWE-200")
    f3 = finding(3, "Missing rate limiting on password reset", Severity.medium, FindingStatus.needs_review,
                 "Repeated reset requests for one account are not throttled.", "Enables email flooding and enumeration.", None, "CWE-307")
    f4 = finding(4, "Verbose error messages on /search", Severity.informational, FindingStatus.draft,
                 "Stack traces are returned for malformed input.", "Information leakage only.")
    f5 = finding(5, "Reflected XSS candidate in /search?q=", Severity.medium, FindingStatus.false_positive,
                 "Input is reflected but properly encoded; retested and not exploitable.", "None.")

    def rem(f, title, desc, pri, st):
        r = Remediation(assessment_id=a.id, finding_id=f.id, title=title, description=desc, priority=pri, status=st)
        db.add(r); db.flush(); return r
    r1 = rem(f1, "Enforce ownership checks server-side", "Authorize every order lookup against the authenticated customer.", RemediationPriority.immediate, RemediationStatus.in_progress)
    rem(f2, "Upgrade nginx and hide version tokens", "Upgrade to a supported release; set server_tokens off.", RemediationPriority.short_term, RemediationStatus.open)
    rem(f3, "Add per-account and per-IP throttling", "Limit reset requests and return identical responses.", RemediationPriority.short_term, RemediationStatus.open)

    def evidence(filename, ctype, data, desc):
        key = f"{a.id}/{uuid.uuid4().hex}"
        p = path_for_key(settings, key)
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        p.write_bytes(data)
        os.chmod(p, 0o600)
        e = Evidence(assessment_id=a.id, filename=filename, description=desc, content_type=ctype, size_bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest(), storage_key=key, uploaded_by_id=user.id,
                     collected_at=datetime.now(timezone.utc) - timedelta(days=3))
        db.add(e); db.flush(); return e
    e1 = evidence("bola-order-request.txt", "text/plain", LOG.encode(), "Synthetic HTTP transcript for F-001.")
    e2 = evidence("nmap-web-01.txt", "text/plain", VERSION_NOTE.encode(), "Synthetic service scan for web-01.")
    e3 = evidence("placeholder-screenshot.png", "image/png", _png(), "Generated placeholder image (not a real screenshot).")

    n1 = Note(assessment_id=a.id, title="Testing approach", created_by_id=user.id,
              content="## Plan\n- Map the API from the storefront\n- Test authorization on every object id\n- Check headers and TLS\n\n_Synthetic demo note._")
    n2 = Note(assessment_id=a.id, title="Follow-ups", created_by_id=user.id, content="- Confirm scope of `admin.example.test` with the client\n- Retest F-003 after rate limiting ships")
    db.add_all([n1, n2]); db.flush()

    def link(st, sid, tt, tid, rel, conf=Confidence.confirmed, desc=""):
        create_edge(db, user, source_type=st, source_id=sid, target_type=tt, target_id=tid, relation_type=rel, confidence=conf, description=desc, commit=False)
    link(N.finding, f1.id, N.asset, api.id, R.affects)
    link(N.finding, f1.id, N.asset, web.id, R.affects, Confidence.inferred, "The storefront calls this endpoint.")
    link(N.finding, f2.id, N.service, http.id, R.affects)
    link(N.finding, f2.id, N.service, https.id, R.affects)
    link(N.finding, f3.id, N.asset, web.id, R.affects, Confidence.unverified, "Not yet reproduced on the live flow.")
    link(N.finding, f4.id, N.asset, web.id, R.affects)
    link(N.evidence, e1.id, N.finding, f1.id, R.supports)
    link(N.evidence, e2.id, N.finding, f2.id, R.supports)
    link(N.evidence, e3.id, N.finding, f4.id, R.supports, Confidence.inferred)
    link(N.evidence, e2.id, N.asset, host.id, R.captured_from)
    link(N.evidence, e1.id, N.asset, api.id, R.captured_from)
    link(N.finding, f1.id, N.finding, f3.id, R.related_to, Confidence.inferred, "Both stem from weak server-side checks.")
    link(N.asset, web.id, N.asset, api.id, R.leads_to, Confidence.confirmed, "Storefront calls the API.")
    link(N.note, n1.id, N.finding, f1.id, R.references)
    link(N.note, n2.id, N.asset, admin.id, R.references)
    link(N.note, n2.id, N.remediation, r1.id, R.references, Confidence.inferred)

    rep = Report(assessment_id=a.id, title=PREFIX + "Draft report", template=ReportTemplate.standard, status=ReportStatus.draft,
                 author=DEMO_NAME, executive_summary="Synthetic demo summary. The tested application showed one high-severity authorization weakness and several lower-risk issues.",
                 methodology="Manual testing against the in-scope assets using intercepting proxy and command-line tools.")
    rep.findings = [f1, f2, f3]; rep.assets = [web, api, host]; rep.evidence_items = [e1, e2]; rep.remediations = [r1]
    db.add(rep)
    db.commit()
    return user.id


def reset(db, settings) -> None:
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if not user:
        return
    from app.services.storage import delete_files
    keys = [k for (k,) in db.execute(select(Evidence.storage_key).join(Assessment, Assessment.id == Evidence.assessment_id).where(Assessment.owner_id == user.id))]
    db.delete(user)  # ORM cascade, so integrity hooks run
    db.commit()
    delete_files(settings, keys)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="delete the demo user and its data first")
    args = ap.parse_args()
    settings = get_settings()
    register_integrity_hooks()
    Session = make_sessionmaker(make_engine(settings.database_url))
    with Session() as db:
        if args.reset:
            reset(db, settings)
        elif db.scalar(select(User.id).where(User.email == DEMO_EMAIL)):
            print(f"Demo user {DEMO_EMAIL} already exists; nothing to do (use --reset to recreate).")
            return 0
        generated = "DEMO_PASSWORD" not in os.environ
        password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)
        seed(db, settings, password=password)
    print(f"Demo data created.\n  email:    {DEMO_EMAIL}")
    print(f"  password: {password}" if generated else "  password: (from DEMO_PASSWORD)")
    print("All records are synthetic and flagged DEMO.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
