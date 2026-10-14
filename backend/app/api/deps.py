"""Shared FastAPI dependencies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.db import get_db
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False, description="Access token from POST /api/v1/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_current_user(
    request: Request,
    db: DbSession,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError()
    payload = decode_access_token(credentials.credentials, settings.secret_key)
    if payload is None:
        raise UnauthorizedError("Your session is invalid or has expired. Please sign in again.")
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active or user.token_version != payload.get("tv"):
        raise UnauthorizedError("Your session is invalid or has expired. Please sign in again.")
    request.state.user_id = user.id
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DEMO_WRITABLE_PATHS = {"/api/v1/auth/login", "/api/v1/auth/demo-login", "/api/v1/auth/logout"}


def demo_read_only_guard(request: Request, settings: SettingsDep) -> None:
    """In demo mode the server refuses every write except signing in and out. This is enforced here,
    not in the UI, so hiding buttons is never the protection."""
    if settings.demo_mode and request.method not in SAFE_METHODS and request.url.path not in DEMO_WRITABLE_PATHS:
        raise ForbiddenError(
            "This is a read-only public demo, so changes are disabled. Run ReportX yourself to create and edit data.",
            code="demo_read_only",
        )


@dataclass
class PageParams:
    page: int
    page_size: int


def page_params(
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 25,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


Pagination = Annotated[PageParams, Depends(page_params)]
SortOrder = Annotated[Literal["asc", "desc"], Query()]
