import json
import re
from typing import Any

import httpx

from app.config import settings
from app.schemas import ExtractedRequirements


def _local_extract_requirements(text: str, filename: str) -> ExtractedRequirements:
    """Deterministic fallback extractor when no external LLM API key is configured."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    goals: list[str] = []
    deliverables: list[str] = []
    constraints: list[str] = []
    citations: list[str] = []

    timeline_signal = "Not specified"
    budget_signal = "Not specified"

    for idx, line in enumerate(lines, start=1):
        lower = line.lower()
        if any(k in lower for k in ("goal", "objective", "looking to", "need to", "automate", "reduce")):
            goals.append(line.lstrip("-* "))
            citations.append(f"{filename} line {idx}: {line[:90]}")
        if any(k in lower for k in ("deliverable", "build", "feature", "integration", "crm", "proposal", "dashboard")):
            deliverables.append(line.lstrip("-* "))
        if any(k in lower for k in ("must", "require", "compliance", "security", "api", "oauth", "gdpr")):
            constraints.append(line.lstrip("-* "))
        if timeline_signal == "Not specified" and re.search(r"\b(\d+\s*(weeks?|months?|days?)|q[1-4])\b", lower):
            timeline_signal = line
        if budget_signal == "Not specified" and re.search(r"(\$\s?\d[\d,]*|\bbudget\b)", lower):
            budget_signal = line

    if not goals and lines:
        goals = [lines[0][:180]]
    if not deliverables and len(lines) > 1:
        deliverables = [l.lstrip("-* ") for l in lines[1:4]]

    missing: list[str] = []
    if timeline_signal == "Not specified":
        missing.append("Target launch timeline or milestone dates")
    if budget_signal == "Not specified":
        missing.append("Estimated budget range or pricing model preference")
    if not constraints:
        missing.append("Security, compliance, or hosting/deployment constraints")
    if not any("approval" in l.lower() or "stakeholder" in l.lower() for l in lines):
        missing.append("Decision-maker / stakeholder sign-off process")

    summary = (
        f"Extracted {len(goals)} goal(s) and {len(deliverables)} deliverable(s) from {filename}. "
        f"{len(missing)} item(s) flagged for clarification."
    )

    return ExtractedRequirements(
        client_goals=goals[:6],
        deliverables=deliverables[:8],
        timeline_signal=timeline_signal,
        budget_signal=budget_signal,
        technical_constraints=constraints[:6],
        missing_details=missing,
        summary=summary,
        citations=citations[:5],
    )


def _call_openai_extract(text: str, filename: str) -> ExtractedRequirements:
    prompt = (
        "Extract structured client requirements from the following document. "
        "Return valid JSON matching keys: client_goals (list[str]), deliverables (list[str]), "
        "timeline_signal (str), budget_signal (str), technical_constraints (list[str]), "
        "missing_details (list[str]), summary (str), citations (list[str]).\n\n"
        f"Filename: {filename}\n\nDocument:\n{text[:12000]}"
    )
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        json={
            "model": "gpt-4o-mini",
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "You are a precise B2B solutions architect."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
        },
        timeout=30.0,
    )
    resp.raise_for_status()
    data = json.loads(resp.json()["choices"][0]["message"]["content"])
    return ExtractedRequirements(**data)


def extract_document_requirements(text: str, filename: str) -> ExtractedRequirements:
    """Extract structured requirements and missing details from document text."""
    if settings.ai_provider == "openai" and settings.openai_api_key:
        try:
            return _call_openai_extract(text, filename)
        except Exception:
            # Fall back safely so document ingestion never silently drops
            return _local_extract_requirements(text, filename)
    return _local_extract_requirements(text, filename)


def draft_proposal_markdown(
    *,
    company_name: str,
    contact_name: str,
    estimated_value: float,
    notes: str,
    extracted_docs: list[dict[str, Any]],
    template_name: str = "standard_services",
    custom_instructions: str = "",
) -> str:
    """Draft an editable Markdown proposal from CRM data + extracted document requirements."""
    goals: list[str] = []
    deliverables: list[str] = []
    missing: list[str] = []
    timeline = "To be confirmed"

    for doc in extracted_docs:
        goals.extend(doc.get("client_goals", []))
        deliverables.extend(doc.get("deliverables", []))
        missing.extend(doc.get("missing_details", []))
        if doc.get("timeline_signal") and doc["timeline_signal"] != "Not specified":
            timeline = doc["timeline_signal"]

    goals_md = "\n".join(f"- {g}" for g in dict.fromkeys(goals)) or "- Streamline sales pipeline and client follow-ups"
    deliverables_md = (
        "\n".join(f"- {d}" for d in dict.fromkeys(deliverables))
        or "- Custom CRM & Pipeline Board\n- AI Document Processing\n- Automated Follow-Up Sequences"
    )
    open_questions_md = (
        "\n".join(f"- [ ] {m}" for m in dict.fromkeys(missing))
        or "- [ ] Confirm final kickoff date and primary technical contact"
    )

    extra_section = f"\n## Custom Scope Notes\n{custom_instructions}\n" if custom_instructions.strip() else ""
    lead_notes_section = f"\n> **Internal CRM Context:** {notes}\n" if notes.strip() else ""

    return f"""# Proposal: {company_name} — Internal Automation & CRM System
**Prepared for:** {contact_name} ({company_name})  
**Template:** `{template_name}`  
**Estimated Investment:** ${estimated_value:,.2f}  
**Target Timeline:** {timeline}
{lead_notes_section}
## 1. Executive Summary
We propose building a practical, maintainable internal automation platform tailored for **{company_name}** to centralize lead tracking, automate client document analysis, accelerate proposal creation, and eliminate missed follow-ups.

## 2. Client Objectives
{goals_md}

## 3. Proposed Deliverables
{deliverables_md}

## 4. Open Questions & Assumptions (Review Before Sending)
{open_questions_md}
{extra_section}
## 5. Next Steps
1. Review and confirm open scope items above.
2. Approve proposal and schedule kickoff call.
3. Begin Week 1 architecture & core CRM setup.
"""
