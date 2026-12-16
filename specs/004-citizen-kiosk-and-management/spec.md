# Feature Specification: Citizen Kiosk Mode, Persistent Query Audit History & Municipal Management Console

**Feature Branch**: `004-citizen-kiosk-and-management`

**Created**: 2026-12-16

**Status**: Draft

**Input**: User description: "Separate the web interface into two distinct, purpose-built experiences connected by a clean top navigation switch: (1) Atención Ciudadana (/) — a calm, zero-jargon municipal citizen kiosk where residents ask questions (text or optional voice), receive clear answers with readable official document references, and when abstained/low-confidence can submit an escalation request with optional contact info to receive a ticket reference (ESC-2026-XXXX); and (2) Gestión y Auditoría (/admin) — a municipal backoffice and technical audit console backed by persistent PostgreSQL query_logs, featuring KPI metrics, filterable query history & escalation queue, civil-servant review workflow (pending/reviewed/resolved + staff notes), full per-query technical RAG audit snapshot (RRF/Vector/BM25/Rerank scores and chunks), an interactive Technical RAG Inspector lab, and the regulatory corpus & PDF ingestion manager."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Citizen Kiosk Experience (`/` — Atención Ciudadana) (Priority: P1)

As a citizen using a municipal front-desk kiosk or public web portal, I want a warm, accessible, zero-jargon conversational assistant where I can ask questions about municipal procedures and ordinances, see clear answers backed by readable official regulation names, and never be exposed to technical RAG internals (`RRF`, `BM25`, `chunk_id`, `Top-K`).

**Why this priority**: Makes the system immediately presentable to mayors, municipal staff, and citizens as a realistic civic digital service rather than a developer-only test harness.

**Independent Test**: Can be fully tested by opening `/`, clicking a natural citizen topic suggestion (e.g., `"Requisitos y coste de un vado permanente"`), verifying the conversational thread displays a clear answer with readable source citations (`Ordenanza Fiscal de Vados 2026 · Art. 4, pág. 2`) and zero technical scores or developer controls, while persisting the interaction to the PostgreSQL query log.

**Acceptance Scenarios**:

1. **Given** a citizen opens `/`, **When** the page loads, **Then** they see the **Atención Ciudadana** kiosk view with a friendly municipal welcome, 4 natural citizen quick-questions (free of internal jargon like "Multi-doc" or "Trampa"), a clean question box (plus optional voice input if ASR is enabled), and a subtle top switcher to **Gestión y Auditoría** (`/admin`).
2. **Given** the citizen asks `"Quiero poner un vado permanente en Zona A: ¿qué documentos necesito y cuánto cuesta al año?"`, **When** the assistant replies, **Then** the conversation thread displays the grounded answer and clean official reference pills (document title, article/section, page) without displaying raw retrieval scores, `chunk_id`, or mode dropdowns.
3. **Given** the citizen starts a new inquiry or asks a follow-up question in the same kiosk session, **When** each query completes, **Then** each turn is appended chronologically to the conversation view and logged cleanly in the backend `query_logs` table with `channel = "citizen_kiosk"` (or `"voice"`).

---

### User Story 2 - Citizen Escalation Ticket Submission (`ESC-2026-XXXX`) (Priority: P1)

As a citizen whose question is outside indexed regulations or has low confidence, I want a respectful notice explaining that a municipal officer must confirm the answer, with an option to submit my request (optionally adding my name and email/phone) and immediately receive a tracking reference (`ESC-2026-XXXX`) so I know my inquiry was routed to the right municipal department.

**Why this priority**: Turns automated RAG abstention from a dead-end error message into a complete, trustworthy public-service Human-in-the-Loop workflow.

**Independent Test**: Can be fully tested by asking an out-of-scope question (`"¿Hay subvenciones municipales para instalar aerotermia?"`) in `/`, seeing the calm escalation notice without hallucinated answers, clicking **"Solicitar atención de un funcionario"** (with optional contact details), receiving a ticket reference like `ESC-2026-0001`, and verifying it appears in the Management Console's pending escalation queue.

**Acceptance Scenarios**:

