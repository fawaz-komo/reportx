import pytest


def graph(api, aid, **params):
    r = api.get("/graph", params={"assessment_id": aid, **params})
    assert r.status_code == 200, r.text
    return r.json()


def ids(g):
    return {n["id"] for n in g["nodes"]}


def edge_set(g):
    return {(e["source"], e["relation_type"], e["target"]) for e in g["edges"]}


def test_graph_contains_all_node_types_and_expected_edges(api, world):
    g = graph(api, world["aid"])
    assert g["stats"]["nodes_by_type"] == {"assessment": 1, "asset": 1, "service": 1, "finding": 1, "evidence": 1, "note": 1, "remediation": 1}
    a, asset, svc, f, ev, note, rem = (f"{t}:{i}" for t, i in [
        ("assessment", world["aid"]), ("asset", world["asset"]["id"]), ("service", world["service"]["id"]),
        ("finding", world["finding"]["id"]), ("evidence", world["ev"]["id"]), ("note", world["note"]["id"]),
        ("remediation", world["rem"]["id"])])
    expected = {
        (a, "contains", asset), (a, "contains", f), (a, "contains", ev), (a, "contains", note),
        (asset, "exposes", svc), (f, "has_remediation", rem), (f, "affects", asset), (ev, "supports", f), (note, "references", asset),
    }
    assert edge_set(g) == expected
    by = {(e["source"], e["relation_type"], e["target"]): e for e in g["edges"]}
    assert by[(a, "contains", asset)]["structural"] and not by[(a, "contains", asset)]["editable"]
    assert by[(f, "affects", asset)]["editable"] and by[(f, "affects", asset)]["confidence"] == "confirmed"
    assert all(e["source"] in ids(g) and e["target"] in ids(g) for e in g["edges"])  # no dangling edges


def test_graph_requires_assessment_and_is_scoped(api, world):
    assert api.get("/graph").status_code == 422
    other = api.ok("POST", "/assessments", json={"name": "Other"})
    api.ok("POST", "/findings", json={"assessment_id": other["id"], "title": "Only in other"})
    g = graph(api, world["aid"])
    assert all(n["assessment_id"] == world["aid"] for n in g["nodes"])
    assert "Only in other" not in str(g)
    both = graph(api, world["aid"], assessment_id=[world["aid"], other["id"]])
    assert {n["assessment_id"] for n in both["nodes"]} == {world["aid"], other["id"]}
    assert api.get("/graph", params={"assessment_id": "x" * 36}).status_code == 404


def test_graph_filters(api, world):
    aid = world["aid"]
    low = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "Banner leak", "severity": "low"})
    assert {n["type"] for n in graph(api, aid, node_type="finding")["nodes"]} == {"finding"}
    assert graph(api, aid, node_type="finding")["edges"] == []  # edges need both endpoints
    sev = graph(api, aid, severity="low")
    assert [n["ref_id"] for n in sev["nodes"] if n["type"] == "finding"] == [low["id"]]
    assert any(n["type"] == "asset" for n in sev["nodes"])  # severity only filters findings
    assert {e["relation_type"] for e in graph(api, aid, relation_type="affects")["edges"]} == {"affects"}
    assert [n["label"] for n in graph(api, aid, q="banner")["nodes"]] == [f"{low['display_id']} Banner leak"]
    assert api.get("/graph", params={"assessment_id": aid, "node_type": "bogus"}).status_code == 422


def test_confidence_levels_and_filter(api, world):
    aid, f, a = world["aid"], world["finding"]["id"], world["asset"]["id"]
    host = api.ok("POST", "/assets", json={"assessment_id": aid, "name": "10.0.0.5"})
    inferred = api.ok("POST", "/relationships", json={"source_type": "finding", "source_id": f, "target_type": "asset", "target_id": host["id"], "relation_type": "affects", "confidence": "inferred", "description": "same stack"})
    api.ok("POST", "/relationships", json={"source_type": "asset", "source_id": a, "target_type": "asset", "target_id": host["id"], "relation_type": "leads_to", "confidence": "unverified"})
    g = graph(api, aid)
    levels = {e["relation_type"] + ":" + e["confidence"] for e in g["edges"] if not e["structural"]}
    assert {"affects:confirmed", "affects:inferred", "leads_to:unverified"} <= levels
    assert {e["confidence"] for e in graph(api, aid, confidence="inferred")["edges"]} == {"inferred"}
    assert api.patch(f"/relationships/{inferred['id']}", json={"confidence": "confirmed"}).json()["confidence"] == "confirmed"
    assert api.get(f"/findings/{f}").json()["affected_assets"][0]["confidence"] in ("confirmed", "inferred")


def test_relationship_validation(api, world):
    f, a, ev, note, svc = world["finding"]["id"], world["asset"]["id"], world["ev"]["id"], world["note"]["id"], world["service"]["id"]
    def make(st, si, tt, ti, rt, **kw):
        return api.post("/relationships", json={"source_type": st, "source_id": si, "target_type": tt, "target_id": ti, "relation_type": rt, **kw})
    assert make("finding", f, "asset", a, "affects").status_code == 409  # duplicate of the one created with the finding
    assert make("asset", a, "finding", f, "affects").status_code == 422  # wrong direction
    assert make("note", note, "evidence", ev, "supports").status_code == 422
    assert make("finding", f, "finding", f, "related_to").status_code == 422  # self loop
    assert make("asset", a, "service", svc, "exposes").status_code == 422  # structural, not user-creatable
    assert make("assessment", world["aid"], "asset", a, "contains").status_code == 422
    assert make("finding", f, "asset", "00000000-0000-0000-0000-000000000000", "affects").status_code == 404
    assert make("finding", f, "asset", a, "affects", confidence="maybe").status_code == 422
    f2 = api.ok("POST", "/findings", json={"assessment_id": world["aid"], "title": "F2"})
    assert make("finding", f, "finding", f2["id"], "related_to").status_code == 201
    assert make("finding", f2["id"], "finding", f, "related_to").status_code == 409  # symmetric duplicate
    assert make("finding", f, "finding", f2["id"], "leads_to").status_code == 201  # different type is fine


