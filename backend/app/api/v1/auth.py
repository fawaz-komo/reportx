from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, SettingsDep
from app.core.errors import AppError, ConflictError, ForbiddenError, NotFoundError, UnauthorizedError, ValidationFailed
from app.core.logging import audit
from app.core.ratelimit import client_ip
from app.core.security import create_access_token, hash_password, needs_rehash, verify_password
from app.models import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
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


@router.post("/login", response_model=TokenResponse, summary="Sign in and receive an access token")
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
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    audit(user.id, "login", "user", user.id)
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


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out of all sessions")
def logout(db: DbSession, user: CurrentUser, settings: SettingsDep):
    # The demo account is shared, so signing out must not revoke other visitors' sessions.
    if not settings.demo_mode:
        user.token_version += 1
        db.commit()
    audit(user.id, "logout", "user", user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
