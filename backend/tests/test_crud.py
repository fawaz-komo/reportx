import pytest


def test_assessment_crud_and_validation(api):
    a = api.ok("POST", "/assessments", json={"name": "  Pentest  ", "start_date": "2026-10-01", "end_date": "2026-10-10", "status": "active"})
    assert a["name"] == "Pentest" and a["counts"]["findings"] == 0
    assert api.post("/assessments", json={"name": ""}).status_code == 422
    assert api.post("/assessments", json={"name": "x", "start_date": "2026-10-10", "end_date": "2026-10-01"}).status_code == 422
    assert api.post("/assessments", json={"name": "x", "status": "bogus"}).status_code == 422
    assert api.post("/assessments", json={"name": "x", "owner_id": "someone"}).status_code == 422  # mass assignment rejected
    r = api.patch(f"/assessments/{a['id']}", json={"end_date": "2026-09-01"})
    assert r.status_code == 422
    assert api.patch(f"/assessments/{a['id']}", json={"scope": "10.0.0.0/24", "status": "review"}).json()["status"] == "review"
    assert api.delete(f"/assessments/{a['id']}").status_code == 204
    assert api.get(f"/assessments/{a['id']}").status_code == 404


def test_assessment_listing_filters_and_pagination(api):
    for i in range(7):
        api.ok("POST", "/assessments", json={"name": f"Assessment {i}", "client": "Acme" if i % 2 else "Globex"})
    page = api.get("/assessments", params={"page_size": 3, "page": 3, "sort": "name", "order": "asc"}).json()
    assert page["total"] == 7 and page["pages"] == 3 and [i["name"] for i in page["items"]] == ["Assessment 6"]
    assert api.get("/assessments", params={"q": "globex"}).json()["total"] == 4
    assert api.get("/assessments", params={"sort": "password"}).status_code == 422
    assert api.get("/assessments", params={"page_size": 5000}).status_code == 422
    assert api.get("/assessments", params={"page": 0}).status_code == 422


def test_like_wildcards_are_escaped(api, assessment):
    api.ok("POST", "/findings", json={"assessment_id": assessment["id"], "title": "100% coverage gap"})
    api.ok("POST", "/findings", json={"assessment_id": assessment["id"], "title": "Other"})
    assert api.get("/findings", params={"q": "%"}).json()["total"] == 1
    assert api.get("/findings", params={"q": "_"}).json()["total"] == 0


def test_archive_hides_from_default_list(api, assessment):
    api.ok("POST", f"/assessments/{assessment['id']}/archive")
    assert api.get("/assessments").json()["total"] == 0
    assert api.get("/assessments", params={"archived": "only"}).json()["total"] == 1
    assert api.get("/assessments", params={"archived": "include"}).json()["total"] == 1


def test_assets_and_services(api, assessment):
    aid = assessment["id"]
    asset = api.ok("POST", "/assets", json={"assessment_id": aid, "name": "10.10.20.14", "asset_type": "ip_address"})
    assert api.post("/assets", json={"assessment_id": aid, "name": "10.10.20.14"}).status_code == 409
    assert api.post("/assets", json={"assessment_id": aid, "name": "10.10.20.14".upper()}).status_code == 409
    s = api.ok("POST", f"/assets/{asset['id']}/services", json={"port": 22, "protocol": "tcp", "name": "ssh", "version": "OpenSSH 9.6"})
    assert api.post(f"/assets/{asset['id']}/services", json={"port": 22, "protocol": "tcp", "name": "dup"}).status_code == 409
    api.ok("POST", f"/assets/{asset['id']}/services", json={"port": 22, "protocol": "udp", "name": "other"})
    for bad in (0, 65536, -1):
        assert api.post(f"/assets/{asset['id']}/services", json={"port": bad, "name": "x"}).status_code == 422
    assert api.post(f"/assets/{asset['id']}/services", json={"port": 80, "protocol": "icmp", "name": "x"}).status_code == 422
    detail = api.get(f"/assets/{asset['id']}").json()
    assert detail["service_count"] == 2 and len(detail["services"]) == 2
    assert api.patch(f"/services/{s['id']}", json={"port": 2222}).json()["port"] == 2222
    assert api.delete(f"/services/{s['id']}").status_code == 204
    assert api.get(f"/assets/{asset['id']}").json()["service_count"] == 1
    assert api.get("/assets", params={"assessment_id": aid, "q": "10.10"}).json()["total"] == 1


