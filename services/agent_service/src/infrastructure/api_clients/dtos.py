"""
DTOs de entrada e saída para as chamadas ao api-gateway.

Esses DTOs são contratos internos entre o agent_service e o api-gateway.
Separados dos schemas FastAPI — o agent_service não depende do api-gateway
diretamente, apenas do contrato HTTP definido aqui.
"""

from __future__ import annotations

from dataclasses import dataclass


# ── Profile ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class CreateProfileInput:
    """Input para POST /profile."""
    text: str  # texto já decodificado — o client faz o encode Base64


@dataclass(frozen=True)
class CreateProfileOutput:
    """Output de POST /profile."""
    profile_id:     str
    status:         str
    is_new_profile: bool


@dataclass(frozen=True)
class AppendProfileInput:
    """Input para POST /profile/append."""
    text: str  # texto já decodificado — o client faz o encode Base64


@dataclass(frozen=True)
class AppendProfileOutput:
    """Output de POST /profile/append."""
    profile_id:     str
    status:         str
    is_new_profile: bool


@dataclass(frozen=True)
class GetProfileOutput:
    """Output de GET /profile."""
    profile_id:   str
    status:       str
    total_chunks: int | None
    error_reason: str | None


@dataclass(frozen=True)
class DeleteProfileOutput:
    """Output de DELETE /profile."""
    profile_id: str
    deleted:    bool


# ── Jobs ──────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class CreateJobInput:
    """Input para POST /jobs."""
    company:       str
    title:         str
    original_text: str  # texto já decodificado — o client faz o encode Base64


@dataclass(frozen=True)
class CreateJobOutput:
    """Output de POST /jobs."""
    job_id:  str
    status:  str


@dataclass(frozen=True)
class GetJobStatusOutput:
    """Output de GET /jobs/{job_id}/status."""
    job_id:       str
    status:       str
    error_reason: str | None


@dataclass(frozen=True)
class DeleteJobOutput:
    """Output de DELETE /jobs/{job_id}."""
    job_id:  str
    deleted: bool


# ── Exceções ──────────────────────────────────────────────────────────────────

class ApiGatewayError(Exception):
    """Erro genérico ao chamar o api-gateway."""
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail      = detail
        super().__init__(f"api-gateway retornou {status_code}: {detail}")


class ApiGatewayNotFoundError(ApiGatewayError):
    """Recurso não encontrado no api-gateway (404)."""


class ApiGatewayUnprocessableError(ApiGatewayError):
    """Entidade não processável — validação falhou (422)."""


class ApiGatewayUnavailableError(ApiGatewayError):
    """api-gateway indisponível (503) ou timeout de conexão."""