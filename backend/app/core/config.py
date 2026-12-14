"""Application settings, loaded from environment variables (and an optional .env file)."""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

logger = logging.getLogger("reportx.config")

API_PREFIX = "/api/v1"
MIN_SECRET_LENGTH = 32


def _parse_rate(value: str) -> tuple[int, int]:
    """Parse "10/60" (attempts/window-seconds) into a tuple."""
    try:
        limit, window = value.split("/", 1)
        parsed = (int(limit), int(window))
    except ValueError as exc:  # pragma: no cover - defensive
        raise ValueError(f"Invalid rate limit {value!r}; expected 'count/seconds'") from exc
    if parsed[0] < 1 or parsed[1] < 1:
        raise ValueError(f"Invalid rate limit {value!r}; values must be positive")
    return parsed


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "production", "test"] = "development"
    database_url: str = "sqlite:///./data/reportx.db"
    secret_key: str = ""
    access_token_minutes: int = Field(60, ge=1, le=60 * 24 * 7)
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    storage_dir: Path = Path("./data/evidence")
    max_upload_mb: int = Field(25, ge=1, le=1024)
    allow_registration: bool = True
    rate_limit_enabled: bool = True
    login_rate_limit: str = "10/60"
    register_rate_limit: str = "5/60"
    upload_rate_limit: str = "60/60"
    login_account_rate_limit: str = "30/900"  # per account, across all addresses
    mfa_rate_limit: str = "5/300"  # two-factor code attempts per account
    # Shown in authenticator apps next to the account name.
    mfa_issuer: str = Field("ReportX", min_length=1, max_length=60)
    trust_proxy_headers: bool = False
    # Number of reverse proxies you operate in front of the app. The client address is taken that many
    # entries from the right of X-Forwarded-For, because only the entries your own proxies appended are trustworthy.
    trusted_proxy_hops: int = Field(1, ge=1, le=10)
    # Interactive API docs and the OpenAPI schema. Default: on in development, off in production.
    docs_enabled: bool | None = None
    log_level: str = "INFO"
    log_json: bool = True
    ai_enabled: bool = False
    # Public read-only demo: blocks every write, closes registration and offers one-click demo sign-in.
    demo_mode: bool = False
    demo_email: str = "demo@reportx.example"

    # Optional sign-in with Google, GitHub and Apple. A provider is offered only when fully configured.
    # PUBLIC_API_URL is this server's public origin (used to build the provider callback URL);
    # FRONTEND_URL is the web app's origin (where the browser is sent after sign-in).
    public_api_url: str = ""
    frontend_url: str = ""
    oauth_google_client_id: str = ""
    oauth_google_client_secret: str = ""
    oauth_github_client_id: str = ""
    oauth_github_client_secret: str = ""
    oauth_apple_client_id: str = ""  # the Apple "Services ID"
    oauth_apple_team_id: str = ""
    oauth_apple_key_id: str = ""
    oauth_apple_private_key: str = ""  # PEM contents of the .p8 key; "\n" sequences are accepted

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("login_rate_limit", "login_account_rate_limit", "mfa_rate_limit", "register_rate_limit", "upload_rate_limit")
    @classmethod
    def _check_rate(cls, value: str) -> str:
        _parse_rate(value)
        return value

    @field_validator("ai_enabled")
    @classmethod
    def _ai_must_stay_off(cls, value: bool) -> bool:
        if value:
            raise ValueError(
                "AI_ENABLED=true is not supported: no AI provider integration is implemented in this release."
            )
        return value

    @property
    def oauth_providers(self) -> list[str]:
        if self.demo_mode:
            return []  # the public demo uses its own shared account only
        out = []
        if self.oauth_google_client_id and self.oauth_google_client_secret:
            out.append("google")
        if self.oauth_github_client_id and self.oauth_github_client_secret:
            out.append("github")
        if self.oauth_apple_client_id and self.oauth_apple_team_id and self.oauth_apple_key_id and self.oauth_apple_private_key:
            out.append("apple")
        return out

    def finalize(self) -> "Settings":
        """Apply environment-specific safety checks. Called once at app start-up."""
        if self.demo_mode:
            self.allow_registration = False
        self.public_api_url = self.public_api_url.strip().rstrip("/")
        self.frontend_url = self.frontend_url.strip().rstrip("/")
        self.oauth_apple_private_key = self.oauth_apple_private_key.replace("\\n", "\n")
        if self.oauth_providers:
            for name, value in (("PUBLIC_API_URL", self.public_api_url), ("FRONTEND_URL", self.frontend_url)):
                if not value.startswith(("https://", "http://")):
                    raise ValueError(f"{name} must be set to an http(s) URL when a sign-in provider is configured.")
                if self.environment == "production" and not value.startswith("https://"):
                    raise ValueError(f"{name} must use https in production when a sign-in provider is configured.")
            if "apple" in self.oauth_providers and not self.public_api_url.startswith("https://"):
                raise ValueError("Sign in with Apple requires PUBLIC_API_URL to be an https URL.")
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed.")
        if self.environment == "production":
            if len(self.secret_key) < MIN_SECRET_LENGTH:
                raise ValueError(f"SECRET_KEY must be set to at least {MIN_SECRET_LENGTH} characters in production.")
        elif not self.secret_key:
            self.secret_key = secrets.token_urlsafe(48)
            logger.warning(
                "SECRET_KEY is not set; generated an ephemeral key. Sessions will not survive a restart."
            )
        elif len(self.secret_key) < MIN_SECRET_LENGTH and self.environment != "test":
            logger.warning("SECRET_KEY is shorter than %d characters.", MIN_SECRET_LENGTH)
        return self

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def login_rate(self) -> tuple[int, int]:
        return _parse_rate(self.login_rate_limit)

    @property
    def login_account_rate(self) -> tuple[int, int]:
        return _parse_rate(self.login_account_rate_limit)

    @property
    def mfa_rate(self) -> tuple[int, int]:
        return _parse_rate(self.mfa_rate_limit)

    @property
    def docs_on(self) -> bool:
        return self.docs_enabled if self.docs_enabled is not None else self.environment != "production"

    @property
    def register_rate(self) -> tuple[int, int]:
        return _parse_rate(self.register_rate_limit)

    @property
    def upload_rate(self) -> tuple[int, int]:
        return _parse_rate(self.upload_rate_limit)


@lru_cache
def get_settings() -> Settings:
    return Settings().finalize()
