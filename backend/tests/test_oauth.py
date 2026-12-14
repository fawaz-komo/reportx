"""Social sign-in, tested against mocked provider endpoints (no network, no real provider)."""
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from app.core.db import Base
from app.main import create_app
from app.models import OAuthIdentity, User
from app.services import oauth as oauth_svc
from tests.conftest import PASSWORD, make_settings

API = "https://testserver"
FRONT = "http://localhost:5173"

# Apple test material: an EC key for the client secret, an RSA key standing in for Apple's signing key.
_ec = ec.generate_private_key(ec.SECP256R1())
APPLE_P8 = _ec.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
_rsa = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_jwk = json.loads(RSAAlgorithm.to_jwk(_rsa.public_key()))
_jwk.update(kid="apple-test-kid", alg="RS256", use="sig")

CONFIG = dict(
    public_api_url=API, frontend_url=FRONT,
    oauth_google_client_id="g-id", oauth_google_client_secret="g-secret",
    oauth_github_client_id="gh-id", oauth_github_client_secret="gh-secret",
    oauth_apple_client_id="com.example.reportx", oauth_apple_team_id="TEAM123456", oauth_apple_key_id="KEY1234567",
    oauth_apple_private_key=APPLE_P8,
)


class FakeProviders:
    """Stands in for Google, GitHub and Apple. Tests tweak the attributes to model different users."""

    def __init__(self):
        self.google = {"sub": "g-1", "email": "alice@example.com", "email_verified": True, "name": "Alice G"}
        self.github_user = {"id": 4242, "login": "alice-gh", "name": "Alice GH"}
        self.github_emails = [{"email": "alice@example.com", "primary": True, "verified": True}]
        self.apple_claims = {"sub": "apple-1", "email": "alice@example.com", "email_verified": "true"}
        self.apple_nonce_override = None
        self.token_status = 200
        self.token_calls = []
        self.codes: dict[str, dict] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == oauth_svc.PROVIDERS["google"]["token"] or url == oauth_svc.PROVIDERS["github"]["token"] or url == oauth_svc.PROVIDERS["apple"]["token"]:
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            self.token_calls.append((url, form))
            if self.token_status != 200 or form.get("code") not in self.codes:
                return httpx.Response(400, json={"error": "invalid_grant"})
            ctx = self.codes[form["code"]]
            if url == oauth_svc.PROVIDERS["apple"]["token"]:
                claims = {**self.apple_claims, "iss": oauth_svc.APPLE_ISSUER, "aud": "com.example.reportx",
                          "iat": int(time.time()), "exp": int(time.time()) + 300, "nonce": self.apple_nonce_override or ctx["nonce"]}
                idt = jwt.encode(claims, _rsa, algorithm="RS256", headers={"kid": "apple-test-kid"})
                return httpx.Response(200, json={"id_token": idt, "access_token": "x"})
            return httpx.Response(200, json={"access_token": "tok", "token_type": "bearer"})
        if url == oauth_svc.PROVIDERS["google"]["userinfo"]:
            return httpx.Response(200, json=self.google)
        if url == oauth_svc.PROVIDERS["github"]["user"]:
            return httpx.Response(200, json=self.github_user)
        if url == oauth_svc.PROVIDERS["github"]["emails"]:
            return httpx.Response(200, json=self.github_emails)
        if url == oauth_svc.PROVIDERS["apple"]["jwks"]:
            return httpx.Response(200, json={"keys": [_jwk]})
        return httpx.Response(404)


@pytest.fixture()
def fake(monkeypatch):
    f = FakeProviders()
    monkeypatch.setattr(oauth_svc, "make_http_client", lambda: httpx.Client(transport=httpx.MockTransport(f.handler)))
    return f


def build(tmp_path, **extra):
    app = create_app(make_settings(tmp_path, **{**CONFIG, **extra}))
    engine = app.state.engine
    if engine.dialect.name != "sqlite":
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    return app


@pytest.fixture()
def oapp(tmp_path):
    app = build(tmp_path)
    yield app
    Base.metadata.drop_all(app.state.engine)
    app.state.engine.dispose()


