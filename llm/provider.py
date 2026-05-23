from __future__ import annotations

from typing import Any

import litellm
import structlog

from config.settings import LLMProvider, settings

logger = structlog.get_logger(__name__)

# Map internal provider enum → LiteLLM model string
_PROVIDER_MODEL_MAP: dict[LLMProvider, str] = {
    LLMProvider.GEMINI: "gemini/gemini-1.5-pro",
    LLMProvider.CLAUDE: "anthropic/claude-3-5-sonnet-20241022",
    LLMProvider.GITHUB_MODELS: "openai/gpt-4o",  # GitHub Models uses OpenAI-compatible API
}


def _configure_provider() -> None:
    """Inject API keys into LiteLLM based on active provider."""
    provider = settings.llm_provider

    if provider == LLMProvider.GEMINI:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not set in environment.")
        litellm.api_key = settings.gemini_api_key

    elif provider == LLMProvider.CLAUDE:
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set in environment.")
        litellm.api_key = settings.anthropic_api_key

    elif provider == LLMProvider.GITHUB_MODELS:
        if not settings.github_token:
            raise RuntimeError("GITHUB_TOKEN is not set in environment.")
        litellm.api_key = settings.github_token
        litellm.api_base = "https://models.inference.ai.azure.com"


def get_model_string() -> str:
    """Return the LiteLLM model string for the active provider."""
    # Allow per-run override via settings.llm_model
    if settings.llm_model:
        return settings.llm_model
    return _PROVIDER_MODEL_MAP.get(settings.llm_provider, "gemini/gemini-1.5-pro")


async def complete(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
    **kwargs: Any,
) -> str:
    """
    Send a completion request to the active LLM provider via LiteLLM.

    All LLM calls in TradingDesk must go through this function.
    Never instantiate provider clients (google.generativeai, anthropic, openai) directly.
    """
    _configure_provider()
    model = get_model_string()

    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    logger.debug("llm.request", model=model, provider=settings.llm_provider.value)

    response = await litellm.acompletion(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        **kwargs,
    )

    content: str = response.choices[0].message.content or ""
    logger.debug("llm.response", tokens_used=response.usage.total_tokens if response.usage else None)
    return content


async def complete_json(
    prompt: str,
    system: str | None = None,
    temperature: float = 0.1,
    max_tokens: int = 4096,
    **kwargs: Any,
) -> str:
    """
    Request a JSON-mode completion. Appends a JSON instruction to the prompt.
    The caller is responsible for parsing the returned string.
    """
    json_system = (system or "") + "\nAlways respond with valid JSON only. No markdown fences."
    return await complete(
        prompt=prompt,
        system=json_system.strip(),
        temperature=temperature,
        max_tokens=max_tokens,
        **kwargs,
    )
