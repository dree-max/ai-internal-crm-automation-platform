"""Password hashing and stateless bearer-token auth (stdlib only).

Tokens are compact, signed and self-contained:
    base64url(json_payload).base64url(hmac_sha256(secret, payload))
This avoids adding a JWT dependency while keeping the same contract, so the
implementation can be swapped for PyJWT/python-jose later without touching
any route code.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User

PBKDF2_ITERATIONS = 260_000
_bearer = HTTPBearer(auto_error=False)


class AuthError(Exception):
    """Raised when a token is missing, malformed, expired or tampered with."""


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64encode(salt)}${_b64encode(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), _b64decode(salt_b64), int(iterations)
        )
        return hmac.compare_digest(digest, _b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


def _sign(payload_segment: str) -> str:
    signature = hmac.new(
        settings.jwt_secret.encode("utf-8"), payload_segment.encode("ascii"), hashlib.sha256
    ).digest()
    return _b64encode(signature)


def create_access_token(subject: str, role: str, ttl_minutes: int | None = None) -> str:
    now = int(time.time())
    ttl = ttl_minutes if ttl_minutes is not None else settings.access_token_ttl_minutes
    payload = {"sub": subject, "role": role, "iat": now, "exp": now + ttl * 60}
    segment = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{segment}.{_sign(segment)}"


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload_segment, signature = token.split(".")
    except ValueError as exc:
        raise AuthError("Malformed token.") from exc

    expected = _sign(payload_segment)
    if not hmac.compare_digest(expected, signature):
        raise AuthError("Invalid token signature.")

    try:
        payload = json.loads(_b64decode(payload_segment))
    except (ValueError, TypeError) as exc:
        raise AuthError("Malformed token payload.") from exc

    if not isinstance(payload, dict) or "sub" not in payload or "exp" not in payload:
        raise AuthError("Malformed token payload.")
    if int(payload["exp"]) < int(time.time()):
        raise AuthError("Token expired.")
    return payload


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """Resolve the caller when a bearer token is present, otherwise return None."""
    if credentials is None or not credentials.credentials:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except AuthError:
        return None

    user = db.query(User).filter(User.email == payload["sub"]).first()
    if user is None or not user.is_active:
        return None
    return user


def get_current_user(
    user: User | None = Depends(get_optional_user),
) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required.")
    return user