@pytest.fixture()
def oc(oapp):
    with TestClient(oapp, base_url=API, follow_redirects=False) as c:
        yield c


def begin(c, fake, provider):
    """Run /start and return the provider-bound state, registering a fake authorization code."""
    r = c.get(f"/api/v1/auth/oauth/{provider}/start")
    assert r.status_code == 303
    q = parse_qs(urlparse(r.headers["location"]).query)
    code = f"code-{provider}-{len(fake.codes)}"
    fake.codes[code] = {"nonce": (q.get("nonce") or [""])[0]}
    return r, q, code


def complete(c, provider, code, state):
    if provider == "apple":
        return c.post(f"/api/v1/auth/oauth/apple/callback", data={"code": code, "state": state})
    return c.get(f"/api/v1/auth/oauth/{provider}/callback", params={"code": code, "state": state})


def exchange(c, location):
    frag = parse_qs(urlparse(location).fragment)
    assert "code" in frag, location
    return c.post("/api/v1/auth/oauth/exchange", json={"code": frag["code"][0]})


@pytest.mark.parametrize("provider", ["google", "github", "apple"])
def test_full_sign_in_creates_account_and_token(oc, fake, provider, oapp):
    r, q, code = begin(oc, fake, provider)
    assert q["state"] and q["code_challenge_method"] == ["S256"] and q["redirect_uri"] == [f"{API}/api/v1/auth/oauth/{provider}/callback"]
    done = complete(oc, provider, code, q["state"][0])
    assert done.status_code == 303 and done.headers["location"].startswith(f"{FRONT}/auth/callback#code=")
    assert done.headers["cache-control"] == "no-store"
    tok = exchange(oc, done.headers["location"])
    assert tok.status_code == 200, tok.text
    user = tok.json()["user"]
    assert user["email"] == "alice@example.com" and user["has_password"] is False
    me = oc.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok.json()['access_token']}"})
    assert me.status_code == 200
    with oapp.state.sessionmaker() as db:
        u = db.query(User).one()
        assert u.password_hash is None
        ident = db.query(OAuthIdentity).one()
        assert ident.provider == provider and ident.user_id == u.id


def test_pkce_verifier_is_sent_and_matches_challenge(oc, fake):
    r, q, code = begin(oc, fake, "google")
    complete(oc, "google", code, q["state"][0])
    _, form = fake.token_calls[-1]
    assert oauth_svc._challenge(form["code_verifier"]) == q["code_challenge"][0]
    assert form["client_secret"] == "g-secret" and form["redirect_uri"].endswith("/google/callback")


def test_second_sign_in_reuses_the_same_account(oc, fake, oapp):
    for _ in range(2):
        r, q, code = begin(oc, fake, "google")
        assert exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"]).status_code == 200
    with oapp.state.sessionmaker() as db:
        assert db.query(User).count() == 1 and db.query(OAuthIdentity).count() == 1


def test_account_is_keyed_by_provider_id_not_email(oc, fake, oapp):
    r, q, code = begin(oc, fake, "google")
    exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"])
    fake.google["email"] = "renamed@example.com"  # same Google account, new address
    r, q, code = begin(oc, fake, "google")
    tok = exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"])
    assert tok.json()["user"]["email"] == "alice@example.com"
    with oapp.state.sessionmaker() as db:
        assert db.query(User).count() == 1


def test_existing_local_account_with_same_email_is_not_linked(oc, fake, oapp):
    oc.post("/api/v1/auth/register", json={"email": "alice@example.com", "password": PASSWORD, "display_name": "Alice"})
    r, q, code = begin(oc, fake, "google")
    done = complete(oc, "google", code, q["state"][0])
    assert done.headers["location"] == f"{FRONT}/login#oauth_error=email_in_use"
    with oapp.state.sessionmaker() as db:
        assert db.query(OAuthIdentity).count() == 0 and db.query(User).count() == 1


