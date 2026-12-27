from pathlib import Path

import pytest

import app.services.llm as llm_module
from app.config import settings
from app.services import doc_parser
from app.services.ai import (
    _json_from_text,
    _local_extract_requirements,
    draft_proposal,
    extract_document_requirements,
)
from app.services.doc_parser import DocumentParseError, extract_text_from_file
from app.services.integrations import create_calendar_event, send_email_notification
from app.services.llm import LLMError, LLMResponse

SAMPLE_TEXT = """Goal: Automate our manual client intake process.
Deliverable: Build a Kanban CRM board with Gmail integration.
Timeline: 6 weeks target launch.
Budget: $20,000 approved.
Security: SSO and GDPR compliance required.
"""


def test_local_extractor_pulls_structured_signals():
    result = _local_extract_requirements(SAMPLE_TEXT, "rfp.txt")
    assert any("Automate" in goal for goal in result.client_goals)
    assert any("Kanban" in item for item in result.deliverables)
    assert not any("Goal:" in item for item in result.deliverables)
    assert "6 weeks" in result.timeline_signal
    assert "20,000" in result.budget_signal
    assert any("SSO" in item for item in result.technical_constraints)
    assert result.missing_details  # stakeholder sign-off absent
    assert result.citations and result.citations[0].startswith("rfp.txt line")
    assert "Extracted" in result.summary


def test_local_extractor_handles_empty_and_unstructured_text():
    empty = _local_extract_requirements("", "empty.txt")
    assert empty.missing_details
    assert empty.timeline_signal == "Not specified"

    single_line = _local_extract_requirements("Hello there.", "note.txt")
    assert single_line.client_goals == ["Hello there."]


def test_local_extractor_recognizes_wrapped_calendar_milestones():
    text = """MOONLIGHTAI SOLUTIONS
AI-Powered CRM & Workflow Automation
PRICING MODEL: Fixed fee, milestone-based payments (illustrative).
ESTIMATED BUDGET RANGE: UGX 4,000,000 to UGX 6,000,000 (illustrative).
MILESTONE DATES: 8 January 2027 discovery sign-off; 15 January 2027 CRM
configuration; 22 January 2027 automation testing; 29 January 2027 launch and
handover.
PROJECT START DATE: 4 January 2027 (illustrative).
TARGET LAUNCH DATE: 29 January 2027 (illustrative).
"""
    result = _local_extract_requirements(text, "proposal.pdf")
    assert "8 January 2027" in result.timeline_signal
    assert "29 January 2027" in result.timeline_signal
    assert "launch and handover" in result.timeline_signal
    assert "Target launch timeline or milestone dates" not in result.missing_details
    assert "UGX 4,000,000" in result.budget_signal
    assert not any("MILESTONE DATES" in item for item in result.deliverables)


@pytest.mark.parametrize(
    "text",
    [
        "Rollout: go-live 29/01/2027.",
        "The implementation is planned for 15 March 2027.",
        "Phase 1: discovery\nPhase 2: build",
        "We expect to launch within 3 months.",
        "Target: end of Q3 2027.",
        "Kickoff by end of March.",
        "Week 1: Discovery, Week 2: Configuration",
        "The migration will happen next quarter.",
        "Budget: EUR 12,000 approved.",
        "Estimated cost: UGX 4,000,000 to UGX 6,000,000.",
    ],
)
def test_local_extractor_detects_broader_timeline_and_budget_formats(text):
    result = _local_extract_requirements(text, "brief.txt")
    assert result.timeline_signal != "Not specified" or "UGX" in text or "EUR" in text
    assert result.budget_signal != "Not specified" or ("UGX" not in text and "EUR" not in text)
    if result.timeline_signal != "Not specified":
        assert "Target launch timeline or milestone dates" not in result.missing_details
    if result.budget_signal != "Not specified":
        assert "Estimated budget range or pricing model preference" not in result.missing_details


def test_local_extractor_ignores_document_date_as_timeline():
    result = _local_extract_requirements(
        "Proposal date 27 December 2026\nScope: build a CRM dashboard.", "quote.txt"
    )
    assert result.timeline_signal == "Not specified"
    assert "Target launch timeline or milestone dates" in result.missing_details


def test_llm_extraction_is_repaired_with_local_signals(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "key")
    monkeypatch.setattr(
        llm_module,
        "complete",
        lambda *a, **k: LLMResponse(
            text=(
                '{"client_goals": ["Automate intake"], "deliverables": ["Kanban CRM"], '
                '"timeline_signal": "Not specified", "budget_signal": "Not specified", '
                '"missing_details": ["Target launch timeline or milestone dates", '
                '"Estimated budget range or pricing model preference", "Decision-maker sign-off"], '
                '"summary": "Done"}'
            ),
            model="gpt-test",
        ),
    )
    result = extract_document_requirements(SAMPLE_TEXT, "rfp.txt")
    assert result.ai_generated is True
    assert "6 weeks" in result.requirements.timeline_signal
    assert "20,000" in result.requirements.budget_signal
    assert result.requirements.missing_details == ["Decision-maker sign-off"]


