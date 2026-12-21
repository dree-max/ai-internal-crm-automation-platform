"""Password hashing, password policy, brute-force protection and bearer auth.

Tokens are compact, signed and self-contained:
    base64url(json_payload).base64url(hmac_sha256(secret, payload))
This avoids adding a JWT dependency while keeping the same contract, so the
implementation can be swapped for PyJWT/python-jose later without touching
any route code.

Tokens carry a ``tv`` (token version) claim that must match ``User.token_version``.
Bumping the user's version (password change/reset, deactivation) immediately
invalidates every token issued before that point.
"""

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from http.cookies import SimpleCookie
from typing import Any
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import MIN_PASSWORD_LENGTH, settings
from app.database import get_db
from app.models import User

PBKDF2_ITERATIONS = 260_000
PBKDF2_PREFIX = "pbkdf2_sha256"
_bearer = HTTPBearer(auto_error=False)

# Curated list of the most-guessed passwords. Company/identity-specific
# passwords are additionally blocked by the policy checks below.
COMMON_PASSWORDS = frozenset(
    """
    123456 1234567 12345678 123456789 1234567890 111111 000000 121212 123123 654321
    666666 696969 112233 131313 123321 159753 147258369 1q2w3e4r 1qaz2wsx 987654321
    password password1 password12 password123 password1234 passw0rd p@ssw0rd p@ssword
    qwerty qwerty123 qwertyuiop asdfgh asdfghjkl zxcvbnm 1qaz2wsx3edc iloveyou
    admin admin123 administrator root toor letmein welcome welcome1 welcome123
    monkey dragon sunshine princess football baseball basketball soccer hockey
    master shadow superman batman trustno1 abc123 abcdef abcd1234 access
    hello hello123 freedom whatever qazwsx michael jennifer jordan23 harley
    hunter hunter2 ranger buster thomas robert daniel matthew jessica charlie
    donald george andrew joshua amanda ashley nicole chelsea austin mustang
    starwars klaster 112233445566 87654321 computer internet samsung google
    secret secret123 changeme change_me default temp123 test123 demo1234
    company company123 business office work love youandme loveme mylove
    """.split()
)

MIN_PASSWORD = MIN_PASSWORD_LENGTH


class AuthError(Exception):
    """Raised when a token is missing, malformed, expired or tampered with."""


class PasswordPolicyError(ValueError):
    """Raised when a password does not satisfy the workspace policy."""


# ------------------------------------------------------------------ encoding
def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


