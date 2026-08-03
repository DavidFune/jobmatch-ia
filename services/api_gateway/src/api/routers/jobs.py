"""
Router FastAPI — endpoints de Job.

Richardson Maturity Level 2:
- Recursos nomeados como substantivos (/jobs, /jobs/{job_id})
- Verbos HTTP com semântica correta (POST, GET, DELETE)
- HTTP status codes precisos por operação

GET /jobs aceita query param ?status= para filtrar.
Se vazio ou ausente, retorna todas as Jobs.
"""

from __future__ import annotations

import os
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.schemas import (
    CreateJobRequest,
    CreateJobResponse,
    DeleteJobResponse,
    JobStatusResponse,
    JobSummaryResponse,
)
from src.application.create_job import CreateJobInput, CreateJobUseCase
from src.application.delete_job import DeleteJobInput, DeleteJobUseCase
from src.domain.value_objects.job_status import JobStatus
from src.application.get_job_status import GetJobStatusUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_job_repository import SQLAlchemyJobRepository

router = APIRouter(prefix="/jobs", tags=["jobs"])

QUEUE_JOBS    = os.getenv("QUEUE_JOBS_URL")
QUEUE_PROFILE = os.getenv("QUEUE_PROFILE_URL")
SQS_ENDPOINT  = os.getenv("SQS_ENDPOINT")

# ── Dependency factories ───────────────────────────────────────────────────────

def get_job_repository(session: AsyncSession = Depends(get_session)):
    return SQLAlchemyJobRepository(session)


def get_event_publisher():
    return SQSEventPublisher(
        sqs_endpoint=SQS_ENDPOINT,
        queue_jobs_url=QUEUE_JOBS,
        queue_profile_url=QUEUE_PROFILE
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=CreateJobResponse,
    status_code=201,
    summary="Cadastrar nova vaga",
    responses={422: {"description": "Campos obrigatórios ausentes ou inválidos"}},
)
async def create_job(
    body: CreateJobRequest,
    repository=Depends(get_job_repository),
    publisher=Depends(get_event_publisher),
) -> CreateJobResponse:
    """
    Cadastra uma nova vaga e enfileira para indexação assíncrona.
    Retorna job_id e status=queued imediatamente — não aguarda a indexação.
    Use GET /jobs/{job_id}/status para acompanhar o progresso.
    """
    use_case = CreateJobUseCase(repository, publisher)
        
    output   = await use_case.execute(CreateJobInput(
        company=body.company,
        title=body.title,
        original_text=body.original_text,
    ))
    return CreateJobResponse(job_id=output.job_id, status=output.status)


@router.get(
    "",
    response_model=list[JobSummaryResponse],
    summary="Listar vagas",
)
async def list_jobs(
    status: JobStatus | None = Query(
        default=None,
        description="Filtrar por status. Omitir para retornar todas.",
    ),
    repository=Depends(get_job_repository),
) -> list[JobSummaryResponse]:
    """
    Lista vagas cadastradas.
    - Sem ?status → retorna todas
    - Com ?status=indexed → retorna apenas as indexadas (prontas para análise)
    """
    if status == JobStatus.INDEXED:
        jobs = await repository.find_indexed()
    elif status is not None:
        # Filtro genérico — dataset pequeno, sem impacto de performance
        all_jobs = await repository.find_all()
        jobs = [j for j in all_jobs if j.status == status]
    else:
        jobs = await repository.find_all()
 
    return [
        JobSummaryResponse(
            job_id=str(job.id),
            company=job.company,
            title=job.title,
            status=job.status.value,
        )
        for job in jobs
    ]


@router.get(
    "/{job_id}/status",
    response_model=JobStatusResponse,
    summary="Consultar status de uma vaga",
    responses={404: {"description": "Vaga não encontrada"}},
)
async def get_job_status(
    job_id: str,
    repository=Depends(get_job_repository),
) -> JobStatusResponse:
    """
    Retorna o status atual de uma vaga.
    Usado pelo Gradio para polling após o cadastro:
    queued → indexed | error
    """
    use_case = GetJobStatusUseCase(repository)
    output   = await use_case.execute(job_id)
    return JobStatusResponse(
        job_id=output.job_id,
        status=output.status,
        error_reason=output.error_reason,
    )


@router.delete(
    "/{job_id}",
    response_model=DeleteJobResponse,
    summary="Remover vaga",
    responses={404: {"description": "Vaga não encontrada"}},
)
async def delete_job(
    job_id: str,
    repository=Depends(get_job_repository),
    publisher=Depends(get_event_publisher),
) -> DeleteJobResponse:
    """
    Remove a vaga do banco e publica JobDeleted na fila SQS.
    O worker-vagas limpa os chunks associados no PGVector.
    Analyses associadas não são removidas automaticamente.
    """
    use_case = DeleteJobUseCase(repository, publisher)
    output   = await use_case.execute(DeleteJobInput(job_id=job_id))
    return DeleteJobResponse(job_id=output.job_id, deleted=output.deleted)