def test_json_parser_handles_fences_and_noise():
    assert _json_from_text('```json\n{"a": 1}\n```') == {"a": 1}
    assert _json_from_text('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(ValueError):
        _json_from_text("no json here")
    with pytest.raises(ValueError):
        _json_from_text("[1, 2, 3]")


def test_provider_routing_respects_keys(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "")
    assert llm_module.effective_provider() == "local"
    assert llm_module.is_configured() is False

    monkeypatch.setattr(settings, "openai_api_key", "key")
    assert llm_module.effective_provider() == "openai"
    assert llm_module.is_configured() is True

    monkeypatch.setattr(settings, "ai_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "key")
    assert llm_module.effective_provider() == "anthropic"

    monkeypatch.setattr(settings, "ai_provider", "unknown-provider")
    assert llm_module.effective_provider() == "local"


def test_complete_raises_when_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "local")
    with pytest.raises(LLMError):
        llm_module.complete([{"role": "user", "content": "hi"}])


def test_extraction_uses_llm_and_coerces_loose_lists(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "key")
    monkeypatch.setattr(
        llm_module,
        "complete",
        lambda *a, **k: LLMResponse(
            text='{"client_goals": "Automate intake", "deliverables": [], "summary": "Done", "missing_details": {}}',
            model="gpt-test",
        ),
    )

    result = extract_document_requirements(SAMPLE_TEXT, "rfp.txt")
    assert result.ai_generated is True
    assert result.model_name == "gpt-test"
    assert result.requirements.client_goals == ["Automate intake"]
    assert result.requirements.missing_details == []


def test_extraction_falls_back_on_provider_error(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "key")

    def boom(*_args, **_kwargs):
        raise LLMError("timeout")

    monkeypatch.setattr(llm_module, "complete", boom)
    result = extract_document_requirements(SAMPLE_TEXT, "rfp.txt")
    assert result.ai_generated is False
    assert result.model_name == "deterministic-extractor"
    assert "timeout" in result.error
    assert result.requirements.client_goals


def test_local_proposal_contains_all_sections():
    draft = draft_proposal(
        company_name="Acme",
        contact_name="Jane",
        estimated_value=12345.67,
        notes="internal note",
        extracted_docs=[
            {
                "client_goals": ["Automate intake"],
                "deliverables": ["Kanban CRM"],
                "technical_constraints": ["SSO"],
                "missing_details": ["Timeline"],
                "timeline_signal": "6 weeks",
            }
        ],
    )
    assert draft.ai_generated is False
    assert draft.model_name == "deterministic-template"
    markdown = draft.markdown
    assert "# Proposal: Acme" in markdown
    assert "Automate intake" in markdown
    assert "Kanban CRM" in markdown
    assert "$12,345.67" in markdown
    assert "6 weeks" in markdown
    assert "SSO" in markdown
    assert "Timeline" in markdown
    assert "internal note" in markdown
    assert markdown.count("##") >= 5


# ------------------------------------------------------------------ doc parser
def test_text_extraction(tmp_path: Path):
    path = tmp_path / "doc.txt"
    path.write_text("hello", encoding="utf-8")
    text, pages = extract_text_from_file(path)
    assert text == "hello"
    assert pages == 1


def test_missing_and_unsupported_files(tmp_path: Path):
    with pytest.raises(DocumentParseError):
        extract_text_from_file(tmp_path / "nope.txt")

    unsupported = tmp_path / "doc.docx"
    unsupported.write_bytes(b"binary")
    with pytest.raises(DocumentParseError):
        extract_text_from_file(unsupported)


class _FakePage:
    def __init__(self, text: str) -> None:
        self._text = text

    def extract_text(self) -> str:
        return self._text


class _FakeReader:
    def __init__(self, pages: list[str]) -> None:
        self.pages = [_FakePage(text) for text in pages]


def test_pdf_page_limit(tmp_path: Path, monkeypatch):
    path = tmp_path / "big.pdf"
    path.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(doc_parser, "PdfReader", lambda _path: _FakeReader(["a", "b", "c"]))
    monkeypatch.setattr(settings, "max_pdf_pages", 2)

    with pytest.raises(DocumentParseError, match="page processing limit"):
        extract_text_from_file(path)


def test_scanned_pdf_without_text_is_rejected(tmp_path: Path, monkeypatch):
    path = tmp_path / "scan.pdf"
    path.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(doc_parser, "PdfReader", lambda _path: _FakeReader(["", "  "]))

    with pytest.raises(DocumentParseError, match="scanned image"):
        extract_text_from_file(path)


def test_pdf_text_includes_page_markers(tmp_path: Path, monkeypatch):
    path = tmp_path / "ok.pdf"
    path.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(doc_parser, "PdfReader", lambda _path: _FakeReader(["first", "second"]))

    text, pages = extract_text_from_file(path)
    assert pages == 2
    assert "[Page 1]" in text and "[Page 2]" in text


# ------------------------------------------------------------------ integrations
def test_integrations_simulate_when_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "email_webhook_url", "")
    monkeypatch.setattr(settings, "calendar_webhook_url", "")

    email = send_email_notification("a@example.com", "Subject", "Body")
    assert email["delivered"] is True
    assert email["mode"] == "simulated"
    assert email["body"] == "Body"

    event = create_calendar_event("Kickoff", "a@example.com", "2026-01-01T10:00:00+00:00")
    assert event["scheduled"] is True
    assert event["mode"] == "simulated"


