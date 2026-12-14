"""Two-factor authentication (TOTP + recovery codes)."""

from __future__ import annotations

import time
from types import SimpleNamespace

import jwt
import pytest
from sqlalchemy import select

from app.core import totp
from app.models import MfaRecoveryCode, User
from tests.conftest import PASSWORD, Api, make_settings, register


class Clock:
    """Controls the time TOTP sees, so tests can move to the next 30-second step."""

    def __init__(self, monkeypatch):
        self.now = 1_800_000_000.0
        monkeypatch.setattr(totp, "time", SimpleNamespace(time=lambda: self.now))  # only TOTP sees this clock

    def tick(self, steps: int = 1) -> None:
        self.now += totp.PERIOD * steps


@pytest.fixture()
def clock(monkeypatch):
    return Clock(monkeypatch)


def code(secret: str, clock: Clock, offset: int = 0) -> str:
    return totp.code_at(secret, totp.current_step(clock.now) + offset)


def enable(api: Api, clock: Clock) -> tuple[str, list[str]]:
    setup = api.ok("POST", "/auth/mfa/setup", json={"password": PASSWORD})
    body = api.ok("POST", "/auth/mfa/enable", json={"code": code(setup["secret"], clock)})
    api.token = body["token"]["access_token"]
    clock.tick()
    return setup["secret"], body["recovery_codes"]


