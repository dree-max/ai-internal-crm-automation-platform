"""Event-driven workflow engine so new automations plug in without touching core CRM.

Each subscriber runs inside a savepoint: a failing workflow can never leave
half-written rows behind or poison the request's session, and every execution
is recorded in ``workflow_runs`` with its duration and result.
"""

import logging
import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.models import WorkflowRun

logger = logging.getLogger(__name__)

WorkflowHandler = Callable[[Session, int | None, dict[str, Any]], dict[str, Any]]


class WorkflowEventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[tuple[str, WorkflowHandler]]] = defaultdict(list)

    def subscribe(self, event_name: str, workflow_name: str, handler: WorkflowHandler) -> None:
        """Register a named workflow handler for a domain event."""
        existing = [name for name, _ in self._subscribers[event_name]]
        if workflow_name not in existing:
            self._subscribers[event_name].append((workflow_name, handler))

    def subscribers(self) -> list[tuple[str, str]]:
        """Return ``(event_name, workflow_name)`` pairs — used by the admin UI."""
        return [
            (event_name, name)
            for event_name, handlers in sorted(self._subscribers.items())
            for name, _ in handlers
        ]

    def emit(
        self,
        db: Session,
        event_name: str,
        lead_id: int | None = None,
        payload: dict[str, Any] | None = None,
    ) -> list[WorkflowRun]:
        """Dispatch an event to all subscribed workflows and persist audit runs."""
        payload = payload or {}
        runs: list[WorkflowRun] = []

        for workflow_name, handler in list(self._subscribers.get(event_name, [])):
            run = WorkflowRun(
                event_name=event_name,
                workflow_name=workflow_name,
                lead_id=lead_id,
                status="running",
                payload=payload,
                result={},
            )
            # Commit the audit row first so a crash mid-handler is still traceable.
            db.add(run)
            db.commit()
            db.refresh(run)

            started = time.perf_counter()
            try:
                with db.begin_nested():
                    result = handler(db, lead_id, payload) or {}
                run.status = "failed" if result.get("status") == "failed" else "completed"
                run.result = result
            except Exception as exc:  # noqa: BLE001 - isolate one workflow from the rest
                logger.exception("Workflow %s failed for event %s", workflow_name, event_name)
                run.status = "failed"
                run.result = {"error": str(exc), "error_type": type(exc).__name__}

            run.duration_ms = int((time.perf_counter() - started) * 1000)
            db.add(run)
            db.commit()
            db.refresh(run)
            runs.append(run)

        return runs


event_bus = WorkflowEventBus()
