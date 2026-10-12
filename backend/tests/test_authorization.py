"""Insecure-direct-object-reference and cross-tenant tests: user B must never see or change user A's data."""

import io

import pytest


def test_other_user_cannot_see_assessment_lists(api, other, assessment):
    assert other.get("/assessments").json()["total"] == 0
    assert other.get(f"/assessments/{assessment['id']}").status_code == 404
    assert other.patch(f"/assessments/{assessment['id']}", json={"name": "pwned"}).status_code == 404
    assert other.delete(f"/assessments/{assessment['id']}").status_code == 404
    assert other.post(f"/assessments/{assessment['id']}/archive").status_code == 404
    assert api.get(f"/assessments/{assessment['id']}").json()["name"] == "Acme external"


@pytest.mark.parametrize(
    "path",
    [
        "/assets/{asset}", "/findings/{finding}", "/remediations/{rem}", "/evidence/{ev}", "/evidence/{ev}/content",
        "/notes/{note}", "/notes/{note}/history", "/services/{service}", "/assets/{asset}/services",
    ],
)
def test_other_user_cannot_read_records(api, other, world, path):
    url = path.format(**{k: world[k]["id"] if isinstance(world[k], dict) else world[k] for k in world})
    assert api.get(url).status_code == 200
    assert other.get(url).status_code == 404


def test_other_user_cannot_modify_or_delete_records(api, other, world):
    f, a, ev, n = world["finding"]["id"], world["asset"]["id"], world["ev"]["id"], world["note"]["id"]
    assert other.patch(f"/findings/{f}", json={"title": "x"}).status_code == 404
    assert other.delete(f"/findings/{f}").status_code == 404
    assert other.patch(f"/assets/{a}", json={"name": "x"}).status_code == 404
    assert other.post(f"/assets/{a}/services", json={"port": 22, "name": "ssh"}).status_code == 404
    assert other.delete(f"/evidence/{ev}").status_code == 404
    assert other.patch(f"/notes/{n}", json={"title": "x"}).status_code == 404
    assert other.post("/remediations", json={"finding_id": f, "title": "x"}).status_code == 404
    assert api.get(f"/findings/{f}").json()["title"] == "SQL injection"


def test_other_user_cannot_create_in_foreign_assessment(other, world):
    aid = world["aid"]
    assert other.post("/assets", json={"assessment_id": aid, "name": "x"}).status_code == 404
    assert other.post("/findings", json={"assessment_id": aid, "title": "x"}).status_code == 404
    assert other.post("/notes", json={"assessment_id": aid, "title": "x"}).status_code == 404
    assert other.post("/reports", json={"assessment_id": aid, "title": "x"}).status_code == 404
    r = other.post("/evidence", data={"assessment_id": aid}, files={"file": ("a.txt", io.BytesIO(b"hi"), "text/plain")})
    assert r.status_code == 404


def test_listing_with_foreign_assessment_id_is_404_not_empty(other, world):
    for path in ("/findings", "/assets", "/evidence", "/notes", "/reports", "/relationships", "/services", "/remediations"):
        assert other.get(path, params={"assessment_id": world["aid"]}).status_code == 404, path
    assert other.get("/graph", params={"assessment_id": world["aid"]}).status_code == 404
    assert other.get("/dashboard", params={"assessment_id": world["aid"]}).status_code == 404


def test_lists_never_include_other_users_rows(api, other, world):
    for path in ("/findings", "/assets", "/evidence", "/notes", "/services", "/remediations", "/relationships"):
        assert other.get(path).json()["total"] == 0, path
    dash = other.get("/dashboard").json()
    assert dash["totals"]["findings"] == 0 and dash["totals"]["assets"] == 0


def test_cannot_link_across_assessments(api, world):
    other_assessment = api.ok("POST", "/assessments", json={"name": "Second"})
    foreign_asset = api.ok("POST", "/assets", json={"assessment_id": other_assessment["id"], "name": "other.test"})
    r = api.post("/relationships", json={"source_type": "finding", "source_id": world["finding"]["id"],
                                         "target_type": "asset", "target_id": foreign_asset["id"], "relation_type": "affects"})
    assert r.status_code == 422
    r = api.post("/findings", json={"assessment_id": world["aid"], "title": "x", "affected_asset_ids": [foreign_asset["id"]]})
    assert r.status_code == 422


def test_cannot_link_to_another_users_record(api, other, world):
    theirs = other.ok("POST", "/assessments", json={"name": "Theirs"})
    their_asset = other.ok("POST", "/assets", json={"assessment_id": theirs["id"], "name": "secret.test"})
    r = api.post("/relationships", json={"source_type": "finding", "source_id": world["finding"]["id"],
                                         "target_type": "asset", "target_id": their_asset["id"], "relation_type": "affects"})
    assert r.status_code == 404  # indistinguishable from "does not exist"


def test_report_cannot_select_records_from_other_assessment(api, world):
    second = api.ok("POST", "/assessments", json={"name": "Second"})
    foreign = api.ok("POST", "/findings", json={"assessment_id": second["id"], "title": "Foreign finding"})
    r = api.post("/reports", json={"assessment_id": world["aid"], "title": "R", "finding_ids": [foreign["id"]]})
    assert r.status_code == 422


def test_other_user_cannot_export_report(api, other, world):
    rep = api.ok("POST", "/reports", json={"assessment_id": world["aid"], "title": "R"})
    assert other.get(f"/reports/{rep['id']}/preview").status_code == 404
    assert other.get(f"/reports/{rep['id']}/export").status_code == 404
    assert other.delete(f"/reports/{rep['id']}").status_code == 404


def test_graph_node_endpoint_is_scoped(api, other, world):
    assert api.get(f"/graph/nodes/finding/{world['finding']['id']}").status_code == 200
    assert other.get(f"/graph/nodes/finding/{world['finding']['id']}").status_code == 404
    assert other.get(f"/graph/nodes/assessment/{world['aid']}").status_code == 404


def test_archived_assessment_is_read_only(api, world):
    api.ok("POST", f"/assessments/{world['aid']}/archive")
    assert api.get(f"/findings/{world['finding']['id']}").status_code == 200  # still readable
    for r in (
        api.patch(f"/findings/{world['finding']['id']}", json={"title": "x"}),
        api.post("/assets", json={"assessment_id": world["aid"], "name": "new"}),
        api.delete(f"/notes/{world['note']['id']}"),
        api.patch(f"/assessments/{world['aid']}", json={"name": "x"}),
    ):
        assert r.status_code == 409 and r.json()["error"]["code"] == "assessment_archived"
    api.ok("POST", f"/assessments/{world['aid']}/unarchive")
    assert api.patch(f"/findings/{world['finding']['id']}", json={"title": "ok"}).status_code == 200