def login(client, email="tester@example.com", password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


# ----------------------------------------------------------------------------- TOTP core


def test_rfc6238_sha1_vectors():
    # RFC 6238 appendix B, SHA-1 secret "12345678901234567890", truncated to 6 digits.
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    for t, expected in [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037")]:
        assert totp.code_at(secret, t // 30) == expected


def test_match_step_accepts_one_step_of_drift_only():
    secret = totp.generate_secret()
    now = 1_800_000_000
    step = totp.current_step(now)
    for offset in (-1, 0, 1):
        assert totp.match_step(secret, totp.code_at(secret, step + offset), now) == step + offset
    assert totp.match_step(secret, totp.code_at(secret, step + 3), now) is None
    assert totp.match_step(secret, "abcdef", now) is None and totp.match_step(secret, "12345", now) is None


def test_secret_encryption_round_trip_and_wrong_key():
    secret = totp.generate_secret()
    stored = totp.encrypt_secret(secret, "k" * 40)
    assert secret not in stored
    assert totp.decrypt_secret(stored, "k" * 40) == secret
    assert totp.decrypt_secret(stored, "x" * 40) is None


def test_provisioning_uri_format():
    uri = totp.provisioning_uri("ABC", "a@b.test", "ReportX")
    assert uri.startswith("otpauth://totp/ReportX%3Aa%40b.test?") and "secret=ABC" in uri and "issuer=ReportX" in uri


# ----------------------------------------------------------------------------- setup


def test_setup_and_enable(api, clock, app):
    assert api.ok("GET", "/auth/me")["mfa_enabled"] is False
    setup = api.ok("POST", "/auth/mfa/setup", json={"password": PASSWORD})
    assert setup["otpauth_uri"].startswith("otpauth://totp/") and setup["qr_svg"].startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in setup["qr_svg"]
    old_token = api.token
    body = api.ok("POST", "/auth/mfa/enable", json={"code": code(setup["secret"], clock)})
    assert len(body["recovery_codes"]) == 10 and len(set(body["recovery_codes"])) == 10
    assert body["token"]["user"]["mfa_enabled"] is True
    # Sessions opened before the second factor existed are signed out.
    assert Api(api.client, old_token).get("/auth/me").status_code == 401
    api.token = body["token"]["access_token"]
    status = api.ok("GET", "/auth/mfa")
    assert status["enabled"] is True and status["recovery_codes_left"] == 10
    # The secret is stored encrypted and recovery codes hashed.
    with app.state.sessionmaker() as db:
        user = db.scalar(select(User).where(User.email == "tester@example.com"))
        assert setup["secret"] not in user.mfa_secret and user.mfa_pending_secret is None
        hashes = db.scalars(select(MfaRecoveryCode.code_hash).where(MfaRecoveryCode.user_id == user.id)).all()
        assert not set(body["recovery_codes"]) & set(hashes)


def test_setup_requires_the_password(api):
    r = api.post("/auth/mfa/setup", json={"password": "wrong"})
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "password"
    assert api.post("/auth/mfa/setup", json={}).status_code == 422


def test_enable_rejects_wrong_code_and_requires_setup(api, clock):
    r = api.post("/auth/mfa/enable", json={"code": "123456"})
    assert r.status_code == 422  # no setup started
    setup = api.ok("POST", "/auth/mfa/setup", json={"password": PASSWORD})
    wrong = "000000" if code(setup["secret"], clock) != "000000" else "111111"
    assert api.post("/auth/mfa/enable", json={"code": wrong}).status_code == 422
    assert api.ok("GET", "/auth/me")["mfa_enabled"] is False


def test_setup_refused_while_enabled(api, clock):
    enable(api, clock)
    assert api.post("/auth/mfa/setup", json={"password": PASSWORD}).status_code == 409


def test_mfa_endpoints_need_a_session(client):
    for path in ("/auth/mfa/setup", "/auth/mfa/enable", "/auth/mfa/disable", "/auth/mfa/recovery-codes"):
        assert client.post(f"/api/v1{path}", json={"code": "123456"}).status_code == 401
    assert client.get("/api/v1/auth/mfa").status_code == 401


# ----------------------------------------------------------------------------- sign-in


def test_login_returns_challenge_then_code_gives_token(api, client, clock):
    secret, _ = enable(api, clock)
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["mfa_required"] is True and "access_token" not in body
    v = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": body["mfa_token"], "code": code(secret, clock)})
    assert v.status_code == 200, v.text
    assert Api(client, v.json()["access_token"]).get("/auth/me").status_code == 200


def test_wrong_password_never_reaches_the_challenge(api, client, clock):
    enable(api, clock)
    assert login(client, password="wrong password!").status_code == 401


def test_challenge_token_is_not_an_access_token_and_vice_versa(api, client, clock):
    secret, _ = enable(api, clock)
    challenge = login(client).json()["mfa_token"]
    assert Api(client, challenge).get("/auth/me").status_code == 401
    r = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": api.token, "code": code(secret, clock)})
    assert r.status_code == 401


def test_wrong_code_is_rejected(api, client, clock):
    secret, _ = enable(api, clock)
    challenge = login(client).json()["mfa_token"]
    good = code(secret, clock)
    wrong = str((int(good) + 1) % 1_000_000).zfill(6)
    r = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": challenge, "code": wrong})
    assert r.status_code == 422 and r.json()["error"]["details"][0]["field"] == "code"


def test_a_code_cannot_be_used_twice(api, client, clock):
    secret, _ = enable(api, clock)
    c = code(secret, clock)
    first = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": c})
    assert first.status_code == 200
    again = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": c})
    assert again.status_code == 422
    # Nor can an older code from the drift window once a newer one was accepted.
    assert client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": code(secret, clock, -1)}).status_code == 422


def test_the_code_used_to_enable_cannot_sign_in(api, client, clock):
    setup = api.ok("POST", "/auth/mfa/setup", json={"password": PASSWORD})
    c = code(setup["secret"], clock)
    api.ok("POST", "/auth/mfa/enable", json={"code": c})
    r = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": c})
    assert r.status_code == 422


def test_recovery_code_signs_in_once(api, client, clock):
    _, codes = enable(api, clock)
    v = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": codes[0].upper().replace("-", " ")})
    assert v.status_code == 200, v.text
    again = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": codes[0]})
    assert again.status_code == 422
    assert Api(client, v.json()["access_token"]).ok("GET", "/auth/mfa")["recovery_codes_left"] == 9


def test_challenge_expires(api, client, clock, app):
    secret, _ = enable(api, clock)
    challenge = login(client).json()  # a real challenge, to read the claims shape from
    claims = jwt.decode(challenge["mfa_token"], options={"verify_signature": False})
    claims["exp"] = int(time.time()) - 1
    expired = jwt.encode(claims, app.state.settings.secret_key, algorithm="HS256")
    r = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": expired, "code": code(secret, clock)})
    assert r.status_code == 401


def test_challenge_dies_when_sessions_are_revoked(api, client, clock):
    secret, _ = enable(api, clock)
    challenge = login(client).json()["mfa_token"]
    api.ok("POST", "/auth/logout", expected=(204,))  # bumps token_version
    r = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": challenge, "code": code(secret, clock)})
    assert r.status_code == 401


def test_verify_is_rate_limited_per_account(tmp_path, clock):
    from fastapi.testclient import TestClient

    from app.core.db import Base
    from app.main import create_app

    application = create_app(make_settings(tmp_path, rate_limit_enabled=True, mfa_rate_limit="3/300", login_rate_limit="100/60"))
    Base.metadata.create_all(application.state.engine)
    with TestClient(application) as c:
        api = register(c)
        secret, _ = enable(api, clock)
        challenge = login(c).json()["mfa_token"]
        statuses = [c.post("/api/v1/auth/mfa/verify", json={"mfa_token": challenge, "code": "000000"}).status_code for _ in range(4)]
        assert statuses[-1] == 429
        # Still blocked even with the right code until the window passes.
        assert c.post("/api/v1/auth/mfa/verify", json={"mfa_token": challenge, "code": code(secret, clock)}).status_code == 429
    Base.metadata.drop_all(application.state.engine)
    application.state.engine.dispose()


# ----------------------------------------------------------------------------- disable / regenerate


def test_disable_needs_password_and_code(api, client, clock):
    secret, _ = enable(api, clock)
    assert api.post("/auth/mfa/disable", json={"code": code(secret, clock), "password": "wrong"}).status_code == 422
    assert api.post("/auth/mfa/disable", json={"code": "000000" if code(secret, clock) != "000000" else "111111", "password": PASSWORD}).status_code == 422
    user = api.ok("POST", "/auth/mfa/disable", json={"code": code(secret, clock), "password": PASSWORD})
    assert user["mfa_enabled"] is False
    assert "access_token" in login(client).json()
    assert api.ok("GET", "/auth/mfa") == {"enabled": False, "enabled_at": None, "recovery_codes_left": 0}


def test_disable_with_recovery_code(api, clock):
    _, codes = enable(api, clock)
    assert api.ok("POST", "/auth/mfa/disable", json={"code": codes[3], "password": PASSWORD})["mfa_enabled"] is False


def test_regenerate_recovery_codes_invalidates_old_ones(api, client, clock):
    secret, old = enable(api, clock)
    new = api.ok("POST", "/auth/mfa/recovery-codes", json={"code": code(secret, clock)})["recovery_codes"]
    assert len(new) == 10 and not set(new) & set(old)
    r = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": old[0]})
    assert r.status_code == 422
    r = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": login(client).json()["mfa_token"], "code": new[0]})
    assert r.status_code == 200


def test_mfa_is_per_user(api, other, client, clock):
    enable(api, clock)
    assert "access_token" in login(client, "intruder@example.com").json()
    assert other.ok("GET", "/auth/mfa")["enabled"] is False


def test_unreadable_secret_still_allows_recovery_code(api, client, clock, app):
    _, codes = enable(api, clock)
    with app.state.sessionmaker() as db:  # as if SECRET_KEY had been changed
        user = db.scalar(select(User).where(User.email == "tester@example.com"))
        user.mfa_secret = totp.encrypt_secret(totp.generate_secret(), "another-secret-key-another-secret-key!!")
        db.commit()
    challenge = login(client).json()["mfa_token"]
    assert client.post("/api/v1/auth/mfa/verify", json={"mfa_token": challenge, "code": "123456"}).status_code == 422
    assert client.post("/api/v1/auth/mfa/verify", json={"mfa_token": challenge, "code": codes[1]}).status_code == 200
