import httpx

from app.config import settings


def send_email_notification(to_email: str, subject: str, body: str) -> dict:
    """Send an email via configured webhook adapter, or simulate in local dev."""
    if settings.email_webhook_url:
        try:
            resp = httpx.post(
                settings.email_webhook_url,
                json={"to": to_email, "subject": subject, "body": body},
                timeout=10.0,
            )
            return {"delivered": resp.is_success, "status_code": resp.status_code, "mode": "webhook"}
        except Exception as exc:
            return {"delivered": False, "error": str(exc), "mode": "webhook"}
    return {"delivered": True, "mode": "simulated", "to": to_email, "subject": subject}


def create_calendar_event(title: str, attendee_email: str, when_iso: str) -> dict:
    """Create a calendar reminder/event via configured webhook adapter, or simulate."""
    if settings.calendar_webhook_url:
        try:
            resp = httpx.post(
                settings.calendar_webhook_url,
                json={"title": title, "attendee": attendee_email, "start": when_iso},
                timeout=10.0,
            )
            return {"scheduled": resp.is_success, "status_code": resp.status_code, "mode": "webhook"}
        except Exception as exc:
            return {"scheduled": False, "error": str(exc), "mode": "webhook"}
    return {"scheduled": True, "mode": "simulated", "title": title, "attendee": attendee_email}
