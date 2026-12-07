from fastapi.testclient import TestClient

import app.main as main_module
from app.config import settings


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_lifespan_runs_migrations_and_starts_scheduler(monkeypatch):
    calls = {"migrations": 0, "scheduler_started": False}
    monkeypatch.setattr(settings, "auto_migrate", True)
    monkeypatch.setattr(settings, "scheduler_enabled", True)

    def fake_init_db():
        calls["migrations"] += 1
        return {"mode": "test", "columns_added": []}

    async def fake_scheduler(stop_event):
        calls["scheduler_started"] = True
        await stop_event.wait()

    monkeypatch.setattr(main_module, "init_db", fake_init_db)
    monkeypatch.setattr(main_module, "scheduler_loop", fake_scheduler)

    with TestClient(main_module.app) as test_client:
        assert test_client.get("/health").status_code == 200
        assert calls["scheduler_started"] is True

    assert calls["migrations"] == 1
