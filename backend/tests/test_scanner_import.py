import io
import json
from pathlib import Path

import pytest

from app.models.enums import Severity
from app.services import scanner_import as svc

FIX = Path(__file__).parent / "fixtures"
FILES = {
    "nessus": FIX / "nessus_sample.nessus",
    "burp": FIX / "burp_sample.xml",
    "zap": FIX / "zap_sample.json",
    "zap_xml": FIX / "zap_sample.xml",
    "nuclei": FIX / "nuclei_sample.jsonl",
}
SECRET = "FAKE-SECRET-TOKEN-do-not-import-12345"


def read(name):
    return FILES[name].read_bytes()


def do_import(api, aid, data, tool="auto", dry_run=True, expected=200, include_info=False):
    r = api.post(
        "/imports/scanner",
        params={"dry_run": str(dry_run).lower(), "include_informational": str(include_info).lower()},
        data={"assessment_id": aid, "tool": tool},
        files={"file": ("export.bin", io.BytesIO(data), "application/octet-stream")},
    )
    assert r.status_code == expected, r.text
    return r.json()


def findings(api, aid):
    return api.get("/findings", params={"assessment_id": aid, "page_size": 100}).json()["items"]


def assets(api, aid):
    return api.get("/assets", params={"assessment_id": aid, "page_size": 100}).json()["items"]


# ----------------------------------------------------------------------------- parsing (no database)


@pytest.mark.parametrize(
    "name,tool,titles",
    [
        ("nessus", "nessus", {"Synthetic Critical Database Exposure", "SSL Certificate Cannot Be Trusted", "SSH Weak MAC Algorithms Enabled"}),
        ("burp", "burp", {"SQL injection", "Cookie without HttpOnly flag set"}),
        ("zap", "zap", {"Cross Site Scripting (Reflected)", "Content Security Policy (CSP) Header Not Set"}),
        ("zap_xml", "zap", {"Cross Site Scripting (Reflected)"}),
        ("nuclei", "nuclei", {"Synthetic Remote Code Execution", "Exposed Git Repository", "SSH Weak Algorithms"}),
    ],
)
def test_each_format_is_detected_and_parsed(name, tool, titles):
    assert svc.detect_tool(read(name)) == tool
    out = svc.parse_scanner_file(read(name))
    assert out.tool == tool and {i.title for i in out.issues} == titles


def test_issues_are_sorted_most_severe_first():
    sev = [i.severity for i in svc.parse_scanner_file(read("nessus")).issues]
    assert sev == [Severity.critical, Severity.high, Severity.medium]


def test_informational_results_are_skipped_unless_asked():
    default = svc.parse_scanner_file(read("nessus"))
    assert default.skipped_informational == 1 and len(default.issues) == 3
    assert len(svc.parse_scanner_file(read("nessus"), include_informational=True).issues) == 4


def test_nessus_details():
    by = {i.rule_id: i for i in svc.parse_scanner_file(read("nessus")).issues}
    ssl = by["51192"]
    assert ssl.cwe == "CWE-295" and ssl.cvss_vector == "CVSS:3.0/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:N"
    assert ssl.references == ["https://www.itu.int/rec/T-REC-X.509/en"]  # the file:/// link is dropped
    assert by["999001"].references == ["CVE-2099-0001"] and by["999001"].cvss_score == 9.8
    assert by["999001"].solution == ""  # "n/a" is not a remediation
    weak = by["71049"]
    assert sorted(t.label for t in weak.targets) == ["192.0.2.11:22/tcp", "web-01.example.test:22/tcp"]
    assert next(t for t in ssl.targets).address == "192.0.2.10"


def test_burp_details_and_html_is_plain_text():
    by = {i.rule_id: i for i in svc.parse_scanner_file(read("burp")).issues}
    sqli = by["1049088"]
    assert sqli.cwe == "CWE-89" and sqli.references == ["https://portswigger.net/web-security/sql-injection"]  # javascript: dropped
    assert "<" not in sqli.description and "<script" not in sqli.description.lower()
    assert "SQL injection vulnerabilities arise" in sqli.description and "vulnerable" in sqli.description
    # two URLs on the same site collapse to one target with both locations noted
    assert [t.name for t in sqli.targets] == ["https://shop.example.test"]
    assert "/search" in sqli.targets[0].detail and "/products" in sqli.targets[0].detail
    assert [t.name for t in by["5244416"].targets] == ["http://api.example.test:8080"]


