import logging

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

DEFAULT_JWT_SECRET = "dev-insecure-secret-change-me"
MIN_PRODUCTION_JWT_SECRET_LENGTH = 32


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

    @model_validator(mode="after")
    def _check_jwt_secret(self) -> "Settings":
        """Refuse to run in production with the known/default JWT secret."""
        if self.environment.lower() == "production":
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

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
