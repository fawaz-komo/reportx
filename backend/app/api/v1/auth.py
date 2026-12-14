from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, SettingsDep
from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError, UnauthorizedError, ValidationFailed
from app.core.logging import audit
from app.core.ratelimit import client_ip
from app.core import totp
from app.core.security import create_access_token, decode_mfa_token, hash_password, needs_rehash, verify_password
from app.models import MfaRecoveryCode, User
from app.services import mfa
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    MfaChallenge,
    MfaCodeRequest,
    MfaDisableRequest,
    MfaEnableResponse,
    MfaRecoveryCodesResponse,
    MfaSetupRequest,
    MfaSetupResponse,
    MfaStatus,
    MfaVerifyRequest,
    Preferences,
    RegisterRequest,
    TokenResponse,
    UserRead,
    UserUpdate,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _token_response(user: User, settings) -> TokenResponse:
    token, expires = create_access_token(
        user_id=user.id, token_version=user.token_version, secret=settings.secret_key, minutes=settings.access_token_minutes
    )
    return TokenResponse(access_token=token, expires_at=expires, user=UserRead.model_validate(user))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, summary="Create an account")
def register(body: RegisterRequest, request: Request, db: DbSession, settings: SettingsDep):
    if not settings.allow_registration:
        raise ForbiddenError("Registration is disabled on this server.")
    request.app.state.limiters["register"].check(f"register:{client_ip(request)}")
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise ConflictError("An account with this email already exists.", code="email_taken")
    user = User(
        email=email,
        display_name=body.display_name,
        organization=body.organization or None,
        password_hash=hash_password(body.password),
        preferences=Preferences().model_dump(),
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    audit(user.id, "register", "user", user.id)
    return _token_response(user, settings)


@router.post(
    "/login",
    response_model=TokenResponse | MfaChallenge,
    summary="Sign in and receive an access token, or a two-factor challenge when the account has it on",
)
def login(body: LoginRequest, request: Request, db: DbSession, settings: SettingsDep):
    limiters = request.app.state.limiters
    ip = client_ip(request)
    email = body.email.lower()
    limiters["login"].check(f"login:ip:{ip}")
    limiters["login"].check(f"login:acct:{ip}:{email}")
    limiters["login_account"].check(f"login:acct:{email}")  # caps guessing spread over many addresses
    user = db.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, user.password_hash if user else None)
    if user is None or not ok or not user.is_active:
        audit(None, "login_failed", "user", None, ip=ip)
        raise UnauthorizedError("Incorrect email or password.")
    if user.password_hash and needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    if user.mfa_enabled:
        db.commit()
        audit(user.id, "login_mfa_challenge", "user", user.id)
        return mfa.challenge(user, settings)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(user.id, "login", "user", user.id)
    return _token_response(user, settings)


_MFA_EXPIRED = "Your sign-in attempt expired. Please sign in again."


@router.post("/mfa/verify", response_model=TokenResponse, summary="Finish a two-factor sign-in with a code")
def mfa_verify(body: MfaVerifyRequest, request: Request, db: DbSession, settings: SettingsDep):
    limiters = request.app.state.limiters
    ip = client_ip(request)
    limiters["login"].check(f"mfa:ip:{ip}")
    payload = decode_mfa_token(body.mfa_token, settings.secret_key)
    if payload is None:
        raise UnauthorizedError(_MFA_EXPIRED)
    limiters["mfa"].check(f"mfa:acct:{payload['sub']}")
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active or user.token_version != payload.get("tv") or not user.mfa_enabled:
        raise UnauthorizedError(_MFA_EXPIRED)
    method = mfa.verify_code(db, user, body.code, settings)
    if method is None:
        db.rollback()
        audit(user.id, "mfa_failed", "user", user.id, ip=ip)
        raise ValidationFailed("That code is not valid. Check your authenticator app, or use a recovery code.", field="code")
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(user.id, "login", "user", user.id, mfa=method)
    return _token_response(user, settings)


@router.post("/demo-login", response_model=TokenResponse, summary="Sign in as the demo user (demo mode only)")
def demo_login(request: Request, db: DbSession, settings: SettingsDep):
    if not settings.demo_mode:
        raise NotFoundError("Resource")
    request.app.state.limiters["login"].check(f"login:ip:{client_ip(request)}")
    user = db.scalar(select(User).where(User.email == settings.demo_email.lower()))
    if user is None or not user.is_active:
        raise AppError("The demo data has not been set up on this server yet.", code="demo_unavailable", status_code=503)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(user.id, "demo_login", "user", user.id)
    return _token_response(user, settings)


@router.get("/me", response_model=UserRead, summary="Current user")
def me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserRead, summary="Update profile and preferences")
def update_me(body: UserUpdate, db: DbSession, user: CurrentUser):
    data = body.model_dump(exclude_unset=True)
    if "display_name" in data and data["display_name"] is None:
        raise ValidationFailed("This field cannot be null.", field="display_name")
    if "preferences" in data:
        user.preferences = body.preferences.model_dump() if body.preferences else Preferences().model_dump()
        data.pop("preferences")
    for key, value in data.items():
        setattr(user, key, value or None if key == "organization" else value)
    db.commit()
    audit(user.id, "update", "user", user.id)
    return user


