import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.security import login_limiter
from app.workflows.handlers import register_workflows

register_workflows()


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    """Point the app at throwaway storage and deterministic providers."""
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "auto_migrate", False)
    monkeypatch.setattr(settings, "scheduler_enabled", False)
    monkeypatch.setattr(settings, "ai_provider", "local")
    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "openai_model", "gpt-test")
    monkeypatch.setattr(settings, "anthropic_model", "claude-test")
    monkeypatch.setattr(settings, "email_webhook_url", "")
    monkeypatch.setattr(settings, "calendar_webhook_url", "")
    monkeypatch.setattr(settings, "jwt_secret", "test-secret")
    monkeypatch.setattr(settings, "follow_up_max_attempts", 3)
    monkeypatch.setattr(settings, "max_upload_bytes", 1024 * 1024)
    monkeypatch.setattr(settings, "max_pdf_pages", 40)
    # Failed-login counters are process-wide; each test starts from a clean slate.
    login_limiter.clear()
    yield
    login_limiter.clear()


@pytest.fixture
def engine(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}, future=True
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


@pytest.fixture
def db_session(session_factory):
    session = session_factory()
    yield session
    session.close()


@pytest.fixture
def client(session_factory):
    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register_user(client: TestClient, email: str, password: str = "supersecret", **extra) -> dict:
    payload = {"email": email, "name": extra.pop("name", email.split("@")[0]), "password": password, **extra}
    return client.post("/api/auth/register", json=payload)


def login(client: TestClient, email: str, password: str = "supersecret") -> str:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_headers(client: TestClient, email: str, password: str = "supersecret") -> dict[str, str]:
    return {"Authorization": f"Bearer {login(client, email, password)}"}


@pytest.fixture
def admin(client):
    """Bootstrap the first user (becomes admin) and return credentials."""
    response = register_user(client, "admin@example.com", name="Admin User")
    assert response.status_code == 201, response.text
    return {"email": "admin@example.com", "password": "supersecret", "id": response.json()["id"]}


@pytest.fixture
def admin_headers(client, admin):
    return auth_headers(client, admin["email"], admin["password"])


@pytest.fixture
def member(client, admin_headers):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "member@example.com",
            "name": "Member User",
            "password": "supersecret",
            "role": "member",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return {"email": "member@example.com", "password": "supersecret", "id": response.json()["id"]}


@pytest.fixture
def member_headers(client, member):
    return auth_headers(client, member["email"], member["password"])


@pytest.fixture
def lead(client, admin_headers):
    response = client.post(
        "/api/leads",
        json={
            "company_name": "Acme Services",
            "contact_name": "Jane Doe",
            "contact_email": "jane@acme.example",
            "source": "website",
            "estimated_value": 15000,
            "notes": "Needs automated proposal & follow-up workflows.",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def processed_document(client, admin_headers, lead):
    content = (
        "Goal: Automate our manual client intake and proposal process.\n"
        "Deliverable: Build a Kanban CRM board with Gmail integration.\n"
        "Timeline: 6 weeks target launch.\n"
        "Budget: $20,000 approved.\n"
        "Security: SSO required.\n"
    ).encode("utf-8")
    response = client.post(
        f"/api/leads/{lead['id']}/documents",
        files={"file": ("acme_rfp.txt", content, "text/plain")},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()
