def test_leads_require_authentication(client):
    assert client.get("/api/leads").status_code == 401
    assert (
        client.post(
            "/api/leads",
            json={"company_name": "X", "contact_name": "Y", "contact_email": "y@x.com"},
        ).status_code
        == 401
    )


def test_create_lead_assigns_owner_and_logs_activity(client, admin_headers):
    response = client.post(
        "/api/leads",
        json={
            "company_name": "Globex",
            "contact_name": "Hank Scorpio",
            "contact_email": "Hank@Globex.COM",
            "estimated_value": 42000,
            "notes": "Wants automation",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    lead = response.json()
    assert lead["contact_email"] == "hank@globex.com"  # normalised
    assert lead["stage"] == "new_lead"
    assert lead["owner"] == "Admin User"
    assert lead["owner_id"] == 1

    activities = client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).json()
    assert any(a["summary"] == "Lead created in CRM." for a in activities)


def test_lead_validation(client, admin_headers):
    bad_email = client.post(
        "/api/leads",
        json={"company_name": "X", "contact_name": "Y", "contact_email": "not-an-email"},
        headers=admin_headers,
    )
    assert bad_email.status_code == 422

    negative = client.post(
        "/api/leads",
        json={
            "company_name": "X",
            "contact_name": "Y",
            "contact_email": "y@x.com",
            "estimated_value": -5,
        },
        headers=admin_headers,
    )
    assert negative.status_code == 422

    missing = client.post("/api/leads", json={"contact_email": "y@x.com"}, headers=admin_headers)
    assert missing.status_code == 422


def test_lead_listing_filters_and_pagination(client, admin_headers):
    for index in range(4):
        client.post(
            "/api/leads",
            json={
                "company_name": f"Company {index}",
                "contact_name": f"Contact {index}",
                "contact_email": f"c{index}@example.com",
                "stage": "qualified" if index % 2 else "new_lead",
            },
            headers=admin_headers,
        )

    assert len(client.get("/api/leads", headers=admin_headers).json()) == 4
    assert len(client.get("/api/leads?stage=qualified", headers=admin_headers).json()) == 2
    assert len(client.get("/api/leads?q=Company 2", headers=admin_headers).json()) == 1
    assert len(client.get("/api/leads?q=EXAMPLE.COM", headers=admin_headers).json()) == 4
    assert len(client.get("/api/leads?limit=2", headers=admin_headers).json()) == 2
    assert len(client.get("/api/leads?limit=2&offset=2", headers=admin_headers).json()) == 2
    assert len(client.get("/api/leads?offset=10", headers=admin_headers).json()) == 0


def test_get_and_patch_lead(client, admin_headers):
    created = client.post(
        "/api/leads",
        json={"company_name": "Initech", "contact_name": "Bill", "contact_email": "bill@initech.com"},
        headers=admin_headers,
    ).json()

    assert client.get("/api/leads/9999", headers=admin_headers).status_code == 404

    patched = client.patch(
        f"/api/leads/{created['id']}",
        json={"notes": "Updated notes", "estimated_value": 9900, "owner": "Dylan"},
        headers=admin_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["notes"] == "Updated notes"
    assert patched.json()["estimated_value"] == 9900


def test_stage_change_logs_activity_and_emits_workflows(client, admin_headers, lead):
    response = client.patch(
        f"/api/leads/{lead['id']}", json={"stage": "qualified"}, headers=admin_headers
    )
    assert response.status_code == 200
    assert response.json()["stage"] == "qualified"

    activities = client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).json()
    assert any(a["kind"] == "stage_change" for a in activities)

    runs = client.get(f"/api/workflows/runs?lead_id={lead['id']}", headers=admin_headers).json()
    assert any(run["event_name"] == "opportunity.stage_changed" for run in runs)
    assert all(run["status"] in {"completed", "failed"} for run in runs)

    # Re-saving the same stage must not duplicate activity or event runs.
    before = len(runs)
    client.patch(f"/api/leads/{lead['id']}", json={"stage": "qualified"}, headers=admin_headers)
    after = client.get(f"/api/workflows/runs?lead_id={lead['id']}", headers=admin_headers).json()
    assert len(after) == before


def test_delete_lead_cascades_children(client, admin_headers, lead):
    client.post(
        f"/api/leads/{lead['id']}/activities",
        json={"summary": "note to delete"},
        headers=admin_headers,
    )
    client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("a.txt", b"Goal: automate everything", "text/plain")},
        headers=admin_headers,
    )

    assert client.delete(f"/api/leads/{lead['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/leads/{lead['id']}", headers=admin_headers).status_code == 404
    assert client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).status_code == 404


def test_activity_endpoints(client, admin_headers, lead):
    created = client.post(
        f"/api/leads/{lead['id']}/activities",
        json={"kind": "note", "summary": "Called the client"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    assert created.json()["summary"] == "Called the client"
    assert created.json()["actor"] == "Admin User"

    listing = client.get(f"/api/leads/{lead['id']}/activities", headers=admin_headers).json()
    assert listing[0]["summary"] == "Called the client"  # newest first

    assert (
        client.post(
            "/api/leads/9999/activities", json={"summary": "x"}, headers=admin_headers
        ).status_code
        == 404
    )


def test_members_share_the_same_pipeline(client, member_headers, admin_headers, lead):
    response = client.get("/api/leads", headers=member_headers)
    assert response.status_code == 200
    assert len(response.json()) == 1

    update = client.patch(
        f"/api/leads/{lead['id']}", json={"notes": "member edit"}, headers=member_headers
    )
    assert update.status_code == 200
    assert update.json()["notes"] == "member edit"
