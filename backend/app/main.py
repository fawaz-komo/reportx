"""ReportX API application factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.router import api_router
from app.core.config import API_PREFIX, Settings, get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.ratelimit import RateLimiter
from app.services.integrity import register_integrity_hooks
from app.services.storage import storage_root

logger = logging.getLogger("reportx")

DESCRIPTION = """
REST API for **ReportX**, a knowledge and evidence platform for penetration testers.

* Every endpoint requires a bearer token except `/health`, `/meta`, `/auth/register`, `/auth/login`,
  `/auth/demo-login` (demo instances only) and the `/auth/oauth/*` sign-in flow.
* Every record is scoped to an assessment owned by the caller; foreign ids return `404`.
* Errors share one shape: `{"error": {"code", "message", "details", "request_id"}}`.
* Lists are paginated (`page`, `page_size`) and support filtering/sorting where documented.
* AI-assisted features are **not implemented** and no endpoint calls an AI provider.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)
    register_integrity_hooks()

    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        storage_root(settings)
        logger.info("ReportX API starting", extra={"environment": settings.environment})
        yield
        engine.dispose()

    app = FastAPI(
        title="ReportX API",
        version="0.3.0",
        description=DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_on else None,
        openapi_url="/openapi.json" if settings.docs_on else None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.limiters = {
        "login": RateLimiter(*settings.login_rate, enabled=settings.rate_limit_enabled),
        "login_account": RateLimiter(*settings.login_account_rate, enabled=settings.rate_limit_enabled),
        "mfa": RateLimiter(*settings.mfa_rate, enabled=settings.rate_limit_enabled),
        "register": RateLimiter(*settings.register_rate, enabled=settings.rate_limit_enabled),
        "upload": RateLimiter(*settings.upload_rate, enabled=settings.rate_limit_enabled),
    }

    register_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition", "X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware, upload_limit_bytes=settings.max_upload_bytes)

    @app.get("/health", tags=["Health"], summary="Liveness and database check")
    def health():
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            logger.exception("Health check failed")

            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ok", "version": app.version, "ai_enabled": False}

    app.include_router(api_router, prefix=API_PREFIX)
    return app


def _default_app() -> FastAPI:  # pragma: no cover - used by `uvicorn app.main:app`
    return create_app()


def __getattr__(name: str):  # pragma: no cover
    if name == "app":
        global app
        app = _default_app()
        return app
    raise AttributeError(name)