def test_email_webhook_failure_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "email_webhook_url", "https://mail.example/hook")

    import app.services.integrations as integrations

    class BrokenResponse:
        is_success = False
        status_code = 500
        text = "provider down"

    monkeypatch.setattr(integrations.httpx, "post", lambda *a, **k: BrokenResponse())

    result = send_email_notification("a@example.com", "Subject", "Body")
    assert result["delivered"] is False
    assert "provider down" in result["error"]


def test_security_hash_and_verify():
    from app.security import hash_password, verify_password

    stored = hash_password("correct horse battery")
    assert stored.startswith("pbkdf2_sha256$")
    assert verify_password("correct horse battery", stored) is True
    assert verify_password("wrong", stored) is False
    assert verify_password("anything", "garbage") is False


# ------------------------------------------------------------------ llm providers
class _FakeHttpResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.is_success = 200 <= status_code < 300
        self.text = "error body"

    def raise_for_status(self):
        if not self.is_success:
            import httpx

            raise httpx.HTTPStatusError("bad status", request=None, response=None)

    def json(self):
        return self._payload


def test_openai_completion_success(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "key")
    monkeypatch.setattr(settings, "openai_model", "gpt-4o-mini")

    import app.services.llm as llm_module

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        return _FakeHttpResponse({"choices": [{"message": {"content": " hello "}}]})

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)

    response = llm_module.complete(
        [{"role": "user", "content": "hi"}], json_mode=True, temperature=0.1, max_tokens=50
    )
    assert response.text == "hello"
    assert response.model == "gpt-4o-mini"
    assert captured["url"].endswith("/chat/completions")
    assert captured["json"]["response_format"] == {"type": "json_object"}
    assert captured["json"]["max_tokens"] == 50


def test_anthropic_completion_success(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "key")
    monkeypatch.setattr(settings, "anthropic_model", "claude-test")

    import app.services.llm as llm_module

    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _FakeHttpResponse(
            {"content": [{"type": "text", "text": "part one"}, {"type": "text", "text": " part two"}]}
        )

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)

    response = llm_module.complete(
        [{"role": "system", "content": "be nice"}, {"role": "user", "content": "hi"}]
    )
    assert response.text == "part one part two"
    assert captured["url"].endswith("/v1/messages")
    assert captured["headers"]["x-api-key"] == "key"
    assert captured["json"]["system"] == "be nice"
    assert captured["json"]["messages"] == [{"role": "user", "content": "hi"}]


def test_openai_http_error_raises_llm_error(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "key")

    import app.services.llm as llm_module

    monkeypatch.setattr(
        llm_module.httpx, "post", lambda *a, **k: _FakeHttpResponse({}, status_code=500)
    )
    with pytest.raises(LLMError):
        llm_module.complete([{"role": "user", "content": "hi"}])


def test_empty_completion_raises(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "key")

    import app.services.llm as llm_module

    monkeypatch.setattr(
        llm_module.httpx,
        "post",
        lambda *a, **k: _FakeHttpResponse({"choices": [{"message": {"content": "   "}}]}),
    )
    with pytest.raises(LLMError):
        llm_module.complete([{"role": "user", "content": "hi"}])


def test_email_webhook_success(monkeypatch):
    monkeypatch.setattr(settings, "email_webhook_url", "https://mail.example/hook")

    import app.services.integrations as integrations

    monkeypatch.setattr(integrations.httpx, "post", lambda *a, **k: _FakeHttpResponse({}))

    result = send_email_notification("a@example.com", "Subject", "Body")
    assert result["delivered"] is True
    assert result["mode"] == "webhook"


def test_calendar_webhook_success_and_failure(monkeypatch):
    monkeypatch.setattr(settings, "calendar_webhook_url", "https://cal.example/hook")

    import app.services.integrations as integrations

    monkeypatch.setattr(integrations.httpx, "post", lambda *a, **k: _FakeHttpResponse({}))
    ok = create_calendar_event("Kickoff", "a@example.com", "2026-01-01T10:00:00+00:00")
    assert ok["scheduled"] is True and ok["mode"] == "webhook"

    def boom(*_a, **_k):
        raise RuntimeError("calendar down")

    monkeypatch.setattr(integrations.httpx, "post", boom)
    failed = create_calendar_event("Kickoff", "a@example.com", "2026-01-01T10:00:00+00:00")
    assert failed["scheduled"] is False
    assert "calendar down" in failed["error"]


def test_email_webhook_exception_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "email_webhook_url", "https://mail.example/hook")

    import app.services.integrations as integrations

    def boom(*_a, **_k):
        raise RuntimeError("network down")

    monkeypatch.setattr(integrations.httpx, "post", boom)
    result = send_email_notification("a@example.com", "Subject", "Body")
    assert result["delivered"] is False
    assert "network down" in result["error"]
