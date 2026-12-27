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


_MONTH_RE = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_QUANTITY_RE = (
    r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"a\s+couple(?:\s+of)?|a\s+few)"
)

# Calendar dates, relative durations, quarters, week/phase plans and named
# points in time all count as timeline evidence. Earlier versions only looked
# for "6 weeks" / "Q1" and missed explicit dates such as "29 January 2027".
_DATE_PATTERNS = [
    re.compile(
        rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH_RE}\.?,?\s+(?:19|20)\d{{2}}\b", re.I
    ),
    re.compile(rf"\b{_MONTH_RE}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+(?:19|20)\d{{2}}\b", re.I),
    re.compile(rf"\b{_MONTH_RE}\.?\s+(?:19|20)\d{{2}}\b", re.I),
    re.compile(r"\b(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}\b"),
    re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-](?:19|20)?\d{2}\b"),
    re.compile(r"\bq[1-4](?:\s*[-/]?\s*(?:19|20)\d{2})?\b", re.I),
    re.compile(
        rf"\b{_QUANTITY_RE}\+?\s*(?:business\s+|working\s+|calendar\s+)?"
        r"(?:days?|weeks?|months?|quarters?|sprints?|years?)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:week|weeks|day|days|sprint|sprints|phase)\s*\d+(?:\s*(?:[-–—]|to)\s*\d+)?\b",
        re.I,
    ),
    re.compile(r"\b(?:next|this|coming|upcoming)\s+(?:week|month|quarter|year)\b", re.I),
    re.compile(
        rf"\b(?:by|before|until|till|within|from|starting|ending|due)\s+(?:the\s+)?"
        rf"(?:end\s+of\s+|mid[-\s]?|early\s+|late\s+)?(?:{_MONTH_RE}|q[1-4]|"
        r"next\s+(?:week|month|quarter|year)|month[-\s]?end|year[-\s]?end|eom|eoy|eow)\b",
        re.I,
    ),
]

_TIMELINE_LABEL_PREFIX = re.compile(
    r"^\s*(?:target\s+launch(?:\s+(?:date|timeline))?|launch(?:\s+date)?|"
    r"project\s+(?:start(?:\s+date)?|timeline|schedule)|start\s+date|end\s+date|"
    r"milestones?(?:\s+dates?)?|timeline|delivery\s+(?:plan|timeline|schedule)|"
    r"implementation\s+(?:plan|timeline|schedule)|rollout\s+(?:plan|date|timeline)|"
    r"schedule|go[- ]live|kick[- ]?off|deadline|due\s+date)\b[^:\n]{0,40}:",
    re.I,
)
_TIMELINE_KEYWORDS = re.compile(
    r"\b(?:timeline|milestones?(?:\s+dates?)?|target\s+launch|launch\s+date|"
    r"project\s+(?:start|timeline|schedule)|start\s+date|end\s+date|go[- ]live|kick[- ]?off|"
    r"delivery\s+(?:plan|timeline|schedule)|implementation\s+(?:plan|timeline|schedule)|"
    r"rollout\s+(?:plan|date|timeline)|deadline|due\s+date)\b",
    re.I,
)
_CURRENCY_RE = (
    r"(?:[$£€¥]|USD|UGX|GBP|EUR|KES|NGN|ZAR|CAD|AUD|INR|AED|RWF|TZS|XOF|GHS|EGP|CHF|JPY|CNY|ZMW|BWP|NAD)"
)
_BUDGET_PATTERN = re.compile(
    rf"(?:{_CURRENCY_RE}\s?\d[\d,.]*|\b\d[\d,.]*\s*{_CURRENCY_RE}\b|"
    r"\b(?:budget|pricing|price|cost|fees?|investment|quote|quotation|estimate|retainer)\b)",
    re.I,
)
_BUDGET_KEYWORD = re.compile(
    r"\b(?:budget|pricing|price|cost|fees?|investment|quote|quotation|estimate|retainer)\b", re.I
)
_METADATA_LINE = re.compile(
    r"^\s*(?:sample\s+business\s+proposal|demo\s+document|prepared\s+(?:for|by)|proposal\s+date|"
    r"document\s+date|issue\s+date|created\s+(?:on|date)|reference\b|ref\b|status\b|contact\b|email\b|"
    r"lead\s+(?:stage|source|owner)\b|crm\s+opportunity\s+value|opportunity\s+value|"
    r"valid\s+(?:until|through|till)\b|pricing\s+model\b|preferred\s+pricing\s+model\b|"
    r"estimated\s+(?:project\s+)?budget\b|milestone\s+dates\b|project\s+start\s+date\b|target\s+launch\b|"
    r"workstream\s+deliverable\b|total\s*\(sample\s+only\)\b|item\s+illustrative\b)",
    re.I,
)
_DOCUMENT_DATE_LINE = re.compile(
    r"^\s*(?:proposal|document|issue|prepared|created|quote|quotation)\s+(?:date|on)\b", re.I
)
_PAGE_MARKER = re.compile(r"^\[Page \d+\]$", re.I)
_PLACEHOLDER_VALUE = re.compile(
    r"^\W*(?:tbc|tbd|to be (?:confirmed|determined|decided)|unknown|n/?a|none|not specified)\b", re.I
)
_NUMBERED_HEADING = re.compile(r"^\d+[.)]\s+")
_LEADING_JUNK = "\uf0b7\uf0a7\u2022\u25aa\u25cf\u00b7\u2013\u2014-*\u00a0 \t"
_CONSTRAINT_SIGNAL = re.compile(
    r"\b(?:must|shall|compliance|compliant|security|secure|encrypt(?:ion|ed)?|gdpr|hipaa|"
    r"soc\s?2|iso\s?27001|sso|oauth|saml|api|integrations?|hosting|deploy(?:ment)?|"
    r"on[- ]prem(?:ise)?|cloud|data\s+residency|backup|uptime|sla|access\s+control|audit)\b",
    re.I,
)


