"""
Application Service — Use Case: DeleteProfileUseCase

Publica ProfileDeleted após remoção — worker_profile limpa
os chunks do PGVector evitando registros órfãos.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from src.domain.events import ProfileDeleted
from src.domain.ports.profile_repository import ProfileRepository, UserId
from src.domain.ports.event_publisher import EventPublisher
from src.application.get_profile import ProfileNotFoundError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeleteProfileOutput:
    profile_id: str
    deleted:    bool


class DeleteProfileUseCase:

    def __init__(
        self,
        profile_repository: ProfileRepository,
        event_publisher:    EventPublisher,
    ) -> None:
        self._profile_repository = profile_repository
        self._event_publisher    = event_publisher

    async def execute(self, user_id: str) -> DeleteProfileOutput:
        """
        Remove o Profile e publica ProfileDeleted para limpeza do PGVector.

        Fluxo:
            1. Busca o Profile atual
            2. Lança ProfileNotFoundError se não existe
            3. Deleta do banco
            4. Publica ProfileDeleted → worker_profile remove chunks do PGVector
        """
        user_id = UserId.from_string(user_id)
        profile = await self._profile_repository.find_current(user_id)

        if profile is None:
            raise ProfileNotFoundError("Nenhum perfil cadastrado para remover.")

        profile_id = str(profile.id)

        await self._profile_repository.delete(profile.id)

        # Publica ProfileDeleted — worker_profile limpa PGVector
        await self._event_publisher.publish_profile_deleted(
            ProfileDeleted(profile_id=profile_id)
        )

        logger.info("Profile deletado | profile_id=%s", profile_id)

        return DeleteProfileOutput(profile_id=profile_id, deleted=True)