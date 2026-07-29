"""
Porta de saída — persistência do AgentState no PostgreSQL.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.session import AgentState


class SessionRepository(ABC):

    @abstractmethod
    async def get(self, session_id: str) -> AgentState | None:
        """
        Carrega o estado da sessão pelo session_id.
        Retorna None se a sessão não existe — nova conversa.
        """

    @abstractmethod
    async def save(self, state: AgentState) -> None:
        """
        Persiste o estado atual da sessão.
        Upsert por session_id.
        """