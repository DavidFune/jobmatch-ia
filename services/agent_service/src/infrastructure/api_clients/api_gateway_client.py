"""
API Client do api-gateway — funções para cada endpoint.

Cada função:
1. Recebe um DTO de input
2. Chama o endpoint correto via httpx
3. Retorna um DTO de output
4. Lança exceção específica em caso de erro

Os nós do LangGraph chamam essas funções diretamente —
sem conhecer detalhes de HTTP, headers ou encoding.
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

async def create_profile(input_data: CreateProfileInput) -> CreateProfileOutput:
    """
    POST /profile — cria ou substitui o perfil profissional.
    O texto é encodado em Base64 antes de enviar.
    """
    async with create_http_client() as client:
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


async def append_profile(input_data: AppendProfileInput) -> AppendProfileOutput:
    """
    POST /profile/append — adiciona conteúdo ao perfil existente.
    O texto é encodado em Base64 antes de enviar.
    """
    async with create_http_client() as client:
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


async def get_profile() -> GetProfileOutput:
    """
    GET /profile — consulta o perfil atual.
    """
    async with create_http_client() as client:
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


async def delete_profile() -> DeleteProfileOutput:
    """
    DELETE /profile — remove o perfil e dispara limpeza do PGVector.
    """
    async with create_http_client() as client:
        logger.info("Chamando DELETE /profile")
        response = await client.delete("/profile")
        raise_for_status(response)
        data = response.json()

    return DeleteProfileOutput(
        profile_id=data["profile_id"],
        deleted=data["deleted"],
    )


# ── Jobs ──────────────────────────────────────────────────────────────────────

async def create_job(input_data: CreateJobInput) -> CreateJobOutput:
    """
    POST /jobs — cadastra nova vaga para indexação.
    O original_text é encodado em Base64 antes de enviar.
    """
    async with create_http_client() as client:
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


async def get_job_status(job_id: str) -> GetJobStatusOutput:
    """
    GET /jobs/{job_id}/status — consulta status de indexação da vaga.
    """
    async with create_http_client() as client:
        logger.info("Chamando GET /jobs/%s/status", job_id)
        response = await client.get(f"/jobs/{job_id}/status")
        raise_for_status(response)
        data = response.json()

    return GetJobStatusOutput(
        job_id=data["job_id"],
        status=data["status"],
        error_reason=data.get("error_reason"),
    )


async def delete_job(job_id: str) -> DeleteJobOutput:
    """
    DELETE /jobs/{job_id} — remove a vaga.
    """
    async with create_http_client() as client:
        logger.info("Chamando DELETE /jobs/%s", job_id)
        response = await client.delete(f"/jobs/{job_id}")
        raise_for_status(response)
        data = response.json()

    return DeleteJobOutput(
        job_id=data["job_id"],
        deleted=data["deleted"],
    )