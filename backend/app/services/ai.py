"""Document understanding and proposal drafting.

Every AI call has a deterministic fallback so the product behaves predictably
with no API key, offline, or during a provider outage. Results carry
``ai_generated``/``model_name`` metadata so the UI never mislabels a template
draft as an AI draft.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.schemas import ExtractedRequirements
from app.services import llm


@dataclass(slots=True)
class ExtractionResult:
    requirements: ExtractedRequirements
    ai_generated: bool
    model_name: str
    error: str = ""


@dataclass(slots=True)
class ProposalDraft:
    markdown: str
    ai_generated: bool
    model_name: str
    error: str = ""
    warnings: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ extraction
def _json_from_text(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found in model output.")
    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Model output was not a JSON object.")
    return parsed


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
        cleaned = line.lstrip("-*• ").strip()
        explicit_goal = re.match(r"^(goal|objective|aim|outcome)s?\b", cleaned, re.I) is not None
        explicit_deliverable = (
            re.match(r"^(deliverable|scope|build|feature|requirement)s?\b", cleaned, re.I) is not None
        )
        goal_signal = any(
            k in lower for k in ("goal", "objective", "looking to", "need to", "automate", "reduce")
        )
        deliverable_signal = any(
            k in lower
            for k in ("deliverable", "build", "feature", "integration", "crm", "proposal", "dashboard", "pipeline")
        )

        # Explicit labels win, so "Goal: automate proposals" is not also
        # reported as a deliverable just because it mentions "proposal".
        if (explicit_goal or goal_signal) and not explicit_deliverable:
            goals.append(cleaned)
            citations.append(f"{filename} line {idx}: {line[:90]}")
        if (explicit_deliverable or deliverable_signal) and not explicit_goal:
            deliverables.append(cleaned)
        if any(k in lower for k in ("must", "require", "compliance", "security", "api", "oauth", "gdpr", "sso")):
            constraints.append(cleaned)
        if timeline_signal == "Not specified" and re.search(r"\b(\d+\s*(weeks?|months?|days?)|q[1-4])\b", lower):
            timeline_signal = cleaned
        if budget_signal == "Not specified" and re.search(r"(\$\s?\d[\d,]*|\bgbp\b|\beur\b|\bbudget\b)", lower):
            budget_signal = cleaned

    if not goals and lines:
        goals = [lines[0][:180]]
    if not deliverables and len(lines) > 1:
        remaining = [l.lstrip("-*• ")[:180] for l in lines if l not in goals]
        deliverables = remaining[:3]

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
        client_goals=_dedupe(goals)[:6],
        deliverables=_dedupe(deliverables)[:8],
        timeline_signal=timeline_signal,
        budget_signal=budget_signal,
        technical_constraints=_dedupe(constraints)[:6],
        missing_details=missing,
        summary=summary,
        citations=citations[:5],
    )


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        normalized = value.strip()
        if normalized and normalized.lower() not in seen:
            seen.add(normalized.lower())
            output.append(normalized)
    return output


_EXTRACTION_SYSTEM = (
    "You are a precise B2B solutions architect reading client documents. "
    "Extract only what is supported by the text. Never invent budgets, dates or requirements. "
    "When something important is absent, put it in missing_details instead of guessing."
)

_EXTRACTION_INSTRUCTIONS = """Extract structured client requirements from the document below.

