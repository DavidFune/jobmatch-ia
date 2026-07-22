"""
Application Service — Use Case: MarkJobErrorUseCase

Consumido pelo SQS consumer interno do api-gateway ao receber JobIndexingFailed.
Atualiza o status da Job para ERROR no banco com o motivo do erro.

Nota: JobIndexingFailed é um evento futuro — quando o worker_jobs
implementar publicação de erros. Por ora, o status ERROR é atingido
via retry esgotado + DLQ, sem notificação ativa ao api-gateway.
"""

from __future__ import annotations

import logging

from src.domain.job import JobId
from src.domain.ports.job_repository import JobRepository

logger = logging.getLogger(__name__)


class MarkJobErrorUseCase:

    def __init__(self, job_repository: JobRepository) -> None:
        self._job_repository = job_repository

    async def execute(self, job_id: str, reason: str) -> None:
        """
        Marca a Job como ERROR com o motivo registrado.
        """
        job = await self._job_repository.find_by_id(JobId.from_string(job_id))

        if job is None:
            logger.warning(
                "JobIndexingFailed recebido para Job inexistente | job_id=%s",
                job_id,
            )
            return

        job.mark_as_error(reason=reason)
        await self._job_repository.save(job)

        logger.info("Job marcada como ERROR | job_id=%s reason=%s", job_id, reason)