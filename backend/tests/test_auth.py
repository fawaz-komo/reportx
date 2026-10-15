from tests.conftest import PASSWORD, register


def test_register_login_me(client):
    api = register(client)
    assert api.get("/auth/me").json()["email"] == "tester@example.com"
    r = client.post("/api/v1/auth/login", json={"email": "TESTER@example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["access_token"]


def test_password_is_hashed_never_returned(client, app):
    api = register(client)
    me = api.get("/auth/me").json()
    assert me["has_password"] is True  # a boolean flag only; the hash and the password are never returned
    assert "password" not in str({k: v for k, v in me.items() if k != "has_password"}).lower()
    from app.models import User
    with app.state.sessionmaker() as db:
        u = db.query(User).one()
        assert u.password_hash.startswith("$argon2id$") and PASSWORD not in u.password_hash


def test_duplicate_email_and_weak_password(client):
    register(client)
    r = client.post("/api/v1/auth/register", json={"email": "tester@example.com", "password": PASSWORD, "display_name": "x"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"
    r = client.post("/api/v1/auth/register", json={"email": "new@example.com", "password": "Zq9!Xk", "display_name": "x"})
    assert r.status_code == 422
    fields = [d["field"] for d in r.json()["error"]["details"]]
    assert "password" in fields
    assert "Zq9!Xk" not in r.text  # submitted secret is never echoed back


def test_wrong_password_generic_message(client):
    register(client)
    a = client.post("/api/v1/auth/login", json={"email": "tester@example.com", "password": "nope-nope-nope-1"})
    b = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope-1"})
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["message"] == b.json()["error"]["message"]


def test_protected_endpoints_require_token(client):
    for path in ("/assessments", "/findings", "/assets", "/evidence", "/notes", "/graph", "/reports", "/dashboard", "/relationships"):
        r = client.get(f"/api/v1{path}")
        assert r.status_code == 401, path
        assert r.json()["error"]["code"] == "unauthorized"
    r = client.get("/api/v1/assessments", headers={"Authorization": "Bearer not-a-token"})
    assert r.status_code == 401


def test_tampered_and_expired_tokens_rejected(client, app):
    import jwt, time
    api = register(client)
    secret = app.state.settings.secret_key
    uid = api.user["id"]
    expired = jwt.encode({"sub": uid, "tv": 0, "typ": "access", "iat": int(time.time()) - 100, "exp": int(time.time()) - 10}, secret, algorithm="HS256")
    forged = jwt.encode({"sub": uid, "tv": 0, "typ": "access", "iat": int(time.time()), "exp": int(time.time()) + 600}, "wrong-secret-wrong-secret-wrong-secret-xx", algorithm="HS256")
    none_alg = jwt.encode({"sub": uid, "tv": 0, "typ": "access", "iat": 1, "exp": int(time.time()) + 600}, None, algorithm="none")
    for token in (expired, forged, none_alg):
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_and_password_change_invalidate_old_tokens(client):
    api = register(client)
    old = api.token
    r = api.post("/auth/change-password", json={"current_password": PASSWORD, "new_password": "another long passphrase 1"})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401
    new = r.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new}"}).status_code == 200
    assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {new}"}).status_code == 204
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new}"}).status_code == 401


def test_change_password_requires_current(client):
    api = register(client)
    r = api.post("/auth/change-password", json={"current_password": "wrong wrong wrong", "new_password": "another long passphrase 1"})
    assert r.status_code == 422


def test_update_profile_and_preferences(client):
    api = register(client)
    r = api.patch("/auth/me", json={"display_name": "New Name", "preferences": {"page_size": 50, "report_author": "R. Tester"}})
    assert r.status_code == 200
    body = r.json()
    assert body["display_name"] == "New Name" and body["preferences"]["page_size"] == 50
    assert api.patch("/auth/me", json={"preferences": {"page_size": 7}}).status_code == 422
    assert api.patch("/auth/me", json={"email": "x@y.com"}).status_code == 422  # unknown field rejected


def test_registration_can_be_disabled(tmp_path):
    from fastapi.testclient import TestClient
    from app.core.db import Base
    from app.main import create_app
    from tests.conftest import make_settings
    app = create_app(make_settings(tmp_path, allow_registration=False))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        r = c.post("/api/v1/auth/register", json={"email": "a@b.co", "password": PASSWORD, "display_name": "x"})
        assert r.status_code == 403


def test_rate_limits(tmp_path):
    from fastapi.testclient import TestClient
    from app.core.db import Base
    from app.main import create_app
    from tests.conftest import make_settings
    app = create_app(make_settings(tmp_path, rate_limit_enabled=True, login_rate_limit="3/60"))
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        codes = [c.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"}).status_code for _ in range(5)]
        assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]
        r = c.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
        assert r.headers["retry-after"].isdigit() and r.json()["error"]["code"] == "rate_limited"