Return a single JSON object with exactly these keys:
- client_goals: array of strings (what the client wants to achieve)
- deliverables: array of strings (concrete things to build)
- timeline_signal: string (verbatim timeline hint, or "Not specified")
- budget_signal: string (verbatim budget hint, or "Not specified")
- technical_constraints: array of strings (security, compliance, stack, integrations)
- missing_details: array of strings (info needed before a proposal can be finalised)
- summary: one or two sentences
- citations: array of strings formatted "filename line N: excerpt"
"""


def extract_document_requirements(text: str, filename: str) -> ExtractionResult:
    """Extract structured requirements and missing details from document text."""
    if not llm.is_configured():
        return ExtractionResult(
            requirements=_local_extract_requirements(text, filename),
            ai_generated=False,
            model_name="deterministic-extractor",
        )

    prompt = (
        f"{_EXTRACTION_INSTRUCTIONS}\nFilename: {filename}\n\n"
        f"Document:\n{text[: settings.llm_max_input_chars]}"
    )
    try:
        response = llm.complete(
            [
                {"role": "system", "content": _EXTRACTION_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            json_mode=True,
            temperature=0.1,
            max_tokens=1500,
        )
        requirements = ExtractedRequirements(**_json_from_text(response.text))
        if not requirements.summary:
            requirements.summary = _local_extract_requirements(text, filename).summary
        return ExtractionResult(
            requirements=requirements, ai_generated=True, model_name=response.model
        )
    except Exception as exc:  # provider outage, bad JSON, schema mismatch
        fallback = _local_extract_requirements(text, filename)
        return ExtractionResult(
            requirements=fallback,
            ai_generated=False,
            model_name="deterministic-extractor",
            error=f"{type(exc).__name__}: {exc}",
        )


# ------------------------------------------------------------------ proposals
_PROPOSAL_SYSTEM = (
    "You are a senior solutions consultant writing a client-ready proposal. "
    "Use ONLY the supplied facts. Never invent prices, dates, team sizes or commitments. "
    "Where a fact is missing, write the placeholder [Confirm with client]. "
    "Write concise, specific business English in Markdown."
)

_PROPOSAL_STRUCTURE = """Produce a Markdown proposal with exactly these sections:
# Proposal: {company} — {topic}
**Prepared for:** ...
## 1. Executive Summary
## 2. Client Objectives
## 3. Proposed Solution & Deliverables
## 4. Delivery Plan
## 5. Investment
## 6. Assumptions & Open Questions
## 7. Next Steps
Use bullet lists. Keep it between 350 and 900 words."""


def _format_list(items: list[str] | None, bullet: str = "- ") -> str:
    cleaned = _dedupe([str(i) for i in (items or []) if str(i).strip()])
    return "\n".join(f"{bullet}{item}" for item in cleaned)


def _collect_context(extracted_docs: list[dict[str, Any]]) -> dict[str, Any]:
    goals: list[str] = []
    deliverables: list[str] = []
    constraints: list[str] = []
    missing: list[str] = []
    timeline = "To be confirmed"
    budget = ""

    for doc in extracted_docs:
        goals.extend(doc.get("client_goals") or [])
        deliverables.extend(doc.get("deliverables") or [])
        constraints.extend(doc.get("technical_constraints") or [])
        missing.extend(doc.get("missing_details") or [])
        signal = doc.get("timeline_signal")
        if signal and signal != "Not specified" and timeline == "To be confirmed":
            timeline = signal
        budget_signal = doc.get("budget_signal")
        if budget_signal and budget_signal != "Not specified" and not budget:
            budget = budget_signal

    return {
        "goals": _dedupe(goals),
        "deliverables": _dedupe(deliverables),
        "constraints": _dedupe(constraints),
        "missing": _dedupe(missing),
        "timeline": timeline,
        "budget": budget,
    }


def _local_proposal(
    *,
    company_name: str,
    contact_name: str,
    estimated_value: float,
    notes: str,
    extracted_docs: list[dict[str, Any]],
    template_name: str,
    custom_instructions: str,
) -> str:
    context = _collect_context(extracted_docs)

    goals_md = _format_list(context["goals"]) or "- Streamline sales pipeline and client follow-ups"
    deliverables_md = _format_list(context["deliverables"]) or (
        "- Custom CRM & Pipeline Board\n"
        "- AI Document Processing\n"
        "- Proposal Generation\n"
        "- Automated Follow-Up Sequences"
    )
    constraints_md = _format_list(context["constraints"])
    constraints_section = (
        f"\n## 6. Technical Constraints\n{constraints_md}\n" if constraints_md else ""
    )
    budget_line = (
        f"\n**Client-stated budget signal:** {context['budget']}\n" if context["budget"] else ""
    )
    open_questions_md = _format_list(context["missing"], "- [ ] ") or (
        "- [ ] Confirm final kickoff date and primary technical contact"
    )
    extra_section = (
        f"\n## Custom Scope Notes\n{custom_instructions.strip()}\n" if custom_instructions.strip() else ""
    )
    notes_section = f"\n> **Internal context (remove before sending):** {notes.strip()}\n" if notes.strip() else ""

    return f"""# Proposal: {company_name} — Internal Automation & CRM System

