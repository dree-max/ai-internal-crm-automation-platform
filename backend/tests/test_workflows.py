import uuid

from app.models import Lead, WorkflowRun
from app.workflows.engine import event_bus


def test_failing_workflow_rolls_back_its_writes_without_affecting_others(db_session):
    event = f"test.event.{uuid.uuid4().hex[:8]}"
    bad_marker = f"bad-{uuid.uuid4().hex[:8]}"
    good_marker = f"good-{uuid.uuid4().hex[:8]}"

    def bad_handler(db, lead_id, payload):
        db.add(Lead(company_name=bad_marker, contact_name="Bad", contact_email="bad@example.com"))
        db.flush()
        raise RuntimeError("handler exploded")

    def good_handler(db, lead_id, payload):
        db.add(Lead(company_name=good_marker, contact_name="Good", contact_email="good@example.com"))
        return {"created": good_marker}

    def soft_fail_handler(db, lead_id, payload):
        return {"status": "failed", "error": "domain failure"}

    event_bus.subscribe(event, "bad_workflow", bad_handler)
    event_bus.subscribe(event, "good_workflow", good_handler)
    event_bus.subscribe(event, "soft_fail_workflow", soft_fail_handler)

    runs = event_bus.emit(db_session, event, lead_id=None, payload={"x": 1})

    by_name = {run.workflow_name: run for run in runs}
    assert by_name["bad_workflow"].status == "failed"
    assert "handler exploded" in by_name["bad_workflow"].result["error"]
    assert by_name["good_workflow"].status == "completed"
    assert by_name["soft_fail_workflow"].status == "failed"
    assert all(isinstance(run.duration_ms, int) for run in runs)

    # The failing handler's insert was rolled back; the good handler's survived.
    assert db_session.query(Lead).filter(Lead.company_name == bad_marker).count() == 0
    assert db_session.query(Lead).filter(Lead.company_name == good_marker).count() == 1
    assert db_session.query(WorkflowRun).filter(WorkflowRun.event_name == event).count() == 3


def test_subscribers_endpoint_lists_all_workflows(client, admin_headers):
    response = client.get("/api/workflows/subscribers", headers=admin_headers)
    assert response.status_code == 200
    pairs = {(item["event_name"], item["workflow_name"]) for item in response.json()}
    assert ("document.uploaded", "ai_document_extraction") in pairs
    assert ("opportunity.stage_changed", "proposal_followup_sequence") in pairs
    assert ("opportunity.stage_changed", "invoice_generation") in pairs
    assert ("follow_up.sent", "follow_up_audit") in pairs


def test_workflow_run_filters(client, admin_headers, processed_document, lead):
    runs = client.get("/api/workflows/runs", headers=admin_headers).json()
    assert runs

    documents = client.get(
        "/api/workflows/runs?event_name=document.uploaded", headers=admin_headers
    ).json()
    assert documents
    assert all(run["event_name"] == "document.uploaded" for run in documents)

    failed = client.get("/api/workflows/runs?status=failed", headers=admin_headers).json()
    assert all(run["status"] == "failed" for run in failed)

    by_lead = client.get(f"/api/workflows/runs?lead_id={lead['id']}", headers=admin_headers).json()
    assert all(run["lead_id"] == lead["id"] for run in by_lead)

    limited = client.get("/api/workflows/runs?limit=1", headers=admin_headers).json()
    assert len(limited) == 1


def test_stage_change_fans_out_to_all_subscribers(client, admin_headers, lead):
    client.patch(f"/api/leads/{lead['id']}", json={"stage": "won"}, headers=admin_headers)

    runs = client.get(
        f"/api/workflows/runs?event_name=opportunity.stage_changed&lead_id={lead['id']}",
        headers=admin_headers,
    ).json()
    names = {run["workflow_name"] for run in runs}
    assert names == {"proposal_followup_sequence", "won_onboarding", "invoice_generation"}


def test_workflow_runs_record_payload_and_result(client, admin_headers, lead):
    client.patch(f"/api/leads/{lead['id']}", json={"stage": "qualified"}, headers=admin_headers)
    runs = client.get(
        f"/api/workflows/runs?event_name=opportunity.stage_changed&lead_id={lead['id']}",
        headers=admin_headers,
    ).json()
    proposal_run = next(r for r in runs if r["workflow_name"] == "proposal_followup_sequence")
    assert proposal_run["payload"]["new_stage"] == "qualified"
    assert proposal_run["result"]["skipped"] == "stage_not_applicable"
