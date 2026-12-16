# Implementation Plan: Citizen Kiosk Mode, Persistent Query Audit History & Municipal Management Console

**Branch**: `004-citizen-kiosk-and-management` | **Date**: 2026-12-16 | **Spec**: [spec.md](file:///d:/DevStuff/civic-rag-assistant/specs/004-citizen-kiosk-and-management/spec.md)

**Input**: Feature specification from `/specs/004-citizen-kiosk-and-management/spec.md`

## Summary

Elevate `civic-rag-assistant` into a dual-workspace municipal product backed by persistent PostgreSQL query auditing (`query_logs`):
1. **Database & API**: Add `query_logs` table (JSONB snapshots for citations, retrieved chunks with scores, and escalation draft; unique ticket code `ESC-YYYY-NNNN`; staff review state & notes), a clean `QueryHistoryRepository` protocol + PostgreSQL implementation, automatic query logging on `/api/query` and `/api/query/voice`, and management endpoints (`GET /api/history`, `GET /api/history/stats`, `GET /api/history/{id}`, `POST /api/history/{id}/escalate`, `PATCH /api/history/{id}/review`).
2. **Citizen Kiosk (`GET /`)**: Clean, zero-jargon municipal resident interface with conversational thread, 4 natural resident quick-questions, readable official source references, optional local voice input, and an interactive escalation ticket submission flow (`ESC-2026-XXXX`).
3. **Management & Audit Console (`GET /admin`)**: Dedicated municipal supervisor & engineer backoffice reachable in 1 click from `/` (and vice versa), organized into 3 keyboard-accessible tabs: **Histórico y Escalados** (KPIs, filterable history table, click-to-audit detail drawer with chunk score snapshot and civil-servant resolution controls), **Inspector Técnico RAG** (full developer playground), and **Corpus Normativo** (validity catalog + idempotent PDF upload + live system health).

## Technical Context

**Language/Version**: Python 3.12+ (`uv`), FastAPI, Pydantic v2, `psycopg` v3, modern vanilla HTML5/CSS3/ES2023 (zero Node build step)

**Storage**: PostgreSQL 16 + `pgvector` — adds `query_logs` table with JSONB snapshots and indexes on `created_at DESC`, `review_status`, and unique `ticket_code`

**Testing**: Offline `pytest` unit/API suite (using in-memory `QueryHistoryRepository` fake) + real PostgreSQL integration tests + live browser end-to-end verification of `/` and `/admin`

## Constitution Check

*GATE: Passed before implementation.*

- **I. Groundedness & Mandatory Abstention**: Strengthened with end-to-end citizen ticket escalation (`ESC-2026-XXXX`) and persistent staff review tracking (`pending` → `in_review` → `resolved`).
- **II. Verifiable Inline Citations**: Citizen view displays readable official regulation titles/articles/pages; Management Console preserves the exact chunk-level citation snapshot for every past query.
- **III. Transparent, Framework-Free RAG Core**: All history persistence, KPI aggregation, and audit inspection are clean SQL + Python + vanilla JS.
- **IV. Local-First, Zero-Cost & Server-Side Credentials**: Zero browser API key fields across both `/` and `/admin`.
- **V. Regulatory Validity Control**: Preserved intact in the Corpus Normativo tab and technical lab.
- **VI. Synthetic Public Corpus Only**: All demo copy, prompts, and optional contact placeholders remain 100% synthetic ("Ayuntamiento de Ejemplo").
- **VII. Verifiable Evaluation & Reproducible CI**: Full offline unit/API test coverage plus real PostgreSQL integration test.

## Project Structure

```text
src/civic_rag/
├── models.py                        # Add QueryChannel, ReviewStatus, QueryLogSummary, QueryLogDetail, HistoryStats, EscalationSubmitRequest, ReviewUpdateRequest, query_id on QueryResponse
├── db/
│   ├── schema.py                    # Add query_logs table + indexes idempotently
│   ├── history_repository.py        # QueryHistoryRepository protocol + PostgresQueryHistoryRepository
│   └── __init__.py                  # Export history repository
├── api/
│   ├── dependencies.py              # Wire history_repository into AppContainer
│   └── app.py                       # Auto-log /api/query & /api/query/voice; add /api/history* routes; serve / (kiosk) and /admin (management console)
└── web/
    ├── kiosk.html                   # GET / — Atención Ciudadana (clean resident kiosk)
    ├── admin.html                   # GET /admin — Gestión y Auditoría (3-tab console)
    └── static/
        ├── styles.css               # Shared design tokens + kiosk & admin layout styles
        ├── kiosk.js                 # Citizen Kiosk client (textContent-only XSS-safe)
        └── admin.js                 # Management Console client (History/KPIs/Audit + Technical Lab + Corpus)

tests/
├── unit/
│   └── test_history_and_dual_ui.py  # Offline API/unit tests for query_logs, stats, idempotent escalation, review workflow, GET /, GET /admin
└── integration/
    └── test_postgres_hybrid_rag.py  # Extended to verify real Postgres query_logs persistence, ESC ticket generation, and review updates
```

## Complexity Tracking

No constitution violations; zero new runtime dependencies.
