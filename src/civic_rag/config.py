"""Application configuration loaded from environment variables and optional .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for database, embeddings, LLM, retrieval, and optional extras."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default="postgresql://civic:civic@localhost:5434/civic_rag",
        description="PostgreSQL connection URI (local Docker or managed Neon Postgres).",
    )

    # Embeddings
    embedding_provider: Literal["ollama", "openai_compatible", "mock"] = Field(
        default="ollama",
        description="Embedding backend provider.",
    )
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Base URL for local Ollama server.",
    )
    embedding_model: str = Field(
        default="bge-m3",
        description="Embedding model name.",
    )
    embedding_dimensions: int = Field(
        default=1024,
        ge=8,
        le=4096,
        description="Expected embedding vector dimensionality.",
    )
    embedding_timeout_seconds: float = Field(
        default=60.0,
        gt=0,
        description="HTTP timeout for embedding calls.",
    )
    embedding_batch_size: int = Field(
        default=16,
        ge=1,
        le=256,
        description="Number of texts embedded per provider request.",
    )
    embedding_api_base_url: str = Field(
        default="",
        description="OpenAI-compatible embeddings API base URL (server-side only).",
    )
    embedding_api_key: str = Field(
        default="",
        description="OpenAI-compatible embeddings API key (server-side only).",
    )

    # LLM
    llm_provider: Literal["ollama", "openai_compatible", "mock"] = Field(
        default="ollama",
    )
    llm_model: str = Field(default="qwen2.5:7b-instruct")
    llm_temperature: float | None = Field(
        default=0.0,
        ge=0.0,
        le=2.0,
        description="Optional sampling temperature. Set empty/None for models that reject temperature.",
    )
    llm_timeout_seconds: float = Field(default=60.0, gt=0)
    llm_api_base_url: str = Field(default="")
    llm_api_key: str = Field(default="")

    # Chunking
    chunk_max_chars: int = Field(
        default=1400,
        ge=200,
        le=8000,
        description="Maximum character length before splitting an oversized article.",
    )
    chunk_overlap_chars: int = Field(
        default=180,
        ge=0,
        le=1000,
        description="Overlap length used when splitting oversized articles.",
    )

    # Hybrid retrieval, reranking & grounding
    retrieval_top_k_vector: int = Field(default=10, ge=1, le=100)
    retrieval_top_k_bm25: int = Field(default=10, ge=1, le=100)
    retrieval_top_k_final: int = Field(default=5, ge=1, le=50)
    rrf_k: int = Field(default=60, ge=1, le=500)
    min_evidence_rrf_score: float = Field(default=0.012, ge=0.0)
    min_evidence_vector_score: float = Field(
        default=0.54,
        ge=0.0,
        le=1.0,
        description="Minimum top cosine similarity required before invoking grounded generation.",
    )
    low_confidence_threshold: float = Field(default=0.55, ge=0.0, le=1.0)
    reranker_mode: Literal["none", "heuristic", "llm"] = Field(
        default="none",
        description="Optional post-RRF reranker strategy.",
    )

    # Deployment & Security mode
    kiosk_only: bool = Field(
        default=False,
        description=(
            "When true (or via `civic_rag.cli serve --kiosk`), disables /admin, /docs, "
            "ingestion, and history/review endpoints and enforces only_active=true."
        ),
    )

    # Optional Voice / ASR (requires `uv sync --extra voice`)
    asr_enabled: bool = Field(
        default=False,
        description="Enable optional local speech-to-text via faster-whisper.",
    )
    asr_model_size: str = Field(
        default="small",
        description="faster-whisper model size (tiny, base, small, medium, large-v3).",
    )
    asr_language: str = Field(
        default="es",
        description="BCP-47 language code for municipal voice transcription.",
    )
    asr_device: Literal["auto", "cuda", "cpu"] = Field(
        default="auto",
        description="Preferred compute device; 'auto' tries CUDA then falls back to CPU.",
    )
    asr_hotwords: str = Field(
        default=(
            "vado,empadronamiento,declaración responsable,IBI,plusvalía,"
            "licencia de obra menor,ordenanza fiscal,terraza,sede electrónica"
        ),
        description="Comma-separated short list of municipal domain hotwords for context biasing.",
    )

    @field_validator("llm_temperature", mode="before")
    @classmethod
    def _empty_temp_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
