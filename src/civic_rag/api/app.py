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
    HealthResponse,
    IngestionOutcome,
    ProviderHealth,
    QueryRequest,
    QueryResponse,
    RetrievalMode,
    VoiceQueryResponse,
)

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MiB guard
MAX_AUDIO_BYTES = 20 * 1024 * 1024  # 20 MiB guard
ALLOWED_AUDIO_EXTENSIONS = frozenset({".wav", ".ogg", ".mp3", ".webm", ".m4a"})
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
STATIC_DIR = WEB_DIR / "static"


def create_app(container: AppContainer | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    application = FastAPI(
        title="civic-rag-assistant",
        version=__version__,
        description=(
            "Production municipal RAG assistant with PostgreSQL hybrid search "
            "(pgvector + Spanish BM25 + RRF), regulatory validity control, strict citation "
            "grounding, and mandatory human-in-the-loop abstention."
        ),
    )

    state_container: AppContainer | None = container

    def get_container() -> AppContainer:
        nonlocal state_container
        if state_container is None:
            state_container = build_default_container()
        return state_container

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
        try:
            return deps.rag_service.query(payload)
        except (EmbeddingError, LLMError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Model provider unavailable: {exc}",
            ) from exc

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

        try:
            rag_result = deps.rag_service.query(
                QueryRequest(
                    question=transcription.text,
                    top_k=top_k,
                    mode=mode,
                    only_active=only_active,
                    rerank=rerank,
                )
            )
        except (EmbeddingError, LLMError) as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Model provider unavailable: {exc}",
            ) from exc

        return VoiceQueryResponse(transcription=transcription, rag=rag_result)

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/", include_in_schema=False)
    def inspector_ui() -> FileResponse:
        index_path = WEB_DIR / "index.html"
        if not index_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Inspector UI assets not found.",
            )
        return FileResponse(index_path, media_type="text/html; charset=utf-8")

    return application


app = create_app()
