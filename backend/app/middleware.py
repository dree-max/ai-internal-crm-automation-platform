"""HTTP hardening middleware: request ids, body-size guards and security headers.

These are transport-level protections that apply to every route, including
error responses, so a misbehaving client cannot smuggle an unlabelled or
oversized request past the application.
"""

import hmac
import logging
import re
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.config import settings

logger = logging.getLogger(__name__)

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
# Sign-in / sign-out manage their own credentials and must not require a token
# the caller does not have yet.
_CSRF_EXEMPT_PATHS = {
    "/api/auth/login",
    "/api/auth/session",
    "/api/auth/register",
    "/api/auth/logout",
}
_DOCS_PATHS = {"/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


class SecurityMiddleware(BaseHTTPMiddleware):
    """Attach a request id, cap JSON bodies and apply defensive headers."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = self._request_id(request)
        request.state.request_id = request_id

        too_large = self._reject_oversized_json(request, request_id)
        if too_large is not None:
            return too_large

        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", request_id)

        if settings.security_headers_enabled:
            self._apply_security_headers(request, response)

        # API payloads are user data; never let a browser or proxy cache them.
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers.setdefault("Pragma", "no-cache")
        return response

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _request_id(request: Request) -> str:
        incoming = request.headers.get("X-Request-ID", "")
        if incoming and _REQUEST_ID_RE.match(incoming):
            return incoming
        return uuid.uuid4().hex

    def _reject_oversized_json(self, request: Request, request_id: str) -> JSONResponse | None:
        if request.method not in {"POST", "PUT", "PATCH"}:
            return None
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            return None
        raw_length = request.headers.get("content-length")
        if raw_length is None:
            return None
        try:
            length = int(raw_length)
        except ValueError:
            logger.warning("Rejecting request %s with invalid Content-Length", request_id)
            return JSONResponse(
                {"detail": "Invalid Content-Length header."},
                status_code=400,
                headers={"X-Request-ID": request_id},
            )
        if length > settings.max_json_request_bytes:
            logger.warning(
                "Rejecting oversized JSON body (%s bytes) for %s (%s)",
                length,
                request.url.path,
                request_id,
            )
            return JSONResponse(
                {
                    "detail": "Request body is too large.",
                    "max_bytes": settings.max_json_request_bytes,
                },
                status_code=413,
                headers={"X-Request-ID": request_id},
            )
        return None

    @staticmethod
    def _apply_security_headers(request: Request, response: Response) -> None:
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "no-referrer")
        headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        headers.setdefault("Cross-Origin-Resource-Policy", "same-site")

        # The API only returns JSON; the interactive docs need inline assets,
        # so their CSP is left to the documentation UI itself.
        if settings.security_headers_enabled and request.url.path not in _DOCS_PATHS:
            headers.setdefault("Content-Security-Policy", API_CSP)

        if settings.is_production:
            headers.setdefault(
                "Strict-Transport-Security",
                f"max-age={settings.hsts_seconds}; includeSubDomains",
            )


class CSRFMiddleware(BaseHTTPMiddleware):
    """Double-submit CSRF protection for cookie-authenticated writes.

    Requests authenticated with ``Authorization: Bearer`` are not vulnerable to
    CSRF (a browser never attaches that header automatically) and are skipped.
    Requests made with the session cookie must echo the readable CSRF cookie in
    ``X-CSRF-Token``.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if (
            request.method in _SAFE_METHODS
            or not request.url.path.startswith("/api/")
            or request.url.path in _CSRF_EXEMPT_PATHS
            or request.headers.get("authorization")
        ):
            return await call_next(request)

        if not request.cookies.get(settings.auth_cookie_name):
            # No session cookie: let the route answer 401 as usual.
            return await call_next(request)

        header_value = request.headers.get("x-csrf-token", "")
        cookie_value = request.cookies.get(settings.csrf_cookie_name, "")
        if (
            not header_value
            or not cookie_value
            or not hmac.compare_digest(header_value, cookie_value)
        ):
            request_id = getattr(request.state, "request_id", "")
            logger.warning(
                "CSRF check failed path=%s method=%s ip=%s request_id=%s",
                request.url.path,
                request.method,
                request.client.host if request.client else "unknown",
                request_id or "-",
            )
            return JSONResponse(
                {
                    "detail": "CSRF token missing or invalid. Reload the page and try again.",
                    "request_id": request_id,
                },
                status_code=403,
                headers={"X-Request-ID": request_id} if request_id else None,
            )

        return await call_next(request)
