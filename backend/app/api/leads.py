import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Activity, Document, FollowUp, Invoice, Lead, PipelineStage, Proposal, User
from app.schemas import (
    ActivityCreate,
    ActivityOut,
    DocumentOut,
    FollowUpOut,
    InvoiceOut,
    LeadCreate,
    LeadOut,
    LeadUpdate,
    ProposalGenerateRequest,
    ProposalOut,
)
from app.security import get_current_user, require_admin
from app.services.ai import draft_proposal
from app.services.file_validation import UnsupportedUpload, validate_upload_content
from app.workflows.engine import event_bus

router = APIRouter(prefix="/api/leads", tags=["leads"], dependencies=[Depends(get_current_user)])

ALLOWED_UPLOAD_SUFFIXES = {".pdf", ".txt", ".md", ".csv", ".json"}


def _get_lead_or_404(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")
    return lead


def _safe_filename(raw: str) -> str:
    name = Path(raw or "document").name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip() or "document"
    return name[:120]


def _resolve_owner_id(db: Session, owner_id: int | None) -> int | None:
    """Only active users may own a lead (prevents dangling/invalid owners)."""
    if owner_id is None:
        return None
    owner = db.get(User, owner_id)
    if owner is None or not owner.is_active:
        raise HTTPException(
            status_code=422,
            detail="Owner must be an active teammate.",
        )
    return owner.id


def apply_stage_change(db: Session, lead: Lead, new_stage: str, actor: str) -> bool:
    """Persist a stage transition, log it and emit the domain event.

    Returns True when the stage actually changed.
    """
    old_stage = lead.stage
    if old_stage == new_stage:
        return False

    lead.stage = new_stage
    db.add(lead)
    db.commit()
    db.add(
        Activity(
            lead_id=lead.id,
            kind="stage_change",
            summary=f"Moved stage from '{old_stage}' to '{new_stage}'.",
            actor=actor,
        )
    )
    db.commit()
    event_bus.emit(
        db,
        "opportunity.stage_changed",
        lead_id=lead.id,
        payload={"old_stage": old_stage, "new_stage": new_stage, "actor": actor},
    )
    db.refresh(lead)
    return True


@router.get("", response_model=list[LeadOut])
def list_leads(
    stage: str | None = None,
    q: str | None = Query(default=None, max_length=200),
    owner_id: int | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Lead]:
    query = db.query(Lead)
    if stage:
        query = query.filter(Lead.stage == stage)
    if owner_id is not None:
        query = query.filter(Lead.owner_id == owner_id)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Lead.company_name.ilike(like),
                Lead.contact_name.ilike(like),
                Lead.contact_email.ilike(like),
            )
        )
    return query.order_by(Lead.updated_at.desc()).offset(offset).limit(limit).all()


@router.post("", response_model=LeadOut, status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: LeadCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Lead:
    owner_id = _resolve_owner_id(db, payload.owner_id) or user.id
    owner_name = payload.owner or user.name
    lead = Lead(
        company_name=payload.company_name.strip(),
        contact_name=payload.contact_name.strip(),
        contact_email=str(payload.contact_email).lower(),
        source=payload.source,
        stage=payload.stage.value,
        estimated_value=payload.estimated_value,
        owner=owner_name,
        owner_id=owner_id,
        notes=payload.notes,
    )
    db.add(lead)
    db.flush()
    db.add(Activity(lead_id=lead.id, kind="note", summary="Lead created in CRM.", actor=user.name))
    db.commit()
    db.refresh(lead)
    return lead


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: int, db: Session = Depends(get_db)) -> Lead:
    return _get_lead_or_404(db, lead_id)