def _clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip().lstrip(_LEADING_JUNK).strip())


def _has_date_pattern(text: str) -> bool:
    return any(pattern.search(text) for pattern in _DATE_PATTERNS)


def _starts_new_block(raw_line: str, cleaned_line: str) -> bool:
    if not raw_line.strip():
        return True
    if _PAGE_MARKER.match(cleaned_line):
        return True
    if raw_line.lstrip()[0] in "-*•·\uf0b7\uf0a7\u2022\u25aa\u25cf":
        return True
    if _NUMBERED_HEADING.match(cleaned_line):
        return True
    if _DOCUMENT_DATE_LINE.match(cleaned_line) or _METADATA_LINE.match(cleaned_line):
        return True
    if _TIMELINE_LABEL_PREFIX.match(cleaned_line):
        return True
    if len(cleaned_line) <= 60 and cleaned_line == cleaned_line.upper() and len(cleaned_line.split()) <= 8:
        return True
    return False


def _merge_wrapped(raw_lines: list[str], cleaned_lines: list[str], idx: int) -> str:
    """Join PDF-wrapped continuation lines after a matched signal line."""
    parts = [cleaned_lines[idx]]
    cursor = idx
    while cursor + 1 < len(raw_lines) and cursor - idx < 5:
        joined = " ".join(parts).strip()
        if len(joined) >= 360 or re.search(r"[.!?]\s*$", joined):
            break
        if _starts_new_block(raw_lines[cursor + 1], cleaned_lines[cursor + 1]):
            break
        parts.append(cleaned_lines[cursor + 1])
        cursor += 1
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _trim_signal(signal: str, limit: int = 320) -> str:
    if len(signal) <= limit:
        return signal
    return signal[: limit - 3].rstrip() + "..."


