import io

import pytest


def make_report(api, world, **kw):
    return api.ok("POST", "/reports", json={"assessment_id": world["aid"], "title": "Acme report", **kw})


def export(api, rid, fmt="markdown"):
    r = api.get(f"/reports/{rid}/export", params={"format": fmt})
    assert r.status_code == 200, r.text
    return r


def test_default_selection_and_preview(api, world):
    rep = make_report(api, world, author="R. Tester", executive_summary="Overall **good**.")
    assert rep["finding_ids"] == [world["finding"]["id"]] and rep["asset_ids"] == [world["asset"]["id"]]
    assert rep["evidence_ids"] == [world["ev"]["id"]] and rep["remediation_ids"] == [world["rem"]["id"]]
    p = api.get(f"/reports/{rep['id']}/preview").json()
    assert p["stats"] == {"findings": 1, "assets": 1, "evidence": 1, "remediations": 1}
    for section in ("Executive summary", "Scope", "Methodology", "Risk summary", "Findings", "Remediation summary", "Evidence index"):
        assert section in p["markdown"], section
    assert "SQL injection" in p["html"] and "Use parameterized queries" in p["html"] and "sqlmap.txt" in p["html"]
    assert "<strong>good</strong>" in p["html"] and "R. Tester" in p["markdown"]


def test_exports_have_correct_types_and_use_latest_data(api, world):
    rep = make_report(api, world)
    md = export(api, rep["id"])
    assert md.headers["content-type"].startswith("text/markdown") and ".md" in md.headers["content-disposition"]
    html = export(api, rep["id"], "html")
    assert html.headers["content-type"].startswith("text/html") and html.text.startswith("<!doctype html>")
    assert "SQL injection" in md.text
    api.ok("PATCH", f"/findings/{world['finding']['id']}", json={"title": "Blind SQL injection (updated)", "severity": "critical"})
    api.ok("PATCH", f"/assessments/{world['aid']}", json={"scope": "Updated scope text"})
    again = export(api, rep["id"])
    assert "Blind SQL injection (updated)" in again.text and "Updated scope text" in again.text and "Critical" in again.text
    assert api.get(f"/reports/{rep['id']}/export", params={"format": "docx"}).status_code == 422


def test_report_contains_only_selected_and_own_assessment_data(api, world):
    other = api.ok("POST", "/assessments", json={"name": "Other client", "client": "Globex", "scope": "globex secret scope"})
    api.ok("POST", "/findings", json={"assessment_id": other["id"], "title": "GLOBEX-ONLY-FINDING"})
    api.ok("POST", "/assets", json={"assessment_id": other["id"], "name": "globex.internal"})
    extra = api.ok("POST", "/findings", json={"assessment_id": world["aid"], "title": "NOT-SELECTED-FINDING"})
    rep = make_report(api, world, finding_ids=[world["finding"]["id"]])
    text = export(api, rep["id"]).text + export(api, rep["id"], "html").text
    for forbidden in ("GLOBEX-ONLY-FINDING", "globex.internal", "globex secret scope", "NOT-SELECTED-FINDING", "Globex"):
        assert forbidden not in text, forbidden
    assert "SQL injection" in text
    api.ok("PATCH", f"/reports/{rep['id']}", json={"finding_ids": [world["finding"]["id"], extra["id"]]})
    assert "NOT-SELECTED-FINDING" in export(api, rep["id"]).text


def test_selection_controls_content(api, world):
    rep = make_report(api, world, finding_ids=[], asset_ids=[], evidence_ids=[], remediation_ids=[])
    text = export(api, rep["id"]).text
    assert "No findings were selected" in text and "SQL injection" not in text and "Assets covered by this report" not in text
    assert "No evidence items were selected" in text and "No remediation recommendations were selected" in text
    api.ok("PATCH", f"/reports/{rep['id']}", json={"remediation_ids": [world["rem"]["id"]], "finding_ids": [world["finding"]["id"]], "asset_ids": [world["asset"]["id"]]})
    assert "Assets covered by this report" in export(api, rep["id"]).text
    assert "Use parameterized queries" in export(api, rep["id"]).text


def test_deleting_selected_records_updates_reports(api, world):
    rep = make_report(api, world)
    api.ok("DELETE", f"/evidence/{world['ev']['id']}")
    api.ok("DELETE", f"/remediations/{world['rem']['id']}")
    after = api.get(f"/reports/{rep['id']}").json()
    assert after["evidence_ids"] == [] and after["remediation_ids"] == [] and after["finding_ids"] == [world["finding"]["id"]]
    api.ok("DELETE", f"/findings/{world['finding']['id']}")
    assert api.get(f"/reports/{rep['id']}").json()["finding_ids"] == []
    assert "No findings were selected" in export(api, rep["id"]).text