@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: int,
    payload: LeadUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Lead:
    lead = _get_lead_or_404(db, lead_id)
    updates = payload.model_dump(exclude_unset=True)

    new_stage = updates.pop("stage", None)
    if "owner_id" in updates:
        updates["owner_id"] = _resolve_owner_id(db, updates["owner_id"])
    if "contact_email" in updates and updates["contact_email"] is not None:
        updates["contact_email"] = str(updates["contact_email"]).lower()

    for field, value in updates.items():
        if value is not None:
            setattr(lead, field, value)

    db.add(lead)
    db.commit()
    db.refresh(lead)

    if new_stage is not None:
        apply_stage_change(db, lead, new_stage.value, actor=user.name)
    return lead


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(
    lead_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> None:
    """Deleting a lead cascades to documents, proposals and invoices: admin only."""
    lead = _get_lead_or_404(db, lead_id)
    db.delete(lead)
    db.commit()


# ------------------------------------------------------------------ activities
@router.get("/{lead_id}/activities", response_model=list[ActivityOut])
def list_activities(
    lead_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[Activity]:
    _get_lead_or_404(db, lead_id)
    return (
        db.query(Activity)
        .filter(Activity.lead_id == lead_id)
        .order_by(Activity.created_at.desc())
        .limit(limit)
        .all()
    )


@router.post(
    "/{lead_id}/activities", response_model=ActivityOut, status_code=status.HTTP_201_CREATED
)
def create_activity(
    lead_id: int,
    payload: ActivityCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Activity:
    _get_lead_or_404(db, lead_id)
    # The actor is always the authenticated user: audit entries must not be
    # forgeable by a client-supplied field.
    activity = Activity(
        lead_id=lead_id, kind=payload.kind, summary=payload.summary, actor=user.name
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return activity


# ------------------------------------------------------------------ documents
@router.get("/{lead_id}/documents", response_model=list[DocumentOut])
def list_documents(lead_id: int, db: Session = Depends(get_db)) -> list[Document]:
    _get_lead_or_404(db, lead_id)
    return (
        db.query(Document).filter(Document.lead_id == lead_id).order_by(Document.created_at.desc()).all()
    )


@router.post(
    "/{lead_id}/documents", response_model=DocumentOut, status_code=status.HTTP_201_CREATED
)
async def upload_document(
    lead_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> Document:
    lead = _get_lead_or_404(db, lead_id)

    original_name = _safe_filename(file.filename or "document.txt")
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '{suffix or 'none'}'. Allowed: PDF, TXT, MD, CSV, JSON.",
        )

    payload = await file.read(settings.max_upload_bytes + 1)
    if not payload:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(payload) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB limit.",
        )

    try:
        validate_upload_content(original_name, payload)
    except UnsupportedUpload as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc

    upload_root = Path(settings.upload_dir)
    upload_root.mkdir(parents=True, exist_ok=True)
    stored_name = f"{lead.id}_{uuid.uuid4().hex[:8]}_{original_name}"
    destination = upload_root / stored_name
    destination.write_bytes(payload)

    document = Document(
        lead_id=lead.id,
        filename=original_name,
        storage_path=str(destination),
        status="processing",
    )
    db.add(document)
    db.commit()
    db.refresh(document)

    event_bus.emit(db, "document.uploaded", lead_id=lead.id, payload={"document_id": document.id})
    db.refresh(document)
    return document


# ------------------------------------------------------------------ proposals
@router.get("/{lead_id}/proposals", response_model=list[ProposalOut])
def list_proposals(lead_id: int, db: Session = Depends(get_db)) -> list[Proposal]:
    _get_lead_or_404(db, lead_id)
    return (
        db.query(Proposal).filter(Proposal.lead_id == lead_id).order_by(Proposal.created_at.desc()).all()
    )


@router.post(
    "/{lead_id}/proposals/generate", response_model=ProposalOut, status_code=status.HTTP_201_CREATED
)
def generate_proposal(
    lead_id: int,
    payload: ProposalGenerateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Proposal:
    lead = _get_lead_or_404(db, lead_id)

    documents = (
        db.query(Document).filter(Document.lead_id == lead_id, Document.status == "processed").all()
    )
    extracted_docs = [document.extracted_data for document in documents if document.extracted_data]

    draft = draft_proposal(
        company_name=lead.company_name,
        contact_name=lead.contact_name,
        estimated_value=float(lead.estimated_value or 0.0),
        notes=lead.notes or "",
        extracted_docs=extracted_docs,
        template_name=payload.template_name,
        custom_instructions=payload.custom_instructions,
    )

    proposal = Proposal(
        lead_id=lead.id,
        title=f"{lead.company_name} — Automation Proposal",
        template_name=payload.template_name,
        status="draft",
        content_markdown=draft.markdown,
        ai_generated=draft.ai_generated,
        model_name=draft.model_name,
    )
    db.add(proposal)
    db.flush()

    source = "AI" if draft.ai_generated else "Template"
    note = f"{source} drafted proposal '{proposal.title}' from {len(extracted_docs)} processed document(s)."
    if draft.error:
        note += f" Fallback reason: {draft.error[:200]}"
    db.add(Activity(lead_id=lead.id, kind="ai_event", summary=note, actor=user.name))
    db.commit()
    db.refresh(proposal)

    if lead.stage in {PipelineStage.NEW_LEAD.value, PipelineStage.QUALIFIED.value, PipelineStage.DOC_REVIEW.value}:
        apply_stage_change(db, lead, PipelineStage.PROPOSAL_DRAFT.value, actor=user.name)
        db.refresh(proposal)
    return proposal


# ------------------------------------------------------------------ follow-ups
@router.get("/{lead_id}/follow-ups", response_model=list[FollowUpOut])
def list_follow_ups(lead_id: int, db: Session = Depends(get_db)) -> list[FollowUp]:
    _get_lead_or_404(db, lead_id)
    return (
        db.query(FollowUp)
        .filter(FollowUp.lead_id == lead_id)
        .order_by(FollowUp.scheduled_for.asc())
        .all()
    )


@router.post("/{lead_id}/follow-ups/reply")
def mark_client_replied(lead_id: int, db: Session = Depends(get_db)) -> dict[str, int]:
    _get_lead_or_404(db, lead_id)
    runs = event_bus.emit(
        db, "follow_up.reply_received", lead_id=lead_id, payload={"source": "email_webhook"}
    )
    return {"workflow_runs": len(runs)}


# ------------------------------------------------------------------ invoices
@router.get("/{lead_id}/invoices", response_model=list[InvoiceOut])
def list_invoices(lead_id: int, db: Session = Depends(get_db)) -> list[Invoice]:
    _get_lead_or_404(db, lead_id)
    return (
        db.query(Invoice).filter(Invoice.lead_id == lead_id).order_by(Invoice.created_at.desc()).all()
    )
