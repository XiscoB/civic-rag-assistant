"""End-to-end grounded RAG service with evidence gate, citation verification, and escalation."""

from __future__ import annotations

import time
from typing import Literal

from civic_rag.generation.citations import validate_and_resolve_citations
from civic_rag.generation.escalation import build_escalation_draft
from civic_rag.generation.prompts import build_grounded_prompts
from civic_rag.llm.base import LLMParseError, LLMProvider
from civic_rag.models import ConversationTurn, QueryRequest, QueryResponse, RetrievalResult
from civic_rag.retrieval.hybrid import HybridRetriever
from civic_rag.retrieval.reranker import heuristic_rerank, llm_rerank

DEFAULT_ABSTENTION_ANSWER = (
    "No puedo responder a esta consulta con seguridad porque la normativa municipal vigente "
    "indexada en el asistente no contiene información verificable al respecto. "
    "He preparado un borrador de escalado para que un funcionario municipal pueda atenderla."
)


class GroundedRAGService:
    """Coordinates retrieval, optional reranking, evidence gating, grounded JSON generation,
    strict post-generation citation validation, and human-in-the-loop escalation."""

    def __init__(
        self,
        *,
        retriever: HybridRetriever,
        llm_provider: LLMProvider,
        min_evidence_rrf_score: float = 0.012,
        min_evidence_vector_score: float = 0.54,
        low_confidence_threshold: float = 0.55,
        default_reranker_mode: Literal["none", "heuristic", "llm"] = "none",
    ) -> None:
        self._retriever = retriever
        self._llm = llm_provider
        self._min_evidence_rrf = min_evidence_rrf_score
        self._min_evidence_vector = min_evidence_vector_score
        self._low_confidence = low_confidence_threshold
        self._default_reranker_mode = default_reranker_mode

    def query(self, request: QueryRequest) -> QueryResponse:
        """Execute the full grounded RAG pipeline for a citizen question."""
        start = time.perf_counter()

        rerank_mode = self._resolve_rerank_mode(request.rerank)
        fetch_k = max(request.top_k * 2, 8) if rerank_mode != "none" else request.top_k
        retrieval_query = self._build_retrieval_query(
            request.question,
            request.conversation_history,
        )

        retrieved = self._retriever.retrieve(
            retrieval_query,
            top_k=fetch_k,
            only_active=request.only_active,
            mode=request.mode,
        )

        reranked = False
        if rerank_mode == "heuristic" and retrieved:
            retrieved = heuristic_rerank(retrieval_query, retrieved, top_k=request.top_k)
            reranked = True
        elif rerank_mode == "llm" and retrieved:
            retrieved = llm_rerank(
                retrieval_query,
                retrieved,
                llm_provider=self._llm,
                top_k=request.top_k,
            )
            reranked = True
        else:
            retrieved = retrieved[: request.top_k]

        # Pre-generation evidence gate
        gate_reason = self._check_evidence_gate(retrieved, mode=request.mode)
        if gate_reason is not None:
            return self._abstain_response(
                request=request,
                retrieved=retrieved,
                reason=gate_reason,
                confidence=0.1,
                reranked=reranked,
                started_at=start,
            )

        # Grounded structured JSON generation
        system_prompt, user_prompt = build_grounded_prompts(
            request.question,
            retrieved,
            conversation_history=request.conversation_history,
        )
        try:
            raw_payload = self._llm.generate_json(system_prompt, user_prompt)
        except LLMParseError as exc:
            return self._abstain_response(
                request=request,
                retrieved=retrieved,
                reason=f"Salida no estructurada del generador rechazada por validación: {exc}",
                confidence=0.0,
                reranked=reranked,
                started_at=start,
            )

        abstained = bool(raw_payload.get("abstained", False))
        raw_answer = str(raw_payload.get("answer") or "").strip()
        raw_reason = raw_payload.get("abstention_reason")
        confidence = self._coerce_confidence(raw_payload.get("confidence"))

        if abstained:
            reason = (
                str(raw_reason).strip()
                if raw_reason
                else "La normativa municipal indexada no cubre la consulta solicitada."
            )
            return self._abstain_response(
                request=request,
                retrieved=retrieved,
                reason=reason,
                confidence=min(confidence, 0.35),
                reranked=reranked,
                started_at=start,
                answer_override=raw_answer or DEFAULT_ABSTENTION_ANSWER,
            )

        # Strict post-generation citation validation
        valid_citations, invalid_ids = validate_and_resolve_citations(
            raw_payload.get("cited_chunk_ids"),
            retrieved,
        )
        if invalid_ids:
            return self._abstain_response(
                request=request,
                retrieved=retrieved,
                reason=(
                    "Validación post-generación rechazada: el modelo citó fragmentos inexistentes "
                    f"o fuera del contexto recuperado ({invalid_ids})."
                ),
                confidence=0.0,
                reranked=reranked,
                started_at=start,
            )

        if not valid_citations or not raw_answer:
            return self._abstain_response(
                request=request,
                retrieved=retrieved,
                reason=(
                    "Validación post-generación rechazada: la respuesta carecía de citas "
                    "verificables vinculadas a los fragmentos recuperados."
                ),
                confidence=0.0,
                reranked=reranked,
                started_at=start,
            )

        # Ensure traceable citation labels appear in the response text
        answer = raw_answer
        if "[" not in answer:
            labels = ", ".join(c.label for c in valid_citations)
            answer = f"{answer}\n\nFuentes: {labels}"

        escalation = None
        if confidence < self._low_confidence:
            escalation = build_escalation_draft(
                question=request.question,
                reason=(
                    f"Confianza moderada/baja ({confidence:.2f} < {self._low_confidence:.2f}); "
                    "se recomienda verificación por un funcionario municipal."
                ),
                retrieved_chunks=retrieved,
                priority="normal",
            )

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return QueryResponse(
            question=request.question,
            answer=answer,
            citations=valid_citations,
            retrieved_chunks=retrieved,
            grounded=True,
            abstained=False,
            confidence=confidence,
            abstention_reason=None,
            escalation_draft=escalation,
            retrieval_mode=request.mode,
            reranked=reranked,
            latency_ms=latency_ms,
        )

    def _resolve_rerank_mode(self, override: bool | None) -> Literal["none", "heuristic", "llm"]:
        if override is False:
            return "none"
        if override is True:
            return "heuristic" if self._default_reranker_mode == "none" else self._default_reranker_mode
        return self._default_reranker_mode

    def _check_evidence_gate(
        self,
        chunks: list[RetrievalResult],
        *,
        mode: str,
    ) -> str | None:
        if not chunks:
            return "No se recuperaron fragmentos relevantes en la normativa municipal vigente."

        max_rrf = max(c.rrf_score for c in chunks)
        if max_rrf < self._min_evidence_rrf:
            return (
                f"Evidencia insuficiente: puntuación RRF máxima ({max_rrf:.4f}) inferior al "
                f"umbral configurado ({self._min_evidence_rrf:.4f})."
            )

        if mode in ("hybrid", "vector"):
            vector_scores = [c.vector_score for c in chunks if c.vector_score is not None]
            if vector_scores and max(vector_scores) < self._min_evidence_vector:
                return (
                    f"Evidencia semántica insuficiente: similitud máxima ({max(vector_scores):.3f}) "
                    f"inferior al umbral mínimo ({self._min_evidence_vector:.3f})."
                )
        return None

    def _abstain_response(
        self,
        *,
        request: QueryRequest,
        retrieved: list[RetrievalResult],
        reason: str,
        confidence: float,
        reranked: bool,
        started_at: float,
        answer_override: str | None = None,
    ) -> QueryResponse:
        escalation = build_escalation_draft(
            question=request.question,
            reason=reason,
            retrieved_chunks=retrieved,
            priority="high",
        )
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
        return QueryResponse(
            question=request.question,
            answer=answer_override or DEFAULT_ABSTENTION_ANSWER,
            citations=[],
            retrieved_chunks=retrieved,
            grounded=False,
            abstained=True,
            confidence=confidence,
            abstention_reason=reason,
            escalation_draft=escalation,
            retrieval_mode=request.mode,
            reranked=reranked,
            latency_ms=latency_ms,
        )

    @staticmethod
    def _build_retrieval_query(
        question: str,
        history: list[ConversationTurn],
    ) -> str:
        """Enrich short or anaphoric follow-up questions with recent user topic context."""
        cleaned = question.strip()
        if not history:
            return cleaned

        lowered = cleaned.lower()
        follow_up_cues = (
            "entonces",
            "y en ",
            "y si ",
            "y para ",
            "y los ",
            "y las ",
            "y el ",
            "y la ",
            "también",
            "tambien",
            "eso",
            "esa ",
            "ese ",
            "cuánto vale",
            "cuanto vale",
            "que vale",
            "qué vale",
            "cuánto cuesta",
            "cuanto cuesta",
        )
        is_short_followup = len(cleaned) <= 75 and (
            any(cue in lowered for cue in follow_up_cues) or len(cleaned.split()) <= 8
        )
        if not is_short_followup:
            return cleaned

        recent_user_turns = [t.content.strip() for t in history if t.role == "user"][-2:]
        if not recent_user_turns:
            return cleaned
        return f"{cleaned} ({' | '.join(recent_user_turns)})"

    @staticmethod
    def _coerce_confidence(raw: object) -> float:
        try:
            val = float(raw) if raw is not None else 0.75
        except (TypeError, ValueError):
            val = 0.5
        return round(max(0.0, min(1.0, val)), 4)
