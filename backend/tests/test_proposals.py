import pytest

import app.services.llm as llm_module
from app.config import settings
from app.services.llm import LLMError, LLMResponse

VALID_PROPOSAL = (
    "# Proposal: Acme Services — Internal Automation & CRM System\n\n"
    "## 1. Executive Summary\nA focused internal platform.\n\n"
    "## 2. Client Objectives\n- Automate intake\n\n"
    "## 3. Proposed Solution & Deliverables\n- Kanban CRM\n\n"
    "## 4. Delivery Plan\n- Week 1 discovery\n\n"
    "## 5. Investment\n$15,000 fixed scope.\n\n"
    "## 6. Assumptions & Open Questions\n- [Confirm with client]\n\n"
    "## 7. Next Steps\n- Approve\n"
)


def _generate(client, headers, lead_id, **payload):
    return client.post(
        f"/api/leads/{lead_id}/proposals/generate",
        json={"template_name": "standard_services", **payload},
        headers=headers,
    )


def test_generate_falls_back_to_template_without_provider(client, admin_headers, lead):
    response = _generate(client, admin_headers, lead["id"])
    assert response.status_code == 201, response.text
    proposal = response.json()

    assert proposal["status"] == "draft"
    assert proposal["ai_generated"] is False
    assert proposal["model_name"] == "deterministic-template"
    assert proposal["version"] == 1
    assert "Acme Services" in proposal["content_markdown"]
    assert "Estimated Investment" in proposal["content_markdown"]

    lead_after = client.get(f"/api/leads/{lead['id']}", headers=admin_headers).json()
    assert lead_after["stage"] == "proposal_draft"


def test_generate_uses_extracted_document_content(client, admin_headers, lead, processed_document):
    proposal = _generate(client, admin_headers, lead["id"]).json()
    body = proposal["content_markdown"].lower()
    assert "kanban" in body or "crm" in body
    assert "automate" in body
    assert "$20,000" in proposal["content_markdown"]


