from contextlib import asynccontextmanager
from pathlib import Path
import uuid

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, engine, get_db
from app.models import (
    Activity,
    Document,
    FollowUp,
    Lead,
    PipelineStage,
    Proposal,
    WorkflowRun,
)
from app.schemas import (
    ActivityCreate,
    ActivityOut,
    DashboardStats,
    DocumentOut,
    FollowUpOut,
    LeadCreate,
    LeadOut,
    LeadUpdate,
    ProposalGenerateRequest,
    ProposalOut,
    ProposalUpdate,
    WorkflowRunOut,
)
from app.services.ai import draft_proposal_markdown
from app.services.integrations import send_email_notification
from app.workflows.engine import event_bus
from app.workflows.handlers import register_workflows


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    register_workflows()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/dashboard", response_model=DashboardStats)
def get_dashboard(db: Session = Depends(get_db)) -> DashboardStats:
    leads = db.query(Lead).all()
    stage_counts = {stage.value: 0 for stage in PipelineStage}
    pipeline_value = 0.0
    for lead in leads:
        stage_counts[lead.stage] = stage_counts.get(lead.stage, 0) + 1
        if lead.stage != PipelineStage.LOST.value:
            pipeline_value += float(lead.estimated_value or 0.0)

    return DashboardStats(
        total_leads=len(leads),
        pipeline_value=pipeline_value,
        documents_processed=db.query(func.count(Document.id)).filter(Document.status == "processed").scalar() or 0,
        proposals_drafted=db.query(func.count(Proposal.id)).scalar() or 0,
        scheduled_follow_ups=db.query(func.count(FollowUp.id)).filter(FollowUp.status == "scheduled").scalar() or 0,
        workflow_runs=db.query(func.count(WorkflowRun.id)).scalar() or 0,
        stage_counts=stage_counts,
    )


@app.get("/api/leads", response_model=list[LeadOut])
def list_leads(stage: str | None = None, db: Session = Depends(get_db)) -> list[Lead]:
    query = db.query(Lead)
    if stage:
        query = query.filter(Lead.stage == stage)
    return query.order_by(Lead.updated_at.desc()).all()


@app.post("/api/leads", response_model=LeadOut, status_code=201)
def create_lead(payload: LeadCreate, db: Session = Depends(get_db)) -> Lead:
    lead = Lead(
        company_name=payload.company_name,
        contact_name=payload.contact_name,
        contact_email=str(payload.contact_email),
        source=payload.source,
        stage=payload.stage.value,
        estimated_value=payload.estimated_value,
        owner=payload.owner,
        notes=payload.notes,
    )
    db.add(lead)
    db.flush()
    db.add(Activity(lead_id=lead.id, kind="note", summary="Lead created in CRM.", actor=payload.owner))
    db.commit()
    db.refresh(lead)
    return lead