@router.post("/change-password", response_model=TokenResponse, summary="Change password (invalidates other sessions)")
def change_password(body: ChangePasswordRequest, db: DbSession, user: CurrentUser, settings: SettingsDep, request: Request):
    request.app.state.limiters["login"].check(f"chpw:{user.id}")
    if not user.password_hash:
        raise ValidationFailed("This account signs in through an external provider and has no password.", field="current_password")
    if not verify_password(body.current_password, user.password_hash):
        raise ValidationFailed("Current password is incorrect.", field="current_password")
    if body.new_password == body.current_password:
        raise ValidationFailed("The new password must be different from the current one.", field="new_password")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    db.commit()
    audit(user.id, "change_password", "user", user.id)
    return _token_response(user, settings)


# ----------------------------------------------------------------------------- two-factor settings


def _check_password(user: User, password: str | None) -> None:
    """Re-authenticate before security changes. Provider-only accounts have no password to ask for."""
    if user.password_hash and not verify_password(password or "", user.password_hash):
        raise ValidationFailed("Password is incorrect.", field="password")


def _recovery_left(db, user: User) -> int:
    return db.scalar(
        select(func.count()).select_from(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id, MfaRecoveryCode.used_at.is_(None))
    ) or 0


@router.get("/mfa", response_model=MfaStatus, summary="Two-factor authentication status")
def mfa_status(db: DbSession, user: CurrentUser):
    return MfaStatus(enabled=user.mfa_enabled, enabled_at=user.mfa_enabled_at, recovery_codes_left=_recovery_left(db, user))


@router.post("/mfa/setup", response_model=MfaSetupResponse, summary="Start two-factor setup: get a secret and QR code")
def mfa_setup(body: MfaSetupRequest, request: Request, db: DbSession, user: CurrentUser, settings: SettingsDep):
    request.app.state.limiters["mfa"].check(f"mfa:setup:{user.id}")
    if user.mfa_enabled:
        raise ConflictError("Two-factor authentication is already on. Turn it off first to set up a new authenticator.", code="mfa_enabled")
    _check_password(user, body.password)
    secret = totp.generate_secret()
    user.mfa_pending_secret = totp.encrypt_secret(secret, settings.secret_key)
    db.commit()
    audit(user.id, "mfa_setup", "user", user.id)
    uri = totp.provisioning_uri(secret, user.email, settings.mfa_issuer)
    return MfaSetupResponse(secret=secret, otpauth_uri=uri, qr_svg=mfa.qr_svg(uri))


@router.post("/mfa/enable", response_model=MfaEnableResponse, summary="Confirm setup with a code and turn two-factor on")
def mfa_enable(body: MfaCodeRequest, request: Request, db: DbSession, user: CurrentUser, settings: SettingsDep):
    request.app.state.limiters["mfa"].check(f"mfa:acct:{user.id}")
    if user.mfa_enabled:
        raise ConflictError("Two-factor authentication is already on.", code="mfa_enabled")
    secret = totp.decrypt_secret(user.mfa_pending_secret, settings.secret_key) if user.mfa_pending_secret else None
    if secret is None:
        raise ValidationFailed("Start the setup again to get a new QR code.", field="code")
    step = totp.match_step(secret, totp.normalize_code(body.code))
    if step is None:
        raise ValidationFailed("That code is not valid. Check the time on your phone and try the next code.", field="code")
    user.mfa_secret = user.mfa_pending_secret
    user.mfa_pending_secret = None
    user.mfa_enabled_at = datetime.now(timezone.utc)
    user.mfa_last_step = step
    codes = mfa.issue_recovery_codes(db, user)
    user.token_version += 1  # other sessions were opened without the second factor
    db.commit()
    audit(user.id, "mfa_enable", "user", user.id)
    return MfaEnableResponse(recovery_codes=codes, token=_token_response(user, settings))


@router.post("/mfa/disable", response_model=UserRead, summary="Turn two-factor authentication off")
def mfa_disable(body: MfaDisableRequest, request: Request, db: DbSession, user: CurrentUser, settings: SettingsDep):
    request.app.state.limiters["mfa"].check(f"mfa:acct:{user.id}")
    if not user.mfa_enabled:
        raise ConflictError("Two-factor authentication is not on.", code="mfa_disabled")
    _check_password(user, body.password)
    if mfa.verify_code(db, user, body.code, settings) is None:
        db.rollback()
        raise ValidationFailed("That code is not valid.", field="code")
    mfa.clear(db, user)
    db.commit()
    audit(user.id, "mfa_disable", "user", user.id)
    return user


@router.post("/mfa/recovery-codes", response_model=MfaRecoveryCodesResponse, summary="Replace all recovery codes")
def mfa_recovery_codes(body: MfaCodeRequest, request: Request, db: DbSession, user: CurrentUser, settings: SettingsDep):
    request.app.state.limiters["mfa"].check(f"mfa:acct:{user.id}")
    if not user.mfa_enabled:
        raise ConflictError("Two-factor authentication is not on.", code="mfa_disabled")
    if mfa.verify_code(db, user, body.code, settings) is None:
        db.rollback()
        raise ValidationFailed("That code is not valid.", field="code")
    codes = mfa.issue_recovery_codes(db, user)
    db.commit()
    audit(user.id, "mfa_recovery_codes", "user", user.id)
    return MfaRecoveryCodesResponse(recovery_codes=codes)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out of all sessions")
def logout(db: DbSession, user: CurrentUser, settings: SettingsDep):
    # The demo account is shared, so signing out must not revoke other visitors' sessions.
    if not settings.demo_mode:
        user.token_version += 1
        db.commit()
    audit(user.id, "logout", "user", user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
