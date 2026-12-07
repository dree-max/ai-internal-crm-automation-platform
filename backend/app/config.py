from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "AI Internal CRM & Automation Platform"
    database_url: str = "sqlite:///./crm_automation.db"
    upload_dir: str = "uploads"
    ai_provider: str = "local"  # "local", "openai", or "anthropic"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    email_webhook_url: str = ""
    calendar_webhook_url: str = ""
    cors_origins: str = "http://localhost:3000"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