def test_zap_details():
    by = {i.rule_id: i for i in svc.parse_scanner_file(read("zap")).issues}
    csp = by["10038"]
    assert csp.cwe == "CWE-693" and len(csp.references) == 2 and csp.severity == Severity.medium
    assert "parameter: q" in by["40012"].targets[0].detail


def test_nuclei_details():
    by = {i.rule_id: i for i in svc.parse_scanner_file(read("nuclei")).issues}
    rce = by["CVE-2099-0002-synthetic-rce"]
    assert rce.cwe == "CWE-94" and rce.cvss_vector.startswith("CVSS:3.1/")
    assert rce.references == ["https://example.test/advisory/1", "CVE-2099-0002"]  # free text dropped
    assert by["ssh-weak-algo"].targets[0].label == "192.0.2.10:22/tcp"
    assert by["exposed-git"].solution == "Block access to the .git directory."


def test_nuclei_accepts_a_json_array():
    lines = [json.loads(x) for x in read("nuclei").decode().splitlines()]
    out = svc.parse_scanner_file(json.dumps(lines).encode())
    assert out.tool == "nuclei" and len(out.issues) == 3


def test_scanner_text_is_cleaned_and_truncated():
    bad = (b'{"template-id":"x","info":{"name":"' + b"A" * 400 + b'\\u0000\\u0007","severity":"high","description":"<b>bold</b>\\u0000ok"},"matched-at":"https://a.example.test"}')
    issue = svc.parse_scanner_file(bad).issues[0]
    assert len(issue.title) == 255 and "\x00" not in issue.title and "\x07" not in issue.title
    assert issue.description == "boldok"


# ----------------------------------------------------------------------------- hostile and invalid files


