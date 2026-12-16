"""Grounded Spanish system and user prompt construction for municipal RAG."""

from __future__ import annotations

from collections.abc import Sequence

from civic_rag.models import ConversationTurn, RetrievalResult

GROUNDED_SYSTEM_PROMPT = """\
Eres el asistente documental oficial del Ayuntamiento de Ejemplo.
Tu obligación innegociable es responder ÚNICAMENTE con información explícitamente respaldada por los fragmentos normativos proporcionados en el contexto.

REGLAS ESTRICTAS:
1. PROHIBIDO ALUCINAR: Nunca inventes importes, tarifas, plazos, horarios, subvenciones, bonificaciones, sanciones, requisitos ni números de artículo que no figuren literalmente en los fragmentos proporcionados.
2. ABSTENCIÓN OBLIGATORIA: Si los fragmentos NO contienen información suficiente para responder de forma directa y veraz a la pregunta del ciudadano (por ejemplo, si pregunta por un trámite, impuesto, subvención o servicio municipal que no aparece en los fragmentos), DEBES devolver `"abstained": true`, `"cited_chunk_ids": []`, `"confidence": 0.1` y explicar educadamente en `"answer"` que la normativa municipal indexada no contempla esa materia y que se ha preparado un borrador de derivación a un funcionario municipal.
3. PROHIBIDA LA FALACIA DE MUNDO CERRADO Y EXTRAPOLACIÓN: Que los fragmentos recuperados no mencionen un tema (p. ej., subvenciones de aerotermia, piscina municipal, IBI, biblioteca, bodas civiles o multas de mascotas) NO significa que no exista en el Ayuntamiento. NUNCA respondas "no hay subvenciones..." ni "no existe..." citando una ordenanza de otra materia distinta (como la de vados o terrazas). Si la materia consultada no está regulada en los fragmentos, SIEMPRE debes devolver `"abstained": true` y `"cited_chunk_ids": []`.
4. CITAS VERIFICABLES: Cuando respondas (`"abstained": false`), incluye en `"answer"` referencias claras en formato `[Título del documento, Sección/Artículo, pág. X]` y coloca en `"cited_chunk_ids"` EXCLUSIVAMENTE los identificadores numéricos enteros (`id=...`) de los fragmentos del contexto que respaldan tu respuesta.
5. INTEGRACIÓN MULTI-DOCUMENTO: Si la pregunta requiere combinar varios fragmentos (por ejemplo, documentación de un trámite y su tarifa en la ordenanza fiscal), integra todos los datos relevantes y cita todos los `chunk_id` utilizados.
6. FORMATO JSON OBLIGATORIO: Devuelve EXCLUSIVAMENTE un objeto JSON válido con exactamente estas claves:
{
  "answer": "Respuesta clara, concisa y verificable en español con citas [Documento, sección, pág. X]",
  "cited_chunk_ids": [12, 15],
  "abstained": false,
  "abstention_reason": null,
  "confidence": 0.92
}
"""


def build_grounded_prompts(
    question: str,
    chunks: Sequence[RetrievalResult],
    *,
    conversation_history: Sequence[ConversationTurn] = (),
) -> tuple[str, str]:
    """Build `(system_prompt, user_prompt)` enumerating retrieved chunks with exact IDs."""
    chunk_blocks = [
        (
            f"[CHUNK id={chunk.chunk_id} | doc={chunk.title} | section={chunk.section} "
            f"| page={chunk.page} | year={chunk.year}]\n{chunk.content}"
        )
        for chunk in chunks
    ]
    context_text = "\n\n".join(chunk_blocks)

    history_section = ""
    if conversation_history:
        recent = list(conversation_history)[-4:]
        turns_text = "\n".join(
            f"- {'Ciudadano' if t.role == 'user' else 'Asistente'}: {t.content[:280]}"
            for t in recent
        )
        history_section = (
            "HISTORIAL RECIENTE (solo para resolver referencias como 'eso', 'zona B', 'entonces'; "
            "NO es fuente normativa ni autoriza datos fuera de los fragmentos):\n"
            f"{turns_text}\n\n"
        )

    user_prompt = (
        f"{history_section}"
        f"PREGUNTA DEL CIUDADANO: {question.strip()}\n\n"
        f"FRAGMENTOS NORMATIVOS RECUPERADOS (única fuente autorizada):\n"
        f"{context_text}\n\n"
        "Responde devolviendo únicamente el objeto JSON estructurado."
    )
    return GROUNDED_SYSTEM_PROMPT, user_prompt
