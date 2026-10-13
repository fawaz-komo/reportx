from __future__ import annotations

import io
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.db import Base
from app.main import create_app

PASSWORD = "correct horse battery staple"

# 1x1 transparent PNG
PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)


def make_settings(tmp_path: Path, **overrides) -> Settings:
    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    values = dict(
        environment="test",
        database_url=db_url,
        secret_key="test-secret-key-test-secret-key-test-secret",
        storage_dir=tmp_path / "evidence",
        max_upload_mb=1,
        rate_limit_enabled=False,
        log_level="WARNING",
        log_json=False,
        cors_origins=["http://localhost:5173"],
    )
    values.update(overrides)
    return Settings(**values).finalize()


@pytest.fixture()
def app(tmp_path):
    application = create_app(make_settings(tmp_path))
    engine = application.state.engine
    if engine.dialect.name != "sqlite":  # shared Postgres: start clean
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield application
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


class Api:
    """Tiny helper around TestClient with a bearer token."""

    def __init__(self, client: TestClient, token: str | None = None, user: dict | None = None):
        self.client = client
        self.token = token
        self.user = user or {}

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def request(self, method, url, **kw):
        headers = {**self.headers, **kw.pop("headers", {})}
        return self.client.request(method, f"/api/v1{url}", headers=headers, **kw)

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def patch(self, url, **kw):
        return self.request("PATCH", url, **kw)

    def delete(self, url, **kw):
        return self.request("DELETE", url, **kw)

    def ok(self, method, url, expected=(200, 201, 204), **kw):
        r = self.request(method, url, **kw)
        assert r.status_code in expected, f"{method} {url} -> {r.status_code}: {r.text}"
        return r.json() if r.content and r.headers.get("content-type", "").startswith("application/json") else r


def register(client: TestClient, email: str = "tester@example.com", name: str = "Tester") -> Api:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD, "display_name": name})
    assert r.status_code == 201, r.text
    body = r.json()
    return Api(client, body["access_token"], body["user"])


@pytest.fixture()
def api(client) -> Api:
    return register(client)


@pytest.fixture()
def other(client) -> Api:
    return register(client, "intruder@example.com", "Intruder")


@pytest.fixture()
def assessment(api) -> dict:
    return api.ok("POST", "/assessments", json={"name": "Acme external", "client": "Acme", "scope": "portal.acme.test"})


@pytest.fixture()
def world(api, assessment) -> dict:
    """A small connected dataset in one assessment."""
    aid = assessment["id"]
    asset = api.ok("POST", "/assets", json={"assessment_id": aid, "name": "portal.acme.test", "asset_type": "web_application"})
    service = api.ok("POST", f"/assets/{asset['id']}/services", json={"port": 443, "protocol": "tcp", "name": "https"})
    finding = api.ok(
        "POST",
        "/findings",
        json={"assessment_id": aid, "title": "SQL injection", "severity": "high", "status": "confirmed",
              "affected_asset_ids": [asset["id"]], "cwe": "CWE-89"},
    )
    rem = api.ok("POST", "/remediations", json={"finding_id": finding["id"], "title": "Use parameterized queries"})
    ev = api.ok(
        "POST",
        "/evidence",
        data={"assessment_id": aid, "description": "sqlmap output", "finding_ids": [finding["id"]]},
        files={"file": ("sqlmap.txt", io.BytesIO(b"[INFO] injectable\n"), "text/plain")},
    )
    note = api.ok(
        "POST", "/notes",
        json={"assessment_id": aid, "title": "Recon", "content": "notes", "references": [{"type": "asset", "id": asset["id"]}]},
    )
    return dict(aid=aid, asset=asset, service=service, finding=finding, rem=rem, ev=ev, note=note)
