from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.common import Name120, ORMModel, StrictModel

PAGE_SIZES = (10, 25, 50, 100)


class Preferences(StrictModel):
    """Preferences that the application really uses."""

    page_size: Literal[10, 25, 50, 100] = 25
    report_author: str = Field("", max_length=120)  # default author for new reports


class RegisterRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    display_name: Name120
    organization: str | None = Field(None, max_length=120)

    @model_validator(mode="after")
    def _password_not_email(self) -> "RegisterRequest":
        if self.password.lower() == str(self.email).lower():
            raise ValueError("Password must not be the same as the email address.")
        return self


class LoginRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserRead(ORMModel):
    id: str
    email: str
    display_name: str
    organization: str | None
    preferences: dict
    created_at: datetime
    last_login_at: datetime | None
    has_password: bool = True

    @field_validator("preferences", mode="before")
    @classmethod
    def _merge_defaults(cls, value):
        return Preferences(**{k: v for k, v in (value or {}).items() if k in Preferences.model_fields}).model_dump()


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserRead


class UserUpdate(StrictModel):
    display_name: Name120 | None = None
    organization: str | None = Field(None, max_length=120)
    preferences: Preferences | None = None


class ChangePasswordRequest(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
