"""Automated RAG evaluation runner comparing BM25, Vector, Hybrid RRF (+ optional reranker),
and end-to-end grounded generation over evals/golden_dataset.json.

Usage:
    uv run python -m evals.run_eval
    uv run python -m evals.run_eval --retrieval-only
    uv run python -m evals.run_eval --with-rerank
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from civic_rag.api.dependencies import build_default_container
from civic_rag.config import get_settings
from civic_rag.models import QueryRequest, RetrievalMode, RetrievalResult
from civic_rag.retrieval import heuristic_rerank
from evals.metrics import (
    EvalCase,
    GenerationEvalMetrics,
    RetrievalStrategyMetrics,
    aggregate_generation_metrics,
    aggregate_retrieval_metrics,
    evaluate_generation_case,
    load_golden_dataset,
)


def _format_pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render_markdown_report(
    *,
    timestamp_utc: str,
    embedding_model: str,
    llm_model: str,
    retrieval_metrics: list[RetrievalStrategyMetrics],
    generation_metrics: GenerationEvalMetrics | None,
    generation_details: list[dict[str, object]],
) -> str:
    """Render a clean Markdown benchmark report suitable for inspection and README embedding."""
    lines: list[str] = [
        "# civic-rag-assistant — Automated RAG Evaluation Report",
        "",
        f"- **Generated (UTC)**: `{timestamp_utc}`",
        f"- **Embedding model**: `{embedding_model}`",
        f"- **LLM model**: `{llm_model}`",
        "",
        "## 1. Retrieval Strategy Comparison (Answerable Cases, Top-5, `vigente = true`)",
        "",
        "| Retrieval Strategy | Cases | Recall@5 | MRR | Active-Only Purity |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for m in retrieval_metrics:
        lines.append(
            f"| `{m.strategy}` | {m.cases_evaluated} | {_format_pct(m.recall_at_k)} "
            f"| {m.mrr:.4f} | {_format_pct(m.active_only_purity)} |"
        )

    if generation_metrics is not None:
        lines.extend(
            [
                "",
                "## 2. End-to-End Grounded Generation Metrics (Hybrid RRF)",
                "",
                "| Metric | Score |",
                "| --- | ---: |",
                f"| Total golden cases | {generation_metrics.cases_total} ({generation_metrics.answerable_cases} answerable / {generation_metrics.abstention_cases} trap) |",
                f"| Valid Citation Rate (grounded answers) | {_format_pct(generation_metrics.valid_citation_rate)} |",
                f"| Temporal Validity Accuracy (2026 vs 2025) | {_format_pct(generation_metrics.temporal_validity_accuracy)} |",
                f"| Answer Factuality Rate (required terms, 0 leaks) | {_format_pct(generation_metrics.answer_factuality_rate)} |",
                f"| Abstention Accuracy (out-of-scope traps) | {_format_pct(generation_metrics.abstention_accuracy)} |",
                f"| False Abstention Rate (answerable cases) | {_format_pct(generation_metrics.false_abstention_rate)} |",
                f"| Average Query Latency | {generation_metrics.avg_latency_ms:.1f} ms |",
            ]
        )

        failures = [d for d in generation_details if not d["passed"]]
        if failures:
            lines.extend(["", "### Cases Requiring Attention", ""])
            for item in failures:
                lines.append(
                    f"- `{item['id']}` ({item['category']}): abstained={item['abstained']}, "
                    f"missing={item.get('missing_terms', [])}, leaked={item.get('leaked_terms', [])}"
                )
        else:
            lines.extend(["", "> All 24 golden evaluation cases passed."])

    lines.append("")
    return "\n".join(lines)


def run_evaluation(
    *,
    dataset_path: Path | str = "evals/golden_dataset.json",
    output_dir: Path | str = "evals/results",
    top_k: int = 5,
    retrieval_only: bool = False,
    with_rerank: bool = True,
) -> dict[str, object]:
    """Execute retrieval strategy ablation and optional full end-to-end grounded generation eval."""
    settings = get_settings()
    container = build_default_container(settings)
    cases: list[EvalCase] = load_golden_dataset(dataset_path)

    strategies: list[tuple[str, RetrievalMode, bool]] = [
        ("bm25", "bm25", False),
        ("vector", "vector", False),
        ("hybrid_rrf", "hybrid", False),
    ]
    if with_rerank:
        strategies.append(("hybrid_rrf_rerank", "hybrid", True))

    retrieval_reports: list[RetrievalStrategyMetrics] = []
    for label, mode, use_rerank in strategies:
        pairs: list[tuple[EvalCase, list[RetrievalResult]]] = []
        for case in cases:
            if case.should_abstain:
                continue
            fetch_k = max(top_k * 2, 8) if use_rerank else top_k
            hits = container.retriever.retrieve(
                case.question,
                top_k=fetch_k,
                only_active=True,
                mode=mode,
            )
            if use_rerank:
                hits = heuristic_rerank(case.question, hits, top_k=top_k)
            pairs.append((case, hits[:top_k]))
        retrieval_reports.append(aggregate_retrieval_metrics(label, pairs, top_k=top_k))

    generation_metrics: GenerationEvalMetrics | None = None
    generation_details: list[dict[str, object]] = []

    if not retrieval_only:
        print(
            f"Running end-to-end grounded generation over {len(cases)} golden cases "
            f"using {container.llm_provider.provider_name}/{container.llm_provider.model_name}..."
        )
        for idx, case in enumerate(cases, start=1):
            resp = container.rag_service.query(
                QueryRequest(
                    question=case.question,
                    top_k=top_k,
                    mode="hybrid",
                    only_active=True,
                    rerank=False,
                )
            )
            detail = evaluate_generation_case(case, resp)
            generation_details.append(detail)
            status_mark = "PASS" if detail["passed"] else "FAIL"
            print(
                f"  [{idx:02d}/{len(cases)}] {status_mark} {case.id:<12} "
                f"(abstained={resp.abstained}, citations={len(resp.citations)}, {resp.latency_ms:.0f}ms)"
            )
        generation_metrics = aggregate_generation_metrics(generation_details)

    timestamp_utc = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    markdown = render_markdown_report(
        timestamp_utc=timestamp_utc,
        embedding_model=f"{settings.embedding_provider}/{container.embedding_provider.model_name}",
        llm_model=f"{container.llm_provider.provider_name}/{container.llm_provider.model_name}",
        retrieval_metrics=retrieval_reports,
        generation_metrics=generation_metrics,
        generation_details=generation_details,
    )

    payload: dict[str, object] = {
        "generated_at_utc": timestamp_utc,
        "embedding_model": f"{settings.embedding_provider}/{container.embedding_provider.model_name}",
        "llm_model": f"{container.llm_provider.provider_name}/{container.llm_provider.model_name}",
        "top_k": top_k,
        "retrieval": [m.model_dump() for m in retrieval_reports],
        "generation": generation_metrics.model_dump() if generation_metrics else None,
        "case_details": generation_details,
    }

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "latest_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "latest_report.md").write_text(markdown, encoding="utf-8")

    print("\n" + markdown)
    print(f"Saved reports to {out_dir / 'latest_report.md'} and {out_dir / 'latest_report.json'}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run civic-rag-assistant evaluation suite.")
    parser.add_argument("--dataset", default="evals/golden_dataset.json")
    parser.add_argument("--output-dir", default="evals/results")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--retrieval-only",
        action="store_true",
        help="Evaluate only BM25 vs Vector vs Hybrid RRF retrieval (skip LLM generation).",
    )
    parser.add_argument(
        "--no-rerank",
        action="store_true",
        help="Skip the hybrid + heuristic rerank row in retrieval comparison.",
    )
    args = parser.parse_args()
    run_evaluation(
        dataset_path=args.dataset,
        output_dir=args.output_dir,
        top_k=args.top_k,
        retrieval_only=args.retrieval_only,
        with_rerank=not args.no_rerank,
    )


if __name__ == "__main__":
    main()
