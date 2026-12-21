"""Cookie sessions and CSRF protection.

The browser no longer holds a bearer token: it gets an HttpOnly session cookie
plus a readable CSRF cookie, and every mutating request must echo that value.
"""

import pytest


def _login_cookie_session(client, admin):
    response = client.post(
        "/api/auth/session", json={"email": admin["email"], "password": admin["password"]}
    )
    assert response.status_code == 200, response.text
    return response


def _csrf(client) -> str:
    from app.config import settings

    return client.cookies.get(settings.csrf_cookie_name)


# ------------------------------------------------------------------ cookies
def test_login_sets_httponly_session_and_readable_csrf_cookies(client, admin):
    from app.config import settings

    response = _login_cookie_session(client, admin)
    headers = response.headers.get_list("set-cookie")
    session_header = next(h for h in headers if h.startswith(settings.auth_cookie_name + "="))
    csrf_header = next(h for h in headers if h.startswith(settings.csrf_cookie_name + "="))

    assert "HttpOnly" in session_header
    assert "SameSite=strict" in session_header
    assert "HttpOnly" not in csrf_header  # the SPA must be able to read this one
    assert client.cookies.get(settings.auth_cookie_name)
    assert client.cookies.get(settings.csrf_cookie_name)


def test_session_endpoint_never_returns_a_token(client, admin):
    response = _login_cookie_session(client, admin)
    body = response.json()
    assert "access_token" not in body
    assert body["user"]["email"] == admin["email"]
    assert body["expires_in"] > 0


def test_cookie_authenticates_reads(client, admin):
    _login_cookie_session(client, admin)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == admin["email"]
    assert client.get("/api/leads").status_code == 200


# --------------------------------------------------------------------- csrf
def test_cookie_writes_require_a_csrf_header(client, admin):
    _login_cookie_session(client, admin)
    payload = {
        "company_name": "Cookie Co",
        "contact_name": "Cookie Person",
        "contact_email": "cookie@example.com",
    }

    blocked = client.post("/api/leads", json=payload)
    assert blocked.status_code == 403
    assert "csrf" in blocked.json()["detail"].lower()

    allowed = client.post("/api/leads", json=payload, headers={"X-CSRF-Token": _csrf(client)})
    assert allowed.status_code == 201


def test_wrong_csrf_header_is_rejected(client, admin):
    _login_cookie_session(client, admin)
    response = client.patch(
        "/api/leads/1",
        json={"notes": "nope"},
        headers={"X-CSRF-Token": "definitely-not-the-cookie"},
    )
    assert response.status_code == 403


def test_bearer_requests_do_not_need_csrf(client, admin_headers):
    client.cookies.clear()
    response = client.post(
        "/api/leads",
        json={
            "company_name": "Bearer Co",
            "contact_name": "Token Person",
            "contact_email": "token@example.com",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201


def test_csrf_endpoint_reissues_the_cookie(client, admin):
    from app.config import settings

    _login_cookie_session(client, admin)
    client.cookies.delete(settings.csrf_cookie_name)

    response = client.get("/api/auth/csrf")
    assert response.status_code == 200
    token = response.json()["csrf_token"]
    assert token
    assert client.cookies.get(settings.csrf_cookie_name) == token


# ------------------------------------------------------------------- logout
def test_logout_clears_the_session(client, admin):
    _login_cookie_session(client, admin)
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_logout_all_revokes_every_token(client, admin, admin_headers):
    # Bearer token issued before the revocation.
    old_token = admin_headers["Authorization"]
    assert client.post("/api/auth/logout-all", headers=admin_headers).status_code == 204

    assert client.get("/api/auth/me", headers={"Authorization": old_token}).status_code == 401
    fresh = client.post(
        "/api/auth/login", json={"email": admin["email"], "password": admin["password"]}
    )
    assert fresh.status_code == 200


# ------------------------------------------------------- bearer opt-out mode
def test_bearer_tokens_can_be_disabled(client, admin, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "allow_bearer_tokens", False)
    response = client.post(
        "/api/auth/login", json={"email": admin["email"], "password": admin["password"]}
    )
    assert response.status_code == 200
    assert response.json()["access_token"] is None

    # The credential is not returned, and any pre-existing token is ignored.
    import time

    from app.security import _b64encode, _sign

    import json as _json

    payload = {
        "sub": admin["email"],
        "role": "admin",
        "iat": int(time.time()),
        "exp": int(time.time()) + 600,
        "tv": 0,
    }
    segment = _b64encode(_json.dumps(payload).encode())
    token = f"{segment}.{_sign(segment)}"
    client.cookies.clear()
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    # Cookies still work in this mode.
    _login_cookie_session(client, admin)
    assert client.get("/api/auth/me").status_code == 200


# ------------------------------------------------------------------- config
def test_cookies_are_secure_by_default_in_production():
    from app.config import Settings

    settings = Settings(environment="production", jwt_secret="x" * 48)
    assert settings.cookie_secure is True
    assert Settings(environment="development").cookie_secure is False


def test_samesite_none_requires_secure_cookies():
    import pydantic

    from app.config import Settings

    with pytest.raises(pydantic.ValidationError):
        Settings(auth_cookie_samesite="none", auth_cookie_secure=False)

    forced = Settings(auth_cookie_samesite="none", auth_cookie_secure=True)
    assert forced.cookie_secure is True
