from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update

from app.api.deps import DbSession, SettingsDep
from app.api.v1.auth import _token_response
from app.core.errors import NotFoundError, UnauthorizedError
from app.core.logging import audit
from app.core.ratelimit import client_ip
from app.models import OAuthIdentity, OAuthLoginCode, User
from app.schemas.auth import MfaChallenge, Preferences, TokenResponse
from app.services import mfa
from app.services import oauth as svc

router = APIRouter(prefix="/auth/oauth", tags=["Authentication"])


def _provider(settings, provider: str) -> str:
    if provider not in svc.PROVIDERS or provider not in settings.oauth_providers:
        raise NotFoundError("Sign-in provider")
    return provider


def _cookie_name(provider: str) -> str:
    return f"{svc.COOKIE_PREFIX}{provider}"


def _cookie_path() -> str:
    return "/api/v1/auth/oauth"


def _back(settings, *, code: str | None = None, error: str | None = None, provider: str | None = None) -> RedirectResponse:
    """Send the browser back to the web app. The target comes from configuration only (never from the request)."""
    if code:
        resp = RedirectResponse(f"{settings.frontend_url}/auth/callback#{urlencode({'code': code})}", status_code=303)
    else:
        resp = RedirectResponse(f"{settings.frontend_url}/login#{urlencode({'oauth_error': error or 'oauth_failed'})}", status_code=303)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if provider:
        resp.delete_cookie(_cookie_name(provider), path=_cookie_path())
    return resp


@router.get("/{provider}/start", summary="Begin sign-in with an external provider (browser redirect)")
def start(provider: str, request: Request, settings: SettingsDep):
    _provider(settings, provider)
    request.app.state.limiters["login"].check(f"oauth:start:{client_ip(request)}")
    url, cookie = svc.begin(settings, provider)
    resp = RedirectResponse(url, status_code=303)
    secure = settings.public_api_url.startswith("https://")
    resp.set_cookie(
        _cookie_name(provider), cookie, max_age=svc.STATE_TTL, path=_cookie_path(), httponly=True, secure=secure,
        # Apple answers with a cross-site POST, which only carries a SameSite=None cookie (that requires https).
        samesite="none" if provider == "apple" and secure else "lax",
    )
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _finish(request: Request, db, settings, provider: str, code: str | None, state: str | None, error: str | None, apple_user: str | None):
    request.app.state.limiters["login"].check(f"oauth:cb:{client_ip(request)}")
    cookie = request.cookies.get(_cookie_name(provider))
    if error or not code:
        return _back(settings, error="access_denied" if error == "access_denied" else "oauth_failed", provider=provider)
    try:
        data = svc.read_state(settings, provider, cookie, state)
        identity = svc.fetch_identity(settings, provider, code, data, apple_user)
        user = _resolve_user(db, settings, identity)
    except svc.OAuthFailure as exc:
        audit(None, "oauth_failed", "user", None, provider=provider, reason=exc.reason, ip=client_ip(request))
        return _back(settings, error=exc.reason, provider=provider)
    # Opportunistic cleanup, then issue the single-use code the web app will exchange.
    db.execute(delete(OAuthLoginCode).where(OAuthLoginCode.expires_at < datetime.now(timezone.utc)))
    plain, hashed, expires = svc.new_login_code()
    db.add(OAuthLoginCode(code_hash=hashed, user_id=user.id, expires_at=expires))
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(user.id, "oauth_login", "user", user.id, provider=provider)
    return _back(settings, code=plain, provider=provider)


def _resolve_user(db, settings, ident: svc.ExternalIdentity) -> User:
    link = db.scalar(select(OAuthIdentity).where(OAuthIdentity.provider == ident.provider, OAuthIdentity.subject == ident.subject))
    if link is not None:
        user = db.get(User, link.user_id)
        if user is None or not user.is_active:
            raise svc.OAuthFailure("account_disabled")
        return user
    if db.scalar(select(User.id).where(User.email == ident.email)):
        # Never attach a provider to an existing account just because the email matches (see services/oauth.py).
        raise svc.OAuthFailure("email_in_use")
    if not settings.allow_registration:
        raise svc.OAuthFailure("registration_closed")
    name = (ident.name or ident.email.split("@")[0]).strip()[:120] or "ReportX user"
    user = User(email=ident.email, display_name=name, password_hash=None, preferences=Preferences().model_dump())
    db.add(user)
    db.flush()
    db.add(OAuthIdentity(user_id=user.id, provider=ident.provider, subject=ident.subject, email=ident.email))
    audit(user.id, "register", "user", user.id, provider=ident.provider)
    return user


@router.get("/{provider}/callback", summary="Provider redirects here (Google, GitHub)")
def callback_get(
    provider: str, request: Request, db: DbSession, settings: SettingsDep,
    code: Annotated[str | None, Query(max_length=2048)] = None,
    state: Annotated[str | None, Query(max_length=256)] = None,
    error: Annotated[str | None, Query(max_length=100)] = None,
):
    _provider(settings, provider)
    if provider == "apple":
        raise NotFoundError("Resource")  # Apple uses the POST form below
    return _finish(request, db, settings, provider, code, state, error, None)


@router.post("/{provider}/callback", summary="Apple redirects here with a form POST")
def callback_post(
    provider: str, request: Request, db: DbSession, settings: SettingsDep,
    code: Annotated[str | None, Form(max_length=2048)] = None,
    state: Annotated[str | None, Form(max_length=256)] = None,
    error: Annotated[str | None, Form(max_length=100)] = None,
    user: Annotated[str | None, Form(max_length=2000)] = None,
):
    _provider(settings, provider)
    if provider != "apple":
        raise NotFoundError("Resource")
    return _finish(request, db, settings, provider, code, state, error, user)


class ExchangeRequest(BaseModel):
    code: str = Field(min_length=10, max_length=200)


@router.post(
    "/exchange",
    response_model=TokenResponse | MfaChallenge,
    summary="Swap the single-use code for an access token, or a two-factor challenge",
)
def exchange(body: ExchangeRequest, request: Request, db: DbSession, settings: SettingsDep):
    request.app.state.limiters["login"].check(f"oauth:xchg:{client_ip(request)}")
    now = datetime.now(timezone.utc)
    # Atomic single use: only one request can flip used_at from NULL.
    result = db.execute(
        update(OAuthLoginCode)
        .where(OAuthLoginCode.code_hash == svc.hash_code(body.code), OAuthLoginCode.used_at.is_(None), OAuthLoginCode.expires_at > now)
        .values(used_at=now)
    )
    if result.rowcount != 1:
        db.rollback()
        raise UnauthorizedError("This sign-in link has expired or was already used. Please try again.")
    row = db.scalar(select(OAuthLoginCode).where(OAuthLoginCode.code_hash == svc.hash_code(body.code)))
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        db.rollback()
        raise UnauthorizedError("This account is not available.")
    db.commit()
    if user.mfa_enabled:
        return mfa.challenge(user, settings)
    return _token_response(user, settings)
