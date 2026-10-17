import io
from pathlib import Path

import pytest

SAMPLE = (Path(__file__).parent / "fixtures" / "nmap_sample.xml").read_bytes()


def do_import(api, aid, data=SAMPLE, dry_run=True, expected=200):
    r = api.post(
        "/imports/nmap",
        params={"dry_run": str(dry_run).lower()},
        data={"assessment_id": aid},
        files={"file": ("scan.xml", io.BytesIO(data), "text/xml")},
    )
    assert r.status_code == expected, r.text
    return r.json()


def assets(api, aid):
    return api.get("/assets", params={"assessment_id": aid, "page_size": 100}).json()["items"]


def test_dry_run_saves_nothing_and_reports_plan(api, assessment):
    out = do_import(api, assessment["id"])
    assert out["committed"] is False
    c = out["counts"]
    assert (c["hosts_new"], c["hosts_existing"], c["services_new"]) == (2, 0, 4)
    assert c["skipped_hosts"] == 1 and c["skipped_ports"] == 1  # the down host and the closed port
    assert assets(api, assessment["id"]) == []


def test_commit_creates_discovered_assets_and_services(api, assessment):
    out = do_import(api, assessment["id"], dry_run=False)
    assert out["committed"] is True and out["counts"]["hosts_new"] == 2
    items = {a["name"]: a for a in assets(api, assessment["id"])}
    assert set(items) == {"web-01.example.test", "192.0.2.11"}
    web = items["web-01.example.test"]
    assert web["status"] == "discovered" and web["address"] == "192.0.2.10" and web["asset_type"] == "host"
    assert items["192.0.2.11"]["asset_type"] == "ip_address"
    svcs = {(s["port"], s["protocol"]): s for s in api.get(f"/assets/{web['id']}/services").json()}
    assert set(svcs) == {(22, "tcp"), (80, "tcp"), (161, "udp")}
    assert svcs[(22, "tcp")]["name"] == "ssh" and svcs[(22, "tcp")]["version"] == "OpenSSH 8.9p1 (Ubuntu Linux; protocol 2.0)"
    assert svcs[(161, "udp")]["name"] == "snmp" and svcs[(161, "udp")]["version"] is None


def test_reimport_is_idempotent_and_preserves_user_edits(api, assessment):
    aid = assessment["id"]
    do_import(api, aid, dry_run=False)
    web = next(a for a in assets(api, aid) if a["name"] == "web-01.example.test")
    api.ok("PATCH", f"/assets/{web['id']}", json={"status": "in_scope", "description": "Main site"})
    again = do_import(api, aid, dry_run=False)
    c = again["counts"]
    assert (c["hosts_new"], c["hosts_existing"], c["services_new"], c["services_updated"], c["services_unchanged"]) == (0, 2, 0, 0, 4)
    after = next(a for a in assets(api, aid) if a["id"] == web["id"])
    assert after["status"] == "in_scope" and after["description"] == "Main site"
    assert len(assets(api, aid)) == 2


def test_existing_service_is_updated_when_scan_has_new_version(api, assessment):
    aid = assessment["id"]
    do_import(api, aid, dry_run=False)
    newer = SAMPLE.replace(b'version="1.18.0"', b'version="1.24.0"')
    out = do_import(api, aid, data=newer, dry_run=False)
    assert out["counts"]["services_updated"] == 1 and out["counts"]["services_unchanged"] == 3
    web = next(a for a in assets(api, aid) if a["name"] == "web-01.example.test")
    http = next(s for s in api.get(f"/assets/{web['id']}/services").json() if s["port"] == 80)
    assert http["version"] == "nginx 1.24.0"


def test_match_by_address_when_asset_named_differently(api, assessment):
    aid = assessment["id"]
    api.ok("POST", "/assets", json={"assessment_id": aid, "name": "Public website", "address": "192.0.2.10"})
    out = do_import(api, aid, dry_run=False)
    assert out["counts"]["hosts_existing"] == 1 and out["counts"]["hosts_new"] == 1
    assert "Public website" in {a["name"] for a in assets(api, aid)}


def test_no_findings_are_created(api, assessment):
    do_import(api, assessment["id"], dry_run=False)
    assert api.get("/findings", params={"assessment_id": assessment["id"]}).json()["total"] == 0


@pytest.mark.parametrize(
    "payload",
    [
        b"not xml at all",
        b"<?xml version='1.0'?><other/>",
        b"",
        b'<?xml version="1.0"?><!DOCTYPE nmaprun [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><nmaprun>&b;</nmaprun>',
        b'<?xml version="1.0"?><!DOCTYPE nmaprun [<!ENTITY x SYSTEM "file:///etc/passwd">]><nmaprun>&x;</nmaprun>',
    ],
)
def test_bad_or_hostile_xml_is_rejected_cleanly(api, assessment, payload):
    out = do_import(api, assessment["id"], data=payload, dry_run=False, expected=422)
    assert out["error"]["code"] == "invalid_nmap_xml"
    assert "passwd" not in str(out) and assets(api, assessment["id"]) == []


