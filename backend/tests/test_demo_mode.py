"""Read-only demo mode: writes are refused by the server, sign-in is one click, sessions are not shared-revoked."""
import pytest
from fastapi.testclient import TestClient

from app.core.db import Base
from app.main import create_app
from app.models import User
from app.core.security import hash_password
from tests.conftest import make_settings


@pytest.fixture()
def demo_client(tmp_path):
    app = create_app(make_settings(tmp_path, demo_mode=True, demo_email="demo@reportx.example"))
    engine = app.state.engine
    if engine.dialect.name != "sqlite":
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with app.state.sessionmaker() as db:
        db.add(User(email="demo@reportx.example", display_name="Demo", password_hash=hash_password("unused-demo-password-1"), preferences={}))
        db.commit()
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)
    engine.dispose()


def _token(c):
    r = c.post("/api/v1/auth/demo-login")
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_meta_reports_demo_mode(demo_client):
    m = demo_client.get("/api/v1/meta").json()
    assert m["demo_mode"] is True and m["registration_open"] is False


def test_demo_login_issues_token_for_the_demo_user(demo_client):
    h = _token(demo_client)
    me = demo_client.get("/api/v1/auth/me", headers=h).json()
    assert me["email"] == "demo@reportx.example"


@pytest.mark.parametrize("method,url", [
    ("POST", "/api/v1/assessments"), ("PATCH", "/api/v1/auth/me"), ("DELETE", "/api/v1/assessments/x"),
    ("POST", "/api/v1/evidence"), ("POST", "/api/v1/auth/change-password"), ("POST", "/api/v1/relationships"),
])
def test_writes_are_refused_by_the_server(demo_client, method, url):
    r = demo_client.request(method, url, headers=_token(demo_client), json={"name": "x"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "demo_read_only"


def test_registration_is_closed_in_demo_mode(demo_client):
    r = demo_client.post("/api/v1/auth/register", json={"email": "a@b.example", "display_name": "A", "password": "a-long-enough-password-1"})
    assert r.status_code == 403


def test_reads_still_work(demo_client):
    h = _token(demo_client)
    assert demo_client.get("/api/v1/assessments", headers=h).status_code == 200
    assert demo_client.get("/api/v1/dashboard", headers=h).status_code == 200


def test_logout_does_not_revoke_other_sessions(demo_client):
    h1, h2 = _token(demo_client), _token(demo_client)
    assert demo_client.post("/api/v1/auth/logout", headers=h1).status_code == 204
    assert demo_client.get("/api/v1/auth/me", headers=h2).status_code == 200


def test_demo_login_is_unavailable_when_not_in_demo_mode(client):
    assert client.post("/api/v1/auth/demo-login").status_code == 404
    assert client.get("/api/v1/meta").json()["demo_mode"] is False


def test_demo_login_without_seeded_user_is_a_clear_503(tmp_path):
    app = create_app(make_settings(tmp_path, demo_mode=True))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        r = c.post("/api/v1/auth/demo-login")
    assert r.status_code == 503 and r.json()["error"]["code"] == "demo_unavailable"
    Base.metadata.drop_all(app.state.engine)
    app.state.engine.dispose()
