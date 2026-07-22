
"""
Application Service — Use Case: MarkProfileIndexedUseCase
 
Consumido pelo SQS consumer interno do api-gateway ao receber ProfileIndexed.
Atualiza o status do Profile para INDEXED com total_chunks no banco.
"""

from __future__ import annotations
import logging

from src.domain.ports.profile_repository import ProfileRepository
from src.domain.profile import ProfileId

logger = logging.getLogger(__name__)

class MarkProfileIndexedUseCase:

    def __init__(self, profile_repository: ProfileRepository):
        self._profile_repository = profile_repository

    async def execute(self, profile_id: ProfileId, total_chunks: int) -> None:
        """
        Marca Profile como INDEXED com total de chunks gerados.

        Args:
            profile_id: ID do Profile - vem do payload do evento ProfileIndexed
            total_chunks: total de chunks gerados pelo worker_profile
        """
        profile = await self._profile_repository.find_by_id(profile_id)
        
        if profile is None:
            logger.warning(
                "ProfileIndexed recebido para Profile inexistente | profile_id=%s",
                profile_id.__str__(),
            )
            return
        
        profile.mark_as_indexed(total_chunks=total_chunks)
        await self._profile_repository.save(profile)
        
        logger.info(
            "Profile marcado como INDEXED | profile_id=%s total_chunks=%d",
            profile_id, total_chunks,
        )