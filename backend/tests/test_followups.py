import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models import FollowUp, Lead


def _iso(dt: datetime) -> str:
    return dt.isoformat()


@pytest.fixture
def due_follow_up(db_session, lead):
    follow_up = FollowUp(
        lead_id=lead["id"],
        sequence_key=f"test-{uuid.uuid4().hex[:8]}",
        step_number=1,
        subject="Checking in",
        body="Hi Jane, any questions?",
        scheduled_for=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    db_session.add(follow_up)
    db_session.commit()
    db_session.refresh(follow_up)
    return follow_up.id


def _dispatch(client, headers, **payload):
    return client.post("/api/workflows/dispatch", json=payload, headers=headers)


def _refresh(session_factory, follow_up_id: int) -> FollowUp:
    session = session_factory()
    try:
        session.expire_all()
        return session.get(FollowUp, follow_up_id)
    finally:
        session.close()


def test_dispatch_skips_future_follow_ups(client, admin_headers, db_session, lead):
    future = FollowUp(
        lead_id=lead["id"],
        sequence_key="future",
        step_number=1,
        subject="Later",
        body="Not yet",
        scheduled_for=datetime.now(timezone.utc) + timedelta(days=2),
    )
    db_session.add(future)
    db_session.commit()

    response = _dispatch(client, admin_headers)
    assert response.status_code == 200
    assert response.json()["dispatched"] == 0
    assert response.json()["skipped"] == 0

    db_session.expire_all()
    assert db_session.get(FollowUp, future.id).status == "scheduled"


def test_dispatch_sends_due_follow_up_and_logs_activity(
    client, admin_headers, lead, due_follow_up, session_factory
):
    response = _dispatch(client, admin_headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["dispatched"] == 1
    assert result["items"][0]["follow_up_id"] == due_follow_up
    assert result["items"][0]["status"] == "sent"

    stored = _refresh(session_factory, due_follow_up)
    assert stored.status == "sent"
    assert stored.attempts == 1
    assert stored.sent_at is not None
    assert stored.last_error == ""

    activities = client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).json()
    assert any("Follow-up step 1 sent" in activity["summary"] for activity in activities)

    runs = client.get(
        f"/api/workflows/runs?event_name=follow_up.sent&lead_id={lead['id']}", headers=admin_headers
    ).json()
    assert runs and runs[0]["status"] == "completed"


def test_dispatch_is_idempotent(client, admin_headers, due_follow_up):
    assert _dispatch(client, admin_headers).json()["dispatched"] == 1
    second = _dispatch(client, admin_headers).json()
    assert second["dispatched"] == 0
    assert second["items"] == []


def test_dispatch_retries_then_marks_failed(
    client, admin_headers, due_follow_up, session_factory, monkeypatch
):
    import app.workflows.dispatcher as dispatcher

    monkeypatch.setattr(
        dispatcher,
        "send_email_notification",
        lambda *a, **k: {"delivered": False, "error": "smtp 550", "mode": "webhook"},
    )

    first = _dispatch(client, admin_headers).json()
    assert first["dispatched"] == 0
    assert first["retried"] == 1

    stored = _refresh(session_factory, due_follow_up)
    assert stored.status == "scheduled"
    assert stored.attempts == 1
    assert "smtp 550" in stored.last_error

    assert _dispatch(client, admin_headers).json()["retried"] == 1
    third = _dispatch(client, admin_headers).json()
    assert third["failed"] == 1

    stored = _refresh(session_factory, due_follow_up)
    assert stored.status == "failed"
    assert stored.attempts == 3


def test_dispatch_survives_sender_exception(client, admin_headers, due_follow_up, session_factory, monkeypatch):
    import app.workflows.dispatcher as dispatcher

    def explode(*_args, **_kwargs):
        raise RuntimeError("provider crashed")

    monkeypatch.setattr(dispatcher, "send_email_notification", explode)

    result = _dispatch(client, admin_headers).json()
    assert result["retried"] == 1
    stored = _refresh(session_factory, due_follow_up)
    assert stored.status == "scheduled"
    assert "provider crashed" in stored.last_error


def test_dispatch_respects_limit(client, admin_headers, db_session, lead):
    for index in range(3):
        db_session.add(
            FollowUp(
                lead_id=lead["id"],
                sequence_key=f"bulk-{index}",
                step_number=1,
                subject=f"Step {index}",
                body="body",
                scheduled_for=datetime.now(timezone.utc) - timedelta(hours=1),
            )
        )
    db_session.commit()

    result = _dispatch(client, admin_headers, limit=2).json()
    assert result["dispatched"] == 2

    remaining = _dispatch(client, admin_headers, limit=2).json()
    assert remaining["dispatched"] == 1


def test_dispatch_accepts_naive_as_of(client, admin_headers, due_follow_up):
    naive = datetime.now().replace(tzinfo=None)
    response = _dispatch(client, admin_headers, as_of=naive.isoformat())
    assert response.status_code == 200
    assert response.json()["as_of"]


def test_dispatch_past_as_of_sends_nothing(client, admin_headers, due_follow_up):
    past = datetime.now(timezone.utc) - timedelta(days=30)
    response = _dispatch(client, admin_headers, as_of=_iso(past))
    assert response.json()["dispatched"] == 0


def test_reply_cancels_pending_but_not_sent(
    client, admin_headers, lead, db_session, due_follow_up, session_factory
):
    sent = FollowUp(
        lead_id=lead["id"],
        sequence_key="already-sent",
        step_number=1,
        subject="Sent earlier",
        body="body",
        status="sent",
        scheduled_for=datetime.now(timezone.utc) - timedelta(days=1),
    )
    db_session.add(sent)
    db_session.commit()

    response = client.post(f"/api/leads/{lead['id']}/follow-ups/reply", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["workflow_runs"] == 1

    db_session.expire_all()
    assert db_session.get(FollowUp, due_follow_up).status == "cancelled_replied"
    assert db_session.get(FollowUp, sent.id).status == "sent"

    activities = client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).json()
    assert any("cancelled" in activity["summary"] for activity in activities)


def test_due_count_endpoint(client, admin_headers, due_follow_up):
    response = client.get("/api/workflows/dispatch/due", headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {"due": 1, "scheduled": 1}


def test_dispatch_skips_orphaned_follow_up(client, admin_headers, db_session, lead, session_factory):
    """A follow-up whose lead disappeared is skipped, not crashed on."""
    follow_up = FollowUp(
        lead_id=lead["id"],
        sequence_key="orphan",
        step_number=1,
        subject="Orphan",
        body="body",
        scheduled_for=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    db_session.add(follow_up)
    db_session.commit()

    # Delete the lead behind SQLAlchemy's back to simulate a dangling row.
    db_session.execute(Lead.__table__.delete().where(Lead.id == lead["id"]))
    db_session.commit()

    result = _dispatch(client, admin_headers).json()
    assert result["skipped"] == 1
    assert result["dispatched"] == 0
