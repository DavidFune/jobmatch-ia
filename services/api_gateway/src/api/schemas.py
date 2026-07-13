"""
DTOs de entrada e saída da API — Pydantic v2.

Responsabilidade:
- Validar e deserializar o corpo das requisições HTTP
- Serializar os outputs dos use cases para JSON
- Nunca expõem objetos de domínio diretamente

Separação intencional:
- CreateJobInput (application) ≠ CreateJobRequest (api)
  O schema da API pode evoluir sem afetar o use case e vice-versa.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── Job Schemas ───────────────────────────────────────────────────────────────

class CreateJobRequest(BaseModel):
    """Corpo da requisição POST /jobs."""
    company:       str = Field(..., min_length=1, description="Nome da empresa")
    title:         str = Field(..., min_length=1, description="Título da vaga")
    original_text: str = Field(..., min_length=1, description="Descrição completa da vaga")


class CreateJobResponse(BaseModel):
    """Resposta de POST /jobs."""
    job_id: str
    status: str


class JobSummaryResponse(BaseModel):
    """Item da lista retornada por GET /jobs."""
    job_id:  str
    company: str
    title:   str
    status:  str


class JobStatusResponse(BaseModel):
    """Resposta de GET /jobs/{job_id}/status."""
    job_id:       str
    status:       str
    error_reason: str | None = None


class DeleteJobResponse(BaseModel):
    """Resposta de DELETE /jobs/{job_id}."""
    job_id:  str
    deleted: bool


# ── Profile Schemas ───────────────────────────────────────────────────────────

class UpdateProfileRequest(BaseModel):
    """Corpo da requisição POST /profile."""
    text: str = Field(..., min_length=1, description="Conteúdo profissional completo")


class UpdateProfileResponse(BaseModel):
    """Resposta de POST /profile."""
    profile_id:     str
    status:         str
    is_new_profile: bool


class GetProfileResponse(BaseModel):
    """Resposta de GET /profile."""
    profile_id:   str
    status:       str
    total_chunks: int | None = None
    error_reason: str | None = None


class DeleteProfileResponse(BaseModel):
    """Resposta de DELETE /profile."""
    profile_id: str
    deleted:    bool


# ── Error Schema ──────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Formato padrão de erro para todos os endpoints."""
    detail: str