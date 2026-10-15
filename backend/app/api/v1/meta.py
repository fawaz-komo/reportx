from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/meta", tags=["Meta"])


@router.get("", summary="Public server information (no authentication)")
def server_meta(request: Request):
    """Lets the UI know whether this is a read-only demo and whether sign-up is open."""
    settings = request.app.state.settings
    return {
        "version": request.app.version,
        "demo_mode": settings.demo_mode,
        "registration_open": settings.allow_registration and not settings.demo_mode,
        "oauth_providers": settings.oauth_providers,
    }
