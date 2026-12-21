from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import PipelineStage, UserRole


# ---------------------------------------------------------------- auth & users
class UserCreate(BaseModel):
    email: EmailStr
    name: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., min_length=8, max_length=200)
    role: UserRole = UserRole.MEMBER


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    role: UserRole | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str
    is_active: bool
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class TokenResponse(BaseModel):
    # Omitted when ALLOW_BEARER_TOKENS=false (cookie-only deployments).
    access_token: str | None = None
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class SessionResponse(BaseModel):
    """Cookie-based sign-in result: no credential is exposed to JavaScript."""

    user: UserOut
    expires_in: int


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=200)


# ---------------------------------------------------------------- leads
class LeadCreate(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    contact_name: str = Field(..., min_length=1, max_length=150)
    contact_email: EmailStr
    source: str = "inbound"
    stage: PipelineStage = PipelineStage.NEW_LEAD
    estimated_value: float = Field(default=0.0, ge=0)
    owner: str | None = None
    owner_id: int | None = None
    notes: str = ""


class LeadUpdate(BaseModel):
    company_name: str | None = Field(default=None, min_length=1, max_length=200)
    contact_name: str | None = Field(default=None, min_length=1, max_length=150)
    contact_email: EmailStr | None = None
    source: str | None = None
    stage: PipelineStage | None = None
    estimated_value: float | None = Field(default=None, ge=0)
    owner: str | None = None
    owner_id: int | None = None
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
    owner_id: int | None
    notes: str
    created_at: datetime
    updated_at: datetime


class ActivityCreate(BaseModel):
    kind: str = "note"
    summary: str = Field(..., min_length=1)
    actor: str | None = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    kind: str
    summary: str
    actor: str
    created_at: datetime


# ---------------------------------------------------------------- documents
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

    @field_validator(
        "client_goals", "deliverables", "technical_constraints", "missing_details", "citations", mode="before"
    )
    @classmethod
    def _coerce_list(cls, value: Any) -> list[str]:
        """LLMs occasionally return a string or dict where a list was requested."""
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, dict):
            return [f"{k}: {v}" for k, v in value.items()]
        return list(value)


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    filename: str
    status: str
    extracted_data: dict[str, Any]
    missing_details: list[str]
    error_message: str
    page_count: int
    processed_at: datetime | None
    created_at: datetime


# ---------------------------------------------------------------- proposals
class ProposalGenerateRequest(BaseModel):
    template_name: str = "standard_services"
    custom_instructions: str = ""


class ProposalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content_markdown: str | None = Field(default=None, min_length=1)
    template_name: str | None = None


class ProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    title: str
    template_name: str
    status: str
    content_markdown: str
    ai_generated: bool
    model_name: str
    approved_at: datetime | None
    sent_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------- follow-ups
class FollowUpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    sequence_key: str
    step_number: int
    channel: str
    subject: str
    body: str
    status: str
    attempts: int
    last_error: str
    scheduled_for: datetime
    sent_at: datetime | None
    created_at: datetime


class DispatchRequest(BaseModel):
    as_of: datetime | None = None
    limit: int = Field(default=50, ge=1, le=200)


class DispatchItem(BaseModel):
    follow_up_id: int
    lead_id: int
    status: str
    detail: str = ""


class DispatchResult(BaseModel):
    as_of: datetime
    dispatched: int
    retried: int
    failed: int
    skipped: int
    items: list[DispatchItem]


# ---------------------------------------------------------------- invoices
class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    lead_id: int
    number: str
    amount: float
    status: str
    line_items: list[Any]
    issued_at: datetime
    due_at: datetime | None
    created_at: datetime


# ---------------------------------------------------------------- workflows
class WorkflowRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_name: str
    workflow_name: str
    lead_id: int | None
    status: str
    payload: dict[str, Any]
    result: dict[str, Any]
    duration_ms: int
    created_at: datetime


class SubscriberOut(BaseModel):
    event_name: str
    workflow_name: str


# ---------------------------------------------------------------- dashboard
class DashboardStats(BaseModel):
    total_leads: int
    pipeline_value: float
    won_value: float
    documents_processed: int
    documents_failed: int
    proposals_drafted: int
    proposals_sent: int
    scheduled_follow_ups: int
    overdue_follow_ups: int
    workflow_runs: int
    workflow_failures: int
    invoices_total: float
    stage_counts: dict[str, int]


# ---------------------------------------------------------------- integrations
class EmailDeliveryStatusOut(BaseModel):
    mode: Literal["smtp", "webhook", "simulated"]
    configured: bool
    host: str = ""
    port: int = 0
    username: str = ""
    from_email: str = ""
    use_tls: bool = True
    webhook_configured: bool = False


class EmailTestRequest(BaseModel):
    to: EmailStr


class EmailTestResult(BaseModel):
    to: str
    delivered: bool
    mode: str
    error: str = ""


# ---------------------------------------------------------------- health
class HealthOut(BaseModel):
    status: Literal["ok"]
