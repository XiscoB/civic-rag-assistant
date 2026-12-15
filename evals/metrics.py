"""Pure-Python RAG retrieval and grounded-generation evaluation metrics."""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from civic_rag.models import QueryResponse, RetrievalResult

EvalCategory = Literal["direct", "multi_doc", "temporal_validity", "abstention"]


class ExpectedTarget(BaseModel):
    doc_family: str
    section_contains: str


class EvalCase(BaseModel):
    id: str
    category: EvalCategory
    question: str
    should_abstain: bool
    expected_targets: list[ExpectedTarget] = Field(default_factory=list)
    required_terms: list[str] = Field(default_factory=list)
    forbidden_terms: list[str] = Field(default_factory=list)


class RetrievalStrategyMetrics(BaseModel):
    strategy: str
    cases_evaluated: int
    top_k: int
    recall_at_k: float
    mrr: float
    active_only_purity: float


class GenerationEvalMetrics(BaseModel):
    cases_total: int
    answerable_cases: int
    abstention_cases: int
    valid_citation_rate: float
    temporal_validity_accuracy: float
    answer_factuality_rate: float
    abstention_accuracy: float
    false_abstention_rate: float
    avg_latency_ms: float


def normalize_for_match(text: str) -> str:
    """Lowercase and strip Spanish diacritics for robust substring evaluation."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def load_golden_dataset(path: Path | str = "evals/golden_dataset.json") -> list[EvalCase]:
    """Load and validate the golden evaluation dataset."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [EvalCase(**item) for item in raw]


def chunk_matches_target(chunk: RetrievalResult, target: ExpectedTarget) -> bool:
    """Return True if a retrieved active chunk matches the expected family and section."""
    if not chunk.vigente:
        return False
    if chunk.doc_family != target.doc_family:
        return False
    return normalize_for_match(target.section_contains) in normalize_for_match(chunk.section)


def compute_case_recall_and_rr(
    case: EvalCase,
    retrieved: Sequence[RetrievalResult],
    *,
    top_k: int = 5,
) -> tuple[float, float]:
    """Compute `(recall@k, reciprocal_rank)` for one answerable evaluation case."""
    if not case.expected_targets:
        return 1.0, 1.0

    window = list(retrieved[:top_k])
    matched_targets = 0
    for target in case.expected_targets:
        if any(chunk_matches_target(chunk, target) for chunk in window):
            matched_targets += 1
    recall = matched_targets / len(case.expected_targets)

    rr = 0.0
    for rank, chunk in enumerate(window, start=1):
        if any(chunk_matches_target(chunk, target) for target in case.expected_targets):
            rr = 1.0 / rank
            break

    return recall, rr


def aggregate_retrieval_metrics(
    strategy_name: str,
    cases_and_results: Sequence[tuple[EvalCase, Sequence[RetrievalResult]]],
    *,
    top_k: int = 5,
) -> RetrievalStrategyMetrics:
    """Aggregate Recall@K, MRR, and active-only purity across answerable cases."""
    answerable = [(c, r) for c, r in cases_and_results if not c.should_abstain]
    if not answerable:
        return RetrievalStrategyMetrics(
            strategy=strategy_name,
            cases_evaluated=0,
            top_k=top_k,
            recall_at_k=0.0,
            mrr=0.0,
            active_only_purity=1.0,
        )

    recalls: list[float] = []
    rrs: list[float] = []
    total_chunks = 0
    active_chunks = 0

    for case, results in answerable:
        recall, rr = compute_case_recall_and_rr(case, results, top_k=top_k)
        recalls.append(recall)
        rrs.append(rr)
        for chunk in results[:top_k]:
            total_chunks += 1
            if chunk.vigente:
                active_chunks += 1

    purity = (active_chunks / total_chunks) if total_chunks > 0 else 1.0
    return RetrievalStrategyMetrics(
        strategy=strategy_name,
        cases_evaluated=len(answerable),
        top_k=top_k,
        recall_at_k=round(sum(recalls) / len(recalls), 4),
        mrr=round(sum(rrs) / len(rrs), 4),
        active_only_purity=round(purity, 4),
    )