def test_generate_uses_llm_when_configured(client, admin_headers, lead, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    captured: dict = {}

    def fake_complete(messages, **kwargs):
        captured["messages"] = messages
        captured["kwargs"] = kwargs
        return LLMResponse(text=VALID_PROPOSAL, model="gpt-test")

    monkeypatch.setattr(llm_module, "complete", fake_complete)

    proposal = _generate(client, admin_headers, lead["id"], custom_instructions="Emphasise speed.").json()
    assert proposal["ai_generated"] is True
    assert proposal["model_name"] == "gpt-test"
    assert proposal["content_markdown"].startswith("# Proposal: Acme Services")
    assert captured["kwargs"]["temperature"] == 0.3
    assert "Emphasise speed." in captured["messages"][-1]["content"]


@pytest.mark.parametrize(
    "broken_output",
    [
        LLMResponse(text="I cannot help with that.", model="gpt-test"),
        LLMResponse(text="# Too short\n## only\n## two", model="gpt-test"),
    ],
)
def test_invalid_llm_output_falls_back(client, admin_headers, lead, monkeypatch, broken_output):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(llm_module, "complete", lambda *a, **k: broken_output)

    proposal = _generate(client, admin_headers, lead["id"]).json()
    assert proposal["ai_generated"] is False
    assert proposal["model_name"] == "deterministic-template"
    assert "Acme Services" in proposal["content_markdown"]


def test_llm_failure_falls_back_and_logs_reason(client, admin_headers, lead, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")

    def boom(*_args, **_kwargs):
        raise LLMError("provider down")

    monkeypatch.setattr(llm_module, "complete", boom)

    proposal = _generate(client, admin_headers, lead["id"]).json()
    assert proposal["ai_generated"] is False

    activities = client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).json()
    assert any("Fallback reason" in activity["summary"] for activity in activities)


def test_edit_bumps_version_and_requires_reapproval(client, admin_headers, lead):
    proposal = _generate(client, admin_headers, lead["id"]).json()
    approved = client.post(f"/api/proposals/{proposal['id']}/approve", headers=admin_headers).json()
    assert approved["status"] == "approved"
    assert approved["approved_at"] is not None

    edited = client.patch(
        f"/api/proposals/{proposal['id']}",
        json={"content_markdown": "# Revised\n\nNew content."},
        headers=admin_headers,
    )
    assert edited.status_code == 200
    assert edited.json()["version"] == 2
    assert edited.json()["status"] == "draft"
    assert edited.json()["approved_at"] is None
    assert edited.json()["content_markdown"] == "# Revised\n\nNew content."


def test_send_requires_approval_then_moves_pipeline(client, admin_headers, lead):
    proposal = _generate(client, admin_headers, lead["id"]).json()

    premature = client.post(f"/api/proposals/{proposal['id']}/send", headers=admin_headers)
    assert premature.status_code == 409
    assert "approved" in premature.json()["detail"].lower()

    client.post(f"/api/proposals/{proposal['id']}/approve", headers=admin_headers)
    sent = client.post(f"/api/proposals/{proposal['id']}/send", headers=admin_headers)
    assert sent.status_code == 200, sent.text
    assert sent.json()["status"] == "sent"
    assert sent.json()["sent_at"] is not None

    lead_after = client.get(f"/api/leads/{lead['id']}", headers=admin_headers).json()
    assert lead_after["stage"] == "proposal_sent"

    follow_ups = client.get(f"/api/leads/{lead['id']}/follow-ups", headers=admin_headers).json()
    assert [f["step_number"] for f in follow_ups] == [1, 2, 3]
    assert all(f["sequence_key"] == "proposal_sent" for f in follow_ups)
    assert all(f["status"] == "scheduled" for f in follow_ups)

    assert client.post(f"/api/proposals/{proposal['id']}/send", headers=admin_headers).status_code == 409
    assert client.patch(
        f"/api/proposals/{proposal['id']}",
        json={"content_markdown": "# nope"},
        headers=admin_headers,
    ).status_code == 409


def test_send_is_idempotent_on_followups(client, admin_headers, lead):
    proposal = _generate(client, admin_headers, lead["id"]).json()
    client.post(f"/api/proposals/{proposal['id']}/approve", headers=admin_headers)
    client.post(f"/api/proposals/{proposal['id']}/send", headers=admin_headers)

    # Re-entering proposal_sent (e.g. stage bounce) must not duplicate the sequence.
    client.patch(f"/api/leads/{lead['id']}", json={"stage": "qualified"}, headers=admin_headers)
    client.patch(f"/api/leads/{lead['id']}", json={"stage": "proposal_sent"}, headers=admin_headers)

    follow_ups = client.get(f"/api/leads/{lead['id']}/follow-ups", headers=admin_headers).json()
    assert len(follow_ups) == 3

    runs = client.get(
        f"/api/workflows/runs?event_name=opportunity.stage_changed&lead_id={lead['id']}",
        headers=admin_headers,
    ).json()
    skipped = [r for r in runs if r["workflow_name"] == "proposal_followup_sequence" and r["status"] == "completed"]
    assert any(run["result"].get("skipped") == "sequence_already_scheduled" for run in skipped)


def test_send_failure_keeps_proposal_approved(client, admin_headers, lead, monkeypatch):
    proposal = _generate(client, admin_headers, lead["id"]).json()
    client.post(f"/api/proposals/{proposal['id']}/approve", headers=admin_headers)

    import app.api.proposals as proposals_api

    monkeypatch.setattr(
        proposals_api,
        "send_email_notification",
        lambda *a, **k: {"delivered": False, "error": "smtp down", "mode": "webhook"},
    )

    response = client.post(f"/api/proposals/{proposal['id']}/send", headers=admin_headers)
    assert response.status_code == 502

    stored = client.get(f"/api/proposals/{proposal['id']}", headers=admin_headers).json()
    assert stored["status"] == "approved"
    assert stored["sent_at"] is None

    lead_after = client.get(f"/api/leads/{lead['id']}", headers=admin_headers).json()
    assert lead_after["stage"] != "proposal_sent"


def test_proposal_not_found(client, admin_headers):
    assert client.get("/api/proposals/999", headers=admin_headers).status_code == 404
    assert client.post("/api/proposals/999/approve", headers=admin_headers).status_code == 404
    assert client.post("/api/proposals/999/send", headers=admin_headers).status_code == 404
    assert (
        client.patch(
            "/api/proposals/999", json={"title": "x"}, headers=admin_headers
        ).status_code
        == 404
    )


def test_generate_requires_existing_lead(client, admin_headers):
    response = _generate(client, admin_headers, 999)
    assert response.status_code == 404


def test_proposal_listing(client, admin_headers, lead):
    first = _generate(client, admin_headers, lead["id"]).json()
    second = _generate(client, admin_headers, lead["id"]).json()
    listing = client.get(f"/api/leads/{lead['id']}/proposals", headers=admin_headers).json()
    assert {item["id"] for item in listing} == {first["id"], second["id"]}
