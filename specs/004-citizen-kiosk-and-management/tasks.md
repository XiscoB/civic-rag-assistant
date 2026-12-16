# Tasks: Citizen Kiosk Mode, Persistent Query Audit History & Municipal Management Console

**Input**: Design documents from `/specs/004-citizen-kiosk-and-management/`
**Prerequisites**: `plan.md`, `spec.md`

## Phase 1: Schema, Models & Persistent Query History Repository (US3)

- [x] T001 Extend `src/civic_rag/models.py` with `QueryChannel`, `ReviewStatus`, `channel` on `QueryRequest`, `query_id` on `QueryResponse`, `QueryLogSummary`, `QueryLogDetail`, `HistoryStats`, `EscalationSubmitRequest`, and `ReviewUpdateRequest`
- [x] T002 Add `query_logs` table and indexes idempotently to `src/civic_rag/db/schema.py`
- [x] T003 Implement `QueryHistoryRepository` protocol and `PostgresQueryHistoryRepository` in `src/civic_rag/db/history_repository.py` (log query, list with filters, get detail, KPI stats, idempotent `ESC-YYYY-NNNN` escalation, civil-servant review update)

## Phase 2: FastAPI History & Dual-View Routing (US1, US2, US3, US4)

- [x] T004 Wire `history_repository` into `AppContainer` and `build_default_container()` in `src/civic_rag/api/dependencies.py`
- [x] T005 Auto-log `/api/query` and `/api/query/voice`, add `GET /api/history`, `GET /api/history/stats`, `GET /api/history/{id}`, `POST /api/history/{id}/escalate`, `PATCH /api/history/{id}/review`, and serve `kiosk.html` at `GET /` and `admin.html` at `GET /admin` in `src/civic_rag/api/app.py`

## Phase 3: Citizen Kiosk UI (`/` — Atención Ciudadana) (US1 & US2)

- [x] T006 [P] Create clean zero-jargon resident kiosk markup in `src/civic_rag/web/kiosk.html`
- [x] T007 [P] Create Citizen Kiosk client in `src/civic_rag/web/static/kiosk.js` (conversational thread, 4 natural resident questions, readable official references, optional voice input, escalation confirmation with `ESC-2026-XXXX` ticket display)

## Phase 4: Management & Audit Console (`/admin` — Gestión y Auditoría) (US3 & US4)

- [x] T008 [P] Create 3-tab Management Console markup in `src/civic_rag/web/admin.html` (Histórico y Escalados, Inspector Técnico RAG, Corpus Normativo)
- [x] T009 [P] Update shared design system in `src/civic_rag/web/static/styles.css` supporting both Citizen Kiosk and Management Console (KPI grid, history table, audit detail drawer, accessible tabs, light/dark mode)
- [x] T010 Implement Management Console client in `src/civic_rag/web/static/admin.js` (KPIs, filterable history table, full chunk score audit drawer, civil-servant review/notes persistence, Technical RAG lab, Corpus validity & PDF upload)

## Phase 5: Automated Testing & Live Dual-View Browser Verification

- [x] T011 Write offline unit & FastAPI contract tests in `tests/unit/test_history_and_dual_ui.py` and extend `tests/integration/test_postgres_hybrid_rag.py` for real Postgres `query_logs` persistence
- [x] T012 Update existing UI test assertions in `tests/unit/test_voice_and_ui_api.py` for the clean dual-route `/` (Kiosk) and `/admin` (Management Console) architecture
- [x] T013 Run `uv run ruff check .`, `uv run pytest -v`, initialize updated schema in Docker Postgres, verify full end-to-end flow in a live browser (`/` citizen query + `ESC-2026-XXXX` escalation → `/admin` history audit + staff resolution + technical lab), and commit clean atomic history
