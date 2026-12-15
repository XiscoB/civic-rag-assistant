# Implementation Plan: Grounded RAG REST API, Citation Verification, Abstention & Automated Evaluation Suite

**Branch**: `002-grounded-api-and-evals` | **Date**: 2026-12-15 | **Spec**: [spec.md](file:///d:/DevStuff/civic-rag-assistant/specs/002-grounded-api-and-evals/spec.md)

**Input**: Feature specification from `/specs/002-grounded-api-and-evals/spec.md`

## Summary

Build the grounded generation pipeline, decoupled LLM provider layer, optional lightweight reranker, FastAPI REST API (`/api/health`, `/api/documents`, `/api/ingest`, `/api/query`), and empirical RAG evaluation suite (`evals/golden_dataset.json` + `python -m evals.run_eval`) directly on top of Spec 001's hybrid PostgreSQL retriever and ingestion service—maintaining 100% framework-free transparency, zero hallucination on out-of-scope queries, and full offline CI testability.

## Technical Context

**Language/Version**: Python 3.12+ (managed via `uv`)

**Primary Dependencies**: `fastapi`, `uvicorn[standard]`, `pydantic` v2, `httpx`, `python-multipart`; reusing Spec 001's `psycopg` + `pgvector` + `pypdf` core

**Storage**: PostgreSQL 16 + `pgvector` (existing `documents` and `document_chunks` tables from Spec 001)

**Testing**: `pytest` + FastAPI `TestClient` (offline deterministic mocks) + real end-to-end evaluation run against local Docker Postgres and Ollama (`bge-m3` + `qwen2.5:7b-instruct`)

**Target Platform**: Cross-platform local dev (Windows/macOS/Linux) and GitHub Actions CI (`ubuntu-latest`)

**Constraints**: Zero black-box RAG frameworks; zero PyTorch in core; server-side-only credentials; adaptive HTTP 400 parameter omission (`temperature`, `response_format`) for OpenAI-compatible reasoning models; no fabricated metrics

## Constitution Check

*GATE: Passed before implementation.*

- **I. Groundedness & Mandatory Abstention**: Enforced via two independent layers: (1) pre-generation evidence gate checking top semantic/RRF signals, and (2) strict JSON structured generation + post-generation verification that forces `abstained=true` and attaches an `EscalationDraft` whenever evidence is insufficient or citations fail validation.
- **II. Verifiable Inline Citations**: Every `cited_chunk_id` emitted by the LLM is validated against the current query's retrieved chunk IDs and resolved into typed `Citation` objects (`[Documento, sección, pág. Y]`).
- **III. Transparent, Framework-Free RAG Core**: All prompt assembly, JSON extraction, citation validation, escalation drafting, heuristic reranking, and evaluation metrics are pure Python with zero LangChain/LlamaIndex dependencies.
- **IV. Local-First, Zero-Cost & Server-Side Credentials**: Defaults to local Ollama (`qwen2.5:7b-instruct` + `bge-m3`); OpenAI-compatible remote endpoints read credentials strictly from `.env` and gracefully omit unsupported parameters (`temperature`, `response_format`) upon HTTP 400 validation errors.
- **V. Regulatory Validity Control & Idempotent Ingestion**: `POST /api/ingest` delegates directly to `IngestionService`; `POST /api/query` defaults to `only_active=True`.
- **VI. Synthetic Public Corpus Only**: All 24 golden evaluation cases target the synthetic "Ayuntamiento de Ejemplo" 5-PDF corpus.
- **VII. Verifiable Evaluation & Reproducible CI**: Unit/API tests run 100% offline with mocks; real benchmark numbers in `evals/results/` come strictly from running `python -m evals.run_eval`.

## Project Structure

```text
specs/002-grounded-api-and-evals/
├── spec.md
├── plan.md
├── tasks.md
└── checklists/
    └── requirements.md

src/civic_rag/
├── models.py                        # Extended with Citation, EscalationDraft, QueryRequest/Response, HealthResponse, rerank_score
├── config.py                        # Extended with reranker_mode, min_evidence_vector_score, optional llm_temperature
├── llm/
│   ├── __init__.py
│   ├── base.py                      # LLMProvider protocol, LLMError, defensive JSON extractor
│   ├── ollama.py                    # OllamaLLMProvider (/api/chat, format="json", health check)
│   ├── openai_compat.py             # OpenAICompatLLMProvider (adaptive 400 param omission + exponential backoff)
│   ├── mock.py                      # DeterministicMockLLMProvider (offline tests)
│   └── factory.py                   # create_llm_provider(settings)
├── retrieval/
│   └── reranker.py                  # Lightweight configurable reranker (none | heuristic | llm)
├── generation/
│   ├── __init__.py
│   ├── prompts.py                   # Grounded Spanish system/user prompt builder
│   ├── citations.py                 # Citation builder + strict post-generation validator
│   ├── escalation.py                # Human-in-the-loop EscalationDraft builder & department router
│   └── service.py                   # GroundedRAGService (retrieve -> optional rerank -> evidence gate -> generate -> validate -> escalate)
└── api/
    ├── __init__.py
    ├── dependencies.py              # AppContainer & FastAPI dependency injection
    └── app.py                       # FastAPI app (/api/health, /api/documents, /api/ingest, /api/query)

evals/
├── __init__.py
├── golden_dataset.json              # 24 balanced Spanish municipal cases (6 direct, 6 multi_doc, 6 temporal_validity, 6 abstention)
├── metrics.py                       # Pure-Python Recall@K, MRR, citation validity, temporal validity, abstention accuracy
├── run_eval.py                      # CLI runner (`python -m evals.run_eval`) writing JSON + Markdown reports
└── results/
    └── .gitkeep

tests/unit/
├── test_llm_providers.py            # Ollama, OpenAI-compat 400 temperature fallback + backoff, defensive JSON parser
├── test_reranker.py                 # Heuristic reranker boost & deterministic ordering
├── test_grounded_generation.py      # Evidence gate, valid citations, fabricated chunk_id rejection, malformed JSON fallback, escalation draft
├── test_eval_metrics.py             # Golden dataset schema + Recall@5, MRR, citation/validity/abstention metrics
└── test_api.py                      # FastAPI TestClient coverage for /api/health, /api/documents, /api/ingest, /api/query
```

## Key Design Decisions

1. **Adaptive OpenAI-Compatible Parameter Omission**:
   - Models such as reasoning models (`o1`, `o3`, `gpt-5`, `kimi-k2.6`, `deepseek-reasoner`) often reject `temperature` or `response_format` with HTTP 400.
   - `OpenAICompatLLMProvider` tracks an in-instance `_omitted_params: set[str]`. When an HTTP 400 response body references `"temperature"` or `"response_format"`, the parameter is added to `_omitted_params` and the same request is retried immediately without consuming backoff retries. Setting `LLM_TEMPERATURE=""` in `.env` also omits `temperature` from the start.
2. **Two-Layer Anti-Hallucination Gate**:
   - **Pre-generation evidence gate**: If retrieval yields 0 chunks, OR the highest RRF score is below `min_evidence_rrf_score`, OR (when vector scores are present) the highest cosine similarity is below `min_evidence_vector_score` (default `0.42` for `bge-m3`), abstain deterministically before invoking the LLM.
   - **Post-generation verification**: Parse JSON defensively (stripping optional markdown code fences). If `abstained=False`, verify `cited_chunk_ids` is non-empty AND a strict subset of retrieved chunk IDs; any violation forces `grounded=False`, `abstained=True`, `citations=[]`, and populates `escalation_draft`.
3. **Lightweight Heuristic Reranker (Zero PyTorch)**:
   - Combines normalized RRF score, query-token coverage (accent-insensitive Spanish terms excluding stopwords), exact numeric/article match bonus (e.g., `"2026"`, `"sábado"`, `"Zona A"`), and section-title relevance into a transparent `rerank_score` in `[0, 1]`. Toggleable per request (`rerank: true/false`) or via `RERANKER_MODE`.
4. **Empirical Evaluation Architecture**:
   - `python -m evals.run_eval` runs retrieval ablation (`bm25`, `vector`, `hybrid`, and optionally `hybrid + heuristic rerank`) over all 18 answerable cases for exact `Recall@5` and `MRR`, then runs full grounded generation over all 24 cases (including 6 trap abstention cases) to measure `valid_citation_rate`, `temporal_validity_accuracy`, `abstention_accuracy`, and `false_abstention_rate`.

## Complexity Tracking

No constitution violations; zero heavyweight dependencies added.
