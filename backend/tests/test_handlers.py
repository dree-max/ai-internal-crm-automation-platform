from datetime import datetime, timedelta, timezone

import pytest

import app.workflows.handlers as handlers
from app.models import Document, FollowUp, Lead


def _lead(db) -> Lead:
    lead = Lead(
        company_name="Handler Co",
        contact_name="Hana",
        contact_email="hana@example.com",
        stage="qualified",
        estimated_value=1000,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return lead


def test_document_handler_skips_unknown_document(db_session):
    result = handlers.handle_document_uploaded(db_session, None, {})
    assert result["status"] == "failed"
    assert result["skipped"] == "document_not_found"


def test_document_handler_marks_missing_file_failed(db_session):
    lead = _lead(db_session)
    document = Document(
        lead_id=lead.id,
        filename="nope.txt",
        storage_path="C:/definitely/not/here.txt",
        status="processing",
    )
    db_session.add(document)
    db_session.commit()

    result = handlers.handle_document_uploaded(
        db_session, lead.id, {"document_id": document.id}
    )
    assert result["status"] == "failed"
    db_session.commit()  # the workflow engine commits after the handler returns
    db_session.refresh(document)
    assert document.status == "failed"
    assert "missing" in document.error_message.lower()


def test_document_handler_catches_unexpected_errors(db_session, monkeypatch):
    lead = _lead(db_session)
    path = "C:/tmp/unused.txt"
    document = Document(lead_id=lead.id, filename="boom.txt", storage_path=path, status="processing")
    db_session.add(document)
    db_session.commit()

    def explode(*_args, **_kwargs):
        raise RuntimeError("parser crashed")

    monkeypatch.setattr(handlers, "extract_text_from_file", explode)
    result = handlers.handle_document_uploaded(db_session, lead.id, {"document_id": document.id})
    assert result["status"] == "failed"
    db_session.commit()
    db_session.refresh(document)
    assert document.status == "failed"
    assert "parser crashed" in document.error_message


def test_proposal_sequence_requires_valid_stage_and_lead(db_session):
    assert handlers.handle_proposal_sent_followups(
        db_session, None, {"new_stage": "qualified"}
    )["skipped"] == "stage_not_applicable"

    no_lead = handlers.handle_proposal_sent_followups(
        db_session, None, {"new_stage": "proposal_sent"}
    )
    assert no_lead["status"] == "failed"

    missing = handlers.handle_proposal_sent_followups(
        db_session, 999, {"new_stage": "proposal_sent"}
    )
    assert missing["status"] == "failed"


def test_onboarding_and_invoice_require_a_lead(db_session):
    for handler in (handlers.handle_won_onboarding, handlers.handle_won_invoice):
        assert handler(db_session, None, {"new_stage": "qualified"})["skipped"] == "stage_not_applicable"
        no_lead = handler(db_session, None, {"new_stage": "won"})
        assert no_lead["status"] == "failed" and no_lead["skipped"] == "no_lead_id"
        missing = handler(db_session, 999, {"new_stage": "won"})
        assert missing["status"] == "failed"


def test_reply_handler_requires_lead(db_session):
    assert handlers.handle_follow_up_reply(db_session, None, {})["status"] == "failed"


def test_follow_up_audit_skips_without_lead(db_session):
    assert handlers.handle_follow_up_sent(db_session, None, {})["skipped"] == "no_lead_id"


def test_proposal_sequence_creates_three_steps(db_session):
    lead = _lead(db_session)
    result = handlers.handle_proposal_sent_followups(
        db_session, lead.id, {"new_stage": "proposal_sent"}
    )
    assert result["status"] == "completed"
    assert len(result["follow_ups_scheduled"]) == 3

    follow_ups = db_session.query(FollowUp).filter(FollowUp.lead_id == lead.id).all()
    offsets = sorted(f.scheduled_for for f in follow_ups)
    assert all(f.sequence_key == "proposal_sent" for f in follow_ups)
    # SQLite stores naive datetimes; compare against naive UTC now.
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    assert offsets[0] > now + timedelta(days=1)
    assert offsets[-1] < now + timedelta(days=11)
