"""Thin adapters for outbound email/calendar.

Each adapter returns a normalised result dict with a ``delivered``/``scheduled``
flag. When no webhook is configured the call is simulated (and reported as
such) so the whole automation chain is testable end to end without credentials.
"""

import httpx

from app.config import settings


def send_email_notification(to_email: str, subject: str, body: str) -> dict:
    """Send an email via the configured webhook adapter, or simulate in local dev."""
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
