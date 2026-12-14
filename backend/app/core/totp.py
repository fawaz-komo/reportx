"""Time-based one-time passwords (RFC 6238, HMAC-SHA1, 6 digits, 30-second steps).

This is the variant every common authenticator app supports (Google Authenticator, Authy, 1Password,
Bitwarden, Microsoft Authenticator). Secrets are encrypted at rest with a key derived from SECRET_KEY.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

DIGITS = 6
PERIOD = 30
WINDOW = 1  # accept the previous and next step too, for clock drift


def generate_secret() -> str:
    """A 160-bit secret as unpadded base32, the format authenticator apps expect."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _key(secret: str) -> bytes:
    return base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // PERIOD)


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def match_step(secret: str, code: str, now: float | None = None) -> int | None:
    """Return the time step the code belongs to, or None. Callers must reject steps already used."""
    if len(code) != DIGITS or not code.isdigit():
        return None
    step = current_step(now)
    found = None
    for candidate in range(step - WINDOW, step + WINDOW + 1):
        # Compare every candidate so timing does not reveal which step matched.
        if hmac.compare_digest(code_at(secret, candidate), code):
            found = candidate
    return found


def provisioning_uri(secret: str, account: str, issuer: str) -> str:
    label = quote(f"{issuer}:{account}", safe="")
    query = urlencode({"secret": secret, "issuer": issuer, "algorithm": "SHA1", "digits": DIGITS, "period": PERIOD})
    return f"otpauth://totp/{label}?{query}"


# ----------------------------------------------------------------------------- encryption at rest


def _fernet(app_secret: str) -> Fernet:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"reportx-mfa-secret-v1").derive(app_secret.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_secret(secret: str, app_secret: str) -> str:
    return _fernet(app_secret).encrypt(secret.encode()).decode("ascii")


def decrypt_secret(token: str, app_secret: str) -> str | None:
    """None when the stored value cannot be read, for example after SECRET_KEY was changed."""
    try:
        return _fernet(app_secret).decrypt(token.encode()).decode("ascii")
    except (InvalidToken, ValueError):
        return None


# ----------------------------------------------------------------------------- recovery codes

RECOVERY_CODE_COUNT = 10
_RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i


def generate_recovery_codes() -> list[str]:
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def normalize_code(code: str) -> str:
    return "".join(code.split()).replace("-", "").lower()


def hash_recovery_code(code: str) -> str:
    # ~49 bits of randomness each, single use and rate limited, so a fast hash is enough.
    return hashlib.sha256(normalize_code(code).encode()).hexdigest()
