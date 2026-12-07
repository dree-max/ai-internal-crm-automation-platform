"""Follow-up dispatcher: the piece that actually sends due emails.

Kept separate from the request layer so it can be driven by a cron job, the
in-process scheduler, or an external queue (Celery/RQ) without code changes.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.models import FollowUp, Lead
from app.services.integrations import send_email_notification
from app.workflows.engine import event_bus

logger = logging.getLogger(__name__)

Sender = Callable[[str, str, str], dict[str, Any]]


def dispatch_due_follow_ups(
    db: Session,
    *,
    as_of: datetime | None = None,
    limit: int = 50,
    sender: Sender | None = None,
) -> dict[str, Any]:
    """Send every follow-up that is due at ``as_of`` and record the outcome."""
    now = as_of or datetime.now(timezone.utc)
    send = sender or send_email_notification

    due = (
        db.query(FollowUp)
        .filter(FollowUp.status == "scheduled", FollowUp.scheduled_for <= now)
        .order_by(FollowUp.scheduled_for.asc())
        .limit(limit)
        .all()
    )

    items: list[dict[str, Any]] = []
    dispatched = retried = failed = skipped = 0
    sent_ids: list[tuple[int, int, int, str]] = []

    for follow_up in due:
        lead = db.get(Lead, follow_up.lead_id)
        if lead is None:
            skipped += 1
            items.append(
                {
                    "follow_up_id": follow_up.id,
                    "lead_id": follow_up.lead_id,
                    "status": "skipped",
                    "detail": "lead_missing",
                }
            )
            continue

        follow_up.attempts += 1
        try:
            result = send(lead.contact_email, follow_up.subject, follow_up.body)
            delivered = bool(result.get("delivered"))
            detail = result.get("error") or result.get("mode", "")
        except Exception as exc:  # noqa: BLE001 - a bad provider must not stop the batch
            logger.exception("Follow-up %s send raised", follow_up.id)
            delivered = False
            detail = f"{type(exc).__name__}: {exc}"

        if delivered:
            follow_up.status = "sent"
            follow_up.sent_at = now
            follow_up.last_error = ""
            dispatched += 1
            sent_ids.append((follow_up.id, follow_up.lead_id, follow_up.step_number, follow_up.subject))
        else:
            follow_up.last_error = str(detail)[:500]
            if follow_up.attempts >= settings.follow_up_max_attempts:
                follow_up.status = "failed"
                failed += 1
            else:
                retried += 1

        db.add(follow_up)
        items.append(
            {
                "follow_up_id": follow_up.id,
                "lead_id": follow_up.lead_id,
                "status": follow_up.status,
                "detail": str(detail),
            }
        )

    db.commit()

    # Emit after the batch commit so audit workflows never roll back a send.
    for follow_up_id, lead_id, step_number, subject in sent_ids:
        event_bus.emit(
            db,
            "follow_up.sent",
            lead_id=lead_id,
            payload={
                "follow_up_id": follow_up_id,
                "step_number": step_number,
                "subject": subject,
            },
        )

    return {
        "as_of": now,
        "dispatched": dispatched,
        "retried": retried,
        "failed": failed,
        "skipped": skipped,
        "items": items,
    }
