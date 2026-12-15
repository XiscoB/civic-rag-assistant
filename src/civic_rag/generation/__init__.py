"""Grounded generation pipeline: prompts, citation verification, and escalation drafts."""

from civic_rag.generation.citations import format_citation_label, validate_and_resolve_citations
from civic_rag.generation.escalation import build_escalation_draft, suggest_department
from civic_rag.generation.prompts import build_grounded_prompts
from civic_rag.generation.service import GroundedRAGService

__all__ = [
    "GroundedRAGService",
    "build_escalation_draft",
    "build_grounded_prompts",
    "format_citation_label",
    "suggest_department",
    "validate_and_resolve_citations",
]
