"""Built-in workflow subscribers.

Each function is a plain, independently testable unit. Adding a new automation
means writing one of these and registering it in :func:`register_workflows` —
no changes to models, routes or the CRM UI are required.
"""

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import Activity, Document, FollowUp, Invoice, Lead, PipelineStage, Proposal
from app.services.ai import extract_document_requirements
from app.services.doc_parser import DocumentParseError, extract_text_from_file
from app.services.integrations import create_calendar_event
from app.workflows.engine import event_bus

logger = logging.getLogger(__name__)

PROPOSAL_SEQUENCE_KEY = "proposal_sent"
ONBOARDING_SEQUENCE_KEY = "won_onboarding"

FOLLOW_UP_STEPS: list[tuple[int, int, str, str]] = [
    (
        1,
        2,
        "Quick check-in on your proposal",
        "Hi {name}, just checking the proposal reached you cleanly — happy to walk through any of it.",
    ),
    (
        2,
        5,
        "Next steps and timeline",
        "Hi {name}, circling back on timeline and open scope items so we can hold your kickoff slot.",
    ),
    (
        3,
        10,
        "Closing the loop",
        "Hi {name}, I'll assume timing isn't right for now. If that changes, reply and I'll pick it straight back up.",
    ),
]


def _add_activity(db: Session, lead_id: int, kind: str, summary: str, actor: str) -> None:
    db.add(Activity(lead_id=lead_id, kind=kind, summary=summary, actor=actor))


