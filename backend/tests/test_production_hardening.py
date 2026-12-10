"""Production hardening: JWT secret guard and real SMTP email delivery."""

import pydantic
import pytest

from app.config import DEFAULT_JWT_SECRET, Settings
from app.services import integrations
from app.services.integrations import send_email_notification


# ------------------------------------------------------------------ jwt guard


def test_production_rejects_default_jwt_secret():
    with pytest.raises(pydantic.ValidationError):
        Settings(environment="production", jwt_secret=DEFAULT_JWT_SECRET)


def test_production_rejects_short_jwt_secret():
    with pytest.raises(pydantic.ValidationError):
        Settings(environment="production", jwt_secret="too-short")


def test_production_accepts_strong_jwt_secret():
    settings = Settings(environment="production", jwt_secret="x" * 48)
    assert settings.environment == "production"
    assert len(settings.jwt_secret) >= 32


def test_development_allows_default_jwt_secret():
    settings = Settings(environment="development", jwt_secret=DEFAULT_JWT_SECRET)
    assert settings.jwt_secret == DEFAULT_JWT_SECRET


# ------------------------------------------------------------------ smtp email


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.calls: list[tuple] = []
        self.message = None
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        self.calls.append(("starttls",))

    def login(self, username, password):
        self.calls.append(("login", username, password))

    def send_message(self, message):
        self.calls.append(("send_message",))
        self.message = message


class FailingSMTP(FakeSMTP):
    def send_message(self, message):
        raise RuntimeError("550 mailbox unavailable")


@pytest.fixture
def smtp_settings(monkeypatch):
    FakeSMTP.instances.clear()
    monkeypatch.setattr(integrations.settings, "smtp_host", "mail.example.test")
    monkeypatch.setattr(integrations.settings, "smtp_port", 587)
    monkeypatch.setattr(integrations.settings, "smtp_username", "crm@example.test")
    monkeypatch.setattr(integrations.settings, "smtp_password", "s3cret")
    monkeypatch.setattr(integrations.settings, "smtp_from_email", "CRM <crm@example.test>")
    monkeypatch.setattr(integrations.settings, "smtp_use_tls", True)
    # SMTP must win over the webhook when both are configured.
    monkeypatch.setattr(integrations.settings, "email_webhook_url", "https://hook.example.test/mail")
    return monkeypatch


def test_smtp_email_delivered(smtp_settings, monkeypatch):
    monkeypatch.setattr(integrations.smtplib, "SMTP", FakeSMTP)

    result = send_email_notification("lead@example.com", "Hello", "Body text")

    assert result["delivered"] is True
    assert result["mode"] == "smtp"
    server = FakeSMTP.instances[0]
    assert server.host == "mail.example.test"
    assert server.port == 587
    assert ("starttls",) in server.calls
    assert ("login", "crm@example.test", "s3cret") in server.calls
    assert server.message["To"] == "lead@example.com"
    assert server.message["Subject"] == "Hello"
    assert "CRM <crm@example.test>" in server.message["From"]
    assert "Body text" in server.message.get_content()


def test_smtp_failure_is_reported(smtp_settings, monkeypatch):
    monkeypatch.setattr(integrations.smtplib, "SMTP", FailingSMTP)

    result = send_email_notification("lead@example.com", "Hello", "Body text")

    assert result["delivered"] is False
    assert result["mode"] == "smtp"
    assert "550" in result["error"]
