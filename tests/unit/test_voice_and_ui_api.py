"""FastAPI TestClient tests for POST /api/query/voice and Technical RAG Inspector UI routes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from tests.unit.test_api import FullInMemoryRepository

from civic_rag.api import AppContainer, create_app
from civic_rag.asr import ASRProvider, DisabledASRProvider, MockASRProvider
from civic_rag.config import Settings
from civic_rag.embeddings import DeterministicHashEmbeddingProvider
from civic_rag.generation import GroundedRAGService
from civic_rag.ingestion import IngestionService
from civic_rag.llm import DeterministicMockLLMProvider
from civic_rag.retrieval import HybridRetriever


def _build_client(asr_provider: ASRProvider | None = None) -> TestClient:
    settings = Settings(
        embedding_provider="mock",
        embedding_dimensions=64,
        llm_provider="mock",
        min_evidence_vector_score=0.05,
    )
    repo = FullInMemoryRepository()
    embedder = DeterministicHashEmbeddingProvider(dimensions=64)
    llm = DeterministicMockLLMProvider()
    ingestion = IngestionService(repository=repo, embedding_provider=embedder)
    retriever = HybridRetriever(repository=repo, embedding_provider=embedder)
    rag = GroundedRAGService(
        retriever=retriever,
        llm_provider=llm,
        min_evidence_vector_score=0.05,
    )
    container = AppContainer(
        settings=settings,
        repository=repo,
        embedding_provider=embedder,
        llm_provider=llm,
        ingestion_service=ingestion,
        retriever=retriever,
        rag_service=rag,
        asr_provider=asr_provider or DisabledASRProvider(),
    )
    # Seed 2026 vados ordinance so voice query retrieves grounded chunks
    pdf_2026 = Path("sample_docs/ordenanza_fiscal_vados_2026.pdf").read_bytes()
    client = TestClient(create_app(container))
    client.post(
        "/api/ingest",
        files={"file": ("ordenanza_fiscal_vados_2026.pdf", pdf_2026, "application/pdf")},
        data={
            "title": "Ordenanza Fiscal Reguladora de la Tasa de Vados (Ejercicio 2026)",
            "doc_family": "ordenanza_fiscal_vados",
            "year": "2026",
        },
    )
    return client


def test_voice_endpoint_returns_503_when_asr_disabled_while_core_health_is_ok() -> None:
    client = _build_client(asr_provider=DisabledASRProvider())

    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["asr"]["ok"] is False
    assert health["asr"]["provider"] == "disabled"

    resp = client.post(
        "/api/query/voice",
        files={"audio": ("consulta.wav", b"RIFF0000WAVE", "audio/wav")},
    )
    assert resp.status_code == 503
    assert "extra voice" in resp.json()["detail"]


def test_voice_endpoint_transcribes_and_runs_grounded_rag() -> None:
    mock_asr = MockASRProvider(
        transcript="¿Cuál es la tarifa anual del vado permanente en Zona A?",
        hotwords="vado, ordenanza fiscal",
        device_used="cpu",
    )
    client = _build_client(asr_provider=mock_asr)

    health = client.get("/api/health").json()
    assert health["status"] == "ok"
    assert health["asr"]["ok"] is True

    resp = client.post(
        "/api/query/voice",
        files={"audio": ("vado.ogg", b"OggS-fake-audio", "audio/ogg")},
        data={"mode": "hybrid", "top_k": "5", "only_active": "true"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["transcription"]["text"] == "¿Cuál es la tarifa anual del vado permanente en Zona A?"
    assert body["transcription"]["hotwords_applied"] == ["vado", "ordenanza fiscal"]
    assert body["rag"]["grounded"] is True
    assert body["rag"]["abstained"] is False
    assert len(body["rag"]["citations"]) >= 1


def test_voice_endpoint_validates_format_empty_bytes_and_silent_transcript() -> None:
    client = _build_client(asr_provider=MockASRProvider(transcript="tarifa vado"))

    bad_ext = client.post(
        "/api/query/voice",
        files={"audio": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    empty_audio = client.post(
        "/api/query/voice",
        files={"audio": ("empty.wav", b"", "audio/wav")},
    )
    assert empty_audio.status_code == 400

    silent_client = _build_client(asr_provider=MockASRProvider(transcript="   "))
    silent_resp = silent_client.post(
        "/api/query/voice",
        files={"audio": ("silent.wav", b"RIFF0000WAVE", "audio/wav")},
    )
    assert silent_resp.status_code == 400


def test_inspector_ui_routes_serve_html_css_js_with_zero_api_key_inputs() -> None:
    client = _build_client()

    kiosk_resp = client.get("/")
    assert kiosk_resp.status_code == 200
    assert "text/html" in kiosk_resp.headers["content-type"]
    kiosk_html = kiosk_resp.text
    assert "Asistente de Atención Ciudadana" in kiosk_html
    assert 'href="/admin"' in kiosk_html
    assert "api_key" not in kiosk_html.lower()
    assert "api key" not in kiosk_html.lower()

    admin_resp = client.get("/admin")
    assert admin_resp.status_code == 200
    assert "text/html" in admin_resp.headers["content-type"]
    admin_html = admin_resp.text
    assert "Gestión, Auditoría e Inspector Técnico RAG" in admin_html
    assert 'data-preset="vado-multidoc"' in admin_html
    assert 'data-preset="trampa-abstencion"' in admin_html
    assert "api_key" not in admin_html.lower()

    css_resp = client.get("/static/styles.css")
    assert css_resp.status_code == 200
    assert "color-scheme: light dark" in css_resp.text

    kiosk_js = client.get("/static/kiosk.js")
    assert kiosk_js.status_code == 200
    assert "innerHTML" not in kiosk_js.text

    admin_js = client.get("/static/admin.js")
    assert admin_js.status_code == 200
    assert "PRESET_QUERIES" in admin_js.text
    assert "innerHTML" not in admin_js.text
