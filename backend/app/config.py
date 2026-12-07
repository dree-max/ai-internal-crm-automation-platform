from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "AI Internal CRM & Automation Platform"
    environment: str = "development"

    # Persistence
    database_url: str = "sqlite:///./crm_automation.db"
    upload_dir: str = "uploads"
    auto_migrate: bool = True

    # Auth
    jwt_secret: str = "dev-insecure-secret-change-me"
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

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
