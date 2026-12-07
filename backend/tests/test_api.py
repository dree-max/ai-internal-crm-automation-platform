from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_end_to_end_crm_doc_proposal_and_workflows(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    with TestClient(app) as client:
        # 1. Create a lead
        resp = client.post(
            "/api/leads",
            json={
                "company_name": "Acme Services",
                "contact_name": "Jane Doe",
                "contact_email": "jane@acme.example",
                "source": "website",
                "estimated_value": 15000,
                "owner": "dylan",
                "notes": "Needs automated proposal & follow-up workflows.",
            },
        )
        assert resp.status_code == 201
        lead_id = resp.json()["id"]

        # 2. Upload a client requirements document -> triggers AI extraction workflow
        doc_content = (
            "Goal: Automate our manual client intake and proposal process.\n"
            "Deliverable: Build a Kanban CRM board with Gmail integration.\n"
            "Timeline: 6 weeks target launch.\n"
        ).encode("utf-8")
        doc_resp = client.post(
            f"/api/leads/{lead_id}/documents",
            files={"file": ("acme_rfp.txt", doc_content, "text/plain")},
        )
        assert doc_resp.status_code == 201
        doc_data = doc_resp.json()
        assert doc_data["status"] == "processed"
        assert len(doc_data["extracted_data"]["client_goals"]) >= 1
        assert len(doc_data["missing_details"]) >= 1

        # 3. Generate a proposal from CRM + extracted document
        prop_resp = client.post(
            f"/api/leads/{lead_id}/proposals/generate",
            json={"template_name": "standard_services"},
        )
        assert prop_resp.status_code == 201
        proposal_id = prop_resp.json()["id"]
        assert "Acme Services" in prop_resp.json()["content_markdown"]

        # 4. Send proposal -> moves stage to proposal_sent & schedules follow-ups
        send_resp = client.post(f"/api/proposals/{proposal_id}/send")
        assert send_resp.status_code == 200
        assert send_resp.json()["status"] == "sent"

        fu_resp = client.get(f"/api/leads/{lead_id}/follow-ups")
        assert fu_resp.status_code == 200
        assert len(fu_resp.json()) == 2
        assert all(f["status"] == "scheduled" for f in fu_resp.json())

        # 5. Simulate client reply -> cancels pending follow-ups
        reply_resp = client.post(f"/api/leads/{lead_id}/follow-ups/reply")
        assert reply_resp.status_code == 200
        fu_after = client.get(f"/api/leads/{lead_id}/follow-ups").json()
        assert all(f["status"] == "cancelled_replied" for f in fu_after)

        # 6. Verify workflow audit log
        runs = client.get("/api/workflows/runs").json()
        assert len(runs) >= 3