@app.get("/api/leads/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: int, db: Session = Depends(get_db)) -> Lead:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


@app.patch("/api/leads/{lead_id}", response_model=LeadOut)
def update_lead(lead_id: int, payload: LeadUpdate, db: Session = Depends(get_db)) -> Lead:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    old_stage = lead.stage
    updates = payload.model_dump(exclude_unset=True)
    if "stage" in updates and updates["stage"] is not None:
        updates["stage"] = updates["stage"].value

    for field, value in updates.items():
        setattr(lead, field, str(value) if field == "contact_email" else value)

    db.add(lead)
    db.commit()

    if "stage" in updates and updates["stage"] != old_stage:
        db.add(
            Activity(
                lead_id=lead.id,
                kind="stage_change",
                summary=f"Moved stage from '{old_stage}' to '{lead.stage}'.",
                actor="team",
            )
        )
        db.commit()
        event_bus.emit(
            db,
            "opportunity.stage_changed",
            lead_id=lead.id,
            payload={"old_stage": old_stage, "new_stage": lead.stage},
        )

    db.refresh(lead)
    return lead


@app.delete("/api/leads/{lead_id}", status_code=204)
def delete_lead(lead_id: int, db: Session = Depends(get_db)) -> None:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    db.delete(lead)
    db.commit()


@app.get("/api/leads/{lead_id}/activities", response_model=list[ActivityOut])
def list_activities(lead_id: int, db: Session = Depends(get_db)) -> list[Activity]:
    return db.query(Activity).filter(Activity.lead_id == lead_id).order_by(Activity.created_at.desc()).all()


@app.post("/api/leads/{lead_id}/activities", response_model=ActivityOut, status_code=201)
def create_activity(lead_id: int, payload: ActivityCreate, db: Session = Depends(get_db)) -> Activity:
    if not db.get(Lead, lead_id):
        raise HTTPException(status_code=404, detail="Lead not found")
    act = Activity(lead_id=lead_id, kind=payload.kind, summary=payload.summary, actor=payload.actor)
    db.add(act)
    db.commit()
    db.refresh(act)
    return act


@app.get("/api/leads/{lead_id}/documents", response_model=list[DocumentOut])
def list_documents(lead_id: int, db: Session = Depends(get_db)) -> list[Document]:
    return db.query(Document).filter(Document.lead_id == lead_id).order_by(Document.created_at.desc()).all()


@app.post("/api/leads/{lead_id}/documents", response_model=DocumentOut, status_code=201)
async def upload_document(lead_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)) -> Document:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    upload_root = Path(settings.upload_dir)
    upload_root.mkdir(parents=True, exist_ok=True)
    safe_name = f"{lead_id}_{uuid.uuid4().hex[:8]}_{Path(file.filename or 'document.txt').name}"
    dest = upload_root / safe_name
    dest.write_bytes(await file.read())

    doc = Document(
        lead_id=lead_id,
        filename=file.filename or safe_name,
        storage_path=str(dest),
        status="uploaded",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    event_bus.emit(db, "document.uploaded", lead_id=lead_id, payload={"document_id": doc.id})
    db.refresh(doc)
    return doc


@app.get("/api/leads/{lead_id}/proposals", response_model=list[ProposalOut])
def list_proposals(lead_id: int, db: Session = Depends(get_db)) -> list[Proposal]:
    return db.query(Proposal).filter(Proposal.lead_id == lead_id).order_by(Proposal.created_at.desc()).all()


@app.post("/api/leads/{lead_id}/proposals/generate", response_model=ProposalOut, status_code=201)
def generate_proposal(
    lead_id: int, payload: ProposalGenerateRequest, db: Session = Depends(get_db)
) -> Proposal:
    lead = db.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    docs = db.query(Document).filter(Document.lead_id == lead_id, Document.status == "processed").all()
    extracted_docs = [d.extracted_data for d in docs if d.extracted_data]

    markdown = draft_proposal_markdown(
        company_name=lead.company_name,
        contact_name=lead.contact_name,
        estimated_value=float(lead.estimated_value or 0.0),
        notes=lead.notes or "",
        extracted_docs=extracted_docs,
        template_name=payload.template_name,
        custom_instructions=payload.custom_instructions,
    )

    proposal = Proposal(
        lead_id=lead_id,
        title=f"{lead.company_name} — Automation Proposal",
        template_name=payload.template_name,
        status="draft",
        content_markdown=markdown,
    )
    db.add(proposal)
    db.add(
        Activity(
            lead_id=lead_id,
            kind="ai_event",
            summary=f"AI drafted proposal '{proposal.title}' using {len(extracted_docs)} processed document(s).",
            actor="proposal-engine",
        )
    )
    db.commit()
    db.refresh(proposal)
    return proposal


@app.patch("/api/proposals/{proposal_id}", response_model=ProposalOut)
def update_proposal(proposal_id: int, payload: ProposalUpdate, db: Session = Depends(get_db)) -> Proposal:
    proposal = db.get(Proposal, proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(proposal, field, value)
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


@app.post("/api/proposals/{proposal_id}/send", response_model=ProposalOut)
def send_proposal(proposal_id: int, db: Session = Depends(get_db)) -> Proposal:
    proposal = db.get(Proposal, proposal_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Proposal not found")
    lead = db.get(Lead, proposal.lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    send_email_notification(lead.contact_email, proposal.title, proposal.content_markdown)
    proposal.status = "sent"
    db.add(proposal)

    old_stage = lead.stage
    if lead.stage != PipelineStage.PROPOSAL_SENT.value:
        lead.stage = PipelineStage.PROPOSAL_SENT.value
        db.add(lead)
        db.commit()
        event_bus.emit(
            db,
            "opportunity.stage_changed",
            lead_id=lead.id,
            payload={"old_stage": old_stage, "new_stage": lead.stage},
        )
    else:
        db.commit()

    db.refresh(proposal)
    return proposal


@app.get("/api/leads/{lead_id}/follow-ups", response_model=list[FollowUpOut])
def list_follow_ups(lead_id: int, db: Session = Depends(get_db)) -> list[FollowUp]:
    return db.query(FollowUp).filter(FollowUp.lead_id == lead_id).order_by(FollowUp.scheduled_for.asc()).all()


@app.post("/api/leads/{lead_id}/follow-ups/reply")
def mark_client_replied(lead_id: int, db: Session = Depends(get_db)) -> dict[str, int]:
    if not db.get(Lead, lead_id):
        raise HTTPException(status_code=404, detail="Lead not found")
    runs = event_bus.emit(db, "follow_up.reply_received", lead_id=lead_id, payload={"source": "email_webhook"})
    return {"workflow_runs": len(runs)}


@app.get("/api/workflows/runs", response_model=list[WorkflowRunOut])
def list_workflow_runs(db: Session = Depends(get_db)) -> list[WorkflowRun]:
    return db.query(WorkflowRun).order_by(WorkflowRun.created_at.desc()).limit(50).all()