def _find_timeline_signal(raw_lines: list[str], lines: list[str]) -> str:
    best_idx = -1
    best_score = 0
    for idx, line in enumerate(lines):
        if _PAGE_MARKER.match(line) or _DOCUMENT_DATE_LINE.match(line):
            continue
        has_date = _has_date_pattern(line)
        label_prefix = _TIMELINE_LABEL_PREFIX.match(line) is not None
        keywords = _TIMELINE_KEYWORDS.search(line) is not None
        if not (has_date or label_prefix):
            continue
        if label_prefix and not has_date:
            value = line.split(":", 1)[-1] if ":" in line else ""
            if not value.strip() or _PLACEHOLDER_VALUE.match(value.strip()):
                continue
        if _METADATA_LINE.match(line) and not (label_prefix or keywords):
            continue
        if has_date and (label_prefix or keywords):
            score = 4
        elif has_date:
            score = 3
        elif label_prefix:
            score = 2
        else:
            score = 1
        if score > best_score:
            best_score = score
            best_idx = idx
            if score == 4:
                break
    if best_idx == -1:
        return "Not specified"
    return _trim_signal(_merge_wrapped(raw_lines, lines, best_idx))


def _find_budget_signal(raw_lines: list[str], lines: list[str]) -> str:
    best_idx = -1
    best_score = 0
    for idx, line in enumerate(lines):
        if _PAGE_MARKER.match(line) or "opportunity value" in line.lower():
            continue
        if _DOCUMENT_DATE_LINE.match(line):
            continue
        has_currency_amount = bool(
            re.search(rf"(?:{_CURRENCY_RE}\s?\d|\b\d[\d,.]*\s*{_CURRENCY_RE}\b)", line, re.I)
        )
        has_keyword = _BUDGET_KEYWORD.search(line) is not None
        if not (has_currency_amount or has_keyword):
            continue
        if has_currency_amount and has_keyword:
            score = 4
        elif has_currency_amount:
            score = 3
        elif re.search(r"\d", line):
            score = 2
        else:
            score = 1
        if score > best_score:
            best_score = score
            best_idx = idx
            if score == 4:
                break
    if best_idx == -1:
        return "Not specified"
    return _trim_signal(_merge_wrapped(raw_lines, lines, best_idx))


def _local_extract_requirements(text: str, filename: str) -> ExtractedRequirements:
    """Deterministic fallback extractor when no external LLM API key is configured."""
    raw_lines = [line.strip() for line in text.splitlines() if line.strip()]
    lines = [_clean_line(line) for line in raw_lines]
    goals: list[str] = []
    deliverables: list[str] = []
    constraints: list[str] = []
    citations: list[str] = []

    timeline_signal = _find_timeline_signal(raw_lines, lines)
    budget_signal = _find_budget_signal(raw_lines, lines)

    for idx, (raw, cleaned) in enumerate(zip(raw_lines, lines), start=1):
        if not cleaned or _PAGE_MARKER.match(cleaned) or _DOCUMENT_DATE_LINE.match(cleaned):
            continue
        if _METADATA_LINE.match(cleaned) or _NUMBERED_HEADING.match(cleaned):
            continue
        if cleaned[0].islower():
            # Wrapped paragraph / table continuation, not a standalone item.
            continue
        if re.search(r"\b\d{1,3}(?:,\d{3})+\b|\b\d{5,}\b", cleaned):
            # Pricing-table rows / numeric footers, not deliverable names.
            continue
        # Timeline, budget and pricing lines are commercial metadata, not
        # goals or deliverables.
        if (
            _has_date_pattern(cleaned)
            or _TIMELINE_LABEL_PREFIX.match(cleaned)
            or _BUDGET_PATTERN.search(cleaned)
        ):
            continue

        lower = cleaned.lower()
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
            citations.append(f"{filename} line {idx}: {raw[:90]}")
        if (explicit_deliverable or deliverable_signal) and not explicit_goal:
            deliverables.append(cleaned)
        if _CONSTRAINT_SIGNAL.search(cleaned):
            constraints.append(cleaned)

    if not goals and lines:
        goals = [lines[0][:180]]
    if not deliverables and len(lines) > 1:
        remaining = [l[:180] for l in lines if l not in goals]
        deliverables = remaining[:3]

    final_goals = _dedupe(goals)[:6]
    final_deliverables = _dedupe(deliverables)[:8]
    final_constraints = _dedupe(constraints)[:6]

    missing: list[str] = []
    if timeline_signal == "Not specified":
        missing.append("Target launch timeline or milestone dates")
    if budget_signal == "Not specified":
        missing.append("Estimated budget range or pricing model preference")
    if not final_constraints:
        missing.append("Security, compliance, or hosting/deployment constraints")
    if not any("approval" in l.lower() or "stakeholder" in l.lower() for l in lines):
        missing.append("Decision-maker / stakeholder sign-off process")

    summary = (
        f"Extracted {len(final_goals)} goal(s) and {len(final_deliverables)} deliverable(s) from {filename}. "
        f"{len(missing)} item(s) flagged for clarification."
    )

    return ExtractedRequirements(
        client_goals=final_goals,
        deliverables=final_deliverables,
        timeline_signal=timeline_signal,
        budget_signal=budget_signal,
        technical_constraints=final_constraints,
        missing_details=missing,
        summary=summary,
        citations=citations[:5],
    )


