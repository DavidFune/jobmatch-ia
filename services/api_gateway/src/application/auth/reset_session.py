"""
Use Case: ResetSessionUseCase

Remove a sessão do usuário — ele começa a conversa do zero.
A sessão antiga é deletada do banco pelo agent_service.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from src.domain.exceptions import UserNotFoundError
from src.domain.ports.user_repository import UserRepository, UserId

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResetSessionOutput:
    user_id: str
    message: str


class ResetSessionUseCase:

    def __init__(self, user_repository: UserRepository) -> None:
        self._user_repository = user_repository

    async def execute(self, user_id: UserId) -> ResetSessionOutput:
        user = await self._user_repository.find_by_id(user_id)
        if user is None:
            raise UserNotFoundError(f"Usuário '{user_id.__str__()}' não encontrado.")

        user.reset_session()
        await self._user_repository.save(user)

        logger.info("Sessão resetada | user_id=%s", user_id.__str__())

        return ResetSessionOutput(
            user_id=user_id.__str__(),
            message="Sessão encerrada. Uma nova conversa será iniciada no próximo acesso.",
        )