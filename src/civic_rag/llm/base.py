"""Base LLM provider protocol, error type, and defensive JSON response parser."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class LLMError(RuntimeError):
    """Raised when an LLM provider fails due to transport, auth, or API error."""


class LLMParseError(LLMError):
    """Raised when an LLM responds with unparseable or non-object JSON."""


class LLMProvider(Protocol):
    """Clean, framework-free protocol for structured JSON generation."""

    @property
    def provider_name(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]: ...

    def check_health(self) -> bool: ...


def parse_json_defensive(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object defensively from LLM text output.

    Handles optional `<think>...</think>` blocks, markdown ```json code fences,
    and leading/trailing commentary around the outermost JSON object.
    """
    if not raw_text or not raw_text.strip():
        raise LLMParseError("LLM returned an empty response.")

    cleaned = _THINK_BLOCK_RE.sub("", raw_text).strip()
    cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise LLMParseError(
                f"LLM response does not contain a valid JSON object: {cleaned[:200]!r}"
            ) from None
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMParseError(f"Failed to parse JSON object from LLM response: {exc}") from exc

    if not isinstance(parsed, dict):
        raise LLMParseError(f"Expected JSON object from LLM, got {type(parsed).__name__}.")
    return parsed
