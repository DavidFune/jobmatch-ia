"""
Application Service — Use Case: ProcessJobUseCase

Responsabilidade:
- Orquestrar o pipeline de indexação de uma Job.
- Consumido pelo SQS consumer ao receber JobCreated.

Pipeline:
    1. Carrega a Job do banco
    2. Transita para PROCESSING
    3. Faz chunking semântico via JobChunker
    4. Gera embeddings em batch via EmbeddingPort
    5. Persiste chunks no PGVector via JobChunkRepository
    6. Transita para INDEXED

Tratamento de erro:
    - Qualquer falha no pipeline → marca Job como ERROR com motivo
    - Relança a exceção → SQS recoloca na fila via visibility timeout
    - Sem retry manual no código — o SQS gerencia via maxReceiveCount → DLQ
"""

from __future__ import annotations

import logging

from src.domain.events import JobIndexed
from src.domain.services.job_chunker import JobChunker
from src.domain.ports.event_publisher import EventPublisher
from src.domain.ports.job_chunk_repository import JobChunkRepository
from src.domain.ports.embedding_port import EmbeddingPort
from src.application.exceptions import JobNotFoundError
from src.domain.value_objects import UUID

logger = logging.getLogger(__name__)


class ProcessProfileUseCase:
    """
    Orquestra o pipeline completo de indexação da vaga.

    Recebe dependências via construtor — permite injeção de fakes
    nos testes unitários sem precisar de banco, Ollama ou SQS.
    """

    def __init__(
        self,
        job_chunk_repository: JobChunkRepository,
        embedding_port:           EmbeddingPort,
        event_publisher:          EventPublisher,
    ) -> None:
        self._chunk_repository = job_chunk_repository
        self._embedding_port   = embedding_port
        self._event_publisher  = event_publisher
        self._chunker          = JobChunker()

    async def execute(self, job_id, original_text) -> None:
        """
        Executa o pipeline always fresh de indexação da vaga.

        Args:
            job_id:   UUID do Profile — vem do payload do evento ProfileUpdated.
            job_text: texto completo da vaga já decodificado de Base64.

        Raises:
            Exception: qualquer falha no pipeline — SQS faz retry via
                       visibility timeout até maxReceiveCount → DLQ.
        """
        logger.info("Iniciando indexação da vaga | job_id=%s", job_id)

        try:

            # 1. Chunking semântico via heurística
            chunks = self._chunker.chunk(
                job_id=job_id,
                original_text=original_text
            )
            logger.info(
                "Chunking concluído | job_id=%s chunks=%d",
                job_id, len(chunks),
            )

            # 2. Gera embeddings em batch
            chunks = await self._embedding_port.embed_batch(chunks)
            logger.info("Embeddings gerados | job_id=%s", job_id)

            # 3. Persiste novos chunks no PGVector
            await self._chunk_repository.save_batch(chunks)
            logger.info("Chunks persistidos | job_id=%s", job_id)

            # 4. Publica ProfileIndexed — api-gateway atualiza status do Profile
            await self._event_publisher.publish_job_indexed(
                JobIndexed(
                    job_id=job_id,
                    total_chunks=len(chunks),
                )
            )
            logger.info(
                "Indexação concluída | job_id=%s total_chunks=%d",
                job_id, len(chunks),
            )

        except Exception as exc:
            logger.error(
                "Falha na indexação da vaga | job_id=%s erro=%s",
                job_id, exc,
            )
            # Relança — SQS recoloca na fila via visibility timeout
            raise