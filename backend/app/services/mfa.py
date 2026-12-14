"""Two-factor authentication: checking codes, issuing recovery codes and sign-in challenges."""

from __future__ import annotations

import io
import logging
from datetime import datetime, timezone
from typing import Literal

import segno
from sqlalchemy import delete, or_, update
from sqlalchemy.orm import Session

from app.core import totp
from app.core.config import Settings
from app.core.security import create_mfa_token
from app.models import MfaRecoveryCode, User
from app.schemas.auth import MfaChallenge

log = logging.getLogger(__name__)


def verify_code(db: Session, user: User, code: str, settings: Settings) -> Literal["totp", "recovery"] | None:
    """Check an authenticator code or a recovery code and spend it. The caller commits.

    Both paths use a conditional UPDATE, so a code cannot be accepted twice even by concurrent requests:
    a TOTP step must be newer than the last one accepted, and a recovery code must still be unused.
    """
    normalized = totp.normalize_code(code)
    if normalized.isdigit():
        secret = totp.decrypt_secret(user.mfa_secret, settings.secret_key) if user.mfa_secret else None
        if secret is None:
            if user.mfa_secret:
                log.warning("Two-factor secret for user %s cannot be decrypted (was SECRET_KEY changed?)", user.id)
            return None
        step = totp.match_step(secret, normalized)
        if step is None:
            return None
        result = db.execute(
            update(User)
            .where(User.id == user.id, or_(User.mfa_last_step.is_(None), User.mfa_last_step < step))
            .values(mfa_last_step=step)
        )
        return "totp" if result.rowcount == 1 else None
    result = db.execute(
        update(MfaRecoveryCode)
        .where(
            MfaRecoveryCode.user_id == user.id,
            MfaRecoveryCode.code_hash == totp.hash_recovery_code(normalized),
            MfaRecoveryCode.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )
    return "recovery" if result.rowcount == 1 else None


def issue_recovery_codes(db: Session, user: User) -> list[str]:
    """Replace every recovery code of the user with a fresh set. Returned once, stored hashed."""
    db.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))
    codes = totp.generate_recovery_codes()
    db.add_all(MfaRecoveryCode(user_id=user.id, code_hash=totp.hash_recovery_code(c)) for c in codes)
    return codes


def clear(db: Session, user: User) -> None:
    user.mfa_secret = None
    user.mfa_pending_secret = None
    user.mfa_enabled_at = None
    user.mfa_last_step = None
    db.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))


def challenge(user: User, settings: Settings) -> MfaChallenge:
    token, expires = create_mfa_token(user_id=user.id, token_version=user.token_version, secret=settings.secret_key)
    return MfaChallenge(mfa_token=token, expires_at=expires)


def qr_svg(uri: str) -> str:
    """A standalone SVG document. It keeps the SVG namespace, which browsers need to show it as an image."""
    buf = io.BytesIO()
    segno.make(uri, error="m").save(buf, kind="svg", xmldecl=False, svgns=True, nl=False, scale=5, border=2, dark="#000", light="#fff")
    return buf.getvalue().decode("utf-8")
