"""Seed a demo workspace so the CRM has something to click through.

Creates (idempotently) an admin, a teammate, six leads across the pipeline, a
processed client brief and two proposal drafts. Safe to run against a database
that already has data: existing companies/users are skipped.

    cd backend
    python scripts/seed_demo.py                       # http://127.0.0.1:8000
    python scripts/seed_demo.py --url http://127.0.0.1:8010 --password "..."

Uses the bearer login endpoint, so it needs ALLOW_BEARER_TOKENS=true (default).
"""

from __future__ import annotations

import argparse
import sys

import httpx

ADMIN = {
    "email": "demo@crm.example",
    "name": "Demo Admin",
    "password": "demo-passphrase-2026",
    "role": "admin",
}

TEAMMATE = {
    "email": "maya@crm.example",
    "name": "Maya Nakato",
    "password": "kestrel-falls-42",
    "role": "member",
}

LEADS = [
    {
        "company_name": "Northwind Logistics",
        "contact_name": "Ada Lovelace",
        "contact_email": "ada@northwind.co",
        "stage": "qualified",
        "estimated_value": 24000,
        "source": "referral",
        "notes": "Wants inbound RFP triage automated; 8 week pilot agreed.",
    },
    {
        "company_name": "Beacon Health",
        "contact_name": "Grace Hopper",
        "contact_email": "grace@beaconhealth.io",
        "stage": "doc_review",
        "estimated_value": 18500,
        "source": "inbound",
        "notes": "Replacing spreadsheet intake; document extraction is the priority.",
    },
    {
        "company_name": "Atlas Manufacturing",
        "contact_name": "Alan Turing",
        "contact_email": "alan@atlasmfg.com",
        "stage": "proposal_draft",
        "estimated_value": 32000,
        "source": "website",
        "notes": "Kanban pipeline with Gmail integration and automated follow-ups.",
    },
    {
        "company_name": "Kite Studio",
        "contact_name": "Katherine Johnson",
        "contact_email": "kj@kitestudio.co",
        "stage": "new_lead",
        "estimated_value": 9000,
        "source": "outbound",
        "notes": "Small studio; simple pipeline and invoicing.",
    },
    {
        "company_name": "Vertex Analytics",
        "contact_name": "Linus Torvalds",
        "contact_email": "linus@vertexanalytics.com",
        "stage": "proposal_sent",
        "estimated_value": 41000,
        "source": "referral",
        "notes": "12 week rollout; proposal sent, waiting on procurement.",
    },
    {
        "company_name": "Orchard Retail",
        "contact_name": "Margaret Hamilton",
        "contact_email": "mh@orchardretail.com",
        "stage": "won",
        "estimated_value": 15200,
        "source": "inbound",
        "notes": "CRM and invoicing rollout for 12 stores.",
    },
]

BRIEF = """Northwind Logistics — RFP response brief

Goal: Automate inbound RFP triage so no enquiry sits unanswered for more than a day.
Goal: Reduce proposal turnaround from five days to under 24 hours.
Deliverable: A Kanban pipeline with document intake and extraction.
Deliverable: AI-drafted proposals with a human approval step before sending.
Deliverable: A three-step follow-up sequence that stops automatically on reply.
Timeline: 8 weeks to pilot, full rollout in Q2.
Budget: $28,000 approved for this phase.
Security: SSO required for all staff; documents must stay in our tenant.
Constraint: Must integrate with Gmail and our existing HubSpot export.
"""


def _login(client: httpx.Client, email: str, password: str) -> str | None:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    if response.status_code != 200:
        return None
    return response.json().get("access_token")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--email", default=ADMIN["email"])
    parser.add_argument("--password", default=ADMIN["password"])
    args = parser.parse_args()

    with httpx.Client(base_url=args.url.rstrip("/"), timeout=30.0) as client:
        token = _login(client, args.email, args.password)

        if token is None:
            # First run against an empty database: bootstrap the admin account.
            register = client.post("/api/auth/register", json=ADMIN)
            if register.status_code not in {201, 409}:
                print(f"Could not create the demo admin: {register.status_code} {register.text}")
                return 1
            token = _login(client, ADMIN["email"], ADMIN["password"])
            if token is None:
                print(
                    "Admin exists but the credentials do not match. Pass --email/--password "
                    "for an existing admin, or point --url at a fresh database."
                )
                return 1
            print(f"created admin    {ADMIN['email']} / {ADMIN['password']}")

        if not token:
            print("Login succeeded but no bearer token was returned. Set ALLOW_BEARER_TOKENS=true.")
            return 1

        headers = {"Authorization": f"Bearer {token}"}

        try:
            users = client.get("/api/users", headers=headers).json()
        except ValueError:
            users = []
        if isinstance(users, list) and not any(u["email"] == TEAMMATE["email"] for u in users):
            created = client.post("/api/auth/register", json=TEAMMATE, headers=headers)
            if created.status_code == 201:
                print(f"created teammate {TEAMMATE['email']} / {TEAMMATE['password']}")

        leads = client.get("/api/leads", headers=headers, params={"limit": 500}).json()
        existing = {lead["company_name"] for lead in leads}
        created_leads: dict[str, dict] = {}
        for lead in LEADS:
            if lead["company_name"] in existing:
                continue
            response = client.post("/api/leads", json=lead, headers=headers)
            if response.status_code == 201:
                created_leads[lead["company_name"]] = response.json()
        print(f"leads            {len(created_leads)} created, {len(LEADS) - len(created_leads)} already present")

        # Give the pipeline real content: one processed brief + two draft proposals.
        all_leads = {lead["company_name"]: lead for lead in client.get("/api/leads", headers=headers).json()}
        northwind = all_leads.get("Northwind Logistics")

        if northwind:
            documents = client.get(f"/api/leads/{northwind['id']}/documents", headers=headers).json()
            if not documents:
                upload = client.post(
                    f"/api/leads/{northwind['id']}/documents",
                    headers=headers,
                    files={"file": ("northwind_rfp.txt", BRIEF.encode(), "text/plain")},
                )
                if upload.status_code == 201:
                    print(f"document         northwind_rfp.txt -> {upload.json()['status']}")

            proposals = client.get(f"/api/leads/{northwind['id']}/proposals", headers=headers).json()
            if not proposals:
                generated = client.post(
                    f"/api/leads/{northwind['id']}/proposals/generate",
                    headers=headers,
                    json={
                        "template_name": "standard_services",
                        "custom_instructions": "Emphasise SSO and a 24-hour proposal SLA.",
                    },
                )
                if generated.status_code == 201:
                    print(f"proposal         {generated.json()['title']}")

        print(f"\nworkspace ready at {args.url}")
        print(f"  admin    {args.email} / {args.password}")
        print(f"  member   {TEAMMATE['email']} / {TEAMMATE['password']}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
