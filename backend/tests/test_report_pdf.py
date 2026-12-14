import io

from pypdf import PdfReader

from app.services import report_pdf


def make_report(api, world, **kw):
    return api.ok("POST", "/reports", json={"assessment_id": world["aid"], "title": "Acme report", **kw})


def pdf_text(content: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


def export_pdf(api, rid):
    r = api.get(f"/reports/{rid}/export", params={"format": "pdf"})
    assert r.status_code == 200, r.text
    return r


def test_pdf_export_is_a_real_pdf_with_report_content(api, world):
    rep = make_report(api, world, author="R. Tester", executive_summary="Overall **good** result.\n\n- first point\n- second point")
    r = export_pdf(api, rep["id"])
    assert r.headers["content-type"] == "application/pdf"
    assert ".pdf" in r.headers["content-disposition"] and "attachment" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "private, no-store"
    assert r.content.startswith(b"%PDF-")
    text = pdf_text(r.content)
    for expected in ("Acme report", "Executive summary", "SQL injection", "Use parameterized queries", "sqlmap.txt", "good", "first point"):
        assert expected in text, expected


def test_pdf_has_no_scripts_or_attachments(api, world):
    rep = make_report(api, world)
    raw = export_pdf(api, rep["id"]).content
    for marker in (b"/JavaScript", b"/JS", b"/OpenAction", b"/EmbeddedFile", b"/Launch"):
        assert marker not in raw, marker


def test_pdf_only_contains_selected_and_own_data(api, world):
    other = api.ok("POST", "/assessments", json={"name": "Other client", "client": "Globex"})
    api.ok("POST", "/findings", json={"assessment_id": other["id"], "title": "GLOBEX-ONLY-FINDING"})
    api.ok("POST", "/findings", json={"assessment_id": world["aid"], "title": "NOT-SELECTED-FINDING"})
    rep = make_report(api, world, finding_ids=[world["finding"]["id"]])
    text = pdf_text(export_pdf(api, rep["id"]).content)
    assert "SQL injection" in text
    for forbidden in ("GLOBEX-ONLY-FINDING", "NOT-SELECTED-FINDING", "Globex"):
        assert forbidden not in text


def test_pdf_requires_ownership(api, other, world):
    rep = make_report(api, world)
    assert other.get(f"/reports/{rep['id']}/export", params={"format": "pdf"}).status_code == 404


def test_pdf_reflects_latest_data(api, world):
    rep = make_report(api, world)
    api.ok("PATCH", f"/findings/{world['finding']['id']}", json={"title": "Renamed finding XYZ"})
    assert "Renamed finding XYZ" in pdf_text(export_pdf(api, rep["id"]).content)


def test_markup_in_user_content_is_not_interpreted():
    hostile = '<img src="file:///etc/passwd"/> <a href="javascript:alert(1)">x</a> <font size="99">big</font> & <b>'
    blocks = [
        ("title", hostile),
        ("md", f"Text {hostile}\n\n[click](javascript:alert(1)) and [ok](https://example.org)\n\n```\n{hostile}\n```"),
        ("kv", [(hostile, hostile)]),
        ("table", [hostile], [[hostile]]),
    ]
    raw = report_pdf.to_pdf(blocks, hostile, hostile)
    text = pdf_text(raw)
    assert raw.startswith(b"%PDF-")
    # Hostile markup is shown as literal text (so it was escaped), not interpreted.
    assert '<img src="file:///etc/passwd"/>' in text.replace("\n", " ")
    assert '<font size="99">big</font>' in text.replace("\n", " ")
    assert "ok (https://example.org)" in text
    assert b"/Annots" not in raw and b"/Subtype /Image" not in raw and b"/Subtype/Image" not in raw
    assert b"/URI" not in raw  # links are printed as text, never made clickable


def test_unsupported_characters_are_replaced_not_fatal():
    raw = report_pdf.to_pdf([("title", "Rapport 中文 — é"), ("p", "emoji \U0001F600 \x00 ok")], "t")
    text = pdf_text(raw)
    assert "Rapport" in text and "ok" in text and "é" in text
    assert "中" not in text and "\U0001F600" not in text  # no glyph in the bundled fonts -> "?"


def test_unicode_outside_windows_1252_is_printed():
    samples = ["Zażółć gęślą jaźń", "Ελληνικά", "Кириллица", "Đorđe Čović", "→ ≥ ≠ ✓"]
    raw = report_pdf.to_pdf(
        [("title", samples[0]), ("p", samples[1]), ("md", f"**{samples[2]}** *{samples[3]}* `{samples[4]}`"), ("table", ["h"], [[samples[4]]])],
        "t",
    )
    text = pdf_text(raw)
    for s in samples:
        assert s in text, s


def test_fonts_are_embedded_and_output_is_stable():
    blocks = [("title", "Stable Ω"), ("md", "**bold** *it* `code`\n\n```\nmono ж\n```")]
    raw = report_pdf.to_pdf(blocks, "t")
    assert b"/FontFile2" in raw  # TrueType subsets embedded, not referenced
    assert b"DejaVuSans-Bold" in raw and b"DejaVuSansMono" in raw and b"/Courier" not in raw
    assert raw == report_pdf.to_pdf(blocks, "t")


def test_long_unbroken_strings_and_large_reports_render(api, world):
    for i in range(40):
        api.ok("POST", "/findings", json={"assessment_id": world["aid"], "title": f"Finding {i} " + "A" * 200, "description": "word " * 400})
    rep = make_report(api, world)
    r = export_pdf(api, rep["id"])
    assert len(PdfReader(io.BytesIO(r.content)).pages) > 5
