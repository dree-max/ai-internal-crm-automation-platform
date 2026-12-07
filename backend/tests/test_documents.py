from pathlib import Path

import pytest

from app.config import settings


def test_upload_extracts_structured_requirements(client, admin_headers, lead, processed_document):
    document = processed_document
    assert document["status"] == "processed"
    assert document["error_message"] == ""
    assert document["page_count"] == 1

    data = document["extracted_data"]
    assert any("automate" in goal.lower() for goal in data["client_goals"])
    assert any("kanban" in item.lower() or "crm" in item.lower() for item in data["deliverables"])
    assert "6 weeks" in data["timeline_signal"].lower()
    assert "20,000" in data["budget_signal"]
    assert any("sso" in item.lower() for item in data["technical_constraints"])
    assert data["summary"].startswith("Extracted")
    assert document["missing_details"]  # approval process is missing

    listing = client.get(f"/api/leads/{lead['id']}/documents", headers=admin_headers).json()
    assert len(listing) == 1
    assert listing[0]["id"] == document["id"]

    fetched = client.get(f"/api/documents/{document['id']}", headers=admin_headers)
    assert fetched.status_code == 200


def test_upload_rejects_empty_unsupported_and_oversized(client, admin_headers, lead, monkeypatch):
    empty = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=admin_headers,
    )
    assert empty.status_code == 400

    unsupported = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("virus.exe", b"MZ...", "application/octet-stream")},
        headers=admin_headers,
    )
    assert unsupported.status_code == 415

    monkeypatch.setattr(settings, "max_upload_bytes", 10)
    oversized = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("big.txt", b"x" * 500, "text/plain")},
        headers=admin_headers,
    )
    assert oversized.status_code == 413


def test_upload_to_missing_lead(client, admin_headers):
    response = client.post(
        "/api/leads/9999/documents",
        files={"file": ("a.txt", b"hello", "text/plain")},
        headers=admin_headers,
    )
    assert response.status_code == 404


def test_scanned_or_empty_document_is_marked_failed(client, admin_headers, lead):
    response = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("blank.txt", b"   \n  ", "text/plain")},
        headers=admin_headers,
    )
    assert response.status_code == 201
    document = response.json()
    assert document["status"] == "failed"
    assert "empty" in document["error_message"].lower()

    runs = client.get(f"/api/workflows/runs?lead_id={lead['id']}", headers=admin_headers).json()
    assert any(run["event_name"] == "document.uploaded" for run in runs)


def test_corrupt_pdf_is_marked_failed_without_crashing(client, admin_headers, lead):
    response = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("broken.pdf", b"%PDF-1.4 not a real pdf", "application/pdf")},
        headers=admin_headers,
    )
    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert response.json()["error_message"]


def test_reprocess_and_retry_after_fixing_file(client, admin_headers, lead, db_session):
    created = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("later.txt", b"  ", "text/plain")},
        headers=admin_headers,
    ).json()
    assert created["status"] == "failed"

    from app.models import Document

    document = db_session.get(Document, created["id"])
    Path(document.storage_path).write_text("Goal: Automate onboarding.", encoding="utf-8")

    reprocessed = client.post(f"/api/documents/{created['id']}/reprocess", headers=admin_headers)
    assert reprocessed.status_code == 200
    assert reprocessed.json()["status"] == "processed"
    assert reprocessed.json()["error_message"] == ""


def test_reprocess_missing_file_returns_410(client, admin_headers, lead, db_session):
    created = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("gone.txt", b"Goal: test", "text/plain")},
        headers=admin_headers,
    ).json()

    from app.models import Document

    document = db_session.get(Document, created["id"])
    Path(document.storage_path).unlink()

    response = client.post(f"/api/documents/{created['id']}/reprocess", headers=admin_headers)
    assert response.status_code == 410


def test_delete_document_removes_file(client, admin_headers, lead, db_session):
    created = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("temp.txt", b"Goal: delete me", "text/plain")},
        headers=admin_headers,
    ).json()

    from app.models import Document

    document = db_session.get(Document, created["id"])
    stored = Path(document.storage_path)
    assert stored.exists()

    assert client.delete(f"/api/documents/{created['id']}", headers=admin_headers).status_code == 204
    assert not stored.exists()
    assert client.get(f"/api/documents/{created['id']}", headers=admin_headers).status_code == 404