XXE = b'<?xml version="1.0"?><!DOCTYPE issues [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><issues><issue><name>&xxe;</name></issue></issues>'
BOMB = (b'<?xml version="1.0"?><!DOCTYPE issues [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        b'<issues><issue><name>&b;</name></issue></issues>')


@pytest.mark.parametrize("data", [XXE, BOMB], ids=["external-entity", "entity-expansion"])
def test_entities_are_refused(api, assessment, data):
    out = do_import(api, assessment["id"], data, expected=422)
    assert out["error"]["code"] == "invalid_scanner_file"
    assert "passwd" not in json.dumps(out)


@pytest.mark.parametrize(
    "data",
    [b"", b"   \n", b"just some text", b"<html><body>hi</body></html>", b"<issues><broken", b"{not json", b"[1, 2, 3]",
     b'{"foo": "bar"}', b'{"site": "nope", "alerts": 1}'],
)
def test_garbage_is_rejected_with_422(api, assessment, data):
    assert do_import(api, assessment["id"], data, expected=422)["error"]["code"] == "invalid_scanner_file"
    assert findings(api, assessment["id"]) == []


def test_wrong_or_unknown_tool_is_rejected(api, assessment):
    aid = assessment["id"]
    assert do_import(api, aid, read("nessus"), tool="burp", expected=422)["error"]["code"] == "invalid_scanner_file"
    assert do_import(api, aid, read("nessus"), tool="qualys", expected=422)["error"]["code"] == "invalid_scanner_file"


def test_file_with_only_informational_results_says_so(api, assessment):
    only_info = read("nuclei").decode().splitlines()[3].encode()
    msg = do_import(api, assessment["id"], only_info, expected=422)["error"]["message"]
    assert "Informational" in msg
    assert do_import(api, assessment["id"], only_info, include_info=True)["counts"]["findings_new"] == 1


def test_size_and_count_caps(monkeypatch):
    with pytest.raises(svc.ScannerImportError):
        svc.parse_scanner_file(b"x" * (svc.MAX_BYTES + 1))
    monkeypatch.setattr(svc, "MAX_ISSUES", 2)
    with pytest.raises(svc.ScannerImportError, match="distinct issues"):
        svc.parse_scanner_file(read("nessus"))
    monkeypatch.setattr(svc, "MAX_ISSUES", 5000)
    monkeypatch.setattr(svc, "MAX_TARGETS", 2)
    with pytest.raises(svc.ScannerImportError, match="in total"):
        svc.parse_scanner_file(read("nessus"))


def test_per_issue_target_cap_is_enforced_and_reported(monkeypatch):
    monkeypatch.setattr(svc, "MAX_TARGETS_PER_ISSUE", 1)
    out = svc.parse_scanner_file(read("nessus"))
    assert all(len(i.targets) <= 1 for i in out.issues) and out.skipped_targets == 1


# ----------------------------------------------------------------------------- applying to an assessment


def test_dry_run_saves_nothing_and_reports_the_plan(api, assessment):
    aid = assessment["id"]
    out = do_import(api, aid, read("nessus"))
    assert out["committed"] is False and out["tool"] == "nessus" and out["tool_label"] == "Nessus"
    c = out["counts"]
    assert (c["findings_new"], c["assets_new"], c["services_new"], c["remediations_new"]) == (3, 2, 4, 2)
    assert c["skipped_informational"] == 1
    assert findings(api, aid) == [] and assets(api, aid) == []
    first = out["issues"][0]
    assert first["severity"] == "critical" and first["action"] == "new" and first["sample_targets"]


def test_commit_creates_reviewable_findings_linked_to_assets(api, assessment):
    aid = assessment["id"]
    out = do_import(api, aid, read("nessus"), dry_run=False)
    assert out["committed"] is True and out["counts"]["findings_new"] == 3
    items = {f["title"]: f for f in findings(api, aid)}
    ssl = items["SSL Certificate Cannot Be Trusted"]
    assert ssl["status"] == "needs_review" and ssl["severity"] == "high" and ssl["cwe"] == "CWE-295"
    assert ssl["cvss_score"] == 6.5 and ssl["cvss_vector"].startswith("CVSS:3.0/")  # score recomputed from the vector
    assert ssl["remediation_count"] == 1 and "verify" in ssl["description"].lower()
    assert "import_key" not in ssl
    assert items["Synthetic Critical Database Exposure"]["cvss_score"] == 9.8
    assert items["Synthetic Critical Database Exposure"]["references"] == ["CVE-2099-0001"]
    assert {f["number"] for f in items.values()} == {1, 2, 3}
    detail = api.get(f"/findings/{items['SSH Weak MAC Algorithms Enabled']['id']}").json()
    assert len(detail["affected"]) == 2  # one finding, listed against both hosts
    assets_by_name = {a["name"]: a for a in assets(api, aid)}
    assert set(assets_by_name) == {"web-01.example.test", "192.0.2.11"}
    assert all(a["status"] == "discovered" for a in assets_by_name.values())  # never in_scope
    assert assets_by_name["192.0.2.11"]["asset_type"] == "ip_address"
    web = assets_by_name["web-01.example.test"]
    assert {(s["port"], s["name"]) for s in api.get(f"/assets/{web['id']}/services").json()} == {(443, "www"), (22, "ssh")}


def test_raw_scanner_output_is_never_stored(api, assessment):
    aid = assessment["id"]
    for name in ("nessus", "burp", "zap", "nuclei"):
        do_import(api, aid, read(name), dry_run=False)
    blob = json.dumps(findings(api, aid)) + json.dumps(assets(api, aid))
    for f in findings(api, aid):
        blob += json.dumps(api.get(f"/findings/{f['id']}").json())
    assert SECRET not in blob and "<script" not in blob.lower() and "/etc/passwd" not in blob


def test_reimport_is_idempotent_and_keeps_user_edits(api, assessment):
    aid = assessment["id"]
    do_import(api, aid, read("nessus"), dry_run=False)
    ssl = next(f for f in findings(api, aid) if f["title"].startswith("SSL"))
    api.ok("PATCH", f"/findings/{ssl['id']}", json={"title": "Untrusted TLS certificate", "status": "confirmed", "severity": "medium"})
    again = do_import(api, aid, read("nessus"), dry_run=False)["counts"]
    assert (again["findings_new"], again["findings_existing"], again["assets_new"], again["services_new"], again["links_new"]) == (0, 3, 0, 0, 0)
    after = {f["id"]: f for f in findings(api, aid)}
    assert len(after) == 3
    assert after[ssl["id"]]["title"] == "Untrusted TLS certificate" and after[ssl["id"]]["status"] == "confirmed"
    assert after[ssl["id"]]["severity"] == "medium" and after[ssl["id"]]["remediation_count"] == 1


def test_reimport_adds_only_the_new_links(api, assessment):
    aid = assessment["id"]
    do_import(api, aid, read("nessus"), dry_run=False)
    extra = read("nessus").replace(
        b"</Report>",
        b'<ReportHost name="192.0.2.50"><HostProperties><tag name="host-ip">192.0.2.50</tag></HostProperties>'
        b'<ReportItem port="22" svc_name="ssh" protocol="tcp" severity="2" pluginID="71049" pluginName="SSH Weak MAC Algorithms Enabled">'
        b"<description>x</description><solution>n/a</solution></ReportItem></ReportHost></Report>",
    )
    c = do_import(api, aid, extra, dry_run=False)["counts"]
    assert (c["findings_new"], c["findings_existing"], c["assets_new"], c["services_new"], c["links_new"]) == (0, 3, 1, 1, 1)
    weak = next(f for f in findings(api, aid) if f["title"].startswith("SSH Weak"))
    assert len(api.get(f"/findings/{weak['id']}").json()["affected"]) == 3


def test_existing_assets_are_reused_and_scope_is_not_widened(api, assessment):
    aid = assessment["id"]
    mine = api.ok("POST", "/assets", json={"assessment_id": aid, "name": "web-01.example.test", "asset_type": "host", "status": "in_scope"})
    renamed = api.ok("POST", "/assets", json={"assessment_id": aid, "name": "Database server", "address": "192.0.2.11", "status": "out_of_scope"})
    out = do_import(api, aid, read("nessus"), dry_run=False)
    assert out["counts"]["assets_new"] == 0
    by_id = {a["id"]: a for a in assets(api, aid)}
    assert len(by_id) == 2
    assert by_id[mine["id"]]["status"] == "in_scope" and by_id[renamed["id"]]["status"] == "out_of_scope"


def test_numbering_continues_after_existing_findings(api, assessment):
    aid = assessment["id"]
    api.ok("POST", "/findings", json={"assessment_id": aid, "title": "Manual finding"})
    do_import(api, aid, read("burp"), dry_run=False)
    assert sorted(f["number"] for f in findings(api, aid)) == [1, 2, 3]


def test_all_four_tools_into_one_assessment(api, assessment):
    aid = assessment["id"]
    for name in ("nessus", "burp", "zap", "nuclei"):
        do_import(api, aid, read(name), dry_run=False)
    titles = [f["title"] for f in findings(api, aid)]
    assert len(titles) == 3 + 2 + 2 + 3
    # same site seen by Burp, ZAP and Nuclei is one asset, not three
    names = [a["name"] for a in assets(api, aid)]
    assert names.count("https://shop.example.test") == 1


def test_web_findings_link_to_a_web_application_asset(api, assessment):
    aid = assessment["id"]
    do_import(api, aid, read("burp"), dry_run=False)
    site = next(a for a in assets(api, aid) if a["name"] == "https://shop.example.test")
    assert site["asset_type"] == "web_application" and site["status"] == "discovered" and site["address"] == "shop.example.test"


# ----------------------------------------------------------------------------- access control


def test_requires_authentication(client, assessment):
    r = client.post(
        "/api/v1/imports/scanner",
        data={"assessment_id": assessment["id"]},
        files={"file": ("x.xml", io.BytesIO(read("burp")), "text/xml")},
    )
    assert r.status_code == 401


def test_other_users_cannot_import_into_my_assessment(api, other, assessment):
    do_import(other, assessment["id"], read("burp"), expected=404)
    do_import(other, assessment["id"], read("burp"), dry_run=False, expected=404)
    assert findings(api, assessment["id"]) == []


def test_archived_assessment_allows_preview_but_not_import(api, assessment):
    aid = assessment["id"]
    api.ok("POST", f"/assessments/{aid}/archive")
    assert do_import(api, aid, read("burp"))["committed"] is False
    out = do_import(api, aid, read("burp"), dry_run=False, expected=409)
    assert out["error"]["code"] == "assessment_archived"
    assert findings(api, aid) == []


def test_unknown_assessment_is_404(api):
    do_import(api, "00000000-0000-0000-0000-000000000000", read("burp"), expected=404)
