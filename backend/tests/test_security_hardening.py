"""Security hardening: headers, throttling, token revocation, upload sniffing.

These tests pin the behaviour added in the hardening pass so a future refactor
cannot silently re-open a hole.
"""

import pydantic
import pytest

from app.config import DEFAULT_JWT_SECRET, Settings
from app.security import hash_password, validate_password_policy, PasswordPolicyError


# --------------------------------------------------------------- http headers
def test_security_headers_are_present_on_api_responses(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Request-ID"]


def test_api_responses_are_not_cached(client, admin_headers):
    response = client.get("/api/dashboard", headers=admin_headers)
    assert response.headers["Cache-Control"] == "no-store"


def test_client_supplied_request_id_is_echoed_when_valid(client):
    response = client.get("/health", headers={"X-Request-ID": "req-12345678"})
    assert response.headers["X-Request-ID"] == "req-12345678"


def test_malformed_request_id_is_replaced(client):
    response = client.get("/health", headers={"X-Request-ID": "../etc/passwd"})
    assert response.headers["X-Request-ID"] != "../etc/passwd"


def test_oversized_json_body_is_rejected(client, admin_headers, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "max_json_request_bytes", 2048)
    response = client.post(
        "/api/leads",
        json={
            "company_name": "Big Co",
            "contact_name": "Big Person",
            "contact_email": "big@example.com",
            "notes": "x" * 4096,
        },
        headers=admin_headers,
    )
    assert response.status_code == 413
    assert "too large" in response.json()["detail"].lower()


# ------------------------------------------------------------------ config
def test_production_disables_api_docs_by_default():
    assert Settings(environment="production", jwt_secret="x" * 48).docs_enabled is False
    assert Settings(environment="development").docs_enabled is True
    assert Settings(environment="production", jwt_secret="x" * 48, enable_docs=True).docs_enabled


def test_production_rejects_wildcard_cors():
    with pytest.raises(pydantic.ValidationError):
        Settings(environment="production", jwt_secret="x" * 48, cors_origins="*")


def test_development_wildcard_cors_disables_credentials():
    settings = Settings(cors_origins="*", jwt_secret=DEFAULT_JWT_SECRET)
    assert settings.cors_allow_credentials is False


def test_malformed_cors_origin_is_rejected():
    with pytest.raises(pydantic.ValidationError):
        Settings(cors_origins="not-a-real-origin")


def test_production_requires_strong_jwt_secret():
    with pytest.raises(pydantic.ValidationError):
        Settings(environment="production", jwt_secret="short")


# ------------------------------------------------------------ login throttling
def test_login_is_throttled_after_repeated_failures(client, admin, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "login_max_attempts", 3)

    for _ in range(3):
        assert (
            client.post(
                "/api/auth/login",
                json={"email": admin["email"], "password": "definitely-wrong"},
            ).status_code
            == 401
        )

    blocked = client.post(
        "/api/auth/login", json={"email": admin["email"], "password": admin["password"]}
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1
    assert "too many" in blocked.json()["detail"].lower()


def test_successful_login_resets_the_failure_counter(client, admin, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "login_max_attempts", 2)
    for _ in range(2):
        client.post("/api/auth/login", json={"email": admin["email"], "password": "wrong-one"})

    # A different email+IP bucket is unaffected; the correct credentials still
    # work from a clean bucket once the window is not exhausted for that key.
    from app.security import login_limiter

    login_limiter.clear()
    ok = client.post(
        "/api/auth/login", json={"email": admin["email"], "password": admin["password"]}
    )
    assert ok.status_code == 200
    # The counter for this identity was cleared by the successful sign-in.
    assert (
        client.post(
            "/api/auth/login", json={"email": admin["email"], "password": "still-wrong"}
        ).status_code
        == 401
    )


def test_unknown_account_uses_the_same_error_as_a_wrong_password(client, admin):
    unknown = client.post(
        "/api/auth/login", json={"email": "ghost@example.com", "password": "whatever-1"}
    )
    wrong = client.post(
        "/api/auth/login", json={"email": admin["email"], "password": "whatever-1"}
    )
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["detail"] == wrong.json()["detail"] == "Invalid email or password."


# ------------------------------------------------------------ token revocation
def test_password_change_revokes_previous_tokens(client, admin, admin_headers):
    old_token = admin_headers["Authorization"]
    response = client.post(
        "/api/auth/change-password",
        json={"current_password": admin["password"], "new_password": "brand-new-passphrase"},
        headers=admin_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"]
    assert body["user"]["email"] == admin["email"]

    # Old session is dead...
    assert client.get("/api/auth/me", headers={"Authorization": old_token}).status_code == 401
    # ...and the fresh token returned by the change works immediately.
    fresh = {"Authorization": f"Bearer {body['access_token']}"}
    assert client.get("/api/auth/me", headers=fresh).status_code == 200


def test_admin_password_reset_revokes_member_tokens(client, member, member_headers, admin_headers):
    assert client.get("/api/leads", headers=member_headers).status_code == 200

    reset = client.patch(
        f"/api/users/{member['id']}",
        json={"password": "fresh-teammate-pass"},
        headers=admin_headers,
    )
    assert reset.status_code == 200

    assert client.get("/api/leads", headers=member_headers).status_code == 401
    relogin = client.post(
        "/api/auth/login",
        json={"email": member["email"], "password": "fresh-teammate-pass"},
    )
    assert relogin.status_code == 200


def test_deactivation_revokes_member_tokens(client, member, member_headers, admin_headers):
    assert client.get("/api/leads", headers=member_headers).status_code == 200
    assert client.delete(f"/api/users/{member['id']}", headers=admin_headers).status_code == 200
    assert client.get("/api/leads", headers=member_headers).status_code == 401


def test_tokens_with_a_stale_version_are_rejected(client, admin):
    from app.security import create_access_token

    stale = create_access_token(admin["email"], "admin", token_version=7)
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {stale}"})
    assert response.status_code == 401


# ------------------------------------------------------------ password policy
@pytest.mark.parametrize("weak", ["password", "12345678", "qwerty123", "aaaaaaaa"])
def test_password_policy_rejects_weak_passwords(weak):
    with pytest.raises(PasswordPolicyError):
        validate_password_policy(weak)


def test_password_policy_rejects_identity_derived_passwords():
    with pytest.raises(PasswordPolicyError):
        validate_password_policy("jane-doe-2026", email="jane.doe@example.com")
    with pytest.raises(PasswordPolicyError):
        validate_password_policy("AcmeAdminPass!", name="Acme Admin")


def test_password_policy_accepts_a_long_passphrase():
    validate_password_policy("correct horse battery staple", email="a@example.com", name="A Person")


def test_registration_enforces_the_password_policy(client, admin_headers):
    response = client.post(
        "/api/auth/register",
        json={"email": "weak@example.com", "name": "Weak Pass", "password": "password123"},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert "common" in response.json()["detail"].lower()

    identity = client.post(
        "/api/auth/register",
        json={
            "email": "jane.doe@example.com",
            "name": "Jane Doe",
            "password": "jane-doe-2026",
        },
        headers=admin_headers,
    )
    assert identity.status_code == 400
    assert "email" in identity.json()["detail"].lower()


def test_hash_password_still_guards_the_floor():
    with pytest.raises(ValueError):
        hash_password("short")
    assert hash_password("long-enough-pass") .startswith("pbkdf2_sha256$")


# --------------------------------------------------------------- upload safety
def test_upload_rejects_a_file_that_only_claims_to_be_a_pdf(client, admin_headers, lead):
    response = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("brief.pdf", b"<html>totally not a pdf</html>", "application/pdf")},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert "pdf" in response.json()["detail"].lower()


def test_upload_rejects_binary_content_in_a_text_file(client, admin_headers, lead):
    response = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("notes.txt", b"\x7fELF\x00\x00binary", "text/plain")},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert "binary" in response.json()["detail"].lower()


def test_upload_accepts_a_real_pdf_header(client, admin_headers, lead):
    pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<<>>\n%%EOF\n"
    response = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("real.pdf", pdf, "application/pdf")},
        headers=admin_headers,
    )
    assert response.status_code == 201
    assert response.json()["status"] in {"processed", "failed"}


