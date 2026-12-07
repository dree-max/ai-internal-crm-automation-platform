"""Provider-agnostic LLM client (OpenAI, Anthropic, or none).

Everything AI-related funnels through :func:`complete` so swapping or adding a
provider is a one-file change. Callers are expected to degrade gracefully when
the provider is unset or the call fails.
"""

from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.config import settings

Role = Literal["system", "user", "assistant"]


class LLMError(RuntimeError):
    """Any failure while talking to a model provider."""


class LLMNotConfigured(LLMError):
    """No provider/key is configured, so callers should use the local fallback."""


@dataclass(slots=True)
class LLMResponse:
    text: str
    model: str


def effective_provider() -> str:
    provider = (settings.ai_provider or "local").strip().lower()
    if provider == "openai" and settings.openai_api_key:
        return "openai"
    if provider == "anthropic" and settings.anthropic_api_key:
        return "anthropic"
    return "local"


def is_configured() -> bool:
    return effective_provider() != "local"


def _messages_to_prompt(messages: list[dict[str, str]]) -> tuple[str, str]:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    user = "\n\n".join(m["content"] for m in messages if m["role"] != "system")
    return system, user


def _openai_complete(
    messages: list[dict[str, str]], *, json_mode: bool, temperature: float, max_tokens: int
) -> LLMResponse:
    payload: dict[str, Any] = {
        "model": settings.openai_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json=payload,
            timeout=settings.llm_timeout_seconds,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMError(f"OpenAI request failed: {exc}") from exc

    if not isinstance(text, str) or not text.strip():
        raise LLMError("OpenAI returned an empty completion.")
    return LLMResponse(text=text.strip(), model=settings.openai_model)


def _anthropic_complete(
    messages: list[dict[str, str]], *, json_mode: bool, temperature: float, max_tokens: int
) -> LLMResponse:
    system, user = _messages_to_prompt(messages)
    if json_mode:
        system = f"{system}\n\nRespond with a single valid JSON object and nothing else.".strip()

    try:
        response = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.anthropic_api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": settings.anthropic_model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system or "You are a precise B2B solutions architect.",
                "messages": [{"role": "user", "content": user}],
            },
            timeout=settings.llm_timeout_seconds,
        )
        response.raise_for_status()
        blocks = response.json()["content"]
        text = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMError(f"Anthropic request failed: {exc}") from exc

    if not text.strip():
        raise LLMError("Anthropic returned an empty completion.")
    return LLMResponse(text=text.strip(), model=settings.anthropic_model)


def complete(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float = 0.2,
    max_tokens: int = 1800,
) -> LLMResponse:
    """Send a chat-style completion request to the configured provider."""
    provider = effective_provider()
    if provider == "openai":
        return _openai_complete(
            messages, json_mode=json_mode, temperature=temperature, max_tokens=max_tokens
        )
    if provider == "anthropic":
        return _anthropic_complete(
            messages, json_mode=json_mode, temperature=temperature, max_tokens=max_tokens
        )
    raise LLMNotConfigured("No AI provider configured; using the deterministic fallback.")
