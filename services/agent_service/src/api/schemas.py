"""
DTOs de entrada e saída da API do agent_service — Pydantic v2.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Request ───────────────────────────────────────────────────────────────────

class AnalyzeJobRequest(BaseModel):
    """
    Corpo da requisição POST /analyze.
    O Gradio envia os IDs após confirmar que Job está INDEXED.
    """
    job_id:     str = Field(..., description="UUID da Job a analisar")
    profile_id: str = Field(..., description="UUID do Profile do candidato")
    top_k:      int = Field(default=5, ge=1, le=20, description="Chunks por categoria na busca vetorial")


# ── Response ──────────────────────────────────────────────────────────────────

class GapResponse(BaseModel):
    """Lacuna identificada entre perfil e requisito da vaga."""
    skill:       str
    description: str
    severity:    str


class AnalyzeJobResponse(BaseModel):
    """
    Resposta de POST /analyze.
    Contém score, recommendation, gaps e details para o Gradio exibir o relatório.
    """
    analysis_id:    str
    job_id:         str
    profile_id:     str
    score:          float
    recommendation: str
    gaps:           list[GapResponse]
    details:        dict


# ── Error ─────────────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Formato padrão de erro."""
    detail: str