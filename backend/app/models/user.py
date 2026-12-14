from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin, UTCDateTime


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    organization: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # NULL for accounts that only sign in through an external provider (no password exists).
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Bumped on password change / sign-out everywhere; tokens carrying an older value are rejected.
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # Two-factor authentication (TOTP). Secrets are encrypted with a key derived from SECRET_KEY.
    mfa_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mfa_pending_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)  # set up but not yet confirmed
    mfa_enabled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    mfa_last_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # last TOTP step accepted (no replay)

    @property
    def has_password(self) -> bool:
        return self.password_hash is not None

    @property
    def mfa_enabled(self) -> bool:
        return self.mfa_enabled_at is not None and self.mfa_secret is not None

    assessments = relationship("Assessment", back_populates="owner", cascade="all, delete-orphan", passive_deletes=True)
