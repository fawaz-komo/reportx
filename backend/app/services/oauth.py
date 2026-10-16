"""Sign in with Google, GitHub and Apple (OAuth 2.0 authorization-code flow with PKCE).

Security properties:
  * `state` and the PKCE verifier live in a signed, HttpOnly, short-lived cookie, so a callback is only
    accepted in the browser that started the flow (protects against login CSRF and code injection).
  * Only the provider's *verified* email is accepted.
  * Accounts are keyed by (provider, provider user id), never by email. An email that already belongs to a
    local account is NOT linked automatically, because registration does not verify email addresses and
    automatic linking would let someone pre-register a victim's address and later share the account.
  * Provider tokens are used once to read the identity and are never stored.
  * After sign-in the browser receives a single-use code (60 s, stored hashed), not an access token in a URL.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWK

from app.core.config import Settings
from app.core.errors import AppError

STATE_TTL = 600
CODE_TTL_SECONDS = 60
COOKIE_PREFIX = "rx_oauth_"
APPLE_ISSUER = "https://appleid.apple.com"

PROVIDERS = {
    "google": {
        "label": "Google",
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "userinfo": "https://openidconnect.googleapis.com/v1/userinfo",
        "scope": "openid email profile",
    },
    "github": {
        "label": "GitHub",
        "authorize": "https://github.com/login/oauth/authorize",
        "token": "https://github.com/login/oauth/access_token",
        "user": "https://api.github.com/user",
        "emails": "https://api.github.com/user/emails",
        "scope": "read:user user:email",
    },
    "apple": {
        "label": "Apple",
        "authorize": "https://appleid.apple.com/auth/authorize",
        "token": "https://appleid.apple.com/auth/token",
        "jwks": "https://appleid.apple.com/auth/keys",
        "scope": "name email",
    },
}


class OAuthFailure(AppError):
    """A sign-in failure that is shown to the user as a short code (never provider error text)."""

    status_code = 400
    code = "oauth_failed"

    def __init__(self, reason: str):
        super().__init__("Sign-in with the provider failed.", code=reason)
        self.reason = reason


@dataclass
class ExternalIdentity:
    provider: str
    subject: str
    email: str
    name: str


def make_http_client() -> httpx.Client:
    """Single place that builds the outbound HTTP client (tests replace it with a mock transport)."""
    return httpx.Client(timeout=10.0, follow_redirects=False, headers={"User-Agent": "ReportX"})


def redirect_uri(settings: Settings, provider: str) -> str:
    return f"{settings.public_api_url}/api/v1/auth/oauth/{provider}/callback"


def _client_id(settings: Settings, provider: str) -> str:
    return {"google": settings.oauth_google_client_id, "github": settings.oauth_github_client_id}.get(provider, settings.oauth_apple_client_id)


def _client_credentials(settings: Settings, provider: str) -> tuple[str, str]:
    if provider == "google":
        return settings.oauth_google_client_id, settings.oauth_google_client_secret
    if provider == "github":
        return settings.oauth_github_client_id, settings.oauth_github_client_secret
    return settings.oauth_apple_client_id, apple_client_secret(settings)


def apple_client_secret(settings: Settings) -> str:
    """Apple requires the client secret to be a short-lived ES256 JWT signed with the team's private key."""
    now = int(time.time())
    return jwt.encode(
        {"iss": settings.oauth_apple_team_id, "iat": now, "exp": now + 300, "aud": APPLE_ISSUER, "sub": settings.oauth_apple_client_id},
        settings.oauth_apple_private_key,
        algorithm="ES256",
        headers={"kid": settings.oauth_apple_key_id},
    )


def _challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def begin(settings: Settings, provider: str) -> tuple[str, str]:
    """Return (authorization URL, signed state cookie value)."""
    state, verifier, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(48), secrets.token_urlsafe(24)
    spec = PROVIDERS[provider]
    params = {
        "client_id": _client_id(settings, provider),
        "redirect_uri": redirect_uri(settings, provider),
        "response_type": "code",
        "scope": spec["scope"],
        "state": state,
        "code_challenge": _challenge(verifier),
        "code_challenge_method": "S256",
    }
    if provider == "google":
        params["prompt"] = "select_account"
    if provider == "apple":
        params["response_mode"] = "form_post"  # required by Apple when asking for name or email
        params["nonce"] = nonce
    cookie = jwt.encode(
        {"p": provider, "s": state, "v": verifier, "n": nonce, "exp": int(time.time()) + STATE_TTL},
        settings.secret_key,
        algorithm="HS256",
    )
    return f"{spec['authorize']}?{urlencode(params)}", cookie