def test_oversized_file_rejected(api, assessment):
    from app.services import nmap_import

    big = b"<nmaprun>" + b" " * (nmap_import.MAX_BYTES + 10) + b"</nmaprun>"
    with pytest.raises(nmap_import.NmapImportError):  # the parser's own cap
        nmap_import.parse_nmap_xml(big)
    # Through the API the parser's cap answers (422); the request body limit sits above it.
    r = api.post("/imports/nmap", data={"assessment_id": assessment["id"]}, files={"file": ("s.xml", io.BytesIO(big), "text/xml")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_nmap_xml"


def test_import_accepts_files_above_the_default_body_limit(api, assessment):
    """Imports are uploads: a 6 MB export must get past the 5 MB limit that applies to JSON bodies."""
    padded = b"<nmaprun>" + b" " * (6 * 1024 * 1024) + b"</nmaprun>"
    r = api.post("/imports/nmap", data={"assessment_id": assessment["id"]}, files={"file": ("s.xml", io.BytesIO(padded), "text/xml")})
    assert r.status_code == 200, r.text
    r = api.post("/imports/scanner", data={"assessment_id": assessment["id"]}, files={"file": ("s.json", io.BytesIO(b" " * (6 * 1024 * 1024)), "application/json")})
    assert r.status_code == 422  # reaches the parser (empty file), not rejected as too large


def test_import_body_has_an_upper_bound(api, assessment):
    huge = b" " * (27 * 1024 * 1024)
    r = api.post("/imports/scanner", data={"assessment_id": assessment["id"]}, files={"file": ("s.json", io.BytesIO(huge), "application/json")})
    assert r.status_code == 413


def test_host_and_port_caps(monkeypatch):
    from app.services import nmap_import

    monkeypatch.setattr(nmap_import, "MAX_HOSTS", 2)
    hosts = b"".join(b'<host><status state="up"/><address addr="198.51.100.%d" addrtype="ipv4"/></host>' % i for i in range(1, 5))
    with pytest.raises(nmap_import.NmapImportError):
        nmap_import.parse_nmap_xml(b"<nmaprun>" + hosts + b"</nmaprun>")
    monkeypatch.setattr(nmap_import, "MAX_HOSTS", 2000)
    monkeypatch.setattr(nmap_import, "MAX_PORTS", 3)
    ports = b"".join(b'<port protocol="tcp" portid="%d"><state state="open"/></port>' % i for i in range(1, 6))
    with pytest.raises(nmap_import.NmapImportError):
        nmap_import.parse_nmap_xml(b'<nmaprun><host><status state="up"/><address addr="198.51.100.1" addrtype="ipv4"/><ports>' + ports + b"</ports></host></nmaprun>")


def test_hostile_strings_are_cleaned_and_truncated(api, assessment):
    xml = (
        b'<nmaprun><host><status state="up"/><address addr="198.51.100.5" addrtype="ipv4"/>'
        b'<hostnames><hostname name="' + b"h" * 400 + b'" type="user"/></hostnames>'
        b'<ports><port protocol="tcp" portid="8080"><state state="open"/>'
        b'<service name="&lt;script&gt;alert(1)&lt;/script&gt;" product="' + b"p" * 300 + b'"/></port>'
        b'<port protocol="tcp" portid="99999"><state state="open"/></port>'
        b'<port protocol="tcp" portid="abc"><state state="open"/></port></ports></host></nmaprun>'
    )
    out = do_import(api, assessment["id"], data=xml, dry_run=False)
    assert out["counts"]["skipped_ports"] == 2
    a = assets(api, assessment["id"])[0]
    assert len(a["name"]) == 255
    svc = api.get(f"/assets/{a['id']}/services").json()[0]
    assert svc["name"] == "<script>alert(1)</script>"  # stored as inert text; the UI escapes it
    assert len(svc["version"]) == 100


def test_duplicate_hostnames_for_different_ips_do_not_collide(api, assessment):
    host = b'<host><status state="up"/><address addr="%s" addrtype="ipv4"/><hostnames><hostname name="same.test" type="user"/></hostnames><ports/></host>'
    xml = b"<nmaprun>" + host % b"203.0.113.1" + host % b"203.0.113.2" + b"</nmaprun>"
    out = do_import(api, assessment["id"], data=xml, dry_run=False)
    assert out["counts"]["hosts_new"] == 2
    assert {a["name"] for a in assets(api, assessment["id"])} == {"same.test", "203.0.113.2"}


def test_authorization_archive_and_auth(api, other, assessment, client):
    aid = assessment["id"]
    files = lambda: {"file": ("scan.xml", io.BytesIO(SAMPLE), "text/xml")}  # noqa: E731
    assert other.post("/imports/nmap", params={"dry_run": "false"}, data={"assessment_id": aid}, files=files()).status_code == 404
    api.ok("POST", f"/assessments/{aid}/archive")
    assert do_import(api, aid, dry_run=False, expected=409)["error"]["code"] == "assessment_archived"
    assert do_import(api, aid, dry_run=True)["committed"] is False  # preview of an archived assessment is read-only and allowed
    anon = client.post("/api/v1/imports/nmap", data={"assessment_id": aid}, files=files())
    assert anon.status_code == 401