# ------------------------------------------------------------------ passwords
def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"{PBKDF2_PREFIX}${PBKDF2_ITERATIONS}${_b64encode(salt)}${_b64encode(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$")
        if scheme != PBKDF2_PREFIX:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), _b64decode(salt_b64), int(iterations)
        )
        return hmac.compare_digest(digest, _b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


_dummy_hash: str | None = None
_dummy_lock = threading.Lock()


def dummy_password_hash() -> str:
    """A real hash used to equalise login timing for unknown accounts."""
    global _dummy_hash
    if _dummy_hash is None:
        with _dummy_lock:
            if _dummy_hash is None:
                _dummy_hash = hash_password(secrets.token_urlsafe(24))
    return _dummy_hash


def _normalise_identity(value: str) -> str:
    return "".join(character for character in value.lower() if character.isalnum())


def validate_password_policy(
    password: str, *, email: str | None = None, name: str | None = None
) -> None:
    """Enforce the workspace password policy.

    Length-first policy (NIST/OWASP style): a long passphrase is allowed to be
    simple, while short, widely used, or identity-derived passwords are refused.
    """
    minimum = max(MIN_PASSWORD, settings.password_min_length)
    if len(password) < minimum:
        raise PasswordPolicyError(f"Password must be at least {minimum} characters.")
    if len(password) > 200:
        raise PasswordPolicyError("Password must be 200 characters or fewer.")
    if password.strip() != password:
        raise PasswordPolicyError("Password must not start or end with a space.")
    lowered = password.lower()
    if lowered in COMMON_PASSWORDS:
        raise PasswordPolicyError(
            "That password is too common. Choose something longer and unique to you."
        )
    if len(set(lowered)) == 1:
        raise PasswordPolicyError("Password must use more than one distinct character.")
    # Block passwords that are essentially "my email/name + digits". Compare
    # normalised (letters+digits only) forms so punctuation tricks do not help.
    normalised_password = _normalise_identity(password)
    if email:
        local_part = _normalise_identity(email.split("@", 1)[0])
        if len(local_part) >= 5 and local_part in normalised_password:
            raise PasswordPolicyError("Password must not contain your email address.")
    if name:
        full_name = _normalise_identity(name)
        if len(full_name) >= 6 and full_name in normalised_password:
            raise PasswordPolicyError("Password must not contain your name.")


# --------------------------------------------------------------------- tokens
def _sign(payload_segment: str) -> str:
    signature = hmac.new(
        settings.jwt_secret.encode("utf-8"), payload_segment.encode("ascii"), hashlib.sha256
    ).digest()
    return _b64encode(signature)


def create_access_token(
    subject: str, role: str, ttl_minutes: int | None = None, token_version: int = 0
) -> str:
    now = int(time.time())
    ttl = ttl_minutes if ttl_minutes is not None else settings.access_token_ttl_minutes
    payload = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + ttl * 60,
        "tv": int(token_version),
    }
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
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """Resolve the caller from the session cookie or a bearer token.

    The browser uses an HttpOnly session cookie; API clients may keep sending
    ``Authorization: Bearer`` while ``ALLOW_BEARER_TOKENS`` is enabled. The
    chosen mechanism is recorded on the request so the CSRF middleware can
    reason about it.
    """
    token_value = ""
    via_cookie = False

    if settings.allow_bearer_tokens and credentials is not None and credentials.credentials:
        token_value = credentials.credentials
    else:
        cookie_token = request.cookies.get(settings.auth_cookie_name, "")
        if cookie_token:
            token_value = cookie_token
            via_cookie = True

    request.state.auth_via_cookie = via_cookie
    if not token_value:
        return None

    try:
        payload = decode_access_token(token_value)
    except AuthError:
        return None

    user = db.query(User).filter(User.email == payload["sub"]).first()
    if user is None or not user.is_active:
        return None
    # Tokens issued before a password change/reset are no longer valid.
    if int(payload.get("tv", 0)) != int(user.token_version or 0):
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


# ------------------------------------------------------------------- cookies
def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def request_is_embedded(request: Request | None) -> bool:
    """True when the page is rendered in a frame belonging to another site.

    A hosted preview pane or a partner portal embeds the CRM cross-site. Chrome
    refuses to store ``SameSite=Strict``/``Lax`` cookies for such a document, so
    the session would appear to expire the moment it is created.
    """
    if request is None:
        return False

    if request.headers.get("sec-fetch-dest", "").lower() in {"iframe", "frame", "embed", "object"}:
        return True

    # The SPA sets this when it detects it is framed. API calls from inside an
    # iframe are same-origin, so the browser marks them "same-origin" even though
    # the document is third-party; only the page knows it is embedded.
    if request.headers.get("x-embed-frame", "") == "1":
        return True

    referer = request.headers.get("referer", "")
    if not referer:
        return False
    try:
        parsed = urlparse(referer)
    except ValueError:
        return False
    host = request.headers.get("host", "")
    return bool(parsed.netloc) and parsed.netloc != host


def _cookie_kwargs(max_age: int, request: Request | None = None) -> dict[str, Any]:
    samesite = settings.auth_cookie_samesite
    secure = settings.cookie_secure
    partitioned = False

    if request_is_embedded(request):
        # CHIPS: keep the session usable inside the embedder, but scope the
        # cookie to that top-level site so it cannot be replayed elsewhere.
        # Browsers require Secure alongside SameSite=None.
        samesite = "none"
        secure = True

    if samesite == "none":
        # Any cross-site cookie is partitioned: it then survives third-party
        # cookie blocking and cannot be read from an unrelated top-level site.
        secure = True
        partitioned = True

    return {
        "max_age": max_age,
        "path": "/",
        "samesite": samesite,  # type: ignore[arg-type]
        "secure": secure,
        "partitioned": partitioned,
    }