# --------------------------------------------------------------- documents
def handle_document_uploaded(
    db: Session, lead_id: int | None, payload: dict[str, Any]
) -> dict[str, Any]:
    doc_id = payload.get("document_id")
    doc = db.get(Document, doc_id) if doc_id else None
    if not doc:
        return {"status": "failed", "skipped": "document_not_found"}

    try:
        raw_text, page_count = extract_text_from_file(Path(doc.storage_path))
        result = extract_document_requirements(raw_text, doc.filename)
    except DocumentParseError as exc:
        doc.status = "failed"
        doc.error_message = str(exc)[:500]
        db.add(doc)
        if lead_id:
            _add_activity(
                db, lead_id, "ai_event", f"Document '{doc.filename}' could not be processed: {exc}", "ai-doc-worker"
            )
        return {"status": "failed", "document_id": doc.id, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - persist the failure for the UI/retry
        logger.exception("Unexpected document processing failure")
        doc.status = "failed"
        doc.error_message = f"{type(exc).__name__}: {exc}"[:500]
        db.add(doc)
        return {"status": "failed", "document_id": doc.id, "error": str(exc)}

    requirements = result.requirements
    doc.raw_text = raw_text
    doc.extracted_data = requirements.model_dump()
    doc.missing_details = requirements.missing_details
    doc.status = "processed"
    doc.error_message = ""
    doc.page_count = page_count
    doc.processed_at = datetime.now(timezone.utc)
    db.add(doc)

    if lead_id:
        source = "AI" if result.ai_generated else "Fallback extractor"
        _add_activity(
            db,
            lead_id,
            "ai_event",
            f"{source} processed '{doc.filename}': {requirements.summary}",
            "ai-doc-worker",
        )

    return {
        "document_id": doc.id,
        "status": "processed",
        "ai_generated": result.ai_generated,
        "model": result.model_name,
        "missing_count": len(requirements.missing_details),
    }


# --------------------------------------------------------------- pipeline
def handle_proposal_sent_followups(
    db: Session, lead_id: int | None, payload: dict[str, Any]
) -> dict[str, Any]:
    new_stage = payload.get("new_stage")
    if new_stage != PipelineStage.PROPOSAL_SENT.value:
        return {"skipped": "stage_not_applicable"}
    if not lead_id:
        return {"status": "failed", "skipped": "no_lead_id"}

    lead = db.get(Lead, lead_id)
    if not lead:
        return {"status": "failed", "skipped": "lead_not_found"}

    existing = (
        db.query(FollowUp)
        .filter(FollowUp.lead_id == lead_id, FollowUp.sequence_key == PROPOSAL_SEQUENCE_KEY)
        .count()
    )
    if existing:
        return {"skipped": "sequence_already_scheduled", "existing": existing}

    now = datetime.now(timezone.utc)
    created_ids: list[int] = []
    for step_num, days_offset, subject, body_tpl in FOLLOW_UP_STEPS:
        follow_up = FollowUp(
            lead_id=lead.id,
            sequence_key=PROPOSAL_SEQUENCE_KEY,
            step_number=step_num,
            channel="email",
            subject=f"{subject} — {lead.company_name}",
            body=body_tpl.format(name=lead.contact_name),
            status="scheduled",
            scheduled_for=now + timedelta(days=days_offset),
        )
        db.add(follow_up)
        db.flush()
        created_ids.append(follow_up.id)

    _add_activity(
        db,
        lead.id,
        "ai_event",
        f"Scheduled {len(created_ids)} automated follow-up step(s) after proposal sent.",
        "followup-workflow",
    )
    return {"status": "completed", "follow_ups_scheduled": created_ids}


def handle_won_onboarding(
    db: Session, lead_id: int | None, payload: dict[str, Any]
) -> dict[str, Any]:
    if payload.get("new_stage") != PipelineStage.WON.value:
        return {"skipped": "stage_not_applicable"}
    if not lead_id:
        return {"status": "failed", "skipped": "no_lead_id"}

    lead = db.get(Lead, lead_id)
    if not lead:
        return {"status": "failed", "skipped": "lead_not_found"}

    existing = (
        db.query(Activity)
        .filter(Activity.lead_id == lead_id, Activity.actor == "onboarding-workflow")
        .count()
    )
    if existing:
        return {"skipped": "onboarding_already_triggered"}

    calendar = create_calendar_event(
        title=f"Kickoff Call — {lead.company_name}",
        attendee_email=lead.contact_email,
        when_iso=(datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
    )

    # Accepted proposals become 'accepted' — the deal is won.
    for proposal in db.query(Proposal).filter(Proposal.lead_id == lead_id, Proposal.status == "sent").all():
        proposal.status = "accepted"
        db.add(proposal)

    _add_activity(
        db,
        lead.id,
        "ai_event",
        f"Deal won. Kickoff call {calendar.get('mode', 'created')}; onboarding workflow triggered.",
        "onboarding-workflow",
    )
    return {"status": "completed", "onboarding_triggered": True, "calendar": calendar}


def handle_won_invoice(
    db: Session, lead_id: int | None, payload: dict[str, Any]
) -> dict[str, Any]:
    """Second subscriber on the same event — proves workflows compose."""
    if payload.get("new_stage") != PipelineStage.WON.value:
        return {"skipped": "stage_not_applicable"}
    if not lead_id:
        return {"status": "failed", "skipped": "no_lead_id"}

    lead = db.get(Lead, lead_id)
    if not lead:
        return {"status": "failed", "skipped": "lead_not_found"}

    existing = (
        db.query(Invoice)
        .filter(Invoice.lead_id == lead_id, Invoice.sequence_key == ONBOARDING_SEQUENCE_KEY)
        .first()
    )
    if existing:
        return {"skipped": "invoice_already_created", "invoice_id": existing.id}

    now = datetime.now(timezone.utc)
    count = db.query(Invoice).filter(Invoice.lead_id == lead_id).count() + 1
    invoice = Invoice(
        lead_id=lead.id,
        number=f"INV-{now.year}-{lead.id:04d}-{count:02d}",
        sequence_key=ONBOARDING_SEQUENCE_KEY,
        amount=float(lead.estimated_value or 0.0),
        status="draft",
        line_items=[
            {
                "description": "Internal automation platform — MVP",
                "quantity": 1,
                "unit_price": float(lead.estimated_value or 0.0),
            }
        ],
        issued_at=now,
        due_at=now + timedelta(days=14),
    )
    db.add(invoice)
    db.flush()

    _add_activity(
        db,
        lead.id,
        "ai_event",
        f"Draft invoice {invoice.number} created for ${float(invoice.amount):,.2f}.",
        "invoicing-workflow",
    )
    return {"status": "completed", "invoice_id": invoice.id, "number": invoice.number}


# --------------------------------------------------------------- replies
def handle_follow_up_reply(
    db: Session, lead_id: int | None, payload: dict[str, Any]
) -> dict[str, Any]:
    if not lead_id:
        return {"status": "failed", "skipped": "no_lead_id"}

    pending = (
        db.query(FollowUp)
        .filter(FollowUp.lead_id == lead_id, FollowUp.status == "scheduled")
        .all()
    )
    for follow_up in pending:
        follow_up.status = "cancelled_replied"
        db.add(follow_up)

    _add_activity(
        db,
        lead_id,
        "email",
        f"Client replied; cancelled {len(pending)} pending automated follow-up(s).",
        "followup-workflow",
    )
    return {"status": "completed", "cancelled_count": len(pending)}


def handle_follow_up_sent(
    db: Session, lead_id: int | None, payload: dict[str, Any]
) -> dict[str, Any]:
    """Audit successful sends and log them onto the lead timeline."""
    if not lead_id:
        return {"skipped": "no_lead_id"}
    step = payload.get("step_number", "?")
    _add_activity(
        db,
        lead_id,
        "email",
        f"Follow-up step {step} sent to the client.",
        "followup-dispatcher",
    )
    return {"status": "completed", "logged": True}


def register_workflows() -> None:
    """Wire all domain event subscribers at application startup."""
    event_bus.subscribe("document.uploaded", "ai_document_extraction", handle_document_uploaded)
    event_bus.subscribe("opportunity.stage_changed", "proposal_followup_sequence", handle_proposal_sent_followups)
    event_bus.subscribe("opportunity.stage_changed", "won_onboarding", handle_won_onboarding)
    event_bus.subscribe("opportunity.stage_changed", "invoice_generation", handle_won_invoice)
    event_bus.subscribe("follow_up.reply_received", "stop_follow_ups_on_reply", handle_follow_up_reply)
    event_bus.subscribe("follow_up.sent", "follow_up_audit", handle_follow_up_sent)