def test_relationship_crud_and_listing(api, world):
    f, a = world["finding"]["id"], world["asset"]["id"]
    host = api.ok("POST", "/assets", json={"assessment_id": world["aid"], "name": "h2"})
    e = api.ok("POST", "/relationships", json={"source_type": "finding", "source_id": f, "target_type": "asset", "target_id": host["id"], "relation_type": "affects"})
    assert e["source"]["label"] == "SQL injection" and e["target"]["label"] == "h2"
    assert api.get("/relationships", params={"assessment_id": world["aid"]}).json()["total"] >= 2
    assert api.get("/relationships", params={"node_type": "asset", "node_id": host["id"]}).json()["total"] == 1
    assert api.patch(f"/relationships/{e['id']}", json={"relation_type": "supports"}).status_code == 422
    assert api.patch(f"/relationships/{e['id']}", json={"description": "note"}).json()["description"] == "note"
    assert api.delete(f"/relationships/{e['id']}").status_code == 204
    assert api.get(f"/relationships/{e['id']}").status_code == 404
    types = api.get("/relationships/types").json()
    assert {t["relation_type"] for t in types} == {"affects", "supports", "references", "captured_from", "related_to", "leads_to"}


@pytest.mark.parametrize("victim,kind", [("asset", "asset"), ("finding", "finding"), ("ev", "evidence"), ("note", "note"), ("service", "service"), ("rem", "remediation")])
def test_deleting_a_record_leaves_no_orphan_edges(api, app, world, victim, kind):
    from app.models import GraphEdge
    vid = world[victim]["id"]
    api.ok("DELETE", {"asset": "/assets", "finding": "/findings", "ev": "/evidence", "note": "/notes", "service": "/services", "rem": "/remediations"}[victim] + f"/{vid}")
    g = graph(api, world["aid"])
    nodes = ids(g)
    assert f"{kind}:{vid}" not in nodes
    assert all(e["source"] in nodes and e["target"] in nodes for e in g["edges"])
    with app.state.sessionmaker() as db:
        assert db.query(GraphEdge).filter((GraphEdge.source_id == vid) | (GraphEdge.target_id == vid)).count() == 0


def test_cascade_chains(api, app, world):
    """Asset -> services and finding -> remediations cascade, and edges of the children vanish too."""
    from app.models import GraphEdge, Service
    f2 = api.ok("POST", "/findings", json={"assessment_id": world["aid"], "title": "touches service", "affected_service_ids": [world["service"]["id"]]})
    api.ok("DELETE", f"/assets/{world['asset']['id']}")
    with app.state.sessionmaker() as db:
        assert db.query(Service).count() == 0
        assert db.query(GraphEdge).filter(GraphEdge.target_id == world["service"]["id"]).count() == 0
    g = graph(api, world["aid"])
    assert all(e["source"] in ids(g) and e["target"] in ids(g) for e in g["edges"])
    api.ok("DELETE", f"/findings/{world['finding']['id']}")
    assert api.get(f"/remediations/{world['rem']['id']}").status_code == 404


def test_deleting_assessment_removes_everything(api, app, world):
    from app.models import Asset, Evidence, Finding, GraphEdge, Note, Remediation, Report, Service
    api.ok("POST", "/reports", json={"assessment_id": world["aid"], "title": "R"})
    api.ok("DELETE", f"/assessments/{world['aid']}")
    with app.state.sessionmaker() as db:
        for model in (Asset, Service, Finding, Remediation, Evidence, Note, GraphEdge, Report):
            assert db.query(model).count() == 0, model.__name__


def test_node_detail_endpoint(api, world):
    d = api.get(f"/graph/nodes/finding/{world['finding']['id']}").json()
    assert d["node"]["type"] == "finding" and d["properties"]["cwe"] == "CWE-89"
    assert {n["type"] for n in d["neighbors"]} == {"assessment", "asset", "evidence", "remediation"}
    assert all(world["finding"]["id"] in (e["source"].split(":")[1], e["target"].split(":")[1]) for e in d["edges"])
    assert api.get(f"/graph/nodes/asset/{world['finding']['id']}").status_code == 404  # wrong type for the id


def test_graph_truncation_and_disconnected_nodes(api, assessment):
    aid = assessment["id"]
    for i in range(12):
        api.ok("POST", "/assets", json={"assessment_id": aid, "name": f"orphan-{i}"})
    g = graph(api, aid)
    assert g["stats"]["nodes"] == 13  # disconnected assets still appear (contained by the assessment)
    small = graph(api, aid, limit=5)
    assert small["stats"]["truncated"] and small["stats"]["nodes"] == 5
    assert all(e["source"] in ids(small) and e["target"] in ids(small) for e in small["edges"])
    empty = api.ok("POST", "/assessments", json={"name": "Empty"})
    eg = graph(api, empty["id"])
    assert eg["stats"]["nodes"] == 1 and eg["edges"] == []


def test_updating_records_changes_graph(api, world):
    api.ok("PATCH", f"/findings/{world['finding']['id']}", json={"severity": "critical", "title": "Renamed"})
    node = next(n for n in graph(api, world["aid"])["nodes"] if n["type"] == "finding")
    assert node["severity"] == "critical" and "Renamed" in node["label"]
