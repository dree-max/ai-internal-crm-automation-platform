from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models import PipelineStage


class LeadCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    contact_name: str = Field(..., min_length=1, max_length=150)
    contact_email: EmailStr
    source: str = "inbound"
    stage: PipelineStage = PipelineStage.NEW_LEAD
    estimated_value: float = 0.0
    owner: str = "unassigned"
    notes: str = ""


class LeadUpdate(BaseModel):
    company_name: str | None = None
    contact_name: str | None = None
    contact_email: EmailStr | None = None
    source: str | None = None
    stage: PipelineStage | None = None
    estimated_value: float | None = None
    owner: str | None = None
    notes: str | None = None


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_name: str
    contact_name: str
    contact_email: str
    source: str
    stage: str
    estimated_value: float
    owner: str
    notes: str
    created_at: datetime
    updated_at: datetime


class ActivityCreate(BaseModel):
    kind: str = "note"
    summary: str = Field(..., min_length=1)
    actor: str = "team"


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    kind: str
    summary: str
    actor: str
    created_at: datetime


class ExtractedRequirements(BaseModel):
    """Schema-enforced AI output for client document analysis."""

    client_goals: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    timeline_signal: str = "Not specified"
    budget_signal: str = "Not specified"
    technical_constraints: list[str] = Field(default_factory=list)
    missing_details: list[str] = Field(default_factory=list)
    summary: str = ""
    citations: list[str] = Field(default_factory=list)


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    filename: str
    status: str
    extracted_data: dict[str, Any]
    missing_details: list[str]
    created_at: datetime


class ProposalGenerateRequest(BaseModel):
    template_name: str = "standard_services"
    custom_instructions: str = ""


class ProposalUpdate(BaseModel):
    title: str | None = None
    status: str | None = None
    content_markdown: str | None = None


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    title: str
    template_name: str
    status: str
    content_markdown: str
    created_at: datetime
    updated_at: datetime


class FollowUpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    step_number: int
    channel: str
    subject: str
    body: str
    status: str
    scheduled_for: datetime
    created_at: datetime


class WorkflowRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_name: str
    workflow_name: str
    lead_id: int | None
    status: str
    payload: dict[str, Any]
    result: dict[str, Any]
    created_at: datetime


class DashboardStats(BaseModel):
    total_leads: int
    pipeline_value: float
    documents_processed: int
    proposals_drafted: int
    scheduled_follow_ups: int
    workflow_runs: int
    stage_counts: dict[str, int]