_TIMELINE_GAP = re.compile(
    r"\b(?:timeline|launch|milestone|kick[- ]?off|go[- ]live|start\s+date|end\s+date|"
    r"deadline|target\s+dates?|delivery\s+dates?|schedule\s+dates?)\b",
    re.I,
)
_BUDGET_GAP = re.compile(r"\b(?:budget|pricing|price|cost|fees?|investment|quote|quotation)\b", re.I)
_UNSPECIFIED = {"", "not specified", "tbd", "tbc", "unknown", "n/a", "none"}


def _apply_signal_repairs(
    requirements: ExtractedRequirements, local: ExtractedRequirements
) -> ExtractedRequirements:
    """Backfill timeline/budget signals the model missed and clear stale gaps."""
    missing = list(requirements.missing_details)

    timeline = (requirements.timeline_signal or "").strip()
    if timeline.lower() in _UNSPECIFIED and local.timeline_signal != "Not specified":
        timeline = local.timeline_signal
    requirements.timeline_signal = timeline or "Not specified"
    if timeline.lower() not in _UNSPECIFIED:
        missing = [item for item in missing if not _TIMELINE_GAP.search(item)]

    budget = (requirements.budget_signal or "").strip()
    if budget.lower() in _UNSPECIFIED and local.budget_signal != "Not specified":
        budget = local.budget_signal
    requirements.budget_signal = budget or "Not specified"
    if budget.lower() not in _UNSPECIFIED:
        missing = [item for item in missing if not _BUDGET_GAP.search(item)]

    requirements.missing_details = missing
    return requirements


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
    "When something important is absent, put it in missing_details instead of guessing. "
    "Calendar dates, milestone dates, launch/start/end dates, phases, week-by-week plans, "
    "quarters and durations all count as timeline evidence — do not report the timeline as "
    "missing when any of them appear anywhere in the document."
)

_EXTRACTION_INSTRUCTIONS = """Extract structured client requirements from the document below.

Return a single JSON object with exactly these keys:
- client_goals: array of strings (what the client wants to achieve)
- deliverables: array of strings (concrete things to build)
- timeline_signal: string (verbatim timeline hint, or "Not specified"). Treat any calendar date,
  milestone date, launch/start/end date, phase, week plan, quarter or duration (e.g. "29 January 2027",
  "MILESTONE DATES: ...", "4-week rollout", "Q2 2027", "Week 1: discovery") as a valid timeline hint.
- budget_signal: string (verbatim budget hint, or "Not specified"). Any currency amount or pricing
  model statement counts (USD, EUR, GBP, UGX, KES, etc.).
- technical_constraints: array of strings (security, compliance, stack, integrations)
- missing_details: array of strings (info needed before a proposal can be finalised). Only flag the
  timeline as missing if the document has no dates, milestones, phases, quarters or durations at all.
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
        local = _local_extract_requirements(text, filename)
        requirements = ExtractedRequirements(**_json_from_text(response.text))
        requirements = _apply_signal_repairs(requirements, local)
        if not requirements.summary:
            requirements.summary = local.summary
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
