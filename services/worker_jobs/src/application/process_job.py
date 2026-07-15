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

from src.domain.services.job_chunker import JobChunker
from src.domain.ports.job_repository import JobRepository
from src.domain.ports.job_chunk_repository import JobChunkRepository
from src.domain.ports.embedding_port import EmbeddingPort
from src.application.exceptions import JobNotFoundError
from src.domain.value_objects import UUID

logger = logging.getLogger(__name__)


class ProcessJobUseCase:
    """
    Orquestra o pipeline completo de indexação de uma Job.

    Recebe dependências via construtor — permite injeção de fakes
    nos testes unitários sem precisar de banco ou Ollama rodando.
    """

    def __init__(
        self,
        job_repository:       JobRepository,
        job_chunk_repository: JobChunkRepository,
        embedding_port:       EmbeddingPort,
    ) -> None:
        self._job_repository       = job_repository
        self._job_chunk_repository = job_chunk_repository
        self._embedding_port       = embedding_port
        self._chunker              = JobChunker()

    async def execute(self, job_id: UUID, original_text: str) -> None:
        """
        Executa o pipeline de indexação para uma Job.

        Args:
            job_id:        UUID da Job — vem do payload do evento JobCreated.
            original_text: texto da vaga já decodificado de Base64.

        Raises:
            JobNotFoundError: Job não existe no banco — não deve ser reprocessada.
            Exception:        qualquer falha no pipeline — SQS faz retry via
                              visibility timeout até maxReceiveCount → DLQ.
        """
        # 1. Carrega a Job
        job = await self._job_repository.find_by_id(job_id)

        if job is None:
            raise JobNotFoundError(
                f"Job não encontrada no banco: '{job_id}'. "
                f"Mensagem órfã ou race condition — enviando para DLQ."
            )

        logger.info("Iniciando indexação | job_id=%s", job_id)

        try:
            # 2. Transita para PROCESSING
            job.start_processing()
            await self._job_repository.save(job)

            # 3. Chunking semântico via heurística
            chunks = self._chunker.chunk(job_id=job_id, original_text=original_text)
            logger.info(
                "Chunking concluído | job_id=%s chunks=%d",
                job_id, len(chunks),
            )

            # 4. Gera embeddings em batch
            chunks = await self._embedding_port.embed_batch(chunks)
            logger.info("Embeddings gerados | job_id=%s", job_id)

            # 5. Persiste chunks no PGVector
            await self._job_chunk_repository.save_batch(chunks)
            logger.info("Chunks persistidos | job_id=%s", job_id)

            # 6. Transita para INDEXED
            job.mark_as_indexed()
            await self._job_repository.save(job)
            logger.info("Indexação concluída | job_id=%s", job_id)

        except Exception as exc:
            # Registra o erro no domínio antes de relançar
            reason = f"{type(exc).__name__}: {exc}"
            logger.error("Falha na indexação | job_id=%s erro=%s", job_id, reason)

            job.mark_as_error(reason=reason)
            await self._job_repository.save(job)

            # Relança — SQS recoloca na fila via visibility timeout
            raise