"""
DTOs de entrada e saída da API do agent_service — Pydantic v2.
"""

from __future__ import annotations

import base64
from pydantic import BaseModel, Field
from pydantic import BaseModel, Field, field_validator

# ── /chat ───────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)

    @field_validator("message", mode="before")
    @classmethod
    def decode_base64(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        try:
            return base64.b64decode(v.encode()).decode("utf-8")
        except Exception as e:
            raise ValueError("O campo 'message' deve ser encodado em Base64.") from e


class ChatResponse(BaseModel):
    profile_id:   str | None = None
    response:     str
    intent:       str | None = None
    job_count:    int        = 0
    has_analysis: bool       = False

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

# ── /session ──────────────────────────────────────────────────────────────────
class SessionResponse(BaseModel):
    """Dados mínimos para preencher o sidebar do Gradio."""
    profile_id:   str | None = None
    job_count:    int        = 0
    has_analysis: bool       = False

# ── Error ─────────────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Formato padrão de erro."""
    detail: str