"""Structured Human-in-the-Loop escalation draft builder for abstained or low-confidence queries."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from civic_rag.models import EscalationDraft, RetrievalResult

_DEPARTMENT_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        ("vado", "garaje", "acera", "bordillo", "aparcamiento", "tráfico", "trafico", "movilidad"),
        "Área de Movilidad y Vía Pública",
    ),
    (
        ("obra", "reforma", "licencia urban", "icio", "ruido", "decibelio", "escombro", "fachada"),
        "Gerencia Municipal de Urbanismo y Medio Ambiente",
    ),
    (
        ("empadron", "padrón", "padron", "certificado de residencia", "volante"),
        "Oficina de Estadística y Padrón Municipal",
    ),
    (
        ("terraza", "hosteler", "velador", "bando", "zas", "comercio"),
        "Área de Comercio y Ocupación de Vía Pública",
    ),
    (
        ("ibi", "plusval", "impuesto", "tasa", "tribut", "subvenci", "ayuda", "bonificaci", "aerotermia", "solar"),
        "Área de Hacienda, Tributos y Subvenciones",
    ),
    (
        ("piscina", "polideportivo", "deporte", "biblioteca", "cultura", "escuela", "guarder"),
        "Área de Deportes, Cultura y Servicios Ciudadanos",
    ),
)


def suggest_department(question: str) -> str:
    """Route a citizen inquiry to the most appropriate municipal department."""
    lowered = question.lower()
    for keywords, department in _DEPARTMENT_RULES:
        if any(kw in lowered for kw in keywords):
            return department
    return "Oficina de Atención Ciudadana (OAC)"


def build_escalation_draft(
    *,
    question: str,
    reason: str,
    retrieved_chunks: Sequence[RetrievalResult],
    priority: Literal["normal", "high"] = "high",
) -> EscalationDraft:
    """Create a structured escalation card ready for review by a municipal civil servant."""
    department = suggest_department(question)
    checked_sources: list[str] = []
    seen_sources: set[str] = set()
    for chunk in retrieved_chunks:
        entry = f"{chunk.title} — {chunk.section} (pág. {chunk.page})"
        if entry not in seen_sources:
            seen_sources.add(entry)
            checked_sources.append(entry)

    sources_block = (
        "; ".join(checked_sources[:3])
        if checked_sources
        else "Ningún documento vigente superó el umbral de evidencia."
    )
    draft_message = (
        f"Asunto: Derivación de consulta ciudadana — {department}\n"
        f"Consulta del ciudadano: «{question.strip()}»\n"
        f"Motivo de escalado: {reason}\n"
        f"Fuentes normativas consultadas automáticamente: {sources_block}\n"
        "Acción solicitada: Revisión por personal técnico y respuesta oficial al ciudadano."
    )
    return EscalationDraft(
        suggested_department=department,
        citizen_question=question.strip(),
        reason=reason,
        checked_sources=checked_sources,
        draft_message=draft_message,
        priority=priority,
    )