**Prepared for:** {contact_name} ({company_name})
**Template:** `{template_name}`
**Estimated Investment:** ${estimated_value:,.2f}
**Indicative Timeline:** {context["timeline"]}
{notes_section}
## 1. Executive Summary
We propose building a practical, maintainable internal automation platform for **{company_name}**
that centralises lead tracking, automates client document analysis, accelerates proposal creation,
and removes missed follow-ups.

## 2. Client Objectives
{goals_md}

## 3. Proposed Solution & Deliverables
{deliverables_md}

## 4. Delivery Plan
1. **Week 1 — Discovery & architecture:** confirm scope, data model and integrations.
2. **Weeks 2-3 — Core CRM:** leads, activity history, pipeline board, auth and roles.
3. **Weeks 4-5 — AI workflows:** document extraction, proposal drafting, human review.
4. **Week 6 — Automation & launch:** follow-up sequences, integrations, UAT and handover.

## 5. Investment
**${estimated_value:,.2f}** fixed-scope for the MVP described above, invoiced in three milestones.
{budget_line}{extra_section}{constraints_section}
## 7. Assumptions & Open Questions
{open_questions_md}

## 8. Next Steps
1. Review and confirm the open items above.
2. Approve the proposal and schedule a kickoff call.
3. Begin Week 1 discovery and architecture.
"""


def _clean_markdown(text: str) -> str:
    cleaned = text.strip()
    fence = re.match(r"^```(?:markdown|md)?\s*(.+?)\s*```$", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    return cleaned


def _looks_like_proposal(markdown: str) -> bool:
    return len(markdown) >= 300 and markdown.count("##") >= 3 and markdown.lstrip().startswith("#")


def draft_proposal(
    *,
    company_name: str,
    contact_name: str,
    estimated_value: float,
    notes: str,
    extracted_docs: list[dict[str, Any]],
    template_name: str = "standard_services",
    custom_instructions: str = "",
) -> ProposalDraft:
    """Draft an editable Markdown proposal from CRM data + extracted requirements."""
    fallback_markdown = _local_proposal(
        company_name=company_name,
        contact_name=contact_name,
        estimated_value=estimated_value,
        notes=notes,
        extracted_docs=extracted_docs,
        template_name=template_name,
        custom_instructions=custom_instructions,
    )

    if not llm.is_configured():
        return ProposalDraft(
            markdown=fallback_markdown,
            ai_generated=False,
            model_name="deterministic-template",
            warnings=["No AI provider configured; deterministic template used."],
        )

    context = _collect_context(extracted_docs)
    structure = _PROPOSAL_STRUCTURE.format(company=company_name, topic="Internal Automation & CRM System")
    user_prompt = f"""{structure}

FACTS (do not contradict or extend these):
- Client company: {company_name}
- Primary contact: {contact_name}
- Estimated investment: ${estimated_value:,.2f}
- Template: {template_name}
- Indicative timeline: {context["timeline"]}
- Client goals: {json.dumps(context["goals"], ensure_ascii=False)}
- Requested deliverables: {json.dumps(context["deliverables"], ensure_ascii=False)}
- Technical constraints: {json.dumps(context["constraints"], ensure_ascii=False)}
- Client-stated budget: {context["budget"] or "(not stated)"}
- Known gaps to confirm: {json.dumps(context["missing"], ensure_ascii=False)}
- Internal notes: {notes[:2000] or "(none)"}
- Extra instructions: {custom_instructions[:1000] or "(none)"}
"""

    try:
        response = llm.complete(
            [
                {"role": "system", "content": _PROPOSAL_SYSTEM},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            max_tokens=2200,
        )
        markdown = _clean_markdown(response.text)
        if not _looks_like_proposal(markdown):
            return ProposalDraft(
                markdown=fallback_markdown,
                ai_generated=False,
                model_name="deterministic-template",
                error="Model output failed structural validation.",
                warnings=["AI output rejected by validation; deterministic template used."],
            )
        return ProposalDraft(markdown=markdown, ai_generated=True, model_name=response.model)
    except Exception as exc:
        return ProposalDraft(
            markdown=fallback_markdown,
            ai_generated=False,
            model_name="deterministic-template",
            error=f"{type(exc).__name__}: {exc}",
            warnings=["AI provider failed; deterministic template used."],
        )


# Backwards-compatible helper used by older call sites/tests.
def draft_proposal_markdown(**kwargs: Any) -> str:
    return draft_proposal(**kwargs).markdown