1. **Given** the assistant abstains (`abstained=true`) or produces a low-confidence response in `/`, **When** the response renders, **Then** a citizen-friendly escalation panel appears naming the suggested municipal department (e.g., *Área de Hacienda, Tributos y Subvenciones*), an optional contact form (name + email/phone), and a **"Solicitar atención de un funcionario"** submit button.
2. **Given** the citizen submits the escalation button (with or without optional contact details), **When** `POST /api/history/{query_id}/escalate` succeeds, **Then** the backend updates the persisted `query_logs` row with `review_status = "pending"`, generates a unique deterministic ticket code (`ESC-2026-0001`, `ESC-2026-0002`, ...), stores any provided contact info, and displays a confirmation banner with the reference code to the citizen.

---

### User Story 3 - Persistent Query Audit History & Escalation Management (`/admin` — Gestión y Auditoría) (Priority: P1)

As a municipal supervisor or civil servant, I want a dedicated **Gestión y Auditoría** console at `/admin` backed by PostgreSQL `query_logs` where I can monitor live service KPIs, browse and filter all past citizen queries and escalated tickets, inspect the full technical RAG audit trail for any historical query (exact citations, escalation draft, and retrieved chunks with `RRF`/`Vector`/`BM25`/`Rerank` scores), and mark escalated tickets as reviewed or resolved with staff notes.

**Why this priority**: Provides the operational governance, auditability, and accountability that public administrations require before deploying AI assistants.

**Independent Test**: Can be fully tested via API tests (`GET /api/history`, `GET /api/history/stats`, `GET /api/history/{id}`, `POST /api/history/{id}/escalate`, `PATCH /api/history/{id}/review`) and live browser testing at `/admin`, verifying that queries made from `/` appear immediately in `/admin`, can be filtered (`Pendientes`, `Escaladas`, `Grounded`), audited down to individual chunk scores, and resolved with staff notes.

**Acceptance Scenarios**:

1. **Given** several citizen queries (grounded and abstained/escalated) have been executed, **When** a supervisor opens `/admin`, **Then** the **Histórico y Escalados** tab displays live KPI cards (total queries, grounded rate, abstention rate, pending escalations, average latency) and a filterable table of persisted queries (`Todas`, `Pendientes de revisión`, `Escaladas`, `Verificadas`, `Resueltas`).
2. **Given** the supervisor selects any row in the query history table, **When** the audit detail panel opens, **Then** it displays the full question, channel, timestamp, ticket code (if escalated), citizen contact (if provided), answer, verified citations, escalation draft with copy button, and the complete snapshot of retrieved chunks with `RRF`, `Vector`, `BM25`, and optional `Rerank` scores.
3. **Given** an escalated query with `review_status = "pending"`, **When** the civil servant enters staff notes and clicks **"Marcar como resuelta"** (or **"En revisión"**), **Then** `PATCH /api/history/{id}/review` persists the updated `review_status`, `staff_notes`, and `reviewed_at` timestamp in PostgreSQL and updates the KPIs and table badges immediately.

---

### User Story 4 - Technical RAG Inspector Lab & Regulatory Corpus Tabs inside `/admin` (Priority: P2)

As an engineer, technical evaluator, or document maintainer, I want the **Inspector Técnico RAG** (mode selector `hybrid`/`vector`/`bm25`, `only_active` vs historical 2025 toggle, heuristic reranker toggle, `Top-K`, voice test, live chunk breakdown) and the **Corpus Normativo** (`Vigente` vs `Derogada` catalog + idempotent PDF upload) neatly organized as tabs inside `/admin`, keeping all technical power accessible in one click while keeping `/` completely clean for citizens.

**Why this priority**: Preserves 100% of the technical transparency built in Spec 003 while elevating UX clarity and role separation.

**Independent Test**: Can be fully tested by navigating to `/admin`, switching between the three backoffice tabs (`Histórico y Escalados`, `Inspector Técnico RAG`, `Corpus Normativo`), executing a historical 2025 query in the Inspector tab, and verifying all 5 documents (`4 Vigente`, `1 Derogada`) appear cleanly in the Corpus tab.

**Acceptance Scenarios**:

1. **Given** a reviewer is in `/admin`, **When** they switch to the **Inspector Técnico RAG** tab, **Then** they have full access to retrieval mode (`hybrid`/`vector`/`bm25`), `only_active` toggle, `reranker` toggle, `Top-K`, the 4 technical demo presets, optional voice ASR test, and live chunk score accordions; queries run from the lab are tagged with `channel = "technical_lab"`.
2. **Given** a maintainer switches to the **Corpus Normativo** tab inside `/admin`, **When** loaded, **Then** they see the full indexed documents table (`Vigente` vs `Derogada`), live system health status (`PostgreSQL + pgvector`, `Embeddings`, `LLM`, `ASR`), and the SHA-256 idempotent PDF upload form.

---

### Edge Cases

- **Database unreachable when logging a query**: If `POST /api/query` executes successfully in-memory or against mocked repositories in tests, history logging MUST be cleanly abstracted through the repository protocol; if a query log write fails unexpectedly in production, it MUST NOT crash an already-computed grounded answer (or should fail cleanly in health checks).
- **Duplicate escalation click by citizen**: Calling `POST /api/history/{id}/escalate` twice on the same query MUST be idempotent and return the exact same `ticket_code` (`ESC-2026-XXXX`) without creating duplicate tickets.
- **Escalating a non-existent query ID**: `GET /api/history/{id}`, `POST /api/history/{id}/escalate`, and `PATCH /api/history/{id}/review` MUST return HTTP 404 when the ID does not exist.
- **Zero PII in sample corpus / demo contact info**: Contact fields on citizen escalation are strictly optional and clearly labeled as demo/fictional contact data (`"Ej.: ciudadano@ejemplo.es (demo)"`).
- **XSS safety across persisted history & staff notes**: Citizen questions, contact strings, and civil-servant `staff_notes` rendered in `/admin` MUST use safe DOM `textContent` APIs exclusively (zero raw `innerHTML`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST add a persistent `query_logs` table to the PostgreSQL schema (`ensure_schema()`) storing every executed RAG query: `id`, `created_at`, `channel` (`citizen_kiosk` | `technical_lab` | `voice`), `question`, `answer`, `grounded`, `abstained`, `confidence`, `abstention_reason`, `retrieval_mode`, `reranked`, `only_active`, `latency_ms`, `citations_json` (JSONB), `retrieved_chunks_json` (JSONB), `escalation_draft_json` (JSONB), `ticket_code` (nullable unique string `ESC-YYYY-NNNN`), `citizen_name`, `citizen_contact`, `review_status` (`none` | `pending` | `in_review` | `resolved`), `staff_notes`, and `reviewed_at`.
- **FR-002**: `QueryRequest` MUST accept an optional `channel` field (default `"citizen_kiosk"` or `"technical_lab"` depending on caller), and `QueryResponse` MUST return the persisted `query_id: int | None` so the UI can reference or escalate that exact interaction.
- **FR-003**: Every call to `POST /api/query` and `POST /api/query/voice` MUST automatically persist an audit record in `query_logs` (with initial `review_status = "pending"` when `abstained=true` or `escalation_draft` is present and auto-escalated, or `"none"` when grounded with high confidence).
- **FR-004**: System MUST expose history & escalation management REST endpoints:
  - `GET /api/history` (filterable by `review_status`, `abstained`, `channel`, with `limit` / `offset`, returning newest first)
  - `GET /api/history/stats` (KPI aggregates: `total_queries`, `grounded_count`, `abstained_count`, `pending_escalations`, `resolved_escalations`, `avg_latency_ms`)
  - `GET /api/history/{query_id}` (full audit record including citations, retrieved chunks with scores, escalation draft, and staff review state)
  - `POST /api/history/{query_id}/escalate` (idempotent citizen escalation confirmation with optional `citizen_name` and `citizen_contact`, assigning/returning `ticket_code = "ESC-{year}-{id:04d}"` and setting `review_status = "pending"`)
  - `PATCH /api/history/{query_id}/review` (civil-servant update of `review_status` (`pending` | `in_review` | `resolved`) and optional `staff_notes`, stamping `reviewed_at`)
- **FR-005**: System MUST serve two clean, role-separated views from FastAPI (zero Node build step):
  - `GET /` — **Atención Ciudadana** (Citizen Kiosk): welcoming municipal header with subtle switch link to `/admin`, conversational thread, 4 natural citizen quick-questions, optional voice input when ASR is active, clean grounded answers with readable source references (zero technical RAG scores or mode selectors), and interactive citizen escalation submission with `ESC-2026-XXXX` confirmation.
  - `GET /admin` — **Gestión y Auditoría** (Management & Audit Console): clean top navigation switch back to `/`, live system health bar, and 3 organized tabs:
    1. **Histórico y Escalados** (KPI cards, status filters, query log table, click-to-inspect full technical audit panel with chunk score breakdown + civil-servant review/resolve controls & staff notes)
    2. **Inspector Técnico RAG** (full developer playground with `hybrid`/`vector`/`bm25`, `only_active`, `rerank`, `Top-K`, 4 technical presets, voice test, and chunk score accordions)
    3. **Corpus Normativo** (indexed documents table with `Vigente` vs `Derogada` badges + SHA-256 idempotent PDF upload drawer)
- **FR-006**: Both views MUST follow modern accessibility and security standards (`color-scheme: light dark`, semantic landmarks, keyboard-accessible tabs/accordions, `textContent`-only rendering with zero XSS sinks, and zero browser-side API key inputs).
- **FR-007**: System MUST cover `query_logs` persistence, KPI aggregation, idempotent ticket generation (`ESC-2026-XXXX`), staff review workflow, and both `/` and `/admin` routes with fast offline `pytest` unit/API tests plus real PostgreSQL integration coverage.

### Key Entities *(include if feature involves data)*

- **QueryLogSummary**: Lightweight list row for the Management History table (`id`, `created_at`, `channel`, `question`, `grounded`, `abstained`, `confidence`, `retrieval_mode`, `latency_ms`, `suggested_department`, `ticket_code`, `review_status`, `citation_count`).
- **QueryLogDetail**: Complete auditable snapshot (`QueryLogSummary` + `answer`, `abstention_reason`, `reranked`, `only_active`, `citations`, `retrieved_chunks`, `escalation_draft`, `citizen_name`, `citizen_contact`, `staff_notes`, `reviewed_at`).
- **HistoryStats**: Operational KPIs (`total_queries`, `grounded_count`, `abstained_count`, `grounded_rate`, `abstention_rate`, `pending_escalations`, `resolved_escalations`, `avg_latency_ms`).
- **EscalationSubmitRequest / ReviewUpdateRequest**: Payloads for citizen escalation submission and civil-servant review resolution.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Opening `/` in a real browser renders a clean, jargon-free Citizen Kiosk where a citizen can run a grounded question (seeing readable source references and zero technical scores) and an out-of-scope question (submitting an escalation request and receiving ticket reference `ESC-2026-XXXX`).
- **SC-002**: Clicking **"Gestión y Auditoría"** (`/admin`) immediately displays the citizen's logged queries and newly submitted `ESC-2026-XXXX` ticket in the History table with accurate KPIs, allows inspecting the full technical chunk score breakdown (`RRF`/`Vector`/`BM25`), and allows a civil servant to save review notes and mark the ticket as `Resuelta` persistently in PostgreSQL.
- **SC-003**: Switching to the **Inspector Técnico RAG** and **Corpus Normativo** tabs inside `/admin` provides 100% of the technical retrieval controls and `Vigente`/`Derogada` document management without cluttering `/`.
- **SC-004**: 100% of offline `pytest` unit/API tests, PostgreSQL integration tests, and `ruff check .` pass with zero errors.

## Assumptions

- Authentication/RBAC for `/admin` remains intentionally out of scope (per Constitution Non-Goals) so the open-source demo and municipal presentations work effortlessly out of the box with zero login friction; production deployments would place `/admin` behind standard reverse-proxy SSO/OIDC.
- Spec `005-ci-docs-and-showcase` will follow directly after Spec 004 to add GitHub Actions CI, capture clean portfolio screenshots of both `/` (Citizen Kiosk) and `/admin` (Management & Audit Console), and publish the final `README.md`.
