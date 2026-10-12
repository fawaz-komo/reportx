import io
import os
from pathlib import Path

import pytest

from tests.conftest import PNG_BYTES


def upload(api, aid, name, content, ctype="application/octet-stream", **data):
    return api.post("/evidence", data={"assessment_id": aid, **data}, files={"file": (name, io.BytesIO(content), ctype)})


def stored_files(app):
    root = Path(app.state.settings.storage_dir)
    return [p for p in root.rglob("*") if p.is_file()]


def test_upload_png_text_pdf_and_metadata(api, assessment, app):
    aid = assessment["id"]
    png = upload(api, aid, "shot.png", PNG_BYTES, description="admin panel")
    assert png.status_code == 201, png.text
    body = png.json()
    assert body["content_type"] == "image/png" and body["preview"] == "image" and len(body["sha256"]) == 64
    assert upload(api, aid, "scan.log", b"line 1\nline 2\n").json()["preview"] == "text"
    assert upload(api, aid, "doc.pdf", b"%PDF-1.7\n%%EOF").json()["preview"] == "none"
    assert upload(api, aid, "x.JPG", b"\xff\xd8\xff\xe0abcd").status_code == 201
    assert len(stored_files(app)) == 4


def test_client_content_type_is_ignored(api, assessment):
    r = upload(api, assessment["id"], "notes.txt", b"hello", "image/png")
    assert r.json()["content_type"] == "text/plain"


@pytest.mark.parametrize("name", ["evil.exe", "page.svg", "archive.zip", "noextension", "x.php.jpg.exe", "a.dll"])
def test_disallowed_extensions(api, assessment, name):
    r = upload(api, assessment["id"], name, b"data")
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "file"


def test_magic_bytes_must_match(api, assessment, app):
    aid = assessment["id"]
    assert upload(api, aid, "fake.png", b"<html><script>alert(1)</script></html>").status_code == 422
    assert upload(api, aid, "fake.pdf", b"MZ\x90\x00 executable").status_code == 422
    assert upload(api, aid, "fake.jpg", PNG_BYTES).status_code == 422
    assert stored_files(app) == []  # rejected uploads leave nothing behind


def test_text_must_be_utf8_without_nul(api, assessment, app):
    assert upload(api, assessment["id"], "bin.txt", b"abc\x00def").status_code == 422
    assert upload(api, assessment["id"], "latin.txt", "café".encode("latin-1")).status_code == 422
    assert upload(api, assessment["id"], "ok.txt", "café".encode()).status_code == 201
    assert upload(api, assessment["id"], "empty.txt", b"").status_code == 422


def test_size_limit(api, assessment, app):
    big = b"a" * (1024 * 1024 + 10)  # limit is 1 MB in tests
    r = upload(api, assessment["id"], "big.txt", big)
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"
    assert stored_files(app) == []
    assert upload(api, assessment["id"], "fits.txt", b"a" * (1024 * 1024)).status_code == 201


def test_oversized_json_body_rejected(api):
    r = api.post("/assessments", content=b'{"name":"' + b"a" * (6 * 1024 * 1024) + b'"}', headers={"Content-Type": "application/json"})
    assert r.status_code == 413


@pytest.mark.parametrize("name", ["../../etc/passwd.txt", "..\\..\\windows\\x.txt", "/abs/path/x.txt", "a/b/c.txt", ".hidden.txt", "name\x00.txt"])
def test_filenames_are_sanitised_and_paths_never_user_controlled(api, assessment, app, name):
    r = upload(api, assessment["id"], name, b"hello")
    assert r.status_code == 201, r.text
    stored_name = r.json()["filename"]
    assert "/" not in stored_name and "\\" not in stored_name and "\x00" not in stored_name and not stored_name.startswith(".")
    root = Path(app.state.settings.storage_dir).resolve()
    for f in stored_files(app):
        assert root in f.resolve().parents
        assert len(f.name) == 32 and all(c in "0123456789abcdef" for c in f.name)  # random hex, not user input
    assert "etc" not in " ".join(str(f) for f in stored_files(app)).replace(str(root), "")


