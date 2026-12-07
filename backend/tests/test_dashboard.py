def test_dashboard_empty(client, admin_headers):
    stats = client.get("/api/dashboard", headers=admin_headers).json()
    assert stats["total_leads"] == 0
    assert stats["pipeline_value"] == 0
    assert stats["stage_counts"]["new_lead"] == 0
    assert set(stats["stage_counts"]) == {
        "new_lead",
        "qualified",
        "doc_review",
        "proposal_draft",
        "proposal_sent",
        "won",
        "lost",
    }


def test_dashboard_reflects_pipeline_state(client, admin_headers, lead, processed_document):
    # Lead 1: proposal sent (counts toward open pipeline, 3 follow-ups scheduled).
    proposal = client.post(
        f"/api/leads/{lead['id']}/proposals/generate",
        json={"template_name": "standard_services"},
        headers=admin_headers,
    ).json()
    client.post(f"/api/proposals/{proposal['id']}/approve", headers=admin_headers)
    client.post(f"/api/proposals/{proposal['id']}/send", headers=admin_headers)

    # Lead 2: won, 5000. Lead 3: lost, 3000 (excluded from pipeline value).
    won = client.post(
        "/api/leads",
        json={
            "company_name": "Won Co",
            "contact_name": "Win",
            "contact_email": "win@example.com",
            "estimated_value": 5000,
        },
        headers=admin_headers,
    ).json()
    client.patch(f"/api/leads/{won['id']}", json={"stage": "won"}, headers=admin_headers)

    lost = client.post(
        "/api/leads",
        json={
            "company_name": "Lost Co",
            "contact_name": "Loss",
            "contact_email": "loss@example.com",
            "estimated_value": 3000,
        },
        headers=admin_headers,
    ).json()
    client.patch(f"/api/leads/{lost['id']}", json={"stage": "lost"}, headers=admin_headers)

    stats = client.get("/api/dashboard", headers=admin_headers).json()
    assert stats["total_leads"] == 3
    assert stats["pipeline_value"] == 15000  # won + lost excluded
    assert stats["won_value"] == 5000
    assert stats["stage_counts"]["proposal_sent"] == 1
    assert stats["stage_counts"]["won"] == 1
    assert stats["stage_counts"]["lost"] == 1
    assert stats["documents_processed"] == 1
    assert stats["documents_failed"] == 0
    assert stats["proposals_drafted"] == 1
    assert stats["proposals_sent"] == 1
    assert stats["scheduled_follow_ups"] == 3
    assert stats["overdue_follow_ups"] == 0
    assert stats["workflow_runs"] > 0
    assert stats["invoices_total"] == 5000


def test_dashboard_counts_failed_documents(client, admin_headers, lead):
    client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("blank.txt", b"   ", "text/plain")},
        headers=admin_headers,
    )
    stats = client.get("/api/dashboard", headers=admin_headers).json()
    assert stats["documents_failed"] == 1
    assert stats["documents_processed"] == 0


def test_dashboard_requires_auth(client):
    assert client.get("/api/dashboard").status_code == 401
