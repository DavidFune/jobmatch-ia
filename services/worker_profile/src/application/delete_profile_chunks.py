"""
Application Service — Use Case: DeleteProfileChunksUseCase

Consumido pelo SQS consumer ao receber ProfileDeleted.
Remove todos os chunks do perfil do PGVector — evita registros órfãos
quando o usuário deleta o perfil e cria um novo com profile_id diferente.
"""

from __future__ import annotations

import logging
from src.domain.value_objects import UUID
from src.domain.ports.profile_chunk_repository import ProfileChunkRepository

logger = logging.getLogger(__name__)


class DeleteProfileChunksUseCase:

    def __init__(self, profile_chunk_repository: ProfileChunkRepository) -> None:
        self._chunk_repository = profile_chunk_repository

    async def execute(self, profile_id: UUID) -> None:
        """
        Remove todos os chunks do perfil do PGVector.

        Operação idempotente — se os chunks já foram removidos
        (ou nunca existiram), não lança exceção.
        """
        logger.info("Removendo chunks do perfil | profile_id=%s", profile_id)
        await self._chunk_repository.delete_by_profile_id(profile_id)
        logger.info("Chunks removidos | profile_id=%s", profile_id)