def test_finding_crud_numbering_and_filters(api, assessment):
    aid = assessment["id"]
    f1 = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "A", "severity": "critical"})
    f2 = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "B", "severity": "low", "status": "confirmed"})
    assert (f1["display_id"], f2["display_id"]) == ("F-001", "F-002")
    api.ok("DELETE", f"/findings/{f2['id']}")
    f3 = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "C"})
    assert f3["display_id"] == "F-002"  # numbering is max+1 within the assessment
    sev = api.get("/findings", params={"assessment_id": aid, "sort": "severity", "order": "asc"}).json()["items"]
    assert [x["severity"] for x in sev] == ["critical", "medium"]
    assert api.get("/findings", params={"severity": "critical"}).json()["total"] == 1
    assert api.get("/findings", params={"q": "F-001"}).json()["items"][0]["id"] == f1["id"]
    assert api.get("/findings", params={"severity": "extreme"}).status_code == 422
    assert api.patch(f"/findings/{f1['id']}", json={"status": "confirmed", "severity": "high"}).json()["status"] == "confirmed"
    assert api.patch(f"/findings/{f1['id']}", json={"title": None}).status_code == 422


def test_finding_numbers_are_per_assessment(api):
    a = api.ok("POST", "/assessments", json={"name": "A"})
    b = api.ok("POST", "/assessments", json={"name": "B"})
    assert api.ok("POST", "/findings", json={"assessment_id": a["id"], "title": "x"})["display_id"] == "F-001"
    assert api.ok("POST", "/findings", json={"assessment_id": b["id"], "title": "x"})["display_id"] == "F-001"


@pytest.mark.parametrize("field,value", [("cwe", "89"), ("cwe", "CWE-"), ("cvss_vector", "AV:N/AC:L"), ("cvss_score", 10.5), ("cvss_score", -1), ("severity", "urgent"), ("likelihood", "certain")])
def test_finding_validation(api, assessment, field, value):
    r = api.post("/findings", json={"assessment_id": assessment["id"], "title": "x", field: value})
    assert r.status_code == 422, r.text


def test_cvss_vector_and_score_consistency(api, assessment):
    aid = assessment["id"]
    vector = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
    f = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "x", "cvss_vector": vector})
    assert f["cvss_score"] == 9.8  # computed from the vector
    assert api.post("/findings", json={"assessment_id": aid, "title": "y", "cvss_vector": vector, "cvss_score": 5.0}).status_code == 422
    ok = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "z", "cvss_vector": vector, "cvss_score": 9.8})
    assert ok["cvss_score"] == 9.8
    manual = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "m", "cvss_score": 4.3})
    assert manual["cvss_score"] == 4.3 and manual["cvss_vector"] is None
    scope_changed = "CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N"
    assert api.ok("POST", "/findings", json={"assessment_id": aid, "title": "s", "cvss_vector": scope_changed})["cvss_score"] == 6.1