def _set_cookie(
    response: Response,
    name: str,
    value: str,
    *,
    max_age: int,
    httponly: bool,
    attrs: dict[str, Any],
) -> None:
    """Write one ``Set-Cookie`` header.

    Built by hand rather than via ``Response.set_cookie`` because the
    ``Partitioned`` (CHIPS) attribute is only expressible on Python 3.14+, and
    embedded previews need it on every supported runtime.
    """
    cookie = SimpleCookie()
    cookie[name] = value
    morsel = cookie[name]
    morsel["path"] = "/"
    morsel["max-age"] = str(max_age)
    morsel["samesite"] = attrs["samesite"]
    if attrs["secure"]:
        morsel["secure"] = True
    if httponly:
        morsel["httponly"] = True
    if max_age <= 0:
        morsel["expires"] = "Thu, 01 Jan 1970 00:00:00 GMT"

    header = morsel.OutputString()
    if attrs.get("partitioned"):
        header += "; Partitioned"
    response.headers.append("set-cookie", header)


def set_session_cookies(
    response: Response,
    token: str,
    *,
    ttl_seconds: int,
    csrf_token: str | None = None,
    request: Request | None = None,
) -> str:
    """Attach the HttpOnly session cookie and the readable CSRF cookie."""
    csrf = csrf_token or new_csrf_token()
    attrs = _cookie_kwargs(ttl_seconds, request)
    _set_cookie(
        response, settings.auth_cookie_name, token, max_age=ttl_seconds, httponly=True, attrs=attrs
    )
    # Deliberately readable by the SPA: it echoes this value in X-CSRF-Token.
    _set_cookie(
        response, settings.csrf_cookie_name, csrf, max_age=ttl_seconds, httponly=False, attrs=attrs
    )
    return csrf


def clear_session_cookies(response: Response, request: Request | None = None) -> None:
    """Expire both cookies, matching the attributes they were set with.

    A mismatched SameSite/Partitioned value targets a different cookie jar entry,
    which would leave the user signed in after "sign out".
    """
    attrs = _cookie_kwargs(0, request)
    for name in (settings.auth_cookie_name, settings.csrf_cookie_name):
        _set_cookie(response, name, "", max_age=0, httponly=True, attrs=attrs)


# ------------------------------------------------------- brute-force limiting
class LoginRateLimiter:
    """Sliding-window counter for failed sign-in attempts.

    Kept in process memory on purpose: it is a cheap first line of defence for
    a single-instance deployment. Multi-instance deployments should put a
    shared limiter (Redis/API gateway) in front of ``/api/auth/login``.
    """

    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, window: int, now: float) -> list[float]:
        cutoff = now - window
        hits = [stamp for stamp in self._hits.get(key, []) if stamp > cutoff]
        if hits:
            self._hits[key] = hits
        else:
            self._hits.pop(key, None)
        return hits

    def retry_after(self, key: str, *, limit: int, window: int) -> int:
        """Seconds until another attempt is allowed, or 0 when not limited."""
        with self._lock:
            now = time.monotonic()
            hits = self._recent(key, window, now)
            if len(hits) < limit:
                return 0
            return max(1, int(window - (now - min(hits))) + 1)

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._hits.setdefault(key, []).append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


login_limiter = LoginRateLimiter()


def login_rate_limit_keys(client_ip: str, email: str) -> tuple[str, str]:
    """Return the (account, source) buckets used to throttle sign-in.

    The account bucket deliberately ignores the client IP: otherwise rotating
    a spoofable header would refresh the counter for the same account. The
    per-IP bucket keeps one host from spraying many accounts.
    """
    return (f"id:{email.strip().lower()}", f"ip:{client_ip}")
