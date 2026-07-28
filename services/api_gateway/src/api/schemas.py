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
import base64
import unicodedata

from pydantic import BaseModel, Field, field_validator


# ── Base ───────────────────────────────────────────────────────────────

class Base64Request(BaseModel):
    """
    Base para requests que recebem o campo 'text' encodado em Base64.
 
    O JSON parser do Python rejeita caracteres de controle de PDFs e editores
    de texto. O encode Base64 no cliente resolve o problema na fronteira HTTP.
 
    Como encodar:
        Python:  base64.b64encode(texto.encode()).decode()
        Browser: btoa(unescape(encodeURIComponent(texto)))
 
    O decode acontece automaticamente via field_validator antes de qualquer
    validação de negócio — subclasses recebem o texto já decodificado.
    """

    text: str = Field(..., min_length=100)

    @field_validator("text", mode="before")
    @classmethod
    def decode_base64(cls, v: str) -> str:
        """
        Decodifica text de Base64 para string UTF-8.
        Se não for Base64 válido, aceita o texto direto (retrocompatibilidade).
        """
        if not isinstance(v, str):
            return v
        try:
            return base64.b64decode(v.encode()).decode("utf-8")
        except Exception:
            return v


# ── Job Schemas ───────────────────────────────────────────────────────────────

class CreateJobRequest(BaseModel):
    """
    Corpo da requisição POST /jobs.
    original_text deve ser enviado encodado em Base64.
    """
    company:       str = Field(..., min_length=1, description="Nome da empresa")
    title:         str = Field(..., min_length=1, description="Título da vaga")
    original_text: str = Field(..., min_length=1, description="Descrição da vaga encodada em Base64")
 
    @field_validator("original_text", mode="before")
    @classmethod
    def decode_base64(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        try:
            return base64.b64decode(v.encode()).decode("utf-8")
        except Exception:
            return v
 
    @field_validator("company", "title", mode="before")
    @classmethod
    def sanitize_text(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        return "".join(
            ch for ch in v
            if ch == "\n" or ch == "\t" or not unicodedata.category(ch).startswith("C")
        )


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

class UpdateProfileRequest(Base64Request):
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

class AppendProfileRequest(Base64Request):
    """
    Corpo da requisição POST /profile/append.
    text deve ser enviado encodado em Base64.
    Adiciona conteúdo ao perfil existente sem substituir o anterior.
    """
    text: str = Field(..., min_length=1, description="Conteúdo a adicionar ao perfil (encodado em Base64)")
 
 
 
class AppendProfileResponse(BaseModel):
    """Resposta de POST /profile/append."""
    profile_id:     str
    status:         str
    is_new_profile: bool
# ── Error Schema ──────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Formato padrão de erro para todos os endpoints."""
    detail: str