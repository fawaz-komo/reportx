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
    mfa_enabled: bool = False

    @field_validator("preferences", mode="before")
    @classmethod
    def _merge_defaults(cls, value):
        return Preferences(**{k: v for k, v in (value or {}).items() if k in Preferences.model_fields}).model_dump()


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserRead


class MfaChallenge(BaseModel):
    """Returned instead of a token when the account has two-factor authentication on."""

    mfa_required: Literal[True] = True
    mfa_token: str
    expires_at: datetime


class MfaVerifyRequest(StrictModel):
    mfa_token: str = Field(min_length=10, max_length=2000)
    code: str = Field(min_length=6, max_length=32, description="6-digit authenticator code or a recovery code")


class MfaSetupRequest(StrictModel):
    password: str | None = Field(None, max_length=128, description="Required when the account has a password")


class MfaSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str = Field(description="The otpauth URI as an SVG QR code")


class MfaCodeRequest(StrictModel):
    code: str = Field(min_length=6, max_length=32)


class MfaDisableRequest(StrictModel):
    code: str = Field(min_length=6, max_length=32)
    password: str | None = Field(None, max_length=128, description="Required when the account has a password")


class MfaEnableResponse(BaseModel):
    recovery_codes: list[str]
    token: TokenResponse


class MfaRecoveryCodesResponse(BaseModel):
    recovery_codes: list[str]


class MfaStatus(BaseModel):
    enabled: bool
    enabled_at: datetime | None
    recovery_codes_left: int


class UserUpdate(StrictModel):
    display_name: Name120 | None = None
    organization: str | None = Field(None, max_length=120)
    preferences: Preferences | None = None


class ChangePasswordRequest(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