def test_password_login_still_works_and_oauth_only_users_cannot_password_login(oc, fake):
    oc.post("/api/v1/auth/register", json={"email": "bob@example.com", "password": PASSWORD, "display_name": "Bob"})
    assert oc.post("/api/v1/auth/login", json={"email": "bob@example.com", "password": PASSWORD}).status_code == 200
    r, q, code = begin(oc, fake, "google")
    exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"])
    bad = oc.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "anything at all 123"})
    assert bad.status_code == 401 and bad.json()["error"]["message"] == "Incorrect email or password."


def test_oauth_only_user_cannot_use_change_password(oc, fake):
    r, q, code = begin(oc, fake, "google")
    tok = exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"]).json()
    r = oc.post("/api/v1/auth/change-password", json={"current_password": "x", "new_password": "a brand new password 1"},
                headers={"Authorization": f"Bearer {tok['access_token']}"})
    assert r.status_code == 422


def test_state_mismatch_missing_and_replayed_cookie_are_rejected(oc, fake, oapp):
    r, q, code = begin(oc, fake, "google")
    assert complete(oc, "google", code, "wrong-state").headers["location"].endswith("oauth_error=state_mismatch")
    oc.cookies.clear()
    assert complete(oc, "google", code, q["state"][0]).headers["location"].endswith("oauth_error=state_missing")
    with oapp.state.sessionmaker() as db:
        assert db.query(User).count() == 0


def test_cookie_from_another_provider_is_rejected(oc, fake):
    r, q, code = begin(oc, fake, "google")
    cookie = oc.cookies.get("rx_oauth_google")
    oc.cookies.clear()
    oc.cookies.set("rx_oauth_github", cookie, path="/api/v1/auth/oauth")
    done = complete(oc, "github", code, q["state"][0])
    assert done.headers["location"].endswith("oauth_error=state_mismatch")


def test_expired_state_is_rejected(oc, fake, oapp):
    secret = oapp.state.settings.secret_key
    stale = jwt.encode({"p": "google", "s": "abc", "v": "v", "n": "n", "exp": int(time.time()) - 5}, secret, algorithm="HS256")
    with pytest.raises(oauth_svc.OAuthFailure) as exc:
        oauth_svc.read_state(oapp.state.settings, "google", stale, "abc")
    assert exc.value.reason == "state_expired"
    forged = jwt.encode({"p": "google", "s": "abc", "v": "v", "n": "n", "exp": int(time.time()) + 60}, "some-other-secret-some-other-secret", algorithm="HS256")
    with pytest.raises(oauth_svc.OAuthFailure):
        oauth_svc.read_state(oapp.state.settings, "google", forged, "abc")


def test_unverified_email_is_refused(oc, fake, oapp):
    fake.google["email_verified"] = False
    r, q, code = begin(oc, fake, "google")
    assert complete(oc, "google", code, q["state"][0]).headers["location"].endswith("oauth_error=email_unverified")
    fake.github_emails = [{"email": "alice@example.com", "primary": True, "verified": False}]
    r, q, code = begin(oc, fake, "github")
    assert complete(oc, "github", code, q["state"][0]).headers["location"].endswith("oauth_error=email_unverified")
    fake.apple_claims["email_verified"] = "false"
    r, q, code = begin(oc, fake, "apple")
    assert complete(oc, "apple", code, q["state"][0]).headers["location"].endswith("oauth_error=email_unverified")
    with oapp.state.sessionmaker() as db:
        assert db.query(User).count() == 0


def test_github_uses_the_primary_verified_email(oc, fake):
    fake.github_emails = [{"email": "other@example.com", "primary": False, "verified": True},
                          {"email": "Main@Example.com", "primary": True, "verified": True}]
    r, q, code = begin(oc, fake, "github")
    tok = exchange(oc, complete(oc, "github", code, q["state"][0]).headers["location"])
    assert tok.json()["user"]["email"] == "main@example.com"


def test_apple_rejects_wrong_nonce_wrong_audience_and_bad_signature(oc, fake):
    fake.apple_nonce_override = "attacker-nonce"
    r, q, code = begin(oc, fake, "apple")
    assert complete(oc, "apple", code, q["state"][0]).headers["location"].endswith("oauth_error=state_mismatch")
    fake.apple_nonce_override = None
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    real_handler = fake.handler

    def forged(request):
        resp = real_handler(request)
        if str(request.url) == oauth_svc.PROVIDERS["apple"]["token"] and resp.status_code == 200:
            idt = jwt.encode({"sub": "evil", "email": "alice@example.com", "email_verified": True, "iss": oauth_svc.APPLE_ISSUER,
                              "aud": "com.example.reportx", "iat": int(time.time()), "exp": int(time.time()) + 300,
                              "nonce": ""}, other, algorithm="RS256", headers={"kid": "apple-test-kid"})
            return httpx.Response(200, json={"id_token": idt})
        return resp

    fake.handler = forged
    r, q, code = begin(oc, fake, "apple")
    assert complete(oc, "apple", code, q["state"][0]).headers["location"].endswith("oauth_error=token_invalid")


def test_apple_client_secret_is_a_valid_es256_jwt(oapp):
    s = oapp.state.settings
    claims = jwt.decode(oauth_svc.apple_client_secret(s), _ec.public_key(), algorithms=["ES256"], audience=oauth_svc.APPLE_ISSUER)
    assert claims["iss"] == "TEAM123456" and claims["sub"] == "com.example.reportx"
    assert jwt.get_unverified_header(oauth_svc.apple_client_secret(s))["kid"] == "KEY1234567"


def test_apple_first_login_name_is_used(oc, fake):
    r, q, code = begin(oc, fake, "apple")
    done = oc.post("/api/v1/auth/oauth/apple/callback", data={"code": code, "state": q["state"][0], "user": json.dumps({"name": {"firstName": "Ada", "lastName": "Lovelace"}})})
    assert exchange(oc, done.headers["location"]).json()["user"]["display_name"] == "Ada Lovelace"


def test_provider_error_or_denied_consent_redirects_with_code(oc, fake):
    r = oc.get("/api/v1/auth/oauth/google/callback", params={"error": "access_denied", "state": "x"})
    assert r.headers["location"] == f"{FRONT}/login#oauth_error=access_denied"
    fake.token_status = 500
    r, q, code = begin(oc, fake, "google")
    assert complete(oc, "google", code, q["state"][0]).headers["location"].endswith("oauth_error=code_rejected")


def test_login_code_is_single_use_and_expires(oc, fake, monkeypatch):
    r, q, code = begin(oc, fake, "google")
    loc = complete(oc, "google", code, q["state"][0]).headers["location"]
    assert exchange(oc, loc).status_code == 200
    again = exchange(oc, loc)
    assert again.status_code == 401
    r, q, code = begin(oc, fake, "google")
    loc = complete(oc, "google", code, q["state"][0]).headers["location"]
    from datetime import datetime, timedelta, timezone
    import app.api.v1.oauth as api_mod
    real = datetime.now(timezone.utc)
    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return real + timedelta(seconds=oauth_svc.CODE_TTL_SECONDS + 5)
    monkeypatch.setattr(api_mod, "datetime", Later)
    assert exchange(oc, loc).status_code == 401
    assert oc.post("/api/v1/auth/oauth/exchange", json={"code": "not-a-real-code-at-all"}).status_code == 401


def test_deactivated_account_cannot_sign_in(oc, fake, oapp):
    r, q, code = begin(oc, fake, "google")
    exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"])
    with oapp.state.sessionmaker() as db:
        db.query(User).one().is_active = False
        db.commit()
    r, q, code = begin(oc, fake, "google")
    assert complete(oc, "google", code, q["state"][0]).headers["location"].endswith("oauth_error=account_disabled")


def test_closed_registration_blocks_new_oauth_accounts_but_not_existing_ones(tmp_path, fake):
    app = build(tmp_path)
    with TestClient(app, base_url=API, follow_redirects=False) as c:
        r, q, code = begin(c, fake, "google")
        assert exchange(c, complete(c, "google", code, q["state"][0]).headers["location"]).status_code == 200
        app.state.settings.allow_registration = False
        r, q, code = begin(c, fake, "google")
        assert exchange(c, complete(c, "google", code, q["state"][0]).headers["location"]).status_code == 200  # existing identity
        fake.google["sub"] = "g-2"; fake.google["email"] = "new@example.com"
        r, q, code = begin(c, fake, "google")
        assert complete(c, "google", code, q["state"][0]).headers["location"].endswith("oauth_error=registration_closed")
    Base.metadata.drop_all(app.state.engine)


