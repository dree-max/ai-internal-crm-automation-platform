import pytest

import asyncio

from app.config import settings
from app.workflows import scheduler


def test_scheduler_runs_cycles_until_stopped(monkeypatch):
    monkeypatch.setattr(settings, "dispatch_interval_seconds", 0)
    calls: list[int] = []
    monkeypatch.setattr(scheduler, "run_dispatch_cycle", lambda: calls.append(1))

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(scheduler.scheduler_loop(stop))
        await asyncio.sleep(0.05)
        stop.set()
        await asyncio.wait_for(task, timeout=2)

    asyncio.run(scenario())
    assert calls  # at least one dispatch cycle ran


def test_scheduler_survives_cycle_errors(monkeypatch):
    monkeypatch.setattr(settings, "dispatch_interval_seconds", 0)
    attempts: list[int] = []

    def boom():
        attempts.append(1)
        raise RuntimeError("db unavailable")

    monkeypatch.setattr(scheduler, "run_dispatch_cycle", boom)

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(scheduler.scheduler_loop(stop))
        await asyncio.sleep(0.05)
        stop.set()
        await asyncio.wait_for(task, timeout=2)

    asyncio.run(scenario())
    assert attempts


def test_run_dispatch_cycle_opens_and_closes_a_session(monkeypatch):
    from app.workflows import scheduler

    state = {"closed": False}

    class FakeSession:
        def close(self):
            state["closed"] = True

    monkeypatch.setattr(scheduler, "SessionLocal", lambda: FakeSession())
    monkeypatch.setattr(
        scheduler, "dispatch_due_follow_ups", lambda db: {"dispatched": 2, "failed": 0}
    )

    result = scheduler.run_dispatch_cycle()
    assert result["dispatched"] == 2
    assert state["closed"] is True


def test_run_dispatch_cycle_closes_session_on_error(monkeypatch):
    from app.workflows import scheduler

    state = {"closed": False}

    class FakeSession:
        def close(self):
            state["closed"] = True

    def boom(_db):
        raise RuntimeError("db gone")

    monkeypatch.setattr(scheduler, "SessionLocal", lambda: FakeSession())
    monkeypatch.setattr(scheduler, "dispatch_due_follow_ups", boom)

    with pytest.raises(RuntimeError):
        scheduler.run_dispatch_cycle()
    assert state["closed"] is True
