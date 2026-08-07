"""
Porta de saída — persistência do AgentState no PostgreSQL.

Sessão identificada por profile_id (UNIQUE) — não por session_id efêmero.
Uma sessão por usuário, restaurada automaticamente no login.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from src.domain.session import AgentState


class SessionRepository(ABC):

    @abstractmethod
    async def get(self, profile_id: uuid.UUID) -> AgentState | None:
        """
        Carrega o estado da sessão pelo profile_id.
        Retorna None se a sessão não existe — primeira conversa do usuário.
        """
        ...

    @abstractmethod
    async def save(self, state: AgentState) -> None:
        """
        Persiste o estado atual da sessão.
        Upsert por profile_id.
        """
        ...

    @abstractmethod
    async def delete(self, profile_id: uuid.UUID) -> None:
        """
        Remove a sessão — chamado por DELETE /auth/session.
        Usuário começa conversa do zero na próxima interação.
        """
        ...