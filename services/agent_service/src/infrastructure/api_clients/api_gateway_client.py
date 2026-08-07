"""
API Client do api-gateway — funções para cada endpoint.

Cada função recebe `token` (JWT do AgentState) para autenticar
as chamadas ao api-gateway. O token vem do AgentState.user_id
que é o sub do Keycloak injetado a cada turno da conversa.

Os nós do LangGraph chamam essas funções passando o token:
    result = await create_profile(input_data, token=state["user_id"])
"""

from __future__ import annotations

import logging

from src.infrastructure.api_clients.dtos import (
    AppendProfileInput,
    AppendProfileOutput,
    CreateJobInput,
    CreateJobOutput,
    CreateProfileInput,
    CreateProfileOutput,
    DeleteJobOutput,
    DeleteProfileOutput,
    GetJobStatusOutput,
    GetProfileOutput,
)
from src.infrastructure.api_clients.http_client import (
    create_http_client,
    encode_base64,
    raise_for_status,
)

logger = logging.getLogger(__name__)


# ── Profile ───────────────────────────────────────────────────────────────────

async def create_profile(
    input_data: CreateProfileInput,
    token:      str,
) -> CreateProfileOutput:
    """POST /profile — cria ou substitui o perfil profissional."""
    async with create_http_client(token) as client:
        logger.info("Chamando POST /profile")
        response = await client.post(
            "/profile",
            json={"text": encode_base64(input_data.text)},
        )
        raise_for_status(response)
        data = response.json()

    return CreateProfileOutput(
        profile_id=data["profile_id"],
        status=data["status"],
        is_new_profile=data.get("is_new_profile", False),
    )


async def append_profile(
    input_data: AppendProfileInput,
    token:      str,
) -> AppendProfileOutput:
    """POST /profile/append — adiciona conteúdo ao perfil existente."""
    async with create_http_client(token) as client:
        logger.info("Chamando POST /profile/append")
        response = await client.post(
            "/profile/append",
            json={"text": encode_base64(input_data.text)},
        )
        raise_for_status(response)
        data = response.json()

    return AppendProfileOutput(
        profile_id=data["profile_id"],
        status=data["status"],
        is_new_profile=data.get("is_new_profile", False),
    )


async def get_profile(token: str) -> GetProfileOutput:
    """GET /profile — consulta o perfil atual."""
    async with create_http_client(token) as client:
        logger.info("Chamando GET /profile")
        response = await client.get("/profile")
        raise_for_status(response)
        data = response.json()

    return GetProfileOutput(
        profile_id=data["profile_id"],
        status=data["status"],
        total_chunks=data.get("total_chunks"),
        error_reason=data.get("error_reason"),
    )


async def delete_profile(token: str) -> DeleteProfileOutput:
    """DELETE /profile — remove o perfil e dispara limpeza do PGVector."""
    async with create_http_client(token) as client:
        logger.info("Chamando DELETE /profile")
        response = await client.delete("/profile")
        raise_for_status(response)
        data = response.json()

    return DeleteProfileOutput(
        profile_id=data["profile_id"],
        deleted=data["deleted"],
    )


# ── Jobs ──────────────────────────────────────────────────────────────────────

async def create_job(
    input_data: CreateJobInput,
    token:      str,
) -> CreateJobOutput:
    """POST /jobs — cadastra nova vaga para indexação."""
    async with create_http_client(token) as client:
        logger.info("Chamando POST /jobs | title=%s", input_data.title)
        response = await client.post(
            "/jobs",
            json={
                "company":       input_data.company,
                "title":         input_data.title,
                "original_text": encode_base64(input_data.original_text),
            },
        )
        raise_for_status(response)
        data = response.json()

    return CreateJobOutput(
        job_id=data["job_id"],
        status=data["status"],
    )


async def get_job_status(job_id: str, token: str) -> GetJobStatusOutput:
    """GET /jobs/{job_id}/status — consulta status de indexação da vaga."""
    async with create_http_client(token) as client:
        logger.info("Chamando GET /jobs/%s/status", job_id)
        response = await client.get(f"/jobs/{job_id}/status")
        raise_for_status(response)
        data = response.json()

    return GetJobStatusOutput(
        job_id=data["job_id"],
        status=data["status"],
        error_reason=data.get("error_reason"),
    )


async def delete_job(job_id: str, token: str) -> DeleteJobOutput:
    """DELETE /jobs/{job_id} — remove a vaga."""
    async with create_http_client(token) as client:
        logger.info("Chamando DELETE /jobs/%s", job_id)
        response = await client.delete(f"/jobs/{job_id}")
        raise_for_status(response)
        data = response.json()

    return DeleteJobOutput(
        job_id=data["job_id"],
        deleted=data["deleted"],
    )