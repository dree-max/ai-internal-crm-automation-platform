from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.leads import apply_stage_change
from app.database import get_db
from app.models import Activity, Lead, PipelineStage, Proposal, User
from app.schemas import ProposalOut, ProposalUpdate
from app.security import get_current_user
from app.services.integrations import send_email_notification

router = APIRouter(prefix="/api/proposals", tags=["proposals"], dependencies=[Depends(get_current_user)])

EDITABLE_STATUSES = {"draft", "approved"}
SENDABLE_STATUSES = {"approved"}


def _get_proposal_or_404(db: Session, proposal_id: int) -> Proposal:
    proposal = db.get(Proposal, proposal_id)
    if proposal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Proposal not found.")
    return proposal


@router.get("/{proposal_id}", response_model=ProposalOut)
def get_proposal(proposal_id: int, db: Session = Depends(get_db)) -> Proposal:
    return _get_proposal_or_404(db, proposal_id)


@router.patch("/{proposal_id}", response_model=ProposalOut)
def update_proposal(
    proposal_id: int,
    payload: ProposalUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Proposal:
    proposal = _get_proposal_or_404(db, proposal_id)
    if proposal.status not in EDITABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal is '{proposal.status}' and can no longer be edited.",
        )

    updates = payload.model_dump(exclude_unset=True)
    changed = False
    for field, value in updates.items():
        if value is not None and getattr(proposal, field) != value:
            setattr(proposal, field, value)
            changed = True

    if changed:
        proposal.version += 1
        # Any edit after approval requires a fresh review.
        if proposal.status == "approved":
            proposal.status = "draft"
            proposal.approved_at = None
        db.add(
            Activity(
                lead_id=proposal.lead_id,
                kind="note",
                summary=f"Proposal '{proposal.title}' edited (v{proposal.version}); re-approval required.",
                actor=user.name,
            )
        )

    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


@router.post("/{proposal_id}/approve", response_model=ProposalOut)
def approve_proposal(
    proposal_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Proposal:
    proposal = _get_proposal_or_404(db, proposal_id)
    if proposal.status in {"sent", "accepted"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal is already '{proposal.status}'.",
        )

    proposal.status = "approved"
    proposal.approved_at = datetime.now(timezone.utc)
    db.add(proposal)
    db.add(
        Activity(
            lead_id=proposal.lead_id,
            kind="note",
            summary=f"Proposal '{proposal.title}' approved for sending.",
            actor=user.name,
        )
    )
    db.commit()
    db.refresh(proposal)
    return proposal


@router.post("/{proposal_id}/send", response_model=ProposalOut)
def send_proposal(
    proposal_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Proposal:
    proposal = _get_proposal_or_404(db, proposal_id)
    if proposal.status not in SENDABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal must be approved before sending (current status: '{proposal.status}').",
        )

    lead = db.get(Lead, proposal.lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    delivery = send_email_notification(lead.contact_email, proposal.title, proposal.content_markdown)
    if not delivery.get("delivered"):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Email provider rejected the message: {delivery.get('error', 'unknown error')}",
        )

    proposal.status = "sent"
    proposal.sent_at = datetime.now(timezone.utc)
    db.add(proposal)
    db.add(
        Activity(
            lead_id=lead.id,
            kind="email",
            summary=f"Proposal '{proposal.title}' sent to {lead.contact_email}.",
            actor=user.name,
        )
    )
    db.commit()

    apply_stage_change(db, lead, PipelineStage.PROPOSAL_SENT.value, actor=user.name)
    db.refresh(proposal)
    return proposal
