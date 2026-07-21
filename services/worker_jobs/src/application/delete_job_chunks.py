"""
Application Service — Use Case: DeleteJobChunksUseCase
"""
import logging
logger = logging.getLogger(__name__)

from src.domain.value_objects import UUID
from src.domain.ports.job_chunk_repository import JobChunkRepository
from src.domain.ports.event_publisher import EventPublisher
from src.domain.events import JobChunksDeleted


class DeleteJobChunksUseCase:
    """
    Orquestra a remoção dos chunks de uma Job deletada.
    Consumido pelo SQS consumer ao receber JobDeleted.

    Simples e direto — sem transição de status de Job
    (a Job já foi removida do banco pelo api-gateway).
    """

    def __init__(
            self, 
            job_chunk_repository: JobChunkRepository,
            event_publisher:          EventPublisher
        ) -> None:
        self._job_chunk_repository = job_chunk_repository
        self._event_publisher      = event_publisher  

    async def execute(self, job_id: UUID) -> None:
        """
        Remove todos os chunks associados à Job deletada.

        Args:
            job_id: UUID da Job — vem do payload do evento JobDeleted.
        """
        logger.info("Removendo chunks | job_id=%s", job_id)
        await self._job_chunk_repository.delete_by_job_id(job_id)
        logger.info("Chunks removidos | job_id=%s", job_id)

        logger.info("Disparando evento JobChunkDeleted de chunks | job_id=%s", job_id)
        await self._event_publisher.publish_job_chunks_deleted(
        JobChunksDeleted(job_id=job_id)
    )