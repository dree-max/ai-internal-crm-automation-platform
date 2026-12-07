"""Live end-to-end smoke test against a running API.

Usage (from the backend directory, with the venv active):

    uvicorn app.main:app --port 8010
    python scripts/e2e_smoke.py http://127.0.0.1:8010

Exercises the real HTTP surface: auth, CRM, document ingestion, proposal
review + send, follow-up dispatch, reply handling, invoicing and the dashboard.
"""

import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010").rstrip("/")
STAMP = int(time.time())
EMAIL = f"e2e+{STAMP}@example.com"
PASSWORD = "supersecret123"

passed: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    if not condition:
        print(f"FAIL  {label} {detail}")
        sys.exit(1)
    passed.append(label)
    print(f"ok    {label}")


def main() -> None:
    client = httpx.Client(base_url=BASE, timeout=30.0)

    for attempt in range(60):
        try:
            if client.get("/health").status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    else:
        print("FAIL  API never became healthy")
        sys.exit(1)
    check("health", True)

    register = client.post(
        "/api/auth/register",
        json={"email": EMAIL, "name": "E2E Admin", "password": PASSWORD},
    )
    check("bootstrap admin registration", register.status_code == 201, register.text)
    check("first user is admin", register.json()["role"] == "admin")

    login = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    check("login", login.status_code == 200, login.text)
    client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"

    unauthorised = httpx.get(f"{BASE}/api/leads")
    check("protected endpoints reject anonymous calls", unauthorised.status_code == 401)

    lead = client.post(
        "/api/leads",
        json={
            "company_name": "E2E Acme",
            "contact_name": "Jane Doe",
            "contact_email": "jane@acme.example",
            "estimated_value": 18500,
            "notes": "Smoke-test lead.",
        },
    )
    check("create lead", lead.status_code == 201, lead.text)
    lead_id = lead.json()["id"]

    document = client.post(
        f"/api/leads/{lead_id}/documents",
        files={
            "file": (
                "rfp.txt",
                b"Goal: Automate client intake.\n"
                b"Deliverable: Build a Kanban CRM with Gmail integration.\n"
                b"Timeline: 6 weeks target launch.\n"
                b"Budget: $20,000 approved.\n"
                b"Security: SSO required.\n",
                "text/plain",
            )
        },
    )
    check("upload + process document", document.status_code == 201, document.text)
    check("document processed", document.json()["status"] == "processed")
    check("goals extracted", bool(document.json()["extracted_data"].get("client_goals")))
    check("missing details flagged", bool(document.json()["missing_details"]))

    proposal = client.post(
        f"/api/leads/{lead_id}/proposals/generate",
        json={"template_name": "standard_services", "custom_instructions": "Lead with speed."},
    )
    check("generate proposal", proposal.status_code == 201, proposal.text)
    proposal_id = proposal.json()["id"]
    check("proposal is a draft", proposal.json()["status"] == "draft")
    check("proposal mentions the client", "E2E Acme" in proposal.json()["content_markdown"])

    premature = client.post(f"/api/proposals/{proposal_id}/send")
    check("send blocked before approval", premature.status_code == 409, premature.text)

    approved = client.post(f"/api/proposals/{proposal_id}/approve")
    check("approve proposal", approved.status_code == 200 and approved.json()["status"] == "approved")

    updated = client.patch(
        f"/api/proposals/{proposal_id}",
        json={"content_markdown": approved.json()["content_markdown"] + "\n\nReviewed by E2E."},
    )
    check("edit proposal bumps version", updated.status_code == 200 and updated.json()["version"] == 2)
    check("edit resets approval", updated.json()["status"] == "draft")
    client.post(f"/api/proposals/{proposal_id}/approve")

    sent = client.post(f"/api/proposals/{proposal_id}/send")
    check("send proposal", sent.status_code == 200 and sent.json()["status"] == "sent", sent.text)
    check("lead moved to proposal_sent",
          client.get(f"/api/leads/{lead_id}").json()["stage"] == "proposal_sent")

    follow_ups = client.get(f"/api/leads/{lead_id}/follow-ups").json()
    check("follow-up sequence created", len(follow_ups) == 3)
    check("follow-ups scheduled", all(item["status"] == "scheduled" for item in follow_ups))

    as_of = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    dispatch = client.post("/api/workflows/dispatch", json={"as_of": as_of, "limit": 50})
    check("dispatch due follow-ups", dispatch.status_code == 200, dispatch.text)
    check("all three emails dispatched", dispatch.json()["dispatched"] == 3, dispatch.text)

    follow_ups = client.get(f"/api/leads/{lead_id}/follow-ups").json()
    check("follow-ups marked sent", all(item["status"] == "sent" for item in follow_ups))
    check("send timestamps recorded", all(item["sent_at"] for item in follow_ups))

    activity = client.get(f"/api/leads/{lead_id}/activities").json()
    check("send logged on the timeline",
          any("Follow-up step" in item["summary"] for item in activity))

    replied = client.post(f"/api/leads/{lead_id}/follow-ups/reply")
    check("reply webhook accepted", replied.status_code == 200)

    won = client.patch(f"/api/leads/{lead_id}", json={"stage": "won"})
    check("move lead to won", won.status_code == 200 and won.json()["stage"] == "won")

    invoices = client.get(f"/api/leads/{lead_id}/invoices").json()
    check("invoice generated on win", len(invoices) == 1)
    check("invoice amount matches deal", invoices[0]["amount"] == 18500)
    check("invoice numbered", invoices[0]["number"].startswith("INV-"))

    proposal_after = client.get(f"/api/proposals/{proposal_id}").json()
    check("proposal accepted on win", proposal_after["status"] == "accepted")

    runs = client.get("/api/workflows/runs", params={"lead_id": lead_id, "limit": 200}).json()
    names = {run["workflow_name"] for run in runs}
    check("all workflows executed",
          {"ai_document_extraction", "proposal_followup_sequence", "invoice_generation",
           "won_onboarding", "follow_up_audit"} <= names, str(names))
    check("no failed workflow runs", all(run["status"] != "failed" for run in runs),
          str([run for run in runs if run["status"] == "failed"]))

    stats = client.get("/api/dashboard").json()
    check("dashboard counts the lead", stats["total_leads"] == 1)
    check("dashboard counts win value", stats["won_value"] == 18500)
    check("dashboard counts invoice", stats["invoices_total"] == 18500)
    check("dashboard counts processed document", stats["documents_processed"] == 1)

    subscribers = client.get("/api/workflows/subscribers").json()
    check("workflow registry exposed", len(subscribers) >= 6)

    print(f"\n{len(passed)} checks passed against {BASE}")


if __name__ == "__main__":
    main()
