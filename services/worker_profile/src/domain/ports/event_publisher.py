"""
Porta de saída — publicação do evento ProfileIndexed.

Definição:
- O worker_profile PUBLICA eventos (ProfileIndexed)
  além de consumir (ProfileUpdated).
- O api-gateway consome ProfileIndexed para atualizar
  o status do Profile para INDEXED.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.events import ProfileIndexed


class EventPublisher(ABC):

    @abstractmethod
    async def publish_profile_indexed(self, event: ProfileIndexed) -> None:
        """
        Publica ProfileIndexed na fila SQS fila-perfil.
        O api-gateway consome e atualiza status do Profile para INDEXED.
        """
        ...