"""Decoupled LLM provider abstractions and implementations."""

from civic_rag.llm.base import LLMError, LLMParseError, LLMProvider, parse_json_defensive
from civic_rag.llm.factory import create_llm_provider
from civic_rag.llm.mock import DeterministicMockLLMProvider
from civic_rag.llm.ollama import OllamaLLMProvider
from civic_rag.llm.openai_compat import OpenAICompatLLMProvider

__all__ = [
    "DeterministicMockLLMProvider",
    "LLMError",
    "LLMParseError",
    "LLMProvider",
    "OllamaLLMProvider",
    "OpenAICompatLLMProvider",
    "create_llm_provider",
    "parse_json_defensive",
]
