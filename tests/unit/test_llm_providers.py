"""Unit tests for LLM providers, defensive JSON parsing, and adaptive HTTP 400 fallback."""

from __future__ import annotations

import json

import httpx
import pytest

from civic_rag.llm import (
    LLMError,
    LLMParseError,
    OllamaLLMProvider,
    OpenAICompatLLMProvider,
    parse_json_defensive,
)


def test_parse_json_defensive_handles_fences_think_blocks_and_prose() -> None:
    raw = (
        "<think>Razonando sobre la ordenanza...</think>\n"
        "```json\n"
        '{"answer": "Zona A cuesta 45,00 euros.", "cited_chunk_ids": [1], "abstained": false}\n'
        "```"
    )
    parsed = parse_json_defensive(raw)
    assert parsed["abstained"] is False
    assert parsed["cited_chunk_ids"] == [1]

    wrapped = 'Aquí tienes la respuesta: {"ok": true} Gracias.'
    assert parse_json_defensive(wrapped) == {"ok": True}

    with pytest.raises(LLMParseError):
        parse_json_defensive("Texto sin ningún JSON válido.")


def test_ollama_llm_provider_chat_and_health() -> None:
    sent_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b-instruct"}]})
        body = json.loads(request.content)
        sent_payloads.append(body)
        return httpx.Response(
            200,
            json={"message": {"content": '{"answer": "ok", "abstained": false, "cited_chunk_ids": [1]}'}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OllamaLLMProvider(
        base_url="http://ollama.test:11434",
        model="qwen2.5:7b-instruct",
        temperature=0.0,
        client=client,
    )
    assert provider.check_health() is True
    result = provider.generate_json("sys", "user")
    assert result["answer"] == "ok"
    assert sent_payloads[0]["format"] == "json"
    assert sent_payloads[0]["options"]["temperature"] == 0.0  # type: ignore[index]


def test_openai_compat_omits_rejected_temperature_and_remembers_it() -> None:
    seen_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen_payloads.append(body)
        if "temperature" in body:
            return httpx.Response(
                400,
                json={"error": {"message": "invalid temperature: only default is allowed"}},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"answer": "ok", "abstained": false}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatLLMProvider(
        base_url="https://api.example.test/v1",
        api_key="sk-test",
        model="reasoning-model-v1",
        temperature=0.0,
        max_retries=2,
        backoff_base_seconds=0.0,
        client=client,
    )

    first = provider.generate_json("sys", "q1")
    assert first["answer"] == "ok"
    assert "temperature" in provider.omitted_params
    assert len(seen_payloads) == 2
    assert "temperature" in seen_payloads[0]
    assert "temperature" not in seen_payloads[1]

    # Second call must NOT send temperature at all (only 1 HTTP request)
    second = provider.generate_json("sys", "q2")
    assert second["answer"] == "ok"
    assert len(seen_payloads) == 3
    assert "temperature" not in seen_payloads[2]


def test_openai_compat_retries_429_and_validates_credentials() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, json={"error": "rate_limit"})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatLLMProvider(
        base_url="https://api.example.test/v1",
        api_key="sk-test",
        model="gpt-test",
        temperature=None,
        max_retries=2,
        backoff_base_seconds=0.0,
        client=client,
    )
    assert provider.generate_json("sys", "user") == {"ok": True}
    assert attempts == 2

    with pytest.raises(ValueError):
        OpenAICompatLLMProvider(base_url="", api_key="key", model="m")
    with pytest.raises(ValueError):
        OpenAICompatLLMProvider(base_url="https://api.example.test/v1", api_key="", model="m")


def test_ollama_network_error_raises_llm_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OllamaLLMProvider(base_url="http://ollama.test:11434", client=client)
    with pytest.raises(LLMError):
        provider.generate_json("sys", "user")


def test_openai_compat_fails_fast_on_read_timeout() -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timed out")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatLLMProvider(
        base_url="https://api.example.test/v1",
        api_key="sk-test",
        model="slow-model",
        max_retries=3,
        backoff_base_seconds=0.0,
        client=client,
    )
    with pytest.raises(LLMError, match="timed out"):
        provider.generate_json("sys", "user")
    assert attempts == 1
