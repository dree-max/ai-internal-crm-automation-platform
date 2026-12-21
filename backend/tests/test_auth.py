import pytest

from app.security import create_access_token


def test_first_registration_becomes_admin(client, admin):
    response = client.post("/api/auth/login", json={"email": admin["email"], "password": admin["password"]})
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["role"] == "admin"
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0


def test_registration_closed_after_bootstrap(client, admin):
    response = client.post(
        "/api/auth/register",
        json={"email": "sneaky@example.com", "name": "Sneaky", "password": "supersecret"},
    )
    assert response.status_code == 403


def test_admin_can_create_member(client, admin_headers):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "new@example.com",
            "name": "New Person",
            "password": "supersecret",
            "role": "member",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201
    assert response.json()["role"] == "member"
    assert "hashed_password" not in response.json()


def test_duplicate_email_rejected(client, admin_headers):
    response = client.post(
        "/api/auth/register",
        json={"email": "admin@example.com", "name": "Dup", "password": "supersecret"},
        headers=admin_headers,
    )
    assert response.status_code == 409


def test_login_failures(client, admin):
    assert (
        client.post(
            "/api/auth/login", json={"email": admin["email"], "password": "wrongpassword"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login", json={"email": "ghost@example.com", "password": "supersecret"}
        ).status_code
        == 401
    )


def test_me_requires_valid_token(client, admin, admin_headers):
    # Signing in above set session cookies in this client; drop them to act as
    # an anonymous browser.
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401

    ok = client.get("/api/auth/me", headers=admin_headers)
    assert ok.status_code == 200
    assert ok.json()["email"] == admin["email"]


def test_expired_token_rejected(client, admin):
    expired = create_access_token(admin["email"], "admin", ttl_minutes=-5)
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


def test_tampered_token_rejected(client, admin, admin_headers):
    token = admin_headers["Authorization"].split(" ", 1)[1]
    payload, _signature = token.split(".")
    forged = f"{payload}.{'A' * 43}"
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_change_password_flow(client, admin, admin_headers):
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": "nope", "new_password": "brandnewpass"},
            headers=admin_headers,
        ).status_code
        == 400
    )

    ok = client.post(
        "/api/auth/change-password",
        json={"current_password": admin["password"], "new_password": "brandnewpass"},
        headers=admin_headers,
    )
    assert ok.status_code == 200

    assert (
        client.post(
            "/api/auth/login", json={"email": admin["email"], "password": admin["password"]}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login", json={"email": admin["email"], "password": "brandnewpass"}
        ).status_code
        == 200
    )


def test_member_cannot_use_admin_endpoints(client, member_headers):
    assert client.get("/api/users", headers=member_headers).status_code == 403
    assert (
        client.post("/api/workflows/dispatch", json={}, headers=member_headers).status_code == 403
    )


def test_admin_cannot_deactivate_or_demote_self(client, admin, admin_headers):
    assert (
        client.patch(
            f"/api/users/{admin['id']}", json={"is_active": False}, headers=admin_headers
        ).status_code
        == 400
    )
    assert (
        client.patch(f"/api/users/{admin['id']}", json={"role": "member"}, headers=admin_headers).status_code
        == 400
    )


def test_deactivated_member_loses_access(client, member, admin_headers, member_headers):
    member_token_headers = dict(member_headers)
    assert client.get("/api/leads", headers=member_token_headers).status_code == 200

    response = client.patch(
        f"/api/users/{member['id']}", json={"is_active": False}, headers=admin_headers
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False

    assert (
        client.post(
            "/api/auth/login", json={"email": member["email"], "password": member["password"]}
        ).status_code
        == 403
    )
    assert client.get("/api/leads", headers=member_token_headers).status_code == 401


def test_user_admin_update_and_listing(client, member, admin_headers):
    listing = client.get("/api/users", headers=admin_headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 2

    promoted = client.patch(f"/api/users/{member['id']}", json={"role": "admin"}, headers=admin_headers)
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"

    renamed = client.patch(f"/api/users/{member['id']}", json={"name": "Renamed"}, headers=admin_headers)
    assert renamed.json()["name"] == "Renamed"

    assert client.get("/api/users/9999", headers=admin_headers).status_code == 404


def test_soft_delete_user(client, member, admin_headers):
    response = client.delete(f"/api/users/{member['id']}", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert client.delete(f"/api/users/{member['id']}", headers=admin_headers).status_code == 200


def test_security_helpers_reject_short_password():
    import pytest

    from app.security import hash_password

    with pytest.raises(ValueError):
        hash_password("short")


def test_token_payload_is_scoped_to_subject(client, admin):
    token = create_access_token(admin["email"], "member", ttl_minutes=5)
    payload = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert payload.status_code == 200
    assert payload.json()["role"] == "admin"  # live role wins over stale token claim


def test_login_is_case_insensitive(client, admin):
    response = client.post(
        "/api/auth/login", json={"email": admin["email"].upper(), "password": admin["password"]}
    )
    assert response.status_code == 200

def test_decode_rejects_malformed_payload_json():
    from app.security import AuthError, _b64encode, _sign, decode_access_token

    segment = _b64encode(b"{not valid json")
    token = f"{segment}.{_sign(segment)}"
    with pytest.raises(AuthError):
        decode_access_token(token)


def test_decode_rejects_missing_claims():
    import json

    from app.security import AuthError, _b64encode, _sign, decode_access_token

    segment = _b64encode(json.dumps({"sub": "a@example.com"}).encode("utf-8"))
    token = f"{segment}.{_sign(segment)}"
    with pytest.raises(AuthError):
        decode_access_token(token)


def test_decode_rejects_token_without_signature():
    from app.security import AuthError, decode_access_token

    with pytest.raises(AuthError):
        decode_access_token("only-one-segment")


def test_decode_rejects_non_object_payload():
    from app.security import AuthError, _b64encode, _sign, decode_access_token

    segment = _b64encode(b"[1,2,3]")
    token = f"{segment}.{_sign(segment)}"
    with pytest.raises(AuthError):
        decode_access_token(token)