@pytest.mark.parametrize("template", ["standard", "technical", "retest"])
def test_templates(api, world, template):
    api.ok("PATCH", f"/findings/{world['finding']['id']}", json={"reproduction_steps": "1. send `' OR 1=1--`"})
    rep = make_report(api, world, template=template)
    text = export(api, rep["id"]).text
    assert (template == "technical") == ("Reproduction steps" in text)
    assert (template == "retest") == ("Retest status" in text)
    assert (template != "technical") == ("Appendix" not in text)


def test_html_is_escaped_and_scripts_never_render(api, world):
    payload = '<script>alert(1)</script><img src=x onerror=alert(2)>'
    api.ok("PATCH", f"/findings/{world['finding']['id']}", json={"title": payload, "description": f"{payload}\n\n[click](javascript:alert(3))\n\n![i](http://evil/x.png)\n\n<iframe src=//evil></iframe>", "impact": "<b>bold?</b> and `<script>` in code"})
    api.ok("PATCH", f"/assessments/{world['aid']}", json={"name": payload, "client": payload, "scope": payload})
    rep = make_report(api, world, title=payload, author=payload, executive_summary=payload, methodology=payload)
    html = export(api, rep["id"], "html").text
    md = export(api, rep["id"]).text
    from html.parser import HTMLParser

    class Audit(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags, self.attrs = [], []

        def handle_starttag(self, tag, attrs):
            self.tags.append(tag)
            self.attrs += [(tag, k, v) for k, v in attrs]

    parsed = Audit()
    parsed.feed(html)
    # The only elements that may exist are the ones the renderer itself emits.
    assert not {"script", "img", "iframe", "object", "embed", "form", "input", "svg", "b", "u"} & set(parsed.tags), parsed.tags
    assert not [a for a in parsed.attrs if a[1].startswith("on")], parsed.attrs
    assert not [a for a in parsed.attrs if a[1] in ("href", "src") and str(a[2]).lower().strip().startswith(("javascript:", "data:", "vbscript:"))]
    assert not [a for a in parsed.attrs if a[1] == "src"]  # nothing is ever auto-loaded
    for tag, key, value in parsed.attrs:
        if tag == "a" and key == "rel":
            assert "noopener" in value and "noreferrer" in value
    assert any(t == "a" and k == "rel" for t, k, _ in parsed.attrs)  # the author's link was rendered with rel set
    assert "&lt;script&gt;" in html and "Content-Security-Policy" in html
    import re
    outside_code = re.sub(r"`[^`\n]*`", "", md)  # inline code is intentionally preserved verbatim
    assert "<script" not in outside_code and "<iframe" not in outside_code and "<img" not in outside_code and "<b>" not in outside_code
    assert "`<script>`" in md  # inline code is preserved verbatim
    ct = api.get(f"/reports/{rep['id']}/export", params={"format": "html"}).headers
    assert "sandbox" in ct["content-security-policy"]


def test_markdown_code_fences_kept_intact(api, world):
    api.ok("PATCH", f"/findings/{world['finding']['id']}", json={"description": "```\n<script>x</script>\n```\nafter <u>x</u>"})
    md = export(api, make_report(api, world)["id"]).text
    assert "```\n<script>x</script>\n```" in md and "&lt;u>x" in md


def test_table_cells_cannot_break_markdown_tables(api, world):
    api.ok("PATCH", f"/findings/{world['finding']['id']}", json={"title": "a | b\nc"})
    md = export(api, make_report(api, world)["id"]).text
    row = next(l for l in md.splitlines() if l.startswith("| F-001"))
    assert row.count(" | ") + row.count("\\|") >= 4 and "a \\| b c" in row


def test_report_crud_and_validation(api, world):
    rep = make_report(api, world)
    assert api.post("/reports", json={"assessment_id": world["aid"], "title": ""}).status_code == 422
    assert api.post("/reports", json={"assessment_id": world["aid"], "title": "x", "template": "fancy"}).status_code == 422
    assert api.patch(f"/reports/{rep['id']}", json={"title": "Renamed", "status": "final"}).json()["status"] == "final"
    assert api.get("/reports", params={"assessment_id": world["aid"], "q": "renamed"}).json()["total"] == 1
    assert api.delete(f"/reports/{rep['id']}").status_code == 204
    assert api.get(f"/reports/{rep['id']}/preview").status_code == 404


def test_default_author_comes_from_preferences(api, world):
    api.ok("PATCH", "/auth/me", json={"preferences": {"page_size": 25, "report_author": "Pref Author"}})
    assert make_report(api, world)["author"] == "Pref Author"
    assert make_report(api, world, author="Explicit")["author"] == "Explicit"