def test_finding_affected_links_roundtrip(api, world):
    aid, fid = world["aid"], world["finding"]["id"]
    asset2 = api.ok("POST", "/assets", json={"assessment_id": aid, "name": "api.acme.test"})
    detail = api.patch(f"/findings/{fid}", json={"affected_asset_ids": [world["asset"]["id"], asset2["id"]], "affected_service_ids": [world["service"]["id"]]}).json()
    assert {n["label"] for n in detail["affected"]} == {"portal.acme.test", "api.acme.test", "https :443/tcp"}
    got = api.get(f"/findings/{fid}").json()
    assert len(got["affected_assets"]) == 2 and len(got["affected_services"]) == 1 and len(got["evidence"]) == 1
    api.ok("PATCH", f"/findings/{fid}", json={"affected_asset_ids": []})
    assert len(api.get(f"/findings/{fid}").json()["affected_assets"]) == 0
    assert len(api.get(f"/findings/{fid}").json()["affected_services"]) == 1  # untouched
    assert api.get("/findings", params={"asset_id": world["asset"]["id"]}).json()["total"] == 1  # via its service


def test_remediation_crud(api, world):
    fid = world["finding"]["id"]
    r = api.ok("POST", "/remediations", json={"finding_id": fid, "title": "Patch", "priority": "immediate"})
    assert api.patch(f"/remediations/{r['id']}", json={"status": "verified"}).json()["status"] == "verified"
    assert api.get("/remediations", params={"finding_id": fid}).json()["total"] == 2
    assert api.delete(f"/remediations/{r['id']}").status_code == 204
    assert api.get(f"/findings/{fid}").json()["remediation_count"] == 1


def test_notes_history_and_references(api, world):
    nid = world["note"]["id"]
    assert api.get(f"/notes/{nid}").json()["references"][0]["label"] == "portal.acme.test"
    api.ok("PATCH", f"/notes/{nid}", json={"content": "second version"})
    api.ok("PATCH", f"/notes/{nid}", json={"content": "second version"})  # no-op: no new revision
    api.ok("PATCH", f"/notes/{nid}", json={"content": "third", "references": [{"type": "finding", "id": world["finding"]["id"]}]})
    hist = api.get(f"/notes/{nid}/history").json()
    assert [h["revision"] for h in hist] == [2, 1] and hist[1]["content"] == "notes"
    note = api.get(f"/notes/{nid}").json()
    assert note["revision_count"] == 2 and [r["type"] for r in note["references"]] == ["finding"]
    assert api.get("/notes", params={"references_type": "finding", "references_id": world["finding"]["id"]}).json()["total"] == 1
    assert api.get("/notes", params={"references_type": "finding"}).status_code == 422
    assert api.get("/notes", params={"q": "third"}).json()["total"] == 1
    assert api.post("/notes", json={"assessment_id": world["aid"], "title": "x", "references": [{"type": "assessment", "id": world["aid"]}]}).status_code == 422


def test_response_errors_have_one_shape(api):
    for r in (api.get("/assessments/not-a-real-id"), api.post("/assessments", json={}), api.get("/nope"), api.request("PUT", "/assessments")):
        err = r.json()["error"]
        assert set(err) == {"code", "message", "details", "request_id"} and err["request_id"]


def test_dashboard_reflects_data(api, world):
    d = api.get("/dashboard").json()
    t = d["totals"]
    assert (t["assessments"], t["assets"], t["services"], t["findings"], t["evidence"], t["notes"]) == (1, 1, 1, 1, 1, 1)
    assert d["findings_by_severity"]["high"] == 1 and sum(d["findings_by_severity"].values()) == 1
    assert d["recent_activity"] and d["assessment_progress"][0]["progress_pct"] == 100
    api.ok("POST", "/findings", json={"assessment_id": world["aid"], "title": "Draft one", "severity": "low"})
    d = api.get("/dashboard", params={"assessment_id": world["aid"]}).json()
    assert d["totals"]["findings"] == 2 and d["assessment_progress"][0]["progress_pct"] == 50
    assert any(t["kind"] == "review_finding" for t in d["outstanding_tasks"])
    empty = api.ok("POST", "/assessments", json={"name": "Empty"})
    assert api.get("/dashboard", params={"assessment_id": empty["id"]}).json()["totals"]["findings"] == 0
