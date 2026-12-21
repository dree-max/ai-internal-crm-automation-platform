import logging
from urllib.parse import urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

DEFAULT_JWT_SECRET = "dev-insecure-secret-change-me"
MIN_PRODUCTION_JWT_SECRET_LENGTH = 32
MIN_PASSWORD_LENGTH = 8


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "AI Internal CRM & Automation Platform"
    environment: str = "development"

    # Persistence
    database_url: str = "sqlite:///./crm_automation.db"
    upload_dir: str = "uploads"
    auto_migrate: bool = True

    # Auth
    jwt_secret: str = DEFAULT_JWT_SECRET
    access_token_ttl_minutes: int = 60 * 12
    password_min_length: int = MIN_PASSWORD_LENGTH
    # Brute-force protection: failed sign-ins allowed per window before a 429.
    login_max_attempts: int = 8
    login_attempt_window_seconds: int = 900
    login_max_attempts_per_ip: int = 40
    # Only enable behind a reverse proxy you control: it makes X-Forwarded-For
    # (used for per-IP throttling) trustworthy instead of client-spoofable.
    trust_forwarded_for: bool = False

    # Browser sessions. The UI authenticates with an HttpOnly cookie plus a
    # double-submit CSRF cookie; bearer tokens remain available for scripts and
    # integrations when ALLOW_BEARER_TOKENS is on.
    auth_cookie_name: str = "crm_session"
    csrf_cookie_name: str = "crm_csrf"
    auth_cookie_samesite: str = "strict"
    # None -> Secure cookies in production, plain HTTP allowed in development.
    auth_cookie_secure: bool | None = None
    # Log which cookie attributes each auth request/response carried. Invaluable
    # when someone reports "I get signed out immediately" behind a proxy or frame.
    auth_diagnostics: bool = True
    allow_bearer_tokens: bool = True

    # HTTP hardening
    # None -> interactive docs are served outside production, hidden in production.
    enable_docs: bool | None = None
    security_headers_enabled: bool = True
    hsts_seconds: int = 31_536_000
    max_json_request_bytes: int = 2 * 1024 * 1024

    # AI providers: "local" (deterministic fallback), "openai", "anthropic"
    ai_provider: str = "local"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_model: str = "claude-sonnet-4-20250514"
    llm_timeout_seconds: float = 45.0
    llm_max_input_chars: int = 12000

    # Integrations
    # Real email: set SMTP_HOST (and credentials) to send via SMTP.
    # Otherwise EMAIL_WEBHOOK_URL is used if set, else sends are simulated.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    email_webhook_url: str = ""
    calendar_webhook_url: str = ""
    cors_origins: str = "http://localhost:3000"

    # Follow-up dispatch
    scheduler_enabled: bool = True
    dispatch_interval_seconds: int = 60
    follow_up_max_attempts: int = 3

    # Uploads
    max_upload_bytes: int = 10 * 1024 * 1024
    max_pdf_pages: int = 40

    # ------------------------------------------------------------------ props
    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        if self.enable_docs is not None:
            return self.enable_docs
        return not self.is_production

    @property
    def cookie_secure(self) -> bool:
        if self.auth_cookie_secure is not None:
            return self.auth_cookie_secure
        return self.is_production

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.rstrip("/")
            for origin in (part.strip() for part in self.cors_origins.split(","))
            if origin
        ]

    @property
    def cors_allow_credentials(self) -> bool:
        # A wildcard origin may never be combined with credentials.
        return "*" not in self.cors_origin_list

    # ------------------------------------------------------------- validators
    @model_validator(mode="after")
    def _check_jwt_secret(self) -> "Settings":
        """Refuse to run in production with the known/default JWT secret."""
        if self.is_production:
            if self.jwt_secret == DEFAULT_JWT_SECRET or (
                len(self.jwt_secret) < MIN_PRODUCTION_JWT_SECRET_LENGTH
            ):
                raise ValueError(
                    "JWT_SECRET must be set to a strong secret of at least "
                    f"{MIN_PRODUCTION_JWT_SECRET_LENGTH} characters when ENVIRONMENT=production. "
                    'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
                )
        elif self.jwt_secret == DEFAULT_JWT_SECRET:
            logger.warning(
                "JWT_SECRET is the known development default. Set a strong JWT_SECRET in "
                "backend/.env before exposing this app (required when ENVIRONMENT=production)."
            )
        return self

    @model_validator(mode="after")
    def _check_cors_origins(self) -> "Settings":
        """Reject malformed origins and wildcards that would widen the API surface."""
        origins = self.cors_origin_list
        for origin in origins:
            if origin == "*":
                if self.is_production:
                    raise ValueError(
                        "CORS_ORIGINS may not be '*' in production. List the exact frontend "
                        "origins (for example https://crm.example.com)."
                    )
                logger.warning(
                    "CORS_ORIGINS contains '*' — credentials are disabled for this process. "
                    "List explicit origins before deploying."
                )
                continue
            parsed = urlparse(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError(
                    f"CORS_ORIGINS entry '{origin}' is not a valid http(s) origin "
                    "(scheme and host are required, no path)."
                )
        if not origins:
            raise ValueError("CORS_ORIGINS must list at least one frontend origin.")
        return self

    @model_validator(mode="after")
    def _check_limits(self) -> "Settings":
        if self.password_min_length < MIN_PASSWORD_LENGTH:
            raise ValueError(
                f"PASSWORD_MIN_LENGTH must be at least {MIN_PASSWORD_LENGTH} characters."
            )
        if self.login_max_attempts < 1 or self.login_attempt_window_seconds < 1:
            raise ValueError("Login attempt limits must be positive.")
        if self.max_json_request_bytes < 1024:
            raise ValueError("MAX_JSON_REQUEST_BYTES must be at least 1024.")
        samesite = self.auth_cookie_samesite.strip().lower()
        if samesite not in {"strict", "lax", "none"}:
            raise ValueError("AUTH_COOKIE_SAMESITE must be strict, lax or none.")
        if samesite == "none" and not self.cookie_secure:
            raise ValueError(
                "AUTH_COOKIE_SAMESITE=none requires AUTH_COOKIE_SECURE=true (browsers reject "
                "SameSite=None cookies without Secure)."
            )
        return self

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
