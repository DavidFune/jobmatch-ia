"""
Application Service — Use Case: ProcessProfileUseCase

Responsabilidade:
- Orquestrar o pipeline de indexação do perfil profissional.
- Consumido pelo SQS consumer ao receber ProfileUpdated.

Definição:
- Stateless — não acessa banco de entidades (profiles).
  Todos os dados necessários vêm do evento ProfileUpdated.
- Fluxo always fresh: remove chunks anteriores antes de indexar.
- Publica ProfileIndexed após conclusão — api-gateway atualiza status.

Pipeline:
    1. Limpa chunks anteriores do PGVector (always fresh)
    2. Faz chunking semântico via ProfileChunker
    3. Gera embeddings em batch via EmbeddingPort
    4. Persiste novos chunks no PGVector
    5. Publica ProfileIndexed

Tratamento de erro:
    - Qualquer falha → relança exceção
    - SQS recoloca na fila via visibility timeout
    - Sem retry manual, sem acesso ao banco de entidades
"""

from __future__ import annotations

import logging

from src.domain.events import ProfileIndexed
from src.domain.services.profile_chunker import ProfileChunker
from src.domain.ports.profile_chunk_repository import ProfileChunkRepository
from src.domain.ports.embedding_port import EmbeddingPort
from src.domain.value_objects import UUID
from src.domain.ports.event_publisher import EventPublisher

logger = logging.getLogger(__name__)


class ProcessProfileUseCase:
    """
    Orquestra o pipeline completo de indexação do perfil.

    Recebe dependências via construtor — permite injeção de fakes
    nos testes unitários sem precisar de banco, Ollama ou SQS.
    """

    def __init__(
        self,
        profile_chunk_repository: ProfileChunkRepository,
        embedding_port:           EmbeddingPort,
        event_publisher:          EventPublisher,
    ) -> None:
        self._chunk_repository = profile_chunk_repository
        self._embedding_port   = embedding_port
        self._event_publisher  = event_publisher
        self._chunker          = ProfileChunker()

    async def execute(self, profile_id: UUID, profile_text: str) -> None:
        """
        Executa o pipeline always fresh de indexação do perfil.

        Args:
            profile_id:   UUID do Profile — vem do payload do evento ProfileUpdated.
            profile_text: texto completo do perfil já decodificado de Base64.

        Raises:
            Exception: qualquer falha no pipeline — SQS faz retry via
                       visibility timeout até maxReceiveCount → DLQ.
        """
        logger.info("Iniciando indexação do perfil | profile_id=%s", profile_id)

        try:
            # 1. Always fresh — remove chunks anteriores antes de reindexar
            await self._chunk_repository.delete_by_profile_id(profile_id)
            logger.info("Chunks anteriores removidos | profile_id=%s", profile_id)

            # 2. Chunking semântico via heurística
            chunks = self._chunker.chunk(
                profile_id=profile_id,
                profile_text=profile_text,
            )
            logger.info(
                "Chunking concluído | profile_id=%s chunks=%d",
                profile_id, len(chunks),
            )

            # 3. Gera embeddings em batch
            chunks = await self._embedding_port.embed_batch(chunks)
            logger.info("Embeddings gerados | profile_id=%s", profile_id)

            # 4. Persiste novos chunks no PGVector
            await self._chunk_repository.save_batch(chunks)
            logger.info("Chunks persistidos | profile_id=%s", profile_id)

            # 5. Publica ProfileIndexed — api-gateway atualiza status do Profile
            await self._event_publisher.publish_profile_indexed(
                ProfileIndexed(
                    profile_id=profile_id,
                    total_chunks=len(chunks),
                )
            )
            logger.info(
                "Indexação concluída | profile_id=%s total_chunks=%d",
                profile_id, len(chunks),
            )

        except Exception as exc:
            logger.error(
                "Falha na indexação do perfil | profile_id=%s erro=%s",
                profile_id, exc,
            )
            # Relança — SQS recoloca na fila via visibility timeout
            raise