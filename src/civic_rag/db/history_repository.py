"""Persistent query audit log and escalation queue repository (PostgreSQL + in-memory fake)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Protocol

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from civic_rag.models import (
    Citation,
    EscalationDraft,
    HistoryStats,
    QueryChannel,
    QueryLogDetail,
    QueryLogSummary,
    QueryResponse,
    RetrievalResult,
    ReviewStatus,
)


class QueryHistoryRepository(Protocol):
    """Contract for auditing municipal RAG queries and managing civil-servant escalations."""

    def log_query(
        self,
        response: QueryResponse,
        *,
        channel: QueryChannel = "citizen_kiosk",
        only_active: bool = True,
    ) -> int: ...

    def list_queries(
        self,
        *,
        review_status: ReviewStatus | None = None,
        abstained: bool | None = None,
        channel: QueryChannel | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[QueryLogSummary]: ...

    def get_query(self, query_id: int) -> QueryLogDetail | None: ...

    def get_stats(self) -> HistoryStats: ...

    def submit_escalation(
        self,
        query_id: int,
        *,
        citizen_name: str | None = None,
        citizen_contact: str | None = None,
    ) -> QueryLogDetail | None: ...

    def update_review(
        self,
        query_id: int,
        *,
        review_status: ReviewStatus,
        staff_notes: str | None = None,
    ) -> QueryLogDetail | None: ...


class PostgresQueryHistoryRepository:
    """Direct psycopg v3 implementation backed by the PostgreSQL `query_logs` table."""

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self._database_url, row_factory=dict_row)

    def log_query(
        self,
        response: QueryResponse,
        *,
        channel: QueryChannel = "citizen_kiosk",
        only_active: bool = True,
    ) -> int:
        suggested_department = (
            response.escalation_draft.suggested_department if response.escalation_draft else None
        )
        initial_status: ReviewStatus = (
            "pending" if (response.abstained or response.escalation_draft is not None) else "none"
        )
        citations_payload = [c.model_dump(mode="json") for c in response.citations]
        chunks_payload = [ch.model_dump(mode="json") for ch in response.retrieved_chunks]
        escalation_payload = (
            response.escalation_draft.model_dump(mode="json")
            if response.escalation_draft is not None
            else None
        )

        query = """
            INSERT INTO query_logs (
                channel,
                question,
                answer,
                grounded,
                abstained,
                confidence,
                abstention_reason,
                retrieval_mode,
                reranked,
                only_active,
                latency_ms,
                citations_json,
                retrieved_chunks_json,
                escalation_draft_json,
                suggested_department,
                review_status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id;
        """
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                query,
                (
                    channel,
                    response.question,
                    response.answer,
                    response.grounded,
                    response.abstained,
                    response.confidence,
                    response.abstention_reason,
                    response.retrieval_mode,
                    response.reranked,
                    only_active,
                    response.latency_ms,
                    Jsonb(citations_payload),
                    Jsonb(chunks_payload),
                    Jsonb(escalation_payload) if escalation_payload is not None else None,
                    suggested_department,
                    initial_status,
                ),
            )
            row = cur.fetchone()
            conn.commit()
            assert row is not None
            return int(row["id"])

    def list_queries(
        self,
        *,
        review_status: ReviewStatus | None = None,
        abstained: bool | None = None,
        channel: QueryChannel | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[QueryLogSummary]:
        clauses: list[str] = []
        params: list[object] = []

        if review_status is not None:
            clauses.append("review_status = %s")
            params.append(review_status)
        if abstained is not None:
            clauses.append("abstained = %s")
            params.append(abstained)
        if channel is not None:
            clauses.append("channel = %s")
            params.append(channel)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([limit, offset])

        query = f"""
            SELECT
                id,
                created_at,
                channel,
                question,
                grounded,
                abstained,
                confidence,
                retrieval_mode,
                reranked,
                only_active,
                latency_ms,
                suggested_department,
                ticket_code,
                review_status,
                jsonb_array_length(citations_json) AS citation_count
            FROM query_logs
            {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s;
        """
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(query, params)
            return [QueryLogSummary(**row) for row in cur.fetchall()]

    def get_query(self, query_id: int) -> QueryLogDetail | None:
        query = """
            SELECT
                id,
                created_at,
                channel,
                question,
                answer,
                grounded,
                abstained,
                confidence,
                abstention_reason,
                retrieval_mode,
                reranked,
                only_active,
                latency_ms,
                citations_json,
                retrieved_chunks_json,
                escalation_draft_json,
                suggested_department,
                ticket_code,
                citizen_name,
                citizen_contact,
                review_status,
                staff_notes,
                reviewed_at
            FROM query_logs
            WHERE id = %s;
        """
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(query, (query_id,))
            row = cur.fetchone()
            return self._row_to_detail(row) if row else None

    def get_stats(self) -> HistoryStats:
        query = """
            SELECT
                COUNT(*)::int AS total_queries,
                COUNT(*) FILTER (WHERE grounded)::int AS grounded_count,
                COUNT(*) FILTER (WHERE abstained)::int AS abstained_count,
                COUNT(*) FILTER (WHERE review_status = 'pending')::int AS pending_escalations,
                COUNT(*) FILTER (WHERE review_status = 'in_review')::int AS in_review_escalations,
                COUNT(*) FILTER (WHERE review_status = 'resolved')::int AS resolved_escalations,
                COALESCE(AVG(latency_ms), 0.0)::float8 AS avg_latency_ms
            FROM query_logs;
        """
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(query)
            row = cur.fetchone() or {}

        total = int(row.get("total_queries", 0))
        grounded = int(row.get("grounded_count", 0))
        abstained = int(row.get("abstained_count", 0))
        return HistoryStats(
            total_queries=total,
            grounded_count=grounded,
            abstained_count=abstained,
            grounded_rate=round(grounded / total, 4) if total else 0.0,
            abstention_rate=round(abstained / total, 4) if total else 0.0,
            pending_escalations=int(row.get("pending_escalations", 0)),
            in_review_escalations=int(row.get("in_review_escalations", 0)),
            resolved_escalations=int(row.get("resolved_escalations", 0)),
            avg_latency_ms=round(float(row.get("avg_latency_ms", 0.0)), 1),
        )

    def submit_escalation(
        self,
        query_id: int,
        *,
        citizen_name: str | None = None,
        citizen_contact: str | None = None,
    ) -> QueryLogDetail | None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, created_at, ticket_code, review_status FROM query_logs WHERE id = %s FOR UPDATE;",
                (query_id,),
            )
            existing = cur.fetchone()
            if existing is None:
                return None

            year = existing["created_at"].year if existing.get("created_at") else datetime.now(UTC).year
            ticket_code = existing["ticket_code"] or f"ESC-{year}-{int(query_id):04d}"
            next_status: ReviewStatus = (
                existing["review_status"]
                if existing["review_status"] in ("in_review", "resolved")
                else "pending"
            )

            cur.execute(
                """
                UPDATE query_logs
                SET
                    ticket_code = %s,
                    review_status = %s,
                    citizen_name = COALESCE(%s, citizen_name),
                    citizen_contact = COALESCE(%s, citizen_contact)
                WHERE id = %s
                RETURNING
                    id, created_at, channel, question, answer, grounded, abstained,
                    confidence, abstention_reason, retrieval_mode, reranked, only_active,
                    latency_ms, citations_json, retrieved_chunks_json, escalation_draft_json,
                    suggested_department, ticket_code, citizen_name, citizen_contact,
                    review_status, staff_notes, reviewed_at;
                """,
                (
                    ticket_code,
                    next_status,
                    citizen_name.strip() if citizen_name and citizen_name.strip() else None,
                    citizen_contact.strip() if citizen_contact and citizen_contact.strip() else None,
                    query_id,
                ),
            )
            updated = cur.fetchone()
            conn.commit()
            return self._row_to_detail(updated) if updated else None

    def update_review(
        self,
        query_id: int,
        *,
        review_status: ReviewStatus,
        staff_notes: str | None = None,
    ) -> QueryLogDetail | None:
        cleaned_notes = staff_notes.strip() if staff_notes is not None else None
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE query_logs
                SET
                    review_status = %s,
                    staff_notes = COALESCE(%s, staff_notes),
                    reviewed_at = NOW()
                WHERE id = %s
                RETURNING
                    id, created_at, channel, question, answer, grounded, abstained,
                    confidence, abstention_reason, retrieval_mode, reranked, only_active,
                    latency_ms, citations_json, retrieved_chunks_json, escalation_draft_json,
                    suggested_department, ticket_code, citizen_name, citizen_contact,
                    review_status, staff_notes, reviewed_at;
                """,
                (review_status, cleaned_notes, query_id),
            )
            updated = cur.fetchone()
            conn.commit()
            return self._row_to_detail(updated) if updated else None

    @staticmethod
    def _row_to_detail(row: dict[str, object]) -> QueryLogDetail:
        raw_citations = row.get("citations_json") or []
        raw_chunks = row.get("retrieved_chunks_json") or []
        raw_esc = row.get("escalation_draft_json")

        citations = [Citation(**c) for c in raw_citations]  # type: ignore[union-attr]
        chunks = [RetrievalResult(**ch) for ch in raw_chunks]  # type: ignore[union-attr]
        escalation = EscalationDraft(**raw_esc) if isinstance(raw_esc, dict) else None

        return QueryLogDetail(
            id=int(row["id"]),  # type: ignore[arg-type]
            created_at=row["created_at"],  # type: ignore[arg-type]
            channel=row["channel"],  # type: ignore[arg-type]
            question=str(row["question"]),
            answer=str(row["answer"]),
            grounded=bool(row["grounded"]),
            abstained=bool(row["abstained"]),
            confidence=float(row["confidence"]),  # type: ignore[arg-type]
            abstention_reason=row.get("abstention_reason"),  # type: ignore[arg-type]
            retrieval_mode=row["retrieval_mode"],  # type: ignore[arg-type]
            reranked=bool(row["reranked"]),
            only_active=bool(row["only_active"]),
            latency_ms=float(row["latency_ms"]),  # type: ignore[arg-type]
            suggested_department=row.get("suggested_department"),  # type: ignore[arg-type]
            ticket_code=row.get("ticket_code"),  # type: ignore[arg-type]
            review_status=row["review_status"],  # type: ignore[arg-type]
            citation_count=len(citations),
            citations=citations,
            retrieved_chunks=chunks,
            escalation_draft=escalation,
            citizen_name=row.get("citizen_name"),  # type: ignore[arg-type]
            citizen_contact=row.get("citizen_contact"),  # type: ignore[arg-type]
            staff_notes=row.get("staff_notes"),  # type: ignore[arg-type]
            reviewed_at=row.get("reviewed_at"),  # type: ignore[arg-type]
        )


class InMemoryQueryHistoryRepository:
    """In-memory QueryHistoryRepository for fast offline unit and FastAPI tests."""

    def __init__(self) -> None:
        self._records: dict[int, QueryLogDetail] = {}
        self._next_id = 1

    def log_query(
        self,
        response: QueryResponse,
        *,
        channel: QueryChannel = "citizen_kiosk",
        only_active: bool = True,
    ) -> int:
        qid = self._next_id
        self._next_id += 1
        initial_status: ReviewStatus = (
            "pending" if (response.abstained or response.escalation_draft is not None) else "none"
        )
        detail = QueryLogDetail(
            id=qid,
            created_at=datetime.now(UTC),
            channel=channel,
            question=response.question,
            answer=response.answer,
            grounded=response.grounded,
            abstained=response.abstained,
            confidence=response.confidence,
            abstention_reason=response.abstention_reason,
            retrieval_mode=response.retrieval_mode,
            reranked=response.reranked,
            only_active=only_active,
            latency_ms=response.latency_ms,
            suggested_department=(
                response.escalation_draft.suggested_department
                if response.escalation_draft
                else None
            ),
            ticket_code=None,
            review_status=initial_status,
            citation_count=len(response.citations),
            citations=list(response.citations),
            retrieved_chunks=list(response.retrieved_chunks),
            escalation_draft=response.escalation_draft,
        )
        self._records[qid] = detail
        return qid

    def list_queries(
        self,
        *,
        review_status: ReviewStatus | None = None,
        abstained: bool | None = None,
        channel: QueryChannel | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[QueryLogSummary]:
        items = sorted(self._records.values(), key=lambda r: (r.created_at, r.id), reverse=True)
        if review_status is not None:
            items = [r for r in items if r.review_status == review_status]
        if abstained is not None:
            items = [r for r in items if r.abstained == abstained]
        if channel is not None:
            items = [r for r in items if r.channel == channel]
        return [
            QueryLogSummary(**r.model_dump(include=set(QueryLogSummary.model_fields)))
            for r in items[offset : offset + limit]
        ]

    def get_query(self, query_id: int) -> QueryLogDetail | None:
        return self._records.get(query_id)

    def get_stats(self) -> HistoryStats:
        items = list(self._records.values())
        total = len(items)
        grounded = sum(1 for r in items if r.grounded)
        abstained = sum(1 for r in items if r.abstained)
        return HistoryStats(
            total_queries=total,
            grounded_count=grounded,
            abstained_count=abstained,
            grounded_rate=round(grounded / total, 4) if total else 0.0,
            abstention_rate=round(abstained / total, 4) if total else 0.0,
            pending_escalations=sum(1 for r in items if r.review_status == "pending"),
            in_review_escalations=sum(1 for r in items if r.review_status == "in_review"),
            resolved_escalations=sum(1 for r in items if r.review_status == "resolved"),
            avg_latency_ms=round(sum(r.latency_ms for r in items) / total, 1) if total else 0.0,
        )

    def submit_escalation(
        self,
        query_id: int,
        *,
        citizen_name: str | None = None,
        citizen_contact: str | None = None,
    ) -> QueryLogDetail | None:
        rec = self._records.get(query_id)
        if rec is None:
            return None
        ticket = rec.ticket_code or f"ESC-{rec.created_at.year}-{query_id:04d}"
        next_status: ReviewStatus = (
            rec.review_status if rec.review_status in ("in_review", "resolved") else "pending"
        )
        updated = rec.model_copy(
            update={
                "ticket_code": ticket,
                "review_status": next_status,
                "citizen_name": (
                    citizen_name.strip()
                    if citizen_name and citizen_name.strip()
                    else rec.citizen_name
                ),
                "citizen_contact": (
                    citizen_contact.strip()
                    if citizen_contact and citizen_contact.strip()
                    else rec.citizen_contact
                ),
            }
        )
        self._records[query_id] = updated
        return updated

    def update_review(
        self,
        query_id: int,
        *,
        review_status: ReviewStatus,
        staff_notes: str | None = None,
    ) -> QueryLogDetail | None:
        rec = self._records.get(query_id)
        if rec is None:
            return None
        updated = rec.model_copy(
            update={
                "review_status": review_status,
                "staff_notes": (
                    staff_notes.strip() if staff_notes is not None else rec.staff_notes
                ),
                "reviewed_at": datetime.now(UTC),
            }
        )
        self._records[query_id] = updated
        return updated