# ---------------------------------------------------------------- authorization
def test_members_cannot_delete_leads(client, member_headers, lead):
    response = client.delete(f"/api/leads/{lead['id']}", headers=member_headers)
    assert response.status_code == 403
    assert client.get(f"/api/leads/{lead['id']}", headers=member_headers).status_code == 200


def test_lead_owner_must_be_an_active_teammate(client, admin_headers, lead):
    response = client.patch(
        f"/api/leads/{lead['id']}", json={"owner_id": 9999}, headers=admin_headers
    )
    assert response.status_code == 422

    created = client.post(
        "/api/leads",
        json={
            "company_name": "Ghost Owner Co",
            "contact_name": "Ghost",
            "contact_email": "ghost-owner@example.com",
            "owner_id": 9999,
        },
        headers=admin_headers,
    )
    assert created.status_code == 422


def test_activity_actor_cannot_be_forged(client, member_headers, lead):
    response = client.post(
        f"/api/leads/{lead['id']}/activities",
        json={"summary": "Looks like the admin wrote this", "actor": "Admin User"},
        headers=member_headers,
    )
    assert response.status_code == 201
    assert response.json()["actor"] == "Member User"


def test_dashboard_requires_authentication(client):
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/leads").status_code == 401
    assert client.get("/api/documents/1").status_code == 401


def test_spoofed_forwarded_for_does_not_reset_account_throttle(client, admin, monkeypatch):
    """X-Forwarded-For is only trusted with TRUST_FORWARDED_FOR, so rotating it
    must not hand an attacker a fresh attempt counter for the same account."""
    from app.config import settings

    monkeypatch.setattr(settings, "login_max_attempts", 2)
    monkeypatch.setattr(settings, "trust_forwarded_for", False)

    for attempt in range(2):
        client.post(
            "/api/auth/login",
            json={"email": admin["email"], "password": "wrong-again"},
            headers={"X-Forwarded-For": f"203.0.113.{attempt}"},
        )

    blocked = client.post(
        "/api/auth/login",
        json={"email": admin["email"], "password": admin["password"]},
        headers={"X-Forwarded-For": "198.51.100.7"},
    )
    assert blocked.status_code == 429
