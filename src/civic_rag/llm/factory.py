"""Factory helper to instantiate the configured LLM provider."""

from __future__ import annotations

from civic_rag.config import Settings
from civic_rag.llm.base import LLMProvider
from civic_rag.llm.mock import DeterministicMockLLMProvider
from civic_rag.llm.ollama import OllamaLLMProvider
from civic_rag.llm.openai_compat import OpenAICompatLLMProvider


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Create the LLM provider specified in server-side application settings."""
    if settings.llm_provider == "ollama":
        return OllamaLLMProvider(
            base_url=settings.ollama_base_url,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    if settings.llm_provider == "openai_compatible":
        return OpenAICompatLLMProvider(
            base_url=settings.llm_api_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    if settings.llm_provider == "mock":
        return DeterministicMockLLMProvider(model=settings.llm_model)
    raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")
