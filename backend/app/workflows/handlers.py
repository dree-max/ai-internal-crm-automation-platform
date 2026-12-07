"""Built-in workflow subscribers demonstrating modular, extensible automation."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import Activity, Document, FollowUp, Lead, PipelineStage
from app.services.ai import extract_document_requirements
from app.services.doc_parser import extract_text_from_file
from app.services.integrations import create_calendar_event
from app.workflows.engine import event_bus


def handle_document_uploaded(db: Session, lead_id: int | None, payload: dict[str, Any]) -> dict[str, Any]:
    doc_id = payload.get("document_id")
    doc = db.get(Document, doc_id)
    if not doc:
        return {"skipped": "document_not_found"}

    raw_text = extract_text_from_file(Path(doc.storage_path))
    extracted = extract_document_requirements(raw_text, doc.filename)

    doc.raw_text = raw_text
    doc.extracted_data = extracted.model_dump()
    doc.missing_details = extracted.missing_details
    doc.status = "processed"
    db.add(doc)

    if lead_id:
        db.add(
            Activity(
                lead_id=lead_id,
                kind="ai_event",
                summary=f"AI processed '{doc.filename}': {extracted.summary}",
                actor="ai-doc-worker",
            )
        )
    return {"document_id": doc.id, "missing_count": len(extracted.missing_details)}


def handle_stage_changed(db: Session, lead_id: int | None, payload: dict[str, Any]) -> dict[str, Any]:
    new_stage = payload.get("new_stage")
    if not lead_id:
        return {"skipped": "no_lead_id"}

    lead = db.get(Lead, lead_id)
    if not lead:
        return {"skipped": "lead_not_found"}

    if new_stage == PipelineStage.PROPOSAL_SENT.value:
        now = datetime.now(timezone.utc)
        steps = [
            (1, 2, f"Quick check-in on {lead.company_name} proposal", "Hi {name}, wanted to make sure the proposal came through cleanly and see if you have any questions."),
            (2, 5, f"Next steps for {lead.company_name}", "Hi {name}, circling back on the timeline and open scope items so we can reserve your kickoff slot."),
        ]
        created_ids = []
        for step_num, days_offset, subject, body_tpl in steps:
            fu = FollowUp(
                lead_id=lead.id,
                step_number=step_num,
                channel="email",
                subject=subject,
                body=body_tpl.format(name=lead.contact_name),
                status="scheduled",
                scheduled_for=now + timedelta(days=days_offset),
            )
            db.add(fu)
            db.flush()
            created_ids.append(fu.id)

        db.add(
            Activity(
                lead_id=lead.id,
                kind="ai_event",
                summary=f"Scheduled {len(created_ids)} automated follow-up step(s) after proposal sent.",
                actor="followup-workflow",
            )
        )
        return {"follow_ups_scheduled": created_ids}

    if new_stage == PipelineStage.WON.value:
        # Example extension point: Client Onboarding / Invoice Generation
        cal = create_calendar_event(
            title=f"Kickoff Call — {lead.company_name}",
            attendee_email=lead.contact_email,
            when_iso=(datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
        )
        db.add(
            Activity(
                lead_id=lead.id,
                kind="ai_event",
                summary=f"Deal won! Triggered onboarding kickoff ({cal.get('mode')}) and ready for invoicing.",
                actor="onboarding-workflow",
            )
        )
        return {"onboarding_triggered": True, "calendar": cal}

    return {"no_action_for_stage": new_stage}


def handle_follow_up_reply(db: Session, lead_id: int | None, payload: dict[str, Any]) -> dict[str, Any]:
    if not lead_id:
        return {"skipped": "no_lead_id"}

    pending = (
        db.query(FollowUp)
        .filter(FollowUp.lead_id == lead_id, FollowUp.status == "scheduled")
        .all()
    )
    for fu in pending:
        fu.status = "cancelled_replied"
        db.add(fu)

    db.add(
        Activity(
            lead_id=lead_id,
            kind="email",
            summary=f"Client replied; cancelled {len(pending)} pending automated follow-up(s).",
            actor="followup-workflow",
        )
    )
    return {"cancelled_count": len(pending)}


def register_workflows() -> None:
    """Wire all domain event subscribers at application startup."""
    event_bus.subscribe("document.uploaded", "ai_document_extraction", handle_document_uploaded)
    event_bus.subscribe("opportunity.stage_changed", "stage_automation", handle_stage_changed)
    event_bus.subscribe("follow_up.reply_received", "stop_follow_ups_on_reply", handle_follow_up_reply)
