"""Deterministic offline LLM provider for unit tests and CI."""

from __future__ import annotations

import re
from typing import Any

from civic_rag.llm.base import parse_json_defensive

_CHUNK_HEADER_RE = re.compile(
    r"\[CHUNK id=(\d+) \| doc=([^|]+) \| section=([^|]+) \| page=(\d+) \| year=(\d+)\]\n(.*?)(?=\n\[CHUNK id=|\Z)",
    re.DOTALL,
)
_QUESTION_RE = re.compile(r"PREGUNTA DEL CIUDADANO:\s*(.+?)\n", re.DOTALL)


class DeterministicMockLLMProvider:
    """Predictable offline mock LLM implementing the JSON grounded generation contract.

    Can optionally be initialized with `fixed_raw_response` or `fixed_payload` to test
    edge cases such as malformed JSON, fabricated chunk IDs, or low-confidence answers.
    """

    def __init__(
        self,
        *,
        model: str = "deterministic-mock-llm",
        fixed_payload: dict[str, Any] | None = None,
        fixed_raw_response: str | None = None,
        healthy: bool = True,
    ) -> None:
        self._model = model
        self._fixed_payload = fixed_payload
        self._fixed_raw_response = fixed_raw_response
        self._healthy = healthy
        self.call_count = 0

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return self._model

    def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        self.call_count += 1
        if self._fixed_raw_response is not None:
            return parse_json_defensive(self._fixed_raw_response)
        if self._fixed_payload is not None:
            return dict(self._fixed_payload)

        chunks = _CHUNK_HEADER_RE.findall(user_prompt)
        q_match = _QUESTION_RE.search(user_prompt)
        question = q_match.group(1).strip().lower() if q_match else ""

        if not chunks:
            return {
                "answer": "No se ha encontrado información normativa en los documentos indexados.",
                "cited_chunk_ids": [],
                "abstained": True,
                "abstention_reason": "Sin fragmentos recuperados.",
                "confidence": 0.0,
            }

        # Pick chunks sharing meaningful words with the question
        q_tokens = {w for w in re.findall(r"[a-záéíóúñ0-9]{4,}", question)}
        selected: list[tuple[int, str, str, str, str]] = []
        for cid_str, doc, section, page, _year, body in chunks:
            body_lower = f"{doc} {section} {body}".lower()
            overlap = sum(1 for tok in q_tokens if tok in body_lower)
            if overlap >= 1:
                selected.append((int(cid_str), doc.strip(), section.strip(), page.strip(), body.strip()))

        if not selected:
            return {
                "answer": "La normativa municipal indexada no contiene información para responder a esta consulta.",
                "cited_chunk_ids": [],
                "abstained": True,
                "abstention_reason": "Los fragmentos recuperados no responden a la pregunta.",
                "confidence": 0.15,
            }

        top_selected = selected[:2]
        snippets = [
            f"Según [{doc}, {section}, pág. {page}]: {body.splitlines()[0][:180]}."
            for _cid, doc, section, page, body in top_selected
        ]
        return {
            "answer": " ".join(snippets),
            "cited_chunk_ids": [cid for cid, *_ in top_selected],
            "abstained": False,
            "abstention_reason": None,
            "confidence": 0.88,
        }

    def check_health(self) -> bool:
        return self._healthy
