"""FastAPI application exposing grounded municipal RAG and document management endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from civic_rag import __version__
from civic_rag.api.dependencies import AppContainer, build_default_container
from civic_rag.asr import ASRError, ASRUnavailableError
from civic_rag.embeddings import EmbeddingError
from civic_rag.ingestion import EmptyDocumentError
from civic_rag.llm import LLMError
from civic_rag.models import (
    DocumentMetadata,
    DocumentRecord,
    EscalationSubmitRequest,
    HealthResponse,
    HistoryStats,
    IngestionOutcome,
    ProviderHealth,
    QueryChannel,
    QueryLogDetail,
    QueryLogSummary,
    QueryRequest,
    QueryResponse,
    RetrievalMode,
    ReviewStatus,
    ReviewUpdateRequest,
    VoiceQueryResponse,
)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MiB guard
MAX_AUDIO_BYTES = 20 * 1024 * 1024  # 20 MiB guard
ALLOWED_AUDIO_EXTENSIONS = frozenset({".wav", ".ogg", ".mp3", ".webm", ".m4a"})
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
STATIC_DIR = WEB_DIR / "static"


def create_app(
    container: AppContainer | None = None,
    *,
    kiosk_only: bool | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    state_container: AppContainer | None = container

    def get_container() -> AppContainer:
        nonlocal state_container
        if state_container is None:
            state_container = build_default_container()
        return state_container

    if kiosk_only is not None:
        is_kiosk_only = kiosk_only
    elif container is not None:
        is_kiosk_only = container.settings.kiosk_only
    else:
        from civic_rag.config import get_settings

        is_kiosk_only = get_settings().kiosk_only

    application = FastAPI(
        title="civic-rag-assistant",
        version=__version__,
        docs_url=None if is_kiosk_only else "/docs",
        redoc_url=None if is_kiosk_only else "/redoc",
        openapi_url=None if is_kiosk_only else "/openapi.json",
        description=(
            "Production municipal RAG assistant with PostgreSQL hybrid search "
            "(pgvector + Spanish BM25 + RRF), regulatory validity control, strict citation "
            "grounding, and mandatory human-in-the-loop abstention."
        ),
    )

    def _require_admin_enabled() -> None:
        if is_kiosk_only:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Not found.",
            )

    @application.get("/api/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        deps = get_container()
        db_ok = deps.repository.check_health()
        docs_total = 0
        docs_active = 0
        if db_ok:
            try:
                docs = deps.repository.list_documents(only_active=False)
                docs_total = len(docs)
                docs_active = sum(1 for d in docs if d.vigente)
            except Exception:
                db_ok = False

        emb_ok, emb_detail = deps.check_embedding_health()
        llm_ok = deps.llm_provider.check_health()
        asr_ok, asr_detail = deps.asr_provider.check_health()
        overall = "ok" if (db_ok and emb_ok and llm_ok) else "degraded"

        return HealthResponse(
            status=overall,
            kiosk_only=is_kiosk_only,
            database_ok=db_ok,
            pgvector_ok=db_ok,
            embeddings=ProviderHealth(
                provider=deps.settings.embedding_provider,
                model=deps.embedding_provider.model_name,
                ok=emb_ok,
                detail=emb_detail,
            ),
            llm=ProviderHealth(
                provider=deps.llm_provider.provider_name,
                model=deps.llm_provider.model_name,
                ok=llm_ok,
                detail="available" if llm_ok else "unreachable or model missing",
            ),
            asr=ProviderHealth(
                provider=deps.asr_provider.provider_name,
                model=deps.asr_provider.model_name,
                ok=asr_ok,
                detail=asr_detail,
            ),
            documents_total=docs_total,
            documents_active=docs_active,
        )

    @application.get("/api/documents", response_model=list[DocumentRecord], tags=["documents"])
    def list_documents(
        only_active: Annotated[
            bool,
            Query(description="When true, return only currently active (vigente=true) revisions."),
        ] = False,
    ) -> list[DocumentRecord]:
        _require_admin_enabled()
        deps = get_container()
        try:
            return deps.repository.list_documents(only_active=only_active)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Failed to query municipal document catalog: {exc.__class__.__name__}",
            ) from exc

    @application.post(
        "/api/ingest",
        response_model=IngestionOutcome,
        status_code=status.HTTP_200_OK,
        tags=["documents"],
    )
    async def ingest_document(
        file: Annotated[UploadFile, File(description="Municipal regulation or procedure PDF.")],
        title: Annotated[str, Form(min_length=1, max_length=300)],
        doc_family: Annotated[str, Form(min_length=1, max_length=120)],
        year: Annotated[int, Form(ge=1900, le=2100)],
    ) -> IngestionOutcome:
        _require_admin_enabled()
        filename = (file.filename or "").strip()
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only PDF files (.pdf) are supported for municipal document ingestion.",
            )

        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF file is empty.",
            )
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Uploaded PDF exceeds maximum allowed size ({MAX_UPLOAD_BYTES // (1024 * 1024)} MiB).",
            )

        deps = get_container()
        metadata = DocumentMetadata(
            title=title.strip(),
            doc_family=doc_family.strip(),
            year=year,
            source_filename=filename,
        )
        try:
            return deps.ingestion_service.ingest_pdf_bytes(raw_bytes, metadata=metadata)
        except EmptyDocumentError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc
        except EmbeddingError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Embedding provider unavailable during ingestion: {exc}",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not parse or ingest PDF '{filename}': {exc.__class__.__name__}",
            ) from exc

    @application.post("/api/query", response_model=QueryResponse, tags=["rag"])
    def query_rag(payload: QueryRequest) -> QueryResponse:
        deps = get_container()
        effective_payload = (
            payload.model_copy(update={"only_active": True, "channel": "citizen_kiosk"})
            if is_kiosk_only
            else payload
        )
        try:
            response = deps.rag_service.query(effective_payload)
        except (EmbeddingError, LLMError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Model provider unavailable: {exc}",
            ) from exc

        try:
            query_id = deps.history_repository.log_query(
                response,
                channel=effective_payload.channel,
                only_active=effective_payload.only_active,
            )
            response = response.model_copy(update={"query_id": query_id})
        except Exception:
            # Never discard a verified grounded response if audit logging fails transiently
            pass
        return response

    @application.post("/api/query/voice", response_model=VoiceQueryResponse, tags=["voice"])
    async def query_voice(
        audio: Annotated[
            UploadFile,
            File(description="Audio clip (.wav, .ogg, .mp3, .webm, .m4a) with citizen query."),
        ],
        top_k: Annotated[int, Form(ge=1, le=20)] = 5,
        mode: Annotated[RetrievalMode, Form()] = "hybrid",
        only_active: Annotated[bool, Form()] = True,
        rerank: Annotated[bool | None, Form()] = None,
    ) -> VoiceQueryResponse:
        deps = get_container()
        if not deps.asr_provider.enabled:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Voice ASR is disabled. Install optional extra `uv sync --extra voice` "
                    "and set `ASR_ENABLED=true` in `.env`."
                ),
            )

        filename = (audio.filename or "").strip()
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_AUDIO_EXTENSIONS:
            allowed_str = ", ".join(sorted(ALLOWED_AUDIO_EXTENSIONS))
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported audio format '{suffix or 'unknown'}'. Allowed: {allowed_str}.",
            )

        raw_bytes = await audio.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty.",
            )
        if len(raw_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Audio file exceeds maximum allowed size ({MAX_AUDIO_BYTES // (1024 * 1024)} MiB).",
            )

        try:
            transcription = deps.asr_provider.transcribe_bytes(raw_bytes, filename=filename)
        except ASRUnavailableError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc
        except ASRError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        if not transcription.text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pudo transcribir texto del audio proporcionado.",
            )

        effective_only_active = True if is_kiosk_only else only_active
        try:
            rag_result = deps.rag_service.query(
                QueryRequest(
                    question=transcription.text,
                    top_k=top_k,
                    mode=mode,
                    only_active=effective_only_active,
                    rerank=rerank,
                    channel="voice",
                )
            )
        except (EmbeddingError, LLMError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Model provider unavailable: {exc}",
            ) from exc

        try:
            query_id = deps.history_repository.log_query(
                rag_result,
                channel="voice",
                only_active=effective_only_active,
            )
            rag_result = rag_result.model_copy(update={"query_id": query_id})
        except Exception:
            pass

        return VoiceQueryResponse(transcription=transcription, rag=rag_result)

    @application.get("/api/history/stats", response_model=HistoryStats, tags=["history"])
    def history_stats() -> HistoryStats:
        _require_admin_enabled()
        deps = get_container()
        try:
            return deps.history_repository.get_stats()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Failed to compute query history stats: {exc.__class__.__name__}",
            ) from exc

    @application.get("/api/history", response_model=list[QueryLogSummary], tags=["history"])
    def list_history(
        review_status: Annotated[ReviewStatus | None, Query()] = None,
        abstained: Annotated[bool | None, Query()] = None,
        channel: Annotated[QueryChannel | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[QueryLogSummary]:
        _require_admin_enabled()
        deps = get_container()
        try:
            return deps.history_repository.list_queries(
                review_status=review_status,
                abstained=abstained,
                channel=channel,
                limit=limit,
                offset=offset,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Failed to load query history: {exc.__class__.__name__}",
            ) from exc

    @application.get("/api/history/{query_id}", response_model=QueryLogDetail, tags=["history"])
    def get_history_detail(query_id: int) -> QueryLogDetail:
        _require_admin_enabled()
        deps = get_container()
        record = deps.history_repository.get_query(query_id)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Query log #{query_id} not found.",
            )
        return record

    @application.post(
        "/api/history/{query_id}/escalate",
        response_model=QueryLogDetail,
        tags=["history"],
    )
    def escalate_history_query(
        query_id: int,
        payload: EscalationSubmitRequest,
    ) -> QueryLogDetail:
        deps = get_container()
        updated = deps.history_repository.submit_escalation(
            query_id,
            citizen_name=payload.citizen_name,
            citizen_contact=payload.citizen_contact,
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Query log #{query_id} not found.",
            )
        return updated

    @application.patch(
        "/api/history/{query_id}/review",
        response_model=QueryLogDetail,
        tags=["history"],
    )
    def review_history_query(
        query_id: int,
        payload: ReviewUpdateRequest,
    ) -> QueryLogDetail:
        _require_admin_enabled()
        deps = get_container()
        updated = deps.history_repository.update_review(
            query_id,
            review_status=payload.review_status,
            staff_notes=payload.staff_notes,
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Query log #{query_id} not found.",
            )
        return updated

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/", include_in_schema=False)
    def citizen_kiosk_ui() -> FileResponse:
        kiosk_path = WEB_DIR / "kiosk.html"
        if not kiosk_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Citizen Kiosk UI assets not found.",
            )
        return FileResponse(kiosk_path, media_type="text/html; charset=utf-8")

    @application.get("/admin", include_in_schema=False)
    def management_console_ui() -> FileResponse:
        _require_admin_enabled()
        admin_path = WEB_DIR / "admin.html"
        if not admin_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Management Console UI assets not found.",
            )
        return FileResponse(admin_path, media_type="text/html; charset=utf-8")

    return application


app = create_app()
