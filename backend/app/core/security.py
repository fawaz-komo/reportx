"""Password hashing and JWT helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()  # Argon2id with library defaults
# Used to equalise timing when the account does not exist.
_DUMMY_HASH = _hasher.hash("reportx-dummy-password-for-timing")

ALGORITHM = "HS256"
TOKEN_TYPE = "access"
MFA_TOKEN_TYPE = "mfa"  # proves the password (or provider) step passed; never accepted as an access token
MFA_TOKEN_MINUTES = 5


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def create_access_token(*, user_id: str, token_version: int, secret: str, minutes: int) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=minutes)
    payload: dict[str, Any] = {
        "sub": user_id,
        "tv": token_version,
        "typ": TOKEN_TYPE,
        "iat": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM), expires


def create_mfa_token(*, user_id: str, token_version: int, secret: str) -> tuple[str, datetime]:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=MFA_TOKEN_MINUTES)
    payload = {"sub": user_id, "tv": token_version, "typ": MFA_TOKEN_TYPE, "iat": int(now.timestamp()), "exp": int(expires.timestamp())}
    return jwt.encode(payload, secret, algorithm=ALGORITHM), expires


def _decode(token: str, secret: str, typ: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub", "iat"]})
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != typ:
        return None
    return payload


def decode_access_token(token: str, secret: str) -> dict[str, Any] | None:
    return _decode(token, secret, TOKEN_TYPE)


def decode_mfa_token(token: str, secret: str) -> dict[str, Any] | None:
    return _decode(token, secret, MFA_TOKEN_TYPE)
