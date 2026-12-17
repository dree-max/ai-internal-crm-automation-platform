"""Thin adapters for outbound email/calendar.

Each adapter returns a normalised result dict with a ``delivered``/``scheduled``
flag. Email is sent via SMTP when ``SMTP_HOST`` is configured, else via the
webhook adapter when ``EMAIL_WEBHOOK_URL`` is set, else simulated (and
reported as such) so the whole automation chain stays testable end to end
without credentials.
"""

import smtplib
from email.message import EmailMessage

import httpx

from app.config import settings


def _send_via_smtp(to_email: str, subject: str, body: str) -> dict:
    from_addr = settings.smtp_from_email or settings.smtp_username or "crm@localhost"
    message = EmailMessage()
    message["From"] = from_addr
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)
    try:
        smtp_cls = smtplib.SMTP_SSL if settings.smtp_port == 465 else smtplib.SMTP
        with smtp_cls(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls and settings.smtp_port != 465:
                server.starttls()
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
        return {"delivered": True, "status_code": 250, "mode": "smtp", "error": ""}
    except Exception as exc:
        return {"delivered": False, "error": str(exc), "mode": "smtp"}


def email_delivery_status() -> dict:
    """Describe the active outbound email mode without exposing secrets."""
    if settings.smtp_host:
        return {
            "mode": "smtp",
            "configured": True,
            "host": settings.smtp_host,
            "port": settings.smtp_port,
            "username": settings.smtp_username,
            "from_email": settings.smtp_from_email or settings.smtp_username,
            "use_tls": settings.smtp_use_tls,
            "webhook_configured": bool(settings.email_webhook_url),
        }
    if settings.email_webhook_url:
        return {
            "mode": "webhook",
            "configured": True,
            "host": "",
            "port": 0,
            "username": "",
            "from_email": "",
            "use_tls": False,
            "webhook_configured": True,
        }
    return {
        "mode": "simulated",
        "configured": False,
        "host": "",
        "port": 0,
        "username": "",
        "from_email": "",
        "use_tls": False,
        "webhook_configured": False,
    }


def send_email_notification(to_email: str, subject: str, body: str) -> dict:
    """Send an email via SMTP if configured, else webhook, else simulate in local dev."""
    if settings.smtp_host:
        return _send_via_smtp(to_email, subject, body)

    if settings.email_webhook_url:
        try:
            resp = httpx.post(
                settings.email_webhook_url,
                json={"to": to_email, "subject": subject, "body": body},
                timeout=10.0,
            )
            return {
                "delivered": resp.is_success,
                "status_code": resp.status_code,
                "mode": "webhook",
                "error": "" if resp.is_success else resp.text[:300],
            }
        except Exception as exc:
            return {"delivered": False, "error": str(exc), "mode": "webhook"}

    return {
        "delivered": True,
        "mode": "simulated",
        "to": to_email,
        "subject": subject,
        "body": body,
    }


def create_calendar_event(title: str, attendee_email: str, when_iso: str) -> dict:
    """Create a calendar reminder/event via configured webhook adapter, or simulate."""
    if settings.calendar_webhook_url:
        try:
            resp = httpx.post(
                settings.calendar_webhook_url,
                json={"title": title, "attendee": attendee_email, "start": when_iso},
                timeout=10.0,
            )
            return {
                "scheduled": resp.is_success,
                "status_code": resp.status_code,
                "mode": "webhook",
                "error": "" if resp.is_success else resp.text[:300],
            }
        except Exception as exc:
            return {"scheduled": False, "error": str(exc), "mode": "webhook"}

    return {
        "scheduled": True,
        "mode": "simulated",
        "title": title,
        "attendee": attendee_email,
        "start": when_iso,
    }
