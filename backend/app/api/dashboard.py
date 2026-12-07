from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Document,
    FollowUp,
    Invoice,
    Lead,
    PipelineStage,
    Proposal,
    WorkflowRun,
)
from app.schemas import DashboardStats
from app.security import get_current_user

router = APIRouter(prefix="/api", tags=["dashboard"], dependencies=[Depends(get_current_user)])


@router.get("/dashboard", response_model=DashboardStats)
def get_dashboard(db: Session = Depends(get_db)) -> DashboardStats:
    leads = db.query(Lead).all()
    stage_counts = {stage.value: 0 for stage in PipelineStage}
    pipeline_value = 0.0
    won_value = 0.0

    for lead in leads:
        stage_counts[lead.stage] = stage_counts.get(lead.stage, 0) + 1
        value = float(lead.estimated_value or 0.0)
        if lead.stage == PipelineStage.WON.value:
            won_value += value
        elif lead.stage != PipelineStage.LOST.value:
            pipeline_value += value

    now = datetime.now(timezone.utc)
    invoices_total = float(db.query(func.coalesce(func.sum(Invoice.amount), 0.0)).scalar() or 0.0)

    return DashboardStats(
        total_leads=len(leads),
        pipeline_value=pipeline_value,
        won_value=won_value,
        documents_processed=db.query(func.count(Document.id)).filter(Document.status == "processed").scalar() or 0,
        documents_failed=db.query(func.count(Document.id)).filter(Document.status == "failed").scalar() or 0,
        proposals_drafted=db.query(func.count(Proposal.id)).scalar() or 0,
        proposals_sent=db.query(func.count(Proposal.id))
        .filter(Proposal.status.in_(["sent", "accepted"]))
        .scalar()
        or 0,
        scheduled_follow_ups=db.query(func.count(FollowUp.id))
        .filter(FollowUp.status == "scheduled")
        .scalar()
        or 0,
        overdue_follow_ups=db.query(func.count(FollowUp.id))
        .filter(FollowUp.status == "scheduled", FollowUp.scheduled_for <= now)
        .scalar()
        or 0,
        workflow_runs=db.query(func.count(WorkflowRun.id)).scalar() or 0,
        workflow_failures=db.query(func.count(WorkflowRun.id))
        .filter(WorkflowRun.status == "failed")
        .scalar()
        or 0,
        invoices_total=invoices_total,
        stage_counts=stage_counts,
    )
