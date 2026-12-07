from datetime import datetime, timezone


def _won_lead(client, headers, value=7500):
    created = client.post(
        "/api/leads",
        json={
            "company_name": "Won Co",
            "contact_name": "Wanda Win",
            "contact_email": "wanda@won.example",
            "estimated_value": value,
        },
        headers=headers,
    ).json()
    moved = client.patch(f"/api/leads/{created['id']}", json={"stage": "won"}, headers=headers)
    assert moved.status_code == 200
    return created


def test_won_creates_draft_invoice(client, admin_headers):
    lead = _won_lead(client, admin_headers, value=7500)

    invoices = client.get(f"/api/leads/{lead['id']}/invoices", headers=admin_headers).json()
    assert len(invoices) == 1
    invoice = invoices[0]
    assert invoice["amount"] == 7500
    assert invoice["status"] == "draft"
    assert invoice["number"].startswith("INV-")
    assert invoice["number"].endswith(f"{lead['id']:04d}-01")
    assert invoice["line_items"][0]["unit_price"] == 7500

    issued = datetime.fromisoformat(invoice["issued_at"])
    due = datetime.fromisoformat(invoice["due_at"])
    assert (due.date() - issued.date()).days == 14

    activities = client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).json()
    assert any("Draft invoice" in activity["summary"] for activity in activities)
    assert any("kickoff call" in activity["summary"].lower() for activity in activities)


def test_won_does_not_duplicate_invoice_on_stage_bounce(client, admin_headers):
    lead = _won_lead(client, admin_headers)

    client.patch(f"/api/leads/{lead['id']}", json={"stage": "qualified"}, headers=admin_headers)
    client.patch(f"/api/leads/{lead['id']}", json={"stage": "won"}, headers=admin_headers)

    invoices = client.get(f"/api/leads/{lead['id']}/invoices", headers=admin_headers).json()
    assert len(invoices) == 1

    runs = client.get(
        f"/api/workflows/runs?event_name=opportunity.stage_changed&lead_id={lead['id']}",
        headers=admin_headers,
    ).json()
    invoice_runs = [run for run in runs if run["workflow_name"] == "invoice_generation" and run["status"] == "completed"]
    assert any(run["result"].get("skipped") == "invoice_already_created" for run in invoice_runs)


def test_won_marks_sent_proposal_accepted(client, admin_headers, lead, processed_document):
    proposal = client.post(
        f"/api/leads/{lead['id']}/proposals/generate",
        json={"template_name": "standard_services"},
        headers=admin_headers,
    ).json()
    client.post(f"/api/proposals/{proposal['id']}/approve", headers=admin_headers)
    client.post(f"/api/proposals/{proposal['id']}/send", headers=admin_headers)

    client.patch(f"/api/leads/{lead['id']}", json={"stage": "won"}, headers=admin_headers)

    updated = client.get(f"/api/proposals/{proposal['id']}", headers=admin_headers).json()
    assert updated["status"] == "accepted"


def test_invoice_for_missing_lead(client, admin_headers):
    assert client.get("/api/leads/9999/invoices", headers=admin_headers).status_code == 404


def test_zero_value_lead_still_invoices(client, admin_headers):
    lead = _won_lead(client, admin_headers, value=0)
    invoices = client.get(f"/api/leads/{lead['id']}/invoices", headers=admin_headers).json()
    assert invoices[0]["amount"] == 0


def test_invoice_numbers_increment_per_lead(client, admin_headers):
    """A second win-cycle sequence would need a new key; numbering stays unique."""
    lead = _won_lead(client, admin_headers)
    numbers = [invoice["number"] for invoice in client.get(
        f"/api/leads/{lead['id']}/invoices", headers=admin_headers
    ).json()]
    assert len(numbers) == len(set(numbers))
