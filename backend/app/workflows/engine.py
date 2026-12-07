"""Event-driven workflow engine so new automations plug in without modifying core CRM."""

from collections import defaultdict
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.models import WorkflowRun

WorkflowHandler = Callable[[Session, int | None, dict[str, Any]], dict[str, Any]]


class WorkflowEventBus:
    def __init__(self) -> None:
        self._subscribers: dict[str, list[tuple[str, WorkflowHandler]]] = defaultdict(list)

    def subscribe(self, event_name: str, workflow_name: str, handler: WorkflowHandler) -> None:
        """Register a named workflow handler for a domain event."""
        existing = [name for name, _ in self._subscribers[event_name]]
        if workflow_name not in existing:
            self._subscribers[event_name].append((workflow_name, handler))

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

        for workflow_name, handler in self._subscribers.get(event_name, []):
            run = WorkflowRun(
                event_name=event_name,
                workflow_name=workflow_name,
                lead_id=lead_id,
                status="running",
                payload=payload,
                result={},
            )
            db.add(run)
            db.flush()

            try:
                result = handler(db, lead_id, payload)
                run.status = "completed"
                run.result = result or {}
            except Exception as exc:
                run.status = "failed"
                run.result = {"error": str(exc)}

            db.add(run)
            runs.append(run)

        db.commit()
        return runs


event_bus = WorkflowEventBus()
