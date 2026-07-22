
"""
Application Service — Use Case: MarkJobIndexedUseCase
 
Consumido pelo SQS consumer interno do api-gateway ao receber JobIndexed.
Atualiza o status da Job para INDEXED no banco.
 
Se a Job não existe (foi deletada enquanto o worker indexava),
ignora silenciosamente — não é erro, é race condition esperada.
"""

from __future__ import annotations
import logging

from src.domain.ports.job_repository import JobRepository
from src.domain.job import JobId

logger = logging.getLogger(__name__)

class MarkJobIndexedUseCase:

    def __init__(self, job_repository: JobRepository):
        self._job_repository = job_repository
        
    async def execute(self, job_id: JobId, total_chunks: int) -> None:
        """
        Marca a Job como INDEXED.
 
        Args:
            job_id:       ID da Job — vem do payload do evento JobIndexed.
            total_chunks: total de chunks gerados — informação de diagnóstico.
        """
        job = await self._job_repository.find_by_id(job_id)
        if job is None:
            # Job foi deletada enquanto o worker indexava — ignora
            logger.warning(
                "JobIndexed recebido para Job inexistente — ignorando | job_id=%s",
                job_id,
            )
            return
        
        job.mark_as_indexed()
        await self._job_repository.save(job)

        logger.info(
            "Job marcada como INDEXED | job_id=%s total_chunks=%d",
            job_id, total_chunks,
        )