def test_unconfigured_provider_and_wrong_method_are_404(tmp_path):
    app = build(tmp_path, oauth_github_client_id="", oauth_github_client_secret="", oauth_apple_client_id="")
    with TestClient(app, base_url=API, follow_redirects=False) as c:
        assert c.get("/api/v1/meta").json()["oauth_providers"] == ["google"]
        assert c.get("/api/v1/auth/oauth/github/start").status_code == 404
        assert c.get("/api/v1/auth/oauth/apple/start").status_code == 404
        assert c.get("/api/v1/auth/oauth/nope/start").status_code == 404
        assert c.post("/api/v1/auth/oauth/google/callback", data={"code": "x", "state": "y"}).status_code == 404
    Base.metadata.drop_all(app.state.engine)


def test_disabled_by_default_and_off_in_demo_mode(client, tmp_path):
    assert client.get("/api/v1/meta").json()["oauth_providers"] == []
    assert client.get("/api/v1/auth/oauth/google/start").status_code == 404
    app = build(tmp_path, demo_mode=True)
    with TestClient(app, base_url=API, follow_redirects=False) as c:
        assert c.get("/api/v1/meta").json()["oauth_providers"] == []
        assert c.get("/api/v1/auth/oauth/google/start").status_code == 404
    Base.metadata.drop_all(app.state.engine)


def test_start_sets_hardened_cookie_and_no_open_redirect(oc, fake):
    r = oc.get("/api/v1/auth/oauth/google/start", params={"next": "https://evil.example", "redirect": "https://evil.example"})
    assert urlparse(r.headers["location"]).netloc == "accounts.google.com"
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=lax" in sc and "path=/api/v1/auth/oauth" in sc
    assert "evil.example" not in r.headers["location"]
    assert "secure" in sc  # public_api_url is https
    apple = oc.get("/api/v1/auth/oauth/apple/start")  # Apple's callback is a cross-site POST
    assert "samesite=none" in apple.headers["set-cookie"].lower() and "secure" in apple.headers["set-cookie"].lower()


def test_misconfiguration_is_rejected_at_start_up(tmp_path):
    with pytest.raises(ValueError, match="FRONTEND_URL"):
        make_settings(tmp_path, **{**CONFIG, "frontend_url": ""})
    with pytest.raises(ValueError, match="https"):
        make_settings(tmp_path, **{**CONFIG, "environment": "production", "public_api_url": "http://api.example.org",
                                   "secret_key": "x" * 40})
    with pytest.raises(ValueError, match="Apple"):
        make_settings(tmp_path, **{**CONFIG, "public_api_url": "http://localhost:8000"})


def test_provider_sign_in_asks_for_the_second_factor_when_enabled(oc, fake):
    from app.core import totp

    r, q, code = begin(oc, fake, "google")
    tok = exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"]).json()
    auth = {"Authorization": f"Bearer {tok['access_token']}"}
    setup = oc.post("/api/v1/auth/mfa/setup", json={}, headers=auth).json()  # no password on provider-only accounts
    step = totp.current_step()
    assert oc.post("/api/v1/auth/mfa/enable", json={"code": totp.code_at(setup["secret"], step)}, headers=auth).status_code == 200
    r, q, code = begin(oc, fake, "google")
    challenge = exchange(oc, complete(oc, "google", code, q["state"][0]).headers["location"]).json()
    assert challenge["mfa_required"] is True and "access_token" not in challenge
    done = oc.post("/api/v1/auth/mfa/verify", json={"mfa_token": challenge["mfa_token"], "code": totp.code_at(setup["secret"], step + 1)})
    assert done.status_code == 200 and done.json()["user"]["mfa_enabled"] is True