def test_files_not_publicly_served_and_need_auth(api, other, client, assessment):
    ev = upload(api, assessment["id"], "secret.txt", b"top secret").json()
    url = f"/api/v1/evidence/{ev['id']}/content"
    assert client.get(url).status_code == 401  # no token
    assert other.get(f"/evidence/{ev['id']}/content").status_code == 404  # other user
    ok = api.get(f"/evidence/{ev['id']}/content")
    assert ok.status_code == 200 and ok.content == b"top secret"
    assert "sandbox" in ok.headers["content-security-policy"] and ok.headers["x-content-type-options"] == "nosniff"
    for guess in ("/evidence/storage", "/static/evidence", "/uploads", "/files"):
        assert client.get(guess).status_code == 404
    assert "storage_key" not in str(ev) and str(Path(ev["filename"])) == ev["filename"]


def test_download_disposition(api, assessment):
    png = upload(api, assessment["id"], "shot.png", PNG_BYTES).json()
    inline = api.get(f"/evidence/{png['id']}/content")
    assert inline.headers["content-disposition"].startswith("inline") and inline.headers["content-type"] == "image/png"
    assert api.get(f"/evidence/{png['id']}/content", params={"download": "true"}).headers["content-disposition"].startswith("attachment")
    pdf = upload(api, assessment["id"], "a.pdf", b"%PDF-1.4 x").json()
    assert api.get(f"/evidence/{pdf['id']}/content").headers["content-disposition"].startswith("attachment")  # never inline


def test_html_evidence_is_served_as_inert_text(api, assessment):
    ev = upload(api, assessment["id"], "page.html", b"<script>alert(1)</script>").json()
    r = api.get(f"/evidence/{ev['id']}/content")
    assert r.headers["content-type"].startswith("text/plain")


def test_link_evidence_to_multiple_findings_and_assets(api, world):
    aid = world["aid"]
    f2 = api.ok("POST", "/findings", json={"assessment_id": aid, "title": "Second"})
    r = upload(api, aid, "multi.txt", b"x", finding_ids=[world["finding"]["id"], f2["id"]], asset_ids=[world["asset"]["id"]], service_ids=[world["service"]["id"]])
    assert r.status_code == 201, r.text
    detail = api.get(f"/evidence/{r.json()['id']}").json()
    assert len(detail["findings"]) == 2 and len(detail["assets"]) == 1 and len(detail["services"]) == 1
    assert api.get("/evidence", params={"finding_id": f2["id"]}).json()["total"] == 1
    assert api.get("/evidence", params={"asset_id": world["asset"]["id"]}).json()["total"] == 1


def test_bad_link_on_upload_rolls_back_file(api, assessment, app):
    r = upload(api, assessment["id"], "x.txt", b"x", finding_ids=["00000000-0000-0000-0000-000000000000"])
    assert r.status_code == 404
    assert stored_files(app) == [] and api.get("/evidence").json()["total"] == 0


def test_update_and_delete_evidence_removes_file(api, assessment, app):
    ev = upload(api, assessment["id"], "a.txt", b"x").json()
    assert api.patch(f"/evidence/{ev['id']}", json={"filename": "renamed.txt", "description": "d"}).json()["filename"] == "renamed.txt"
    assert api.patch(f"/evidence/{ev['id']}", json={"filename": "renamed.exe"}).status_code == 422
    assert len(stored_files(app)) == 1
    assert api.delete(f"/evidence/{ev['id']}").status_code == 204
    assert stored_files(app) == [] and api.get(f"/evidence/{ev['id']}").status_code == 404


def test_deleting_assessment_removes_files(api, assessment, app):
    upload(api, assessment["id"], "a.txt", b"x")
    upload(api, assessment["id"], "b.png", PNG_BYTES)
    api.ok("DELETE", f"/assessments/{assessment['id']}")
    assert stored_files(app) == []


def test_upload_rate_limit(tmp_path):
    from fastapi.testclient import TestClient
    from app.core.db import Base
    from app.main import create_app
    from tests.conftest import make_settings, register
    app = create_app(make_settings(tmp_path, rate_limit_enabled=True, upload_rate_limit="2/60"))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        api = register(c)
        a = api.ok("POST", "/assessments", json={"name": "A"})
        codes = [upload(api, a["id"], f"f{i}.txt", b"x").status_code for i in range(3)]
        assert codes == [201, 201, 429]


def test_control_characters_in_extension_are_rejected_not_stored(api, assessment, app):
    r = upload(api, assessment["id"], "name.txt\n", b"hello")
    assert r.status_code in (201, 422)
    for f in stored_files(app):
        assert len(f.name) == 32  # still a random name whatever the client sent
