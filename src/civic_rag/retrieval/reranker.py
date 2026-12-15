"""Optional, dependency-free lightweight reranker (heuristic or LLM-assisted)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from civic_rag.llm.base import LLMError, LLMProvider
from civic_rag.models import RetrievalResult

_SPANISH_STOPWORDS = frozenset(
    {
        "el",
        "la",
        "los",
        "las",
        "un",
        "una",
        "unos",
        "unas",
        "de",
        "del",
        "al",
        "a",
        "en",
        "por",
        "para",
        "con",
        "sin",
        "sobre",
        "que",
        "cual",
        "cuales",
        "como",
        "cuando",
        "donde",
        "cuanto",
        "cuanta",
        "cuantos",
        "es",
        "son",
        "se",
        "si",
        "no",
        "o",
        "y",
        "e",
        "u",
        "mi",
        "su",
        "sus",
        "me",
        "te",
        "lo",
        "le",
        "les",
        "hay",
        "puedo",
        "puede",
        "quiero",
        "necesito",
        "tengo",
        "esta",
        "este",
        "estos",
        "estas",
        "mas",
        "muy",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _content_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in _TOKEN_RE.findall(_normalize(text))
        if len(tok) >= 3 and tok not in _SPANISH_STOPWORDS
    }


def heuristic_rerank(
    query: str,
    candidates: Sequence[RetrievalResult],
    *,
    top_k: int | None = None,
) -> list[RetrievalResult]:
    """Deterministic zero-dependency reranker combining RRF, lexical coverage, and section match."""
    if not candidates:
        return []

    q_tokens = _content_tokens(query)
    q_numbers = {tok for tok in _TOKEN_RE.findall(_normalize(query)) if tok.isdigit()}
    max_rrf = max((c.rrf_score for c in candidates), default=1.0) or 1.0

    scored: list[RetrievalResult] = []
    for item in candidates:
        rrf_norm = item.rrf_score / max_rrf
        vec_norm = max(0.0, min(1.0, item.vector_score)) if item.vector_score is not None else rrf_norm

        section_tokens = _content_tokens(f"{item.title} {item.section}")
        body_tokens = _content_tokens(item.content)
        all_tokens = section_tokens | body_tokens

        if q_tokens:
            body_cov = len(q_tokens & all_tokens) / len(q_tokens)
            section_cov = len(q_tokens & section_tokens) / len(q_tokens)
        else:
            body_cov = 0.0
            section_cov = 0.0

        num_bonus = 0.0
        if q_numbers:
            matched_nums = sum(1 for n in q_numbers if n in _normalize(item.content))
            num_bonus = 0.08 * (matched_nums / len(q_numbers))

        score = (
            0.40 * rrf_norm
            + 0.25 * vec_norm
            + 0.22 * body_cov
            + 0.13 * section_cov
            + num_bonus
        )
        clamped = round(max(0.0, min(1.0, score)), 6)
        scored.append(item.model_copy(update={"rerank_score": clamped}))

    scored.sort(key=lambda r: (-(r.rerank_score or 0.0), -r.rrf_score, r.chunk_id))
    return scored[:top_k] if top_k is not None else scored


def llm_rerank(
    query: str,
    candidates: Sequence[RetrievalResult],
    *,
    llm_provider: LLMProvider,
    top_k: int | None = None,
) -> list[RetrievalResult]:
    """Optional LLM-assisted reranker scoring each candidate's direct relevance to the query."""
    if not candidates:
        return []

    system_prompt = (
        "Eres un evaluador de relevancia documental municipal. "
        "Asigna a cada fragmento una puntuación numérica entre 0.0 y 1.0 según su utilidad directa "
        "para responder la pregunta. Devuelve EXCLUSIVAMENTE JSON con formato: "
        '{"scores": {"<chunk_id>": 0.0}}.'
    )
    blocks = [
        f"[ID={c.chunk_id}] {c.title} | {c.section} (pág. {c.page}): {c.content[:450]}"
        for c in candidates
    ]
    user_prompt = f"PREGUNTA: {query}\n\nFRAGMENTOS:\n" + "\n\n".join(blocks)

    try:
        payload = llm_provider.generate_json(system_prompt, user_prompt)
        raw_scores = payload.get("scores", {})
        if not isinstance(raw_scores, dict):
            return heuristic_rerank(query, candidates, top_k=top_k)
    except LLMError:
        return heuristic_rerank(query, candidates, top_k=top_k)

    scored: list[RetrievalResult] = []
    for item in candidates:
        raw_val = raw_scores.get(str(item.chunk_id))
        try:
            val = max(0.0, min(1.0, float(raw_val))) if raw_val is not None else 0.0
        except (TypeError, ValueError):
            val = 0.0
        scored.append(item.model_copy(update={"rerank_score": round(val, 6)}))

    scored.sort(key=lambda r: (-(r.rerank_score or 0.0), -r.rrf_score, r.chunk_id))
    return scored[:top_k] if top_k is not None else scored
