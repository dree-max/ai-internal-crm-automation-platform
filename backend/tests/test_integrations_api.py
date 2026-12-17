"""Admin integration diagnostics: email delivery status and test sends."""

import pytest

from app.config import settings


@pytest.fixture(autouse=True)
def clean_email_settings(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_username", "")
    monkeypatch.setattr(settings, "smtp_password", "")
    monkeypatch.setattr(settings, "smtp_from_email", "")
    monkeypatch.setattr(settings, "smtp_use_tls", True)
    monkeypatch.setattr(settings, "email_webhook_url", "")


def test_email_status_simulated_by_default(client, admin_headers):
    response = client.get("/api/integrations/email", headers=admin_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "simulated"
    assert body["configured"] is False


def test_email_status_requires_admin(client, member_headers):
    assert client.get("/api/integrations/email", headers=member_headers).status_code == 403
    response = client.post(
        "/api/integrations/email/test",
        json={"to": "someone@example.com"},
        headers=member_headers,
    )
    assert response.status_code == 403


def test_email_status_reports_smtp_without_password(client, admin_headers, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_port", 465)
    monkeypatch.setattr(settings, "smtp_username", "crm@example.test")
    monkeypatch.setattr(settings, "smtp_password", "super-secret-password")
    monkeypatch.setattr(settings, "smtp_from_email", "CRM <crm@example.test>")
    monkeypatch.setattr(settings, "smtp_use_tls", False)

    response = client.get("/api/integrations/email", headers=admin_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "smtp"
    assert body["configured"] is True
    assert body["host"] == "smtp.example.test"
    assert body["port"] == 465
    assert body["username"] == "crm@example.test"
    assert body["from_email"] == "CRM <crm@example.test>"
    assert body["use_tls"] is False
    assert "super-secret-password" not in response.text


def test_email_status_reports_webhook(client, admin_headers, monkeypatch):
    monkeypatch.setattr(settings, "email_webhook_url", "https://hook.example.test/mail")

    body = client.get("/api/integrations/email", headers=admin_headers).json()
    assert body["mode"] == "webhook"
    assert body["configured"] is True
    assert body["webhook_configured"] is True


def test_send_test_email_simulated(client, admin_headers):
    response = client.post(
        "/api/integrations/email/test",
        json={"to": "lead@example.com"},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["delivered"] is True
    assert body["mode"] == "simulated"
    assert body["to"] == "lead@example.com"


def test_send_test_email_smtp_reports_failure(client, admin_headers, monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_username", "crm@example.test")
    monkeypatch.setattr(settings, "smtp_password", "wrong-password")

    def failing_smtp(to_email, subject, body):
        return {"delivered": False, "mode": "smtp", "error": "535 Authentication failed"}

    monkeypatch.setattr("app.api.integrations.send_email_notification", failing_smtp)

    response = client.post(
        "/api/integrations/email/test",
        json={"to": "lead@example.com"},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["delivered"] is False
    assert body["mode"] == "smtp"
    assert "Authentication failed" in body["error"]