def evaluate_generation_case(case: EvalCase, response: QueryResponse) -> dict[str, object]:
    """Evaluate a single QueryResponse against golden case expectations."""
    norm_answer = normalize_for_match(response.answer)

    if case.should_abstain:
        abstained_ok = (
            response.abstained is True
            and response.grounded is False
            and len(response.citations) == 0
            and response.escalation_draft is not None
        )
        return {
            "id": case.id,
            "category": case.category,
            "should_abstain": True,
            "abstained": response.abstained,
            "passed": abstained_ok,
            "valid_citations": True,
            "temporal_ok": True,
            "latency_ms": response.latency_ms,
        }

    retrieved_ids = {c.chunk_id for c in response.retrieved_chunks}
    expected_families = {t.doc_family for t in case.expected_targets}

    all_citations_exist = all(c.chunk_id in retrieved_ids for c in response.citations)
    all_citations_active = all(c.year != 2025 for c in response.citations)
    family_matched = any(c.doc_family in expected_families for c in response.citations)
    valid_citations = (
        not response.abstained
        and response.grounded
        and len(response.citations) > 0
        and all_citations_exist
        and family_matched
    )

    missing_terms = [
        term for term in case.required_terms if normalize_for_match(term) not in norm_answer
    ]
    leaked_terms = [
        term for term in case.forbidden_terms if normalize_for_match(term) in norm_answer
    ]
    factual_ok = (not response.abstained) and (not missing_terms) and (not leaked_terms)
    temporal_ok = factual_ok and all_citations_active

    return {
        "id": case.id,
        "category": case.category,
        "should_abstain": False,
        "abstained": response.abstained,
        "grounded": response.grounded,
        "passed": valid_citations and temporal_ok,
        "valid_citations": valid_citations,
        "factual_ok": factual_ok,
        "temporal_ok": temporal_ok,
        "missing_terms": missing_terms,
        "leaked_terms": leaked_terms,
        "citation_count": len(response.citations),
        "confidence": response.confidence,
        "latency_ms": response.latency_ms,
    }


def aggregate_generation_metrics(
    case_results: Sequence[dict[str, object]],
) -> GenerationEvalMetrics:
    """Aggregate end-to-end grounded generation quality metrics across all golden cases."""
    answerable = [r for r in case_results if not r["should_abstain"]]
    traps = [r for r in case_results if r["should_abstain"]]
    temporal = [r for r in answerable if r["category"] == "temporal_validity"]
    non_abstained_answerable = [r for r in answerable if not r["abstained"]]

    valid_citation_rate = (
        sum(1 for r in non_abstained_answerable if r["valid_citations"])
        / len(non_abstained_answerable)
        if non_abstained_answerable
        else 0.0
    )
    temporal_validity_accuracy = (
        sum(1 for r in temporal if r["temporal_ok"]) / len(temporal) if temporal else 1.0
    )
    answer_factuality_rate = (
        sum(1 for r in answerable if r.get("factual_ok")) / len(answerable) if answerable else 0.0
    )
    abstention_accuracy = (
        sum(1 for r in traps if r["passed"]) / len(traps) if traps else 1.0
    )
    false_abstention_rate = (
        sum(1 for r in answerable if r["abstained"]) / len(answerable) if answerable else 0.0
    )
    avg_latency = (
        sum(float(r.get("latency_ms", 0.0)) for r in case_results) / len(case_results)
        if case_results
        else 0.0
    )

    return GenerationEvalMetrics(
        cases_total=len(case_results),
        answerable_cases=len(answerable),
        abstention_cases=len(traps),
        valid_citation_rate=round(valid_citation_rate, 4),
        temporal_validity_accuracy=round(temporal_validity_accuracy, 4),
        answer_factuality_rate=round(answer_factuality_rate, 4),
        abstention_accuracy=round(abstention_accuracy, 4),
        false_abstention_rate=round(false_abstention_rate, 4),
        avg_latency_ms=round(avg_latency, 1),
    )
