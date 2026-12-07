from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FollowUp, WorkflowRun
from app.schemas import DispatchRequest, DispatchResult, SubscriberOut, WorkflowRunOut
from app.security import get_current_user, require_admin
from app.workflows.dispatcher import dispatch_due_follow_ups
from app.workflows.engine import event_bus

router = APIRouter(prefix="/api/workflows", tags=["workflows"], dependencies=[Depends(get_current_user)])


@router.get("/runs", response_model=list[WorkflowRunOut])
def list_workflow_runs(
    event_name: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    lead_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[WorkflowRun]:
    query = db.query(WorkflowRun)
    if event_name:
        query = query.filter(WorkflowRun.event_name == event_name)
    if status_filter:
        query = query.filter(WorkflowRun.status == status_filter)
    if lead_id is not None:
        query = query.filter(WorkflowRun.lead_id == lead_id)
    return query.order_by(WorkflowRun.created_at.desc()).limit(limit).all()


@router.get("/subscribers", response_model=list[SubscriberOut])
def list_subscribers() -> list[SubscriberOut]:
    return [
        SubscriberOut(event_name=event_name, workflow_name=workflow_name)
        for event_name, workflow_name in event_bus.subscribers()
    ]


@router.get("/dispatch/due")
def count_due_follow_ups(db: Session = Depends(get_db)) -> dict[str, int]:
    now = datetime.now(timezone.utc)
    due = (
        db.query(FollowUp)
        .filter(FollowUp.status == "scheduled", FollowUp.scheduled_for <= now)
        .count()
    )
    scheduled = db.query(FollowUp).filter(FollowUp.status == "scheduled").count()
    return {"due": due, "scheduled": scheduled}


@router.post("/dispatch", response_model=DispatchResult)
def dispatch_follow_ups(
    payload: DispatchRequest, db: Session = Depends(get_db), _: object = Depends(require_admin)
) -> DispatchResult:
    """Run the follow-up dispatcher now (also runs automatically on a schedule)."""
    as_of = payload.as_of
    if as_of is not None and as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)
    result = dispatch_due_follow_ups(db, as_of=as_of, limit=payload.limit)
    return DispatchResult(**result)