def read_state(settings: Settings, provider: str, cookie: str | None, state: str | None) -> dict[str, str]:
    if not cookie or not state:
        raise OAuthFailure("state_missing")
    try:
        data = jwt.decode(cookie, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise OAuthFailure("state_expired")
    if data.get("p") != provider or not secrets.compare_digest(str(data.get("s", "")), state):
        raise OAuthFailure("state_mismatch")
    return data


def _post_token(client: httpx.Client, settings: Settings, provider: str, code: str, verifier: str) -> dict[str, Any]:
    client_id, secret = _client_credentials(settings, provider)
    try:
        r = client.post(
            PROVIDERS[provider]["token"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri(settings, provider),
                "client_id": client_id,
                "client_secret": secret,
                "code_verifier": verifier,
            },
            headers={"Accept": "application/json"},
        )
        body = r.json()
    except (httpx.HTTPError, ValueError):
        raise OAuthFailure("provider_unreachable")
    if r.status_code != 200 or not isinstance(body, dict) or body.get("error"):
        raise OAuthFailure("code_rejected")
    return body


def _bearer_get(client: httpx.Client, url: str, token: str) -> Any:
    try:
        r = client.get(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        if r.status_code != 200:
            raise OAuthFailure("profile_unavailable")
        return r.json()
    except (httpx.HTTPError, ValueError):
        raise OAuthFailure("provider_unreachable")


def _truthy(value: Any) -> bool:
    return value is True or (isinstance(value, str) and value.lower() == "true")


def fetch_identity(settings: Settings, provider: str, code: str, state_data: dict[str, str], apple_user: str | None = None) -> ExternalIdentity:
    with make_http_client() as client:
        tokens = _post_token(client, settings, provider, code, state_data["v"])
        if provider == "google":
            access = tokens.get("access_token")
            if not access:
                raise OAuthFailure("code_rejected")
            info = _bearer_get(client, PROVIDERS["google"]["userinfo"], access)
            email, subject = str(info.get("email") or ""), str(info.get("sub") or "")
            if not subject or not email or not _truthy(info.get("email_verified")):
                raise OAuthFailure("email_unverified")
            return ExternalIdentity("google", subject, email.lower(), str(info.get("name") or ""))
        if provider == "github":
            access = tokens.get("access_token")
            if not access:
                raise OAuthFailure("code_rejected")
            user = _bearer_get(client, PROVIDERS["github"]["user"], access)
            emails = _bearer_get(client, PROVIDERS["github"]["emails"], access)
            subject = str(user.get("id") or "")
            primary = next((e for e in emails if isinstance(e, dict) and e.get("primary") and e.get("verified")), None) if isinstance(emails, list) else None
            if not subject or not primary or not primary.get("email"):
                raise OAuthFailure("email_unverified")
            return ExternalIdentity("github", subject, str(primary["email"]).lower(), str(user.get("name") or user.get("login") or ""))
        return _apple_identity(client, settings, tokens, state_data, apple_user)


def _apple_identity(client: httpx.Client, settings: Settings, tokens: dict[str, Any], state_data: dict[str, str], apple_user: str | None) -> ExternalIdentity:
    id_token = tokens.get("id_token")
    if not id_token:
        raise OAuthFailure("code_rejected")
    try:
        kid = jwt.get_unverified_header(id_token).get("kid")
        r = client.get(PROVIDERS["apple"]["jwks"])
        keys = r.json().get("keys", []) if r.status_code == 200 else []
        jwk = next((k for k in keys if k.get("kid") == kid), None)
        if jwk is None:
            raise OAuthFailure("token_invalid")
        claims = jwt.decode(
            id_token, PyJWK(jwk).key, algorithms=["RS256"], audience=settings.oauth_apple_client_id, issuer=APPLE_ISSUER,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except OAuthFailure:
        raise
    except (jwt.PyJWTError, httpx.HTTPError, ValueError):
        raise OAuthFailure("token_invalid")
    if not secrets.compare_digest(str(claims.get("nonce", "")), state_data["n"]):
        raise OAuthFailure("state_mismatch")
    email = str(claims.get("email") or "").lower()
    if not email or not _truthy(claims.get("email_verified")):
        raise OAuthFailure("email_unverified")
    name = ""
    if apple_user:  # Apple sends the name only on the very first authorization, as a JSON form field
        try:
            import json

            n = json.loads(apple_user).get("name", {})
            name = " ".join(x for x in (n.get("firstName"), n.get("lastName")) if x)
        except (ValueError, AttributeError):
            name = ""
    return ExternalIdentity("apple", str(claims["sub"]), email, name)


# ---------------------------------------------------------------------------- one-time browser code


def new_login_code() -> tuple[str, str, datetime]:
    code = secrets.token_urlsafe(32)
    return code, hash_code(code), datetime.now(timezone.utc) + timedelta(seconds=CODE_TTL_SECONDS)


def